// Bounded AppConfig fallback. These reviewed fixture bodies are copied from
// the frozen full-core fixture; no production implementation is replaced.
#include "libslic3r/AppConfig.hpp"
#include "libslic3r/Thread.hpp"
#include "libslic3r/Utils.hpp"
#include <cmath>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

using namespace Slic3r;
using nlohmann::json;
namespace corefs = std::filesystem;
static unsigned checks = 0;
static corefs::path test_directory;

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
    {"save_thread_guard", save_thread_guard}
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
    test_directory = corefs::path(argv[3]) / name;
    corefs::create_directories(test_directory);
    set_data_dir(test_directory.string());
    const char *resource_directory = std::getenv("FLASHFORGE_CORE_RESOURCE_DIR");
    if (resource_directory == nullptr) return 2;
    set_resources_dir(resource_directory);
    save_main_thread_id();
    try {
        cases.at(name)();
        std::cout << json{{"case", name}, {"status", "passed"}, {"assertions", checks}}.dump() << '\n';
        return 0;
    } catch (const std::exception &error) {
        std::cout << json{{"case", name}, {"status", "failed"}, {"assertions", checks}, {"error", error.what()}}.dump() << '\n';
        return 1;
    }
}
