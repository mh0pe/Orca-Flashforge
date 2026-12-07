// Reconstructed after workspace loss from retained test-source/tool-call history.
// This fixture exercises the original core archive, with no replacement product
// implementations. -fno-access-control is applied only to this test translation unit.
#include "libslic3r/AppConfig.hpp"
#include "libslic3r/GCode.hpp"
#include "libslic3r/GCode/GCodeProcessor.hpp"
#include "libslic3r/GCode/PressureEqualizer.hpp"
#include "libslic3r/PlaceholderParser.hpp"
#include "libslic3r/Model.hpp"
#include "libslic3r/MeshBoolean.hpp"
#include "libslic3r/Print.hpp"
#include "libslic3r/PresetBundle.hpp"
#include "libslic3r/Thread.hpp"
#include "libslic3r/Utils.hpp"

#include <clocale>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#include <tbb/global_control.h>
#include <tbb/task_arena.h>
#include <unistd.h>

using namespace Slic3r;
using nlohmann::json;
namespace corefs = std::filesystem;
static unsigned checks = 0;
static corefs::path test_directory;
#ifdef NDEBUG
static constexpr bool fixture_ndebug = true;
#else
static constexpr bool fixture_ndebug = false;
#endif

static json execution_profile()
{
    return {{"ndebug", fixture_ndebug},
            {"orca_check_gcode_placeholders", ORCA_CHECK_GCODE_PLACEHOLDERS},
            {"tbb_max_allowed_parallelism",
             tbb::global_control::active_value(tbb::global_control::max_allowed_parallelism)},
            {"tbb_task_arena_max_concurrency", tbb::this_task_arena::max_concurrency()}};
}

static void check(bool condition, const std::string &description)
{
    ++checks;
    if (!condition) throw std::runtime_error(description);
}

static void near(double actual, double expected, const std::string &description)
{
    check(std::isfinite(actual) && std::abs(actual - expected) <= 1e-5 * std::max(1.0, std::abs(expected)),
          description + ": actual=" + std::to_string(actual) + ", expected=" + std::to_string(expected));
}

static AppConfig::LocalMacInfo machines(AppConfig &config)
{
    AppConfig::LocalMacInfo result;
    config.get_local_mahcines(result);
    return result;
}

static void write_json(const corefs::path &path, const json &value)
{
    std::ofstream stream(path);
    stream << value.dump(2);
    check(bool(stream), "fixture JSON written");
}

static json read_json(const corefs::path &path)
{
    std::ifstream stream(path);
    json value;
    stream >> value;
    return value;
}

static std::string read_file(const corefs::path &path)
{
    std::ifstream stream(path, std::ios::binary);
    return std::string(std::istreambuf_iterator<char>(stream), {});
}

static void binding_add_and_update()
{
    AppConfig config;
    check(machines(config).empty(), "initial bindings empty");
    config.save_bind_machine_to_config("alpha", "Printer A", "desk", 0, false);
    config.save_bind_machine_to_config("beta", "Printer B", "lab", 65535, true);
    auto value = machines(config);
    check(value.size() == 2, "two distinct devices retained");
    check(value[0] == AppConfig::MacInfoMap{{"dev_id", "alpha"}, {"dev_name", "Printer A"},
          {"dev_placement", "desk"}, {"dev_pid", "0"}}, "new record has all four fields");
    check(value[1].at("dev_pid") == "65535", "unsigned short upper bound preserved");
    config.save_bind_machine_to_config("alpha", "Renamed", "ignored", 42, false);
    value = machines(config);
    check(value.size() == 2 && value[0].at("dev_name") == "Renamed", "existing ID updates without duplication");
    check(value[0].at("dev_placement") == "desk", "placement retained when update disabled");
    check(value[0].at("dev_pid") == "42", "existing PID updated");
    config.save_bind_machine_to_config("alpha", "Renamed again", "new room", 7, true);
    value = machines(config);
    check(value[0].at("dev_placement") == "new room", "placement update enabled");
    check(value[1].at("dev_name") == "Printer B", "unrelated device unchanged");
    check(config.dirty(), "binding writes mark dirty");
}

static void binding_copy_and_special_values()
{
    AppConfig config;
    config.save_bind_machine_to_config("", "雪\n\"printer\"", "", 17, false);
    auto copy = machines(config);
    copy[0]["dev_name"] = "modified copy";
    copy.clear();
    const auto value = machines(config);
    check(value.size() == 1 && value[0].at("dev_id").empty(), "empty ID preserved by existing API");
    check(value[0].at("dev_name") == "雪\n\"printer\"", "getter returns an independent copy");
    config.save();
    check(!config.dirty(), "successful save clears dirty flag");
    AppConfig restored;
    check(restored.load().empty(), "special values load successfully");
    check(machines(restored) == value, "Unicode and escapes round-trip");
}

static void binding_erase_contract()
{
    AppConfig config;
    config.save_bind_machine_to_config("first", "One", "a", 1, false);
    config.save_bind_machine_to_config("second", "Two", "b", 2, false);
    config.save();
    config.erase_local_machine("first", "wrong");
    check(machines(config).size() == 2 && !config.dirty(), "wrong name does not erase or dirty");
    config.erase_local_machine("missing", "One");
    check(machines(config).size() == 2 && !config.dirty(), "wrong ID does not erase or dirty");
    config.erase_local_machine("second", "Two");
    check(machines(config).size() == 1 && machines(config)[0].at("dev_id") == "first", "matching later record erased");
    check(config.dirty(), "actual erase marks dirty");
    config.erase_local_machine("first", "One");
    check(machines(config).empty(), "matching first record erased");
    config.save();
    config.erase_local_machine("first", "One");
    check(!config.dirty(), "erasing an empty collection is a no-op");
}

static void binding_json_optional_fields()
{
    AppConfig config;
    write_json(config.config_path(), {{"local_machines", json::array({
        {{"dev_id", "legacy"}, {"dev_name", "Legacy"}},
        {{"dev_id", "placement"}, {"dev_name", "Placed"}, {"dev_placement", "room"}},
        {{"dev_id", "pid"}, {"dev_name", "PID"}, {"dev_pid", "123"}},
        {{"dev_id", "full"}, {"dev_name", "Full"}, {"dev_placement", "rack"}, {"dev_pid", "65535"}}
    })}});
    check(config.load().empty(), "legacy and complete records accepted");
    auto value = machines(config);
    check(value.size() == 4, "all records loaded in order");
    check(value[0].size() == 2, "missing optional fields remain absent");
    check(value[1].count("dev_placement") == 1 && value[1].count("dev_pid") == 0, "placement-only record retained");
    check(value[2].count("dev_pid") == 1 && value[2].count("dev_placement") == 0, "PID-only record retained");
    config.save();
    const auto saved = read_json(config.config_path());
    check(saved.at("local_machines").is_array(), "saved bindings use an array");
    check(saved.at("local_machines")[0].size() == 2, "save does not invent optional fields");
    AppConfig restored;
    check(restored.load().empty() && machines(restored) == value, "optional fields round-trip exactly");
}

static void binding_repeated_load_and_reset()
{
    AppConfig config;
    write_json(config.config_path(), {{"local_machines", json::array({{{"dev_id", "id"}, {"dev_name", "Name"}}})}});
    check(config.load().empty() && config.load().empty(), "repeated loads return success");
    check(machines(config).size() == 2, "characterize existing accumulation on repeated load");
    config.reset();
    check(machines(config).size() == 2, "characterize existing reset retaining local bindings");
    config.save_bind_machine_to_config("id", "new", "place", 4, false);
    const auto value = machines(config);
    check(value[0].at("dev_name") == "new" && value[1].at("dev_name") == "Name", "update changes only first duplicate");
    config.erase_local_machine("id", "Name");
    check(machines(config).size() == 1 && machines(config)[0].at("dev_name") == "new", "erase matches name among duplicate IDs");
}

static void binding_bad_input_and_partial_load()
{
    AppConfig config;
    { std::ofstream stream(config.config_path()); stream << "{broken"; }
    check(!config.load().empty(), "malformed JSON returns an error");
    check(machines(config).empty(), "syntax error adds no binding");
    write_json(config.config_path(), {{"local_machines", json::array({
        {{"dev_id", "valid"}, {"dev_name", "Valid"}},
        {{"dev_id", "invalid"}, {"dev_name", 23}}
    })}});
    check(!config.load().empty(), "wrong field type returns an error");
    check(machines(config).size() == 1 && machines(config)[0].at("dev_id") == "valid", "earlier record remains after later parse error");
    write_json(config.config_path(), {{"local_machines", json::array({{{"dev_id", "missing-name"}}})}});
    check(!config.load().empty() && machines(config).size() == 1, "missing required name rejected without new record");
}

static void binding_oracle_corpus()
{
    json rows = json::array();
    for (const std::string id : {"alpha", ""})
        for (const std::string old_placement : {"desk", "", "雪"})
            for (const std::string placement : {"rack", "", "雪"})
                for (const std::string name : {"Renamed", "", "雪\n\"printer\""})
                    for (const unsigned short pid : {0, 1, 42, 65535})
                        for (const bool modify : {false, true}) {
                            AppConfig config;
                            config.save_bind_machine_to_config(id, "Before", old_placement, 17, false);
                            config.save_bind_machine_to_config(id, name, placement, pid, modify);
                            const auto updated = machines(config);
                            check(updated.size() == 1, "bounded binding update preserves one record per identity");
                            config.save_bind_machine_to_config(id, name, placement, pid, modify);
                            check(machines(config) == updated, "bounded binding update is idempotent");
                            rows.push_back({{"id", id}, {"old_placement", old_placement}, {"name", name},
                                            {"placement", placement}, {"pid", pid}, {"modify", modify},
                                            {"result", updated.front()}});
                        }
    check(rows.size() == 432, "native binding oracle corpus has the exact bounded input census");
    write_json(test_directory / "bindings.json", rows);
}

static void binding_partial_state_serialization()
{
    // Explicit internal-state fault injection covers the serializer's existing
    // missing-field guards without replacing any AppConfig implementation.
    AppConfig config;
    const std::vector<std::pair<std::string, std::string>> fields = {
        {"dev_id", "alpha"}, {"dev_name", "Name"}, {"dev_placement", "desk"}, {"dev_pid", "42"}};
    json expected = json::array();
    for (unsigned mask = 0; mask < 16; ++mask) {
        AppConfig::MacInfoMap machine;
        json row;
        for (unsigned bit = 0; bit < fields.size(); ++bit)
            if ((mask & (1u << bit)) != 0) {
                machine[fields[bit].first] = fields[bit].second;
                row[fields[bit].first] = fields[bit].second;
            }
        config.m_local_machines_ff.push_back(machine);
        expected.push_back(row);
    }
    config.save();
    check(read_json(config.config_path()).at("local_machines") == expected,
          "all sixteen partial binding states serialize only fields actually present");
    auto expected_after_erase = machines(config);
    expected_after_erase.erase(expected_after_erase.begin() + 3);
    config.erase_local_machine("alpha", "Name");
    check(machines(config) == expected_after_erase && config.dirty(),
          "erase skips records missing either required field and removes the first complete match");
    config.save_bind_machine_to_config("fresh", "New", "rack", 65535, false);
    expected_after_erase.push_back({{"dev_id", "fresh"}, {"dev_name", "New"},
                                    {"dev_placement", "rack"}, {"dev_pid", "65535"}});
    check(machines(config) == expected_after_erase,
          "new binding skips incomplete identities and appends a complete record");
}

static void printer_preset_round_trip()
{
    const auto input = test_directory / "presets.json";
    const json preset = {{"machine", "AD5M"}, {"material", "PLA"}, {"nozzle", "0.4"}};
    write_json(input, {{"orca_presets", json::array({preset})}});
    AppConfig config;
    config.set_loading_path(input.string());
    check(config.load().empty(), "printer preset JSON loads");
    check(config.has_printer_settings("AD5M"), "preset indexed by machine field");
    check(config.get_printer_setting("AD5M", "material") == "PLA", "preset fields preserved");
    config.save();
    check(read_json(config.config_path()).at("orca_presets") == json::array({preset}), "preset survives save round trip");
}

static void app_language_and_endpoints()
{
    AppConfig config;
    const std::vector<std::pair<std::string, std::string>> languages = {
        {"", ""}, {"x", "x"}, {"en", "en"}, {"en_US", "en"},
        {"zh_CN", "zh-cn"}, {"zh_TW", "zh"}, {"de_DE", "de"}};
    for (const auto &[input, expected] : languages) {
        config.set("language", input);
        check(config.get_language_code() == expected, "language code conversion: " + input);
    }
    const std::string endpoint = "http://www.ishare3d.com/3dapp/public/Orca-Flashforge/appInfo.json";
    check(config.profile_update_url() == "about:blank", "profile update endpoint is disabled");
    check(config.version_check_url() == endpoint, "default FlashForge update endpoint");
    config.set("version_check_url", "https://example.invalid/version.json");
    check(config.version_check_url() == "https://example.invalid/version.json", "configured update endpoint is respected");
    config.set_version_check_url();
    check(config.version_check_url() == endpoint, "endpoint reset restores FlashForge endpoint");
    config.set("version_check_url", "");
    check(config.version_check_url() == endpoint, "empty endpoint falls back to FlashForge endpoint");
    check(corefs::path(config.config_path()).filename() == "Orca-Flashforge.conf", "configuration filename uses frozen product key");
}

static void save_thread_guard()
{
    AppConfig config;
    bool rejected = false;
    std::thread worker([&] {
        try { config.save(); }
        catch (const std::exception &) { rejected = true; }
    });
    worker.join();
    check(rejected, "save from a worker thread is rejected");
    check(!corefs::exists(config.config_path()), "rejected save creates no configuration file");
}

struct OutputFixture {
    corefs::path path;
    GCodeProcessor processor;
    GCode::GCodeOutputStream stream;
    explicit OutputFixture(const std::string &name)
        : path(test_directory / name), stream(std::fopen(path.c_str(), "wb"), processor)
    {
        check(stream.is_open(), "output stream opened");
        processor.initialize(path.string());
    }
    std::string contents() { stream.flush(); return read_file(path); }
};

static void cache_plain_and_newlines()
{
    OutputFixture out("plain.gcode");
    out.stream.write(nullptr);
    out.stream.write("");
    out.stream.writeln("");
    out.stream.write(std::string("A"));
    out.stream.writeln("B");
    out.stream.writeln("C\n");
    check(out.contents().empty(), "write methods cache until explicit drain");
    out.stream.writeCache();
    check(out.contents() == "AB\nC\n", "empty/null writes and line endings preserved");
    check(!out.stream.is_error(), "ordinary output has no C stdio error");
    out.stream.close();
    check(!out.stream.is_open(), "close clears stream state");
    out.stream.close();
    check(!out.stream.is_open(), "close is idempotent");
}

static void cache_reordering()
{
    OutputFixture out("ordered.gcode");
    out.stream.write("HEADER\n");
    out.stream.setInsertPos();
    out.stream.write("G1 X1\n");
    out.stream.write("G1 X2\n");
    out.stream.setCommentPos();
    out.stream.write("; stats\n");
    out.stream.write("; end\n");
    out.stream.writeCache();
    const std::string once = "HEADER\n; stats\n; end\nG1 X1\nG1 X2\n";
    check(out.contents() == once, "trailing comments are moved between header and executable body");
    out.stream.writeCache();
    check(out.contents() == once + once, "characterize repeated writeCache replaying retained cache");
}

static void cache_marker_boundaries()
{
    for (int markers = 0; markers < 4; ++markers) {
        OutputFixture out("markers-" + std::to_string(markers));
        if (markers & 1) out.stream.setInsertPos();
        if (markers & 2) out.stream.setCommentPos();
        out.stream.write("first\n");
        out.stream.write("last\n");
        out.stream.writeCache();
        check(out.contents() == "first\nlast\n", "zero/equal/one marker preserves full output");
    }
    OutputFixture out("end-markers");
    out.stream.write("all\n");
    out.stream.setInsertPos();
    out.stream.setCommentPos();
    out.stream.writeCache();
    check(out.contents() == "all\n", "end markers allow empty comment and executable blocks");
}

static void cache_formatting()
{
    OutputFixture out("format.gcode");
    out.stream.write_format("%s", "");
    out.stream.write_format("%s %d %.2f\n", "M104", 205, 1.25);
    for (size_t length : {size_t(1022), size_t(1023), size_t(1024), size_t(4096)}) {
        std::string value(length, 'x');
        out.stream.write_format("%s", value.c_str());
        out.stream.write_format("\n");
    }
    out.stream.writeCache();
    std::string expected = "M104 205 1.25\n";
    for (size_t length : {size_t(1022), size_t(1023), size_t(1024), size_t(4096)}) expected += std::string(length, 'x') + "\n";
    check(out.contents() == expected, "format output matches integer/float and stack/heap buffer boundaries");
}

static void cache_processor_interaction()
{
    OutputFixture out("processing.gcode");
    const size_t initial = out.processor.get_result().moves.size();
    out.stream.writeln("G1 X10 F600");
    out.stream.write_format("G1 X%d F600\n", 20);
    check(out.processor.get_result().moves.size() == initial, "characterize writeln/format bypassing processor");
    out.stream.write("G1 X30 F600\n");
    check(out.processor.get_result().moves.size() > initial, "plain write feeds actual processor");
    near(out.processor.get_result().moves.back().position.x(), 30.0, "processor sees plain write position");
    const size_t parsed = out.processor.get_result().moves.size();
    out.stream.writeCache();
    check(out.processor.get_result().moves.size() == parsed, "cache drain does not feed processor a second time");
    check(out.contents() == "G1 X10 F600\nG1 X20 F600\nG1 X30 F600\n", "all methods nevertheless reach final file");
}

static void cache_format_error()
{
    OutputFixture out("format-error.gcode");
    check(std::setlocale(LC_CTYPE, "C") != nullptr, "C locale selected for deterministic encoding failure");
    out.stream.write_format("%lc", static_cast<wint_t>(0x100));
    out.stream.write_format("%s", "after-error\n");
    out.stream.writeCache();
    check(out.contents() == "after-error\n", "failed format conversion adds no partial output and later writes work");
}

static void cache_output_error()
{
    FILE *file = std::fopen("/dev/full", "wb");
    check(file != nullptr, "Linux full device opened");
    check(std::setvbuf(file, nullptr, _IONBF, 0) == 0, "full device made unbuffered");
    GCodeProcessor processor;
    processor.initialize("full-device-fixture");
    GCode::GCodeOutputStream stream(file, processor);
    check(!stream.is_error(), "device starts without stdio error");
    stream.writeln("payload");
    check(!stream.is_error(), "cached write does not touch failing device");
    stream.writeCache();
    check(stream.is_error(), "cache drain exposes the actual ENOSPC stdio error");
    stream.close();
    check(!stream.is_open(), "failed output still closes cleanly");
}

static void processor_flow(bool arc, bool clockwise)
{
    const double area = M_PI * 1.75 * 1.75 / 4;
    for (double ratio : {0.0, 0.5, 1.0, 1.25, 2.0}) {
        GCodeProcessor processor;
        processor.initialize("flow-fixture");
        processor.result().filament_flow_ratios = {float(ratio)};
        processor.process_buffer("G90\nM83\nG1 X0 Y0 Z0.2 F600\n");
        const std::string move = arc ? (clockwise ? "G2" : "G3") + std::string(" X10 Y0 I5 J0 E1 F600\n")
                                     : "G1 X10 Y0 E1 F600\n";
        processor.process_buffer(move);
        const auto &last = processor.get_result().moves.back();
        check(last.type == EMoveType::Extrude, "flow test produces an extrusion move");
        near(last.mm3_per_mm, area * ratio / (arc ? M_PI * 5 : 10), "flow ratio scales linear/arc volume per distance");
        near(last.position.x(), 10, "flow scaling leaves final X coordinate unchanged");
        near(last.delta_extruder, 1, "flow scaling leaves commanded extrusion length unchanged");
    }
}

static void processor_configuration()
{
    GCodeProcessor processor;
    check(!processor.get_result().filament_flow_ratios.empty(), "reset creates default flow ratios");
    for (float value : processor.get_result().filament_flow_ratios) near(value, 1, "default flow ratio is unity");
    PrintConfig config;
    config.filament_diameter.values = {1.75, 2.85};
    config.filament_flow_ratio.values = {0.75, 1.15};
    processor.apply_config(config);
    check(processor.get_result().filament_flow_ratios.size() == 2, "static config sizes flow vector by extruder count");
    near(processor.get_result().filament_flow_ratios[0], 0.75, "first static flow copied");
    near(processor.get_result().filament_flow_ratios[1], 1.15, "second static flow copied");
    GCodeProcessorResult copied;
    copied = processor.get_result();
    check(copied.filament_flow_ratios == processor.get_result().filament_flow_ratios, "result assignment copies flow ratios");
    DynamicPrintConfig dynamic;
    dynamic.set_key_value("filament_diameter", new ConfigOptionFloats({1.75, 1.75, 1.75}));
    dynamic.set_key_value("filament_flow_ratio", new ConfigOptionFloats({0.9, 1.1, 1.3}));
    processor.apply_config(dynamic);
    check(processor.get_result().filament_flow_ratios.size() == 3, "dynamic config copies explicit vector length");
    near(processor.get_result().filament_flow_ratios[2], 1.3, "third dynamic flow copied");
    DynamicPrintConfig absent;
    absent.set_key_value("filament_diameter", new ConfigOptionFloats({1.75, 1.75, 1.75}));
    processor.apply_config(absent);
    check(processor.get_result().filament_flow_ratios.size() == 3, "absent flow option leaves previous vector");
    processor.reset();
    for (float value : processor.get_result().filament_flow_ratios) near(value, 1, "reset restores unity ratios");
}

static void processor_flow_fallback()
{
    const double area = M_PI * 1.75 * 1.75 / 4;
    for (bool arc : {false, true}) {
        GCodeProcessor processor;
        processor.initialize("flow-fallback-fixture");
        PrintConfig config;
        config.filament_diameter.values = {1.75, 1.75};
        config.filament_flow_ratio.values = {0.8};
        processor.apply_config(config);
        near(processor.get_result().filament_flow_ratios[1], 0.8, "static short option repeats last flow ratio");
        processor.result().filament_flow_ratios = {0.6f};
        processor.process_buffer("G90\nM83\nT1\nG1 X0 Y0 Z0.2 F600\n");
        processor.process_buffer(arc ? "G2 X10 Y0 I5 J0 E1 F600\n" : "G1 X10 Y0 E1 F600\n");
        const auto &last = processor.get_result().moves.back();
        check(last.extruder_id == 1, "tool command selects second extruder");
        check(last.type == EMoveType::Extrude, "fallback produces an extrusion move");
        near(last.mm3_per_mm, area * 0.6 / (arc ? M_PI * 5 : 10), "short result vector falls back to final flow value");
    }
}

static void processor_producer_detection()
{
    GCodeProcessor processor;
    check(processor.detect_producer("generated by Flash Studio 1.7.0"), "Flash Studio producer recognized");
    check(processor.m_producer == GCodeProcessor::EProducer::OrcaSlicer, "Flash Studio retains Orca producer parser");
    check(!processor.detect_producer("unrelated tool 7"), "unknown producer does not match");
}

static void version_and_printer_identity()
{
    PlaceholderParser parser;
    check(parser.process("{version}") == "1.7.0", "placeholder version uses frozen FlashForge version");
    check(header_slic3r_generated() == "Flash Studio 1.7.0", "slicer header includes product name and version");
    check(header_gcodeviewer_generated().find("1.7.0") != std::string::npos, "viewer header includes FlashForge version");
    Print print;
    DynamicConfig overridden;
    overridden.set_key_value("version", new ConfigOptionString("wrong"));
    check(print.PrintBase::output_filename("part_{version}.gcode", ".gcode", "input", &overridden) == "part_1.7.0.gcode",
          "output filename uses product version even over a supplied override");
    GCode gcode;
    check(!gcode.is_flashforge_printer(), "missing current print is not FlashForge");
    gcode.m_curr_print = &print;
    print.is_flashforge_printer() = false;
    check(!gcode.is_flashforge_printer(), "false print flag forwarded");
    print.is_flashforge_printer() = true;
    check(gcode.is_flashforge_printer(), "true print flag forwarded");
    print.is_flashforge_printer() = false;
    print.is_BBL_printer() = true;
    check(gcode.set_object_info(&print).empty(), "ordinary BBL printer skips generic object definitions");
    print.is_BBL_printer() = false;
    DynamicPrintConfig unsupported;
    unsupported.set_key_value("gcode_flavor", new ConfigOptionEnum<GCodeFlavor>(gcfRepRapSprinter));
    Model empty_model;
    print.apply(empty_model, unsupported);
    check(gcode.set_object_info(&print).empty(), "unsupported generic firmware skips object definitions");
}

static void preset_vendor_routing()
{
    PresetBundle bundle;
    auto &config = bundle.printers.get_edited_preset().config;
    config.set_key_value("printer_model", new ConfigOptionString("AD5M"));
    check(!bundle.is_flashforge_vendor() && !bundle.use_bbl_device_tab(), "empty vendor catalog has no FlashForge route");
    VendorProfile flashforge("Flashforge");
    VendorProfile::PrinterModel other;
    other.name = "other";
    VendorProfile::PrinterModel matched;
    matched.name = "AD5M";
    flashforge.models = {other, matched};
    bundle.vendors["Flashforge"] = flashforge;
    check(bundle.is_flashforge_vendor(), "matching Flashforge catalog model recognized after unrelated model");
    check(bundle.get_current_vendor_type() == VendorType::Unknown, "Flashforge remains outside BBL firmware category");
    check(bundle.use_bbl_device_tab(), "Flashforge uses its supported device tab route");
    check(!bundle.use_bbl_network(), "Flashforge does not use BBL network");
    config.set_key_value("printer_model", new ConfigOptionString("unknown"));
    check(!bundle.is_flashforge_vendor() && !bundle.use_bbl_device_tab(), "unmatched model cannot inherit vendor routing");
    VendorProfile bbl("BBL");
    matched.name = "X1";
    bbl.models = {matched};
    bundle.vendors["BBL"] = bbl;
    config.set_key_value("printer_model", new ConfigOptionString("X1"));
    config.set_key_value("bbl_use_printhost", new ConfigOptionBool(false));
    check(bundle.get_current_vendor_type() == VendorType::Marlin_BBL, "BBL matching model retains its category");
    check(!bundle.is_flashforge_vendor() && bundle.use_bbl_network() && bundle.use_bbl_device_tab(), "BBL normal network and tab remain available");
    config.set_key_value("bbl_use_printhost", new ConfigOptionBool(true));
    config.set_key_value("print_host_webui", new ConfigOptionString(""));
    check(!bundle.use_bbl_network() && bundle.use_bbl_device_tab(), "BBL custom host without web UI retains device tab");
    config.set_key_value("print_host_webui", new ConfigOptionString("https://printer.invalid"));
    check(!bundle.use_bbl_device_tab(), "BBL custom web UI bypasses device tab");
}

static void object_info_firmware_matrix()
{
    const std::vector<GCodeFlavor> flavors = {gcfKlipper, gcfMarlinLegacy, gcfMarlinFirmware,
                                             gcfRepRapFirmware, gcfRepRapSprinter};
    for (const auto flavor : flavors) {
        for (const bool flashforge : {false, true}) {
            for (const bool bbl : {false, true}) {
                Model model;
                auto *object = model.add_object();
                object->name = "named object.stl";
                object->add_volume(make_cube(2.0, 3.0, 0.6));
                object->add_instance()->set_offset(Vec3d(30, 30, 0));
                object->add_instance()->set_offset(Vec3d(60, 60, 0));
                DynamicPrintConfig config;
                for (const auto &key : FullPrintConfig::defaults().keys()) config.optptr(key, true);
                config.set_key_value("gcode_flavor", new ConfigOptionEnum<GCodeFlavor>(flavor));
                Print print;
                print.auto_assign_extruders(object);
                print.apply(model, config);
                print.is_flashforge_printer() = flashforge;
                print.is_BBL_printer() = bbl;
                check(print.objects().size() == 1 && print.objects().front()->instances().size() == 2,
                      "metadata fixture retains two independent instances of one actual mesh");
                GCode gcode;
                const auto metadata = gcode.set_object_info(&print);
                const bool supported = flavor != gcfRepRapSprinter;
                const bool emits = supported && (flashforge || !bbl);
                check(metadata.empty() != emits, "object definitions follow the firmware and vendor combination");
                if (!emits) continue;
                const auto &instances = print.objects().front()->instances();
                check(instances[0].unique_id == 0 && instances[1].unique_id == 1 &&
                      instances[0].id == 0 && instances[1].id == 1,
                      "independent instances receive distinct sequential exclusion identifiers");
                if (flavor == gcfKlipper) {
                    const std::string token = "EXCLUDE_OBJECT_DEFINE NAME=";
                    const auto first = metadata.find(token);
                    const auto second = metadata.find(token, first + token.size());
                    check(first == 0 && second != std::string::npos &&
                          metadata.find(token, second + token.size()) == std::string::npos,
                          "Klipper emits exactly one definition for each instance");
                    check(metadata.find(" CENTER=") != std::string::npos && metadata.find(" POLYGON=") != std::string::npos,
                          "Klipper definitions include placement and geometry fields");
                } else {
                    check(metadata.find("M486 S0") == 0 && metadata.find("M486 S1") != std::string::npos,
                          "M486 firmware definitions retain both exclusion identifiers");
                    check(metadata.find("M486 S-1\n") != std::string::npos,
                          "M486 definitions restore the unselected object state");
                    if (flavor == gcfRepRapFirmware)
                        check(metadata.find("M486 S0 A\"") == 0,
                              "RepRapFirmware attaches a quoted name to the selection command");
                    else
                        check(metadata.find("\nM486 A") != std::string::npos,
                              "Marlin uses a separate object-name command");
                }
            }
        }
    }
}

static void model_backup_namespace()
{
    set_temporary_dir(test_directory.string());
    Model first, second;
    const auto first_path = first.get_backup_path();
    const auto second_path = second.get_backup_path();
    check(first_path.find(test_directory.string() + "/orca-flashforge/model/") == 0, "backup directory uses frozen FlashForge namespace");
    check(first_path != second_path, "model identity separates simultaneous backup directories");
    check(first.get_backup_path() == first_path, "backup directory is stable for one model");
    check(corefs::is_directory(corefs::path(first_path) / "3D/Objects") &&
          corefs::is_directory(corefs::path(first_path) / "Metadata"), "real backup subdirectories created");
    check(read_file(corefs::path(first_path) / "lock.txt") == std::to_string(::getpid()), "backup lock records actual process");
    first.remove_backup_path_if_exist();
    second.remove_backup_path_if_exist();
    check(!corefs::exists(first_path) && !corefs::exists(second_path), "real backup cleanup removes only fixture model paths");
}

static void cgal_conversion_boundaries()
{
    const indexed_triangle_set empty;
    auto empty_cgal = MeshBoolean::cgal::triangle_mesh_to_cgal(empty);
    check(bool(empty_cgal) && MeshBoolean::cgal::empty(*empty_cgal), "empty mesh conversion preserves emptiness");
    const auto empty_again = MeshBoolean::cgal::cgal_to_indexed_triangle_set(*empty_cgal);
    check(empty_again.vertices.empty() && empty_again.indices.empty(), "empty conversion visits no vertices or faces");

    const TriangleMesh input = make_cube(2.0, 3.0, 4.0);
    auto cgal = MeshBoolean::cgal::triangle_mesh_to_cgal(input);
    check(bool(cgal) && !MeshBoolean::cgal::empty(*cgal), "closed cube enters original CGAL representation");
    check(MeshBoolean::cgal::does_bound_a_volume(*cgal), "closed cube bounds a volume");
    check(!MeshBoolean::cgal::does_self_intersect(*cgal), "converted cube has no self intersection");
    const auto returned = MeshBoolean::cgal::cgal_to_indexed_triangle_set(*cgal);
    check(returned.vertices.size() == input.its.vertices.size(), "conversion preserves vertex cardinality");
    check(returned.indices.size() == input.its.indices.size(), "conversion preserves triangular face cardinality");
    for (size_t index = 0; index < input.its.vertices.size(); ++index)
        check((returned.vertices[index] - input.its.vertices[index]).squaredNorm() == 0.0f,
              "conversion preserves each vertex coordinate and index");
    for (const auto &face : returned.indices) {
        check(face.minCoeff() >= 0 && size_t(face.maxCoeff()) < returned.vertices.size(), "returned face indices remain in bounds");
        check(face[0] != face[1] && face[1] != face[2] && face[2] != face[0], "returned triangle has three distinct vertices");
    }
    auto copy = MeshBoolean::cgal::clone(*cgal);
    near(MeshBoolean::cgal::cgal_to_triangle_mesh(*copy).volume(), 24.0, "independent CGAL clone retains signed cube volume");
    near(TriangleMesh(returned).volume(), 24.0, "conversion preserves orientation and geometric volume");

    indexed_triangle_set open;
    open.vertices = {Vec3f(0, 0, 0), Vec3f(2, 0, 0), Vec3f(0, 3, 0)};
    open.indices = {Vec3i32(0, 1, 2)};
    auto triangle = MeshBoolean::cgal::triangle_mesh_to_cgal(open);
    const auto reopened = MeshBoolean::cgal::cgal_to_indexed_triangle_set(*triangle);
    check(reopened.vertices.size() == 3 && reopened.indices.size() == 1, "open triangle remains representable");
    const auto &face = reopened.indices.front();
    const Vec3f cross = (reopened.vertices[face[1]] - reopened.vertices[face[0]]).cross(
        reopened.vertices[face[2]] - reopened.vertices[face[0]]);
    near(cross.z(), 6.0, "open triangle winding and area survive conversion");
}

static void cgal_boolean_volume_invariants()
{
    TriangleMesh original = make_cube(2.0, 3.0, 4.0);
    TriangleMesh shifted = original;
    shifted.translate(1.0, 1.0, 1.0);
    TriangleMesh intersection = original;
    MeshBoolean::cgal::intersect(intersection, shifted);
    near(intersection.volume(), 6.0, "intersection volume matches analytic box overlap");
    TriangleMesh difference = original;
    MeshBoolean::cgal::minus(difference, shifted);
    near(difference.volume(), 18.0, "difference volume matches original minus overlap");
    TriangleMesh united = original;
    MeshBoolean::cgal::plus(united, shifted);
    near(united.volume(), 42.0, "union volume satisfies inclusion and exclusion");
    near(original.volume(), 24.0, "operations on copies preserve first input");
    near(shifted.volume(), 24.0, "boolean APIs preserve their second input");
    check(!MeshBoolean::cgal::does_self_intersect(united), "union output remains a nonintersecting surface");
}

static void pressure_gap_boundaries()
{
    GCodeConfig config;
    config.max_volumetric_extrusion_rate_slope.value = 1.0;
    PressureEqualizer equalizer(config);
    auto line = [](float distance, bool extrude) {
        PressureEqualizer::GCodeLine value;
        std::fill(std::begin(value.pos_start), std::end(value.pos_start), 0.0f);
        std::fill(std::begin(value.pos_end), std::end(value.pos_end), 0.0f);
        std::fill(std::begin(value.pos_provided), std::end(value.pos_provided), false);
        value.type = extrude ? (distance == 0 ? PressureEqualizer::GCODELINETYPE_UNRETRACT : PressureEqualizer::GCODELINETYPE_EXTRUDE)
                             : (distance == 0 ? PressureEqualizer::GCODELINETYPE_NOOP : PressureEqualizer::GCODELINETYPE_MOVE);
        value.extrusion_role = ExtrusionRole::erNone;
        value.max_volumetric_extrusion_rate_slope_positive = 0.0f;
        value.max_volumetric_extrusion_rate_slope_negative = 0.0f;
        value.pos_end[0] = distance;
        value.pos_end[3] = extrude ? 1.0f : 0.0f;
        return value;
    };
    equalizer.m_gcode_lines = {line(0, false), line(1, true)};
    check(equalizer.advance_segment_beyond_small_gap(0) == 1,
          "removed assertion permits an existing nonextruding origin and finds following extrusion");
    equalizer.m_gcode_lines = {line(1, true)};
    check(equalizer.advance_segment_beyond_small_gap(0) == 0, "last line has no continuation");
    equalizer.m_gcode_lines = {line(1, true), line(1, false), line(2, false), line(1, true)};
    check(equalizer.advance_segment_beyond_small_gap(0) == 3, "exact three millimeter total travel remains a small gap");
    equalizer.m_gcode_lines[2].pos_end[0] = 2.001f;
    check(equalizer.advance_segment_beyond_small_gap(0) == 0, "travel beyond three millimeters breaks the segment");
    equalizer.m_gcode_lines = {line(1, true), line(1, false), line(1, false)};
    check(equalizer.advance_segment_beyond_small_gap(0) == 0, "short travel with no later extrusion does not extend the segment");
    equalizer.m_gcode_lines = {line(1, true), line(0, true), line(1, true)};
    check(equalizer.advance_segment_beyond_small_gap(0) == 2, "stationary deretraction is skipped before real XY extrusion");
    equalizer.m_gcode_lines = {line(1, true), line(4, true)};
    check(equalizer.advance_segment_beyond_small_gap(0) == 1, "extrusion length is not counted against the travel gap limit");
}

static void export_small_print(bool flashforge, bool exclude, bool bbl = false, bool use_default_filament_start_gcode = false, bool supports = false)
{
    Model model;
    auto *object = model.add_object();
    object->name = "coverage cube.stl";
    if (supports) {
        auto pedestal = make_cube(1.0, 1.0, 1.0);
        pedestal.translate(2.0, 2.0, 0.0);
        auto top = make_cube(5.0, 5.0, 0.6);
        top.translate(0.0, 0.0, 1.0);
        object->add_volume(pedestal);
        object->add_volume(top);
    } else {
        object->add_volume(make_cube(5.0, 5.0, 0.6));
    }
    object->add_instance()->set_offset(Vec3d(50, 50, 0));
    object->ensure_on_bed();
    // Use the real definition factory, which attaches enum-vector key maps.
    DynamicPrintConfig config;
    for (const auto &key : FullPrintConfig::defaults().keys()) config.optptr(key, true);
    config.set_key_value("gcode_flavor", new ConfigOptionEnum<GCodeFlavor>(gcfKlipper));
    config.set_key_value("exclude_object", new ConfigOptionBool(exclude));
    config.set_key_value("layer_height", new ConfigOptionFloat(0.2));
    config.set_key_value("initial_layer_print_height", new ConfigOptionFloat(0.2));
    config.set_key_value("machine_start_gcode", new ConfigOptionString("G90\nM83\n"));
    config.set_key_value("machine_end_gcode", new ConfigOptionString("M104 S0\n"));
    if (use_default_filament_start_gcode)
        check(config.opt<ConfigOptionStrings>("filament_start_gcode")->values == std::vector<std::string>{" "},
              "release export uses the actual one-space factory filament start template");
    else
        config.set_key_value("filament_start_gcode", new ConfigOptionStrings({""}));
    config.set_key_value("filament_flow_ratio", new ConfigOptionFloats({0.9}));
    config.set_key_value("enable_support", new ConfigOptionBool(supports));
    Print print;
    print.auto_assign_extruders(object);
    print.apply(model, config);
    print.is_flashforge_printer() = flashforge;
    print.is_BBL_printer() = bbl;
    print.set_status_silent();
    const auto validation = print.validate();
    check(validation.string.empty(), "small print validates: " + validation.string);
    print.process();
    check(!print.objects().empty() && print.objects().front()->layer_count() > 0, "real slicer generates layers");
    if (supports)
        check(!print.objects().front()->support_layers().empty(), "overhang generates real support layers for the enabled simplification path");
    const auto output = test_directory / "small-print.gcode";
    GCodeProcessorResult result;
    print.export_gcode(output.string(), &result, nullptr);
    check(corefs::is_regular_file(output), "normal export creates a retained G-code file");
    const std::string text = read_file(output);
    const auto header_end = text.find("; HEADER_BLOCK_END");
    const auto executable_start = text.find("; EXECUTABLE_BLOCK_START");
    const auto executable_end = text.find("; EXECUTABLE_BLOCK_END");
    const auto config_start = text.find("; CONFIG_BLOCK_START");
    check(text.find("generated by Flash Studio 1.7.0") != std::string::npos, "real export identifies frozen Flash Studio");
    check(header_end != std::string::npos && executable_start != std::string::npos && executable_end != std::string::npos,
          "real export includes complete header and executable markers");
    check(header_end < config_start && config_start < executable_start && executable_start < executable_end,
          "cached real export puts configuration before executable body");
    check(text.find("M104 S0", executable_start) < executable_end, "machine end command remains in executable body");
    const bool klipper_exclusion = exclude && (flashforge || !bbl);
    check((text.find("EXCLUDE_OBJECT_DEFINE NAME=") != std::string::npos) == klipper_exclusion,
          "Klipper object definitions obey exclusion setting and vendor routing");
    if (klipper_exclusion) {
        check(text.find("EXCLUDE_OBJECT_START NAME=") != std::string::npos, "object start command emitted");
        check(text.find("EXCLUDE_OBJECT_END NAME=") != std::string::npos, "object end command emitted");
    } else {
        check(text.find("EXCLUDE_OBJECT_START NAME=") == std::string::npos &&
              text.find("EXCLUDE_OBJECT_END NAME=") == std::string::npos,
              "inactive Klipper exclusion emits neither start nor end markers");
    }
    check(result.moves.size() > 3, "export returns actual processed toolpath moves");
    near(result.filament_flow_ratios[0], 0.9, "export propagates configured flow ratio into processor result");
    DynamicPrintConfig reloaded;
    reloaded.load_from_gcode_file(output.string(), ForwardCompatibilitySubstitutionRule::Disable);
    near(reloaded.opt_float("filament_flow_ratio", 0), 0.9, "original config reader accepts Flash Studio header and recovers flow ratio");
}

static const std::map<std::string, std::function<void()>> cases = {
    {"binding_add_and_update", binding_add_and_update},
    {"binding_copy_and_special_values", binding_copy_and_special_values},
    {"binding_erase_contract", binding_erase_contract},
    {"binding_json_optional_fields", binding_json_optional_fields},
    {"binding_repeated_load_and_reset", binding_repeated_load_and_reset},
    {"binding_bad_input_and_partial_load", binding_bad_input_and_partial_load},
    {"binding_oracle_corpus", binding_oracle_corpus},
    {"binding_partial_state_serialization", binding_partial_state_serialization},
    {"printer_preset_round_trip", printer_preset_round_trip},
    {"app_language_and_endpoints", app_language_and_endpoints},
    {"save_thread_guard", save_thread_guard},
    {"cache_plain_and_newlines", cache_plain_and_newlines},
    {"cache_reordering", cache_reordering},
    {"cache_marker_boundaries", cache_marker_boundaries},
    {"cache_formatting", cache_formatting},
    {"cache_processor_interaction", cache_processor_interaction},
    {"cache_format_error", cache_format_error},
    {"cache_output_error", cache_output_error},
    {"processor_linear_flow", [] { processor_flow(false, false); }},
    {"processor_clockwise_flow", [] { processor_flow(true, true); }},
    {"processor_counterclockwise_flow", [] { processor_flow(true, false); }},
    {"processor_configuration", processor_configuration},
    {"processor_flow_fallback", processor_flow_fallback},
    {"processor_producer_detection", processor_producer_detection},
    {"version_and_printer_identity", version_and_printer_identity},
    {"preset_vendor_routing", preset_vendor_routing},
    {"object_info_firmware_matrix", object_info_firmware_matrix},
    {"model_backup_namespace", model_backup_namespace},
    {"cgal_conversion_boundaries", cgal_conversion_boundaries},
    {"cgal_boolean_volume_invariants", cgal_boolean_volume_invariants},
    {"pressure_gap_boundaries", pressure_gap_boundaries},
    {"export_generic_klipper", [] { export_small_print(false, true); }},
    {"export_generic_no_exclusion", [] { export_small_print(false, false); }},
    {"export_bbl_vendor", [] { export_small_print(false, true, true); }},
    {"export_flashforge_klipper", [] { export_small_print(true, true); }},
    {"export_flashforge_no_exclusion", [] { export_small_print(true, false); }},
    {"export_combined_vendor_flags", [] { export_small_print(true, true, true); }},
    {"export_combined_vendor_no_exclusion", [] { export_small_print(true, false, true); }},
    {"export_release_default_template", [] { export_small_print(true, true, false, true); }},
    {"export_support_path", [] { export_small_print(true, true, false, false, true); }}
};

int main(int argc, char **argv)
{
    if (argc == 2 && std::string(argv[1]) == "--list") {
        std::vector<std::string> names;
        for (const auto &[name, function] : cases) names.push_back(name);
        std::cout << json{{"registered_cases", names}}.dump() << '\n';
        return 0;
    }
    if (argc != 4 || std::string(argv[1]) != "--case") return 2;
    const std::string name = argv[2];
    if (!cases.count(name)) return 2;
    // Both TBB limits enclose setup, the complete case, and its native report.
    // These scheduling guards do not increment product assertion counts.
    const tbb::global_control scheduler_limit(tbb::global_control::max_allowed_parallelism, 1);
    tbb::task_arena case_arena(1);
    return case_arena.execute([&]() -> int {
        const json profile_before = execution_profile();
        try {
            if (!fixture_ndebug || ORCA_CHECK_GCODE_PLACEHOLDERS != 0 ||
                profile_before.at("tbb_max_allowed_parallelism") != 1 ||
                profile_before.at("tbb_task_arena_max_concurrency") != 1)
                throw std::runtime_error("fixture execution profile differs from the admitted single-slot TBB release configuration");
            test_directory = corefs::path(argv[3]) / name;
            corefs::create_directories(test_directory);
            set_data_dir(test_directory.string());
            const char *resource_directory = std::getenv("FLASHFORGE_CORE_RESOURCE_DIR");
            if (resource_directory == nullptr) return 2;
            set_resources_dir(resource_directory);
            save_main_thread_id();
            cases.at(name)();
            const json profile_after = execution_profile();
            if (profile_after.at("tbb_max_allowed_parallelism") != 1 ||
                profile_after.at("tbb_task_arena_max_concurrency") != 1)
                throw std::runtime_error("TBB global or task-arena limit changed during case execution");
            std::cout << json{{"case", name}, {"status", "passed"}, {"assertions", checks},
                             {"execution_profile_before", profile_before},
                             {"execution_profile", profile_after}}.dump() << '\n';
            return 0;
        } catch (const std::exception &error) {
            std::cout << json{{"case", name}, {"status", "failed"}, {"assertions", checks}, {"error", error.what()},
                             {"execution_profile_before", profile_before},
                             {"execution_profile", execution_profile()}}.dump() << '\n';
            return 1;
        }
    });
}
