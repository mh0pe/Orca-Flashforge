// Execute original 3MF importers against immutable, externally sourced files.
// Expected geometry comes from independently parsed package XML, not native output.
#include "libslic3r/Model.hpp"
#include "libslic3r/Format/3mf.hpp"
#include "libslic3r/Format/bbs_3mf.hpp"
#include "libslic3r/Config.hpp"
#include "libslic3r/PrintConfig.hpp"
#include "libslic3r/Preset.hpp"
#include "libslic3r/Thread.hpp"
#include "libslic3r/Utils.hpp"
#include <tbb/global_control.h>
#include <tbb/task_arena.h>
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>

using namespace Slic3r;
using nlohmann::json;
namespace reference_fs = std::filesystem;
static unsigned checks = 0;

static void check(bool value, const std::string &message) {
    ++checks;
    if (!value) throw std::runtime_error(message);
}

static void near(double actual, double expected, const std::string &message) {
    check(std::isfinite(actual) && std::abs(actual-expected) <= 2e-5*std::max(1.,std::abs(expected)),
          message+": actual="+std::to_string(actual)+", expected="+std::to_string(expected));
}

static json profile() {
    return {{"ndebug",
#ifdef NDEBUG
             true
#else
             false
#endif
            }, {"orca_check_gcode_placeholders",ORCA_CHECK_GCODE_PLACEHOLDERS},
            {"tbb_max_allowed_parallelism",tbb::global_control::active_value(tbb::global_control::max_allowed_parallelism)},
            {"tbb_task_arena_max_concurrency",tbb::this_task_arena::max_concurrency()}};
}

static json model_observation(const Model &model) {
    size_t objects=model.objects.size(), volumes=0, instances=0, triangles=0, instanced=0;
    json object_rows=json::array();
    for (const auto *object:model.objects) {
        size_t facets=0;
        for (const auto *volume:object->volumes) facets += volume->mesh().its.indices.size();
        volumes += object->volumes.size();
        instances += object->instances.size();
        triangles += facets;
        instanced += facets*object->instances.size();
        object_rows.push_back({{"name",object->name},{"volumes",object->volumes.size()},
                               {"instances",object->instances.size()},{"triangles",facets}});
    }
    json result={{"objects",objects},{"volumes",volumes},{"instances",instances},
                 {"stored_triangles",triangles},{"instance_triangles",instanced},{"object_rows",object_rows}};
    if (objects && instances) {
        auto box=model.bounding_box_exact();
        result["bbox_min"]={box.min.x(),box.min.y(),box.min.z()};
        result["bbox_max"]={box.max.x(),box.max.y(),box.max.z()};
    }
    return result;
}

static json config_observation(const DynamicPrintConfig &config) {
    json result=json::object();
    for (const auto &key:{"filament_colour","filament_type"}) {
        auto *option=config.opt<ConfigOptionStrings>(key);
        if (option) result[key]=option->values;
    }
    for (const auto &key:{"printer_model","printer_variant"}) {
        auto *option=config.opt<ConfigOptionString>(key);
        if (option) result[key]=option->value;
    }
    return result;
}

int main(int argc,char **argv) {
    if (argc!=6) return 2;
    const std::string name=argv[1], mode=argv[2];
    std::ifstream expectation_stream(argv[4]);
    json selected;expectation_stream>>selected;
    const json expected=selected.at("expected");
    const std::string input=argv[3];
    tbb::global_control global(tbb::global_control::max_allowed_parallelism,1);
    tbb::task_arena arena(1);
    return arena.execute([&]() -> int {
        const json before=profile();
        json observation=json::object();
        try {
            check(before.at("ndebug")==true && before.at("orca_check_gcode_placeholders")==0,
                  "recorded release ABI is active");
            check(before.at("tbb_max_allowed_parallelism")==1 && before.at("tbb_task_arena_max_concurrency")==1,
                  "one-slot global and task-arena limits are active");
            reference_fs::create_directories(argv[5]);
            set_data_dir(argv[5]);set_temporary_dir(argv[5]);
            const char *resources=std::getenv("FLASHFORGE_CORE_RESOURCE_DIR");
            check(resources!=nullptr,"runtime resource directory supplied");
            set_resources_dir(resources);save_main_thread_id();
            Model model;
            DynamicPrintConfig config;
            ConfigSubstitutionContext substitutions(ForwardCompatibilitySubstitutionRule::Enable);
            PlateDataPtrs plates;
            std::vector<Preset*> presets;
            bool is_bbs=false;
            Semver version;
            json callbacks=json::array();
            int cancel_stage=-1;
            if (mode.rfind("cancel-",0)==0) cancel_stage=std::stoi(mode.substr(7));
            auto progress=[&](int stage,int current,int total,bool &cancel) {
                callbacks.push_back({{"stage",stage},{"current",current},{"total",total}});
                if (stage==cancel_stage) cancel=true;
            };
            bool returned=false;
            if (mode=="legacy") {
                returned=load_3mf(input.c_str(),config,substitutions,&model,false);
            } else {
                LoadStrategy strategy=LoadStrategy::AddDefaultInstances|LoadStrategy::Silence;
                if (mode!="config-only") strategy=strategy|LoadStrategy::LoadModel;
                if (mode!="model-only") strategy=strategy|LoadStrategy::LoadConfig;
                returned=load_bbs_3mf(input.c_str(),&config,&substitutions,&model,&plates,&presets,
                                      &is_bbs,&version,progress,strategy);
            }
            observation={{"return",returned},{"is_bbs",is_bbs},{"plate_count",plates.size()},
                         {"preset_count",presets.size()},{"callbacks",callbacks},
                         {"model",model_observation(model)},{"config",config_observation(config)}};
            if (cancel_stage>=0) {
                check(!callbacks.empty(),"cancellation fixture receives progress callbacks");
                check(callbacks.back().at("stage")==cancel_stage,"execution reaches exactly the requested cancellation stage");
                check(!returned,"requested progress cancellation returns false");
            } else if (!expected.at("package_root_exists").get<bool>()) {
                check(!returned,"missing package model target is rejected");
                check(model.objects.empty(),"missing target does not manufacture a model");
                check(callbacks.size()>=2,"negative package traverses open and relationship lookup");
            } else {
                check(returned,"reference import returns success");
                if (mode!="config-only") {
                    const auto &actual=observation.at("model");
                    check(actual.at("instance_triangles")==expected.at("instance_triangles"),
                          "native instanced triangle count equals independent XML graph count");
                    check(actual.at("objects").get<size_t>()>0,"import preserves nonempty source model");
                    check(actual.at("instances").get<size_t>()==expected.at("build_items").get<size_t>(),
                          "native instance count equals source build-item count");
                    for (int i=0;i<3;++i) {
                        near(actual.at("bbox_min").at(i),expected.at("bbox_min").at(i),"source-geometry minimum axis "+std::to_string(i));
                        near(actual.at("bbox_max").at(i),expected.at("bbox_max").at(i),"source-geometry maximum axis "+std::to_string(i));
                    }
                } else {
                    check(model.objects.empty(),"configuration-only import omits model geometry");
                }
                if (mode!="legacy" && mode!="model-only") {
                    for (auto it=expected.at("selected_project_settings").begin();it!=expected.at("selected_project_settings").end();++it) {
                        check(observation.at("config").contains(it.key()),"project setting exists: "+it.key());
                        check(observation.at("config").at(it.key())==it.value(),"project setting matches literal source: "+it.key());
                    }
                    if (!expected.at("plate_count").is_null())
                        check(plates.size()==expected.at("plate_count").get<size_t>(),"plate count equals independent model-settings XML count");
                }
            }
            for (auto *plate:plates) delete plate;
            for (auto *preset:presets) delete preset;
            check(profile()==before,"execution profile remains unchanged");
            std::cout<<json{{"case",name},{"status","passed"},{"assertions",checks},
                           {"execution_profile_before",before},{"execution_profile",profile()},
                           {"observation",observation}}.dump()<<'\n';
            return 0;
        } catch (const std::exception &error) {
            std::cout<<json{{"case",name},{"status","failed"},{"assertions",checks},{"error",error.what()},
                           {"execution_profile_before",before},{"execution_profile",profile()},
                           {"observation",observation}}.dump()<<'\n';
            return 1;
        }
    });
}
