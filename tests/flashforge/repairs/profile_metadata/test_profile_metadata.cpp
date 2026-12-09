#include "libslic3r/ProfileMetadata.hpp"

#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>
#include <array>

using nlohmann::json;
namespace metadata = Slic3r::ProfileMetadata;
namespace fs = std::filesystem;

static size_t assertions = 0;
static size_t cases = 0;

static void require(bool condition, const std::string &message)
{
    ++assertions;
    if (!condition)
        throw std::runtime_error(message);
}

static json read_json(const fs::path &path)
{
    std::ifstream stream(path);
    if (!stream)
        throw std::runtime_error("Cannot read " + path.string());
    json result;
    stream >> result;
    return result;
}

static void inheritance_contracts()
{
    metadata::Documents library, local;
    metadata::add_profile(library, {{"name", "Base"}, {"filament_type", {"PLA"}}, {"filament_vendor", {"Library"}},
                                   {"compatible_printers", {"Printer A"}}, {"instantiation", "false"}});
    metadata::add_profile(library, {{"name", "Shared"}, {"inherits", "Base"}});
    metadata::add_profile(local, {{"name", "Base"}, {"filament_type", {"ABS"}}, {"compatible_printers", {"Printer B"}}});
    metadata::add_profile(local, {{"name", "Local child"}, {"inherits", "Base"}, {"instantiation", "true"}});
    metadata::add_profile(local, {{"name", "Library child"}, {"inherits", "Shared"}, {"filament_vendor", {"Own"}},
                                 {"instantiation", "true"}});
    auto shared = metadata::resolve("Library child", local, library);
    require(bool(shared), "shared-library resolution succeeds");
    require(shared.value.contains("filament_type"), "inherited metadata survives");
    require(shared.value.at("filament_type") == json::array({"PLA"}), "library parent cannot be shadowed by vendor parent");
    require(shared.value.at("filament_vendor") == json::array({"Own"}), "child vendor override survives");
    require(shared.value.at("compatible_printers") == json::array({"Printer A"}), "inherited compatibility survives");
    require(metadata::resolve("Local child", local, library).value.at("filament_type") == json::array({"ABS"}), "local parent wins before fallback");
    local["Library child"]["compatible_printers"] = json::array();
    require(metadata::resolve("Library child", local, library).value.at("compatible_printers").empty(), "explicit empty child list overrides parent");
    local["Library child"]["filament_vendor"] = json::array();
    require(metadata::resolve("Library child", local, library).value.at("filament_vendor").empty(), "empty child metadata does not fall through");
    require(metadata::resolve("Shared", local, library).value.at("filament_type") == json::array({"PLA"}), "direct library lookup keeps scope");
    ++cases;

    // Independent generated oracle: the nearest explicitly defined list wins.
    // Vary depth, override positions, global empty overrides, and insertion order.
    for (int depth = 1; depth <= 32; ++depth) {
        for (int stride = 1; stride <= 5; ++stride) {
            metadata::Documents chain;
            json expected = json::array({"Root printer"});
            for (int i = 0; i <= depth; ++i) {
                json node = {{"name", "Level " + std::to_string(i)}, {"instantiation", "true"}};
                if (i > 0)
                    node["inherits"] = "Level " + std::to_string(i - 1);
                if (i == 0 || i % stride == 0) {
                    expected = i % 2 ? json::array() : json::array({"Printer " + std::to_string(i)});
                    node["compatible_printers"] = expected;
                }
                node["field " + std::to_string(i)] = i;
                metadata::add_profile(chain, std::move(node));
            }
            auto result = metadata::resolve("Level " + std::to_string(depth), chain);
            require(bool(result), "generated valid ancestry resolves");
            require(result.value.at("compatible_printers") == expected, "nearest explicit compatibility is inherited");
            for (int i = 0; i <= depth; ++i)
                require(result.value.at("field " + std::to_string(i)) == i, "all ancestor fields survive");
            ++cases;
        }
    }

    metadata::Documents bad;
    metadata::add_profile(bad, {{"name", "Cycle A"}, {"inherits", "Cycle B"}});
    metadata::add_profile(bad, {{"name", "Cycle B"}, {"inherits", "Cycle A"}});
    require(!metadata::resolve("Cycle A", bad), "local cycle rejected");
    require(!metadata::resolve("Cycle A", {}, bad), "library cycle rejected");
    require(!metadata::resolve("Missing", bad), "missing root rejected");
    require(!metadata::resolve("", bad), "empty root rejected");
    bad["Cycle A"]["inherits"] = "Missing";
    require(!metadata::resolve("Cycle A", bad), "missing parent rejected");
    bad["Cycle A"]["inherits"] = nullptr;
    require(!metadata::resolve("Cycle A", bad), "non-string parent rejected");
    bad["Cycle A"] = json::array();
    require(!metadata::resolve("Cycle A", bad), "non-object profile rejected");
    bad["Cycle A"] = {{"inherits", ""}, {"compatible_printers", {"A"}}};
    require(!metadata::resolve("Cycle A", bad), "explicit empty parent rejected like native PresetBundle");
    require(!metadata::is_instantiated({{"instantiation", false}}), "boolean instantiation is not string true");
    require(!metadata::is_instantiated({{"name", "No flag"}}), "missing instantiation is not inherited accidentally");
    require(!metadata::is_instantiated({{"instantiation", "false"}}), "template not instantiated");
    ++cases;

    metadata::Documents names;
    require(metadata::add_profile(names, {{"name", "Runtime name"}, {"instantiation", "true"}}) == "Runtime name", "index uses runtime name");
    require(names.count("Runtime name") == 1 && names.count("Manifest label") == 0, "manifest display label is not a preset identity");
    for (const json &invalid : {json(nullptr), json::array(), json{{"name", ""}}, json{{"name", 4}}, json{{"other", "value"}}, json{{"name", "Runtime name"}}}) {
        bool rejected = false;
        try { metadata::add_profile(names, invalid); } catch (const std::invalid_argument &) { rejected = true; }
        require(rejected, "invalid or duplicate runtime identity rejected");
    }
    ++cases;
}

static void model_contracts()
{
    const json machines = {
        {"Actual printer A", {{"model", "Model A"}, {"nozzle", "0.4"}}},
        {"Actual printer B", {{"model", "Model B"}, {"nozzle", "0.6"}}},
        {"Actual printer A alias", {{"model", "Model A"}, {"nozzle", "0.4"}}}
    };
    const json explicit_profile = {{"compatible_printers", {"Actual printer B", "Unknown printer", "Actual printer A", "Actual printer A alias"}}};
    auto models = metadata::model_list(explicit_profile, machines);
    require(bool(models), "known explicit printer list accepted");
    require(models.value == "[Model B++0.6][Model A++0.4]", "cross-vendor printers use exact identity and unique model/nozzle keys");
    require(!metadata::model_list({{"compatible_printers", {"Manifest label"}}}, machines), "unknown explicit printer list must not become global");
    require(metadata::model_list({{"compatible_printers", json::array()}}, machines).value == "", "empty explicit list stays global");
    require(metadata::model_list(json::object(), machines).value == "", "absent list stays global");
    require(!metadata::model_list({{"compatible_printers", nullptr}}, machines), "null list rejected");
    require(!metadata::model_list({{"compatible_printers", {1}}}, machines), "non-string printer rejected");
    ++cases;
}

static bool explicit_compatible(const json &profile, const std::string &printer)
{
    auto compatible = profile.find("compatible_printers");
    return compatible == profile.end() || compatible->empty() || std::find(compatible->begin(), compatible->end(), printer) != compatible->end();
}

static void default_contracts()
{
    metadata::Documents profiles;
    metadata::add_profile(profiles, {{"name", "Exact @A"}, {"instantiation", "true"}, {"compatible_printers", {"Printer A"}}});
    metadata::add_profile(profiles, {{"name", "Exact @B"}, {"instantiation", "true"}, {"compatible_printers", {"Printer B"}}});
    metadata::add_profile(profiles, {{"name", "Template"}, {"instantiation", "false"}});
    metadata::add_profile(profiles, {{"name", "Only descendant"}, {"instantiation", "true"}, {"inherits", "Template"}});
    metadata::add_profile(profiles, {{"name", "Global"}, {"instantiation", "true"}, {"compatible_printers", json::array()}});
    auto lookup = [&](const std::string &name) -> const json * {
        auto it = profiles.find(name);
        return it == profiles.end() ? nullptr : &it->second;
    };
    size_t native_predicate_calls = 0;
    auto compatible = [&](const json &profile) {
        ++native_predicate_calls;
        return explicit_compatible(profile, "Printer A");
    };
    metadata::DefaultIssue issue;
    const json *selected = metadata::resolve_default("Exact @A", lookup, metadata::is_instantiated, compatible, issue);
    require(selected == &profiles.at("Exact @A") && issue == metadata::DefaultIssue::none, "compatible exact default retains identity");
    require(metadata::resolve_default("Exact @B", lookup, metadata::is_instantiated, compatible, issue) == nullptr && issue == metadata::DefaultIssue::incompatible, "incompatible default rejected");
    require(metadata::resolve_default("Template", lookup, metadata::is_instantiated, compatible, issue) == nullptr && issue == metadata::DefaultIssue::not_instantiated, "template rejected even with a unique descendant");
    require(metadata::resolve_default("Missing", lookup, metadata::is_instantiated, compatible, issue) == nullptr && issue == metadata::DefaultIssue::not_found, "missing default rejected without fallback");
    require(metadata::resolve_default("Exact", lookup, metadata::is_instantiated, compatible, issue) == nullptr && issue == metadata::DefaultIssue::not_found, "short name is not a default identity");
    require(metadata::resolve_default("Global", lookup, metadata::is_instantiated, compatible, issue) == &profiles.at("Global"), "global instantiated default accepted");
    require(native_predicate_calls == 3, "native compatibility runs only for instantiated exact candidates");
    require(metadata::resolve_default("Exact @A", lookup, metadata::is_instantiated, [](const json &) { return false; }, issue) == nullptr, "native condition or exclusion veto is honored");
    require(std::string(metadata::default_issue_text(issue)) == "incompatible with printer", "default diagnostic identifies incompatibility");
    ++cases;
}

static json corpus_contracts(const fs::path &source)
{
    struct Family { json manifest; metadata::Documents machine, filament, process; };
    std::map<std::string, Family> families;
    json files = json::array();
    for (const std::string vendor : {"OrcaFilamentLibrary", "Custom", "Flashforge"}) {
        auto &family = families[vendor];
        const fs::path root = source / "resources" / "profiles";
        family.manifest = read_json(root / (vendor + ".json"));
        files.push_back((fs::path("resources") / "profiles" / (vendor + ".json")).generic_string());
        const std::array<std::pair<const char *, metadata::Documents *>, 3> kinds = {{{"machine_list", &family.machine}, {"filament_list", &family.filament}, {"process_list", &family.process}}};
        for (const auto &kind : kinds) {
            for (const auto &entry : family.manifest.value(kind.first, json::array())) {
                const fs::path relative = fs::path("resources") / "profiles" / vendor / entry.at("sub_path").get<std::string>();
                metadata::add_profile(*kind.second, read_json(source / relative));
                files.push_back(relative.generic_string());
            }
        }
    }

    json machines = json::object(), inherited = json::array(), unresolved = json::array(), conditional = json::array();
    std::map<std::string, metadata::Documents> effective_machines, effective_filaments, effective_processes;
    size_t resolved_profiles = 0, valid_defaults = 0;
    const auto &library = families.at("OrcaFilamentLibrary").filament;
    for (const auto &family : families) {
        for (const auto &entry : family.second.machine) {
            auto resolved = metadata::resolve(entry.first, family.second.machine);
            require(bool(resolved), "public machine resolves: " + entry.first);
            ++resolved_profiles;
            effective_machines[family.first].emplace(entry.first, resolved.value);
            if (metadata::is_instantiated(entry.second))
                machines[entry.first] = {{"model", resolved.value.at("printer_model")}, {"nozzle", resolved.value.at("nozzle_diameter").at(0)}, {"vendor", family.first}};
        }
        for (const auto &entry : family.second.filament) {
            auto resolved = metadata::resolve(entry.first, family.second.filament, library);
            require(bool(resolved), "public filament resolves: " + entry.first);
            ++resolved_profiles;
            effective_filaments[family.first].emplace(entry.first, resolved.value);
            if (metadata::is_instantiated(entry.second) && !entry.second.contains("compatible_printers") &&
                resolved.value.contains("compatible_printers") && !resolved.value.at("compatible_printers").empty())
                inherited.push_back({{"vendor", family.first}, {"name", entry.first}, {"compatible_printers", resolved.value.at("compatible_printers")}});
        }
        for (const auto &entry : family.second.process) {
            auto resolved = metadata::resolve(entry.first, family.second.process);
            require(bool(resolved), "public process resolves: " + entry.first);
            ++resolved_profiles;
            effective_processes[family.first].emplace(entry.first, std::move(resolved.value));
        }
    }
    for (auto &entry : inherited) {
        auto models = metadata::model_list(entry, machines);
        require(bool(models) && !models.value.get<std::string>().empty(), "public inherited list maps to real models: " + entry.at("name").get<std::string>());
        entry["models"] = std::move(models.value);
    }
    const auto &known = effective_filaments.at("Flashforge").at("Flashforge ABS Basic @FF AD5M 0.25 nozzle");
    require(known.at("compatible_printers") == json::array({"Flashforge Adventurer 5M 0.25 Nozzle", "Flashforge Adventurer 5M Pro 0.25 Nozzle"}), "public sparse AD5M leaf inherits its two exact printers");
    require(metadata::model_list(known, machines).value == "[Flashforge Adventurer 5M++0.25][Flashforge Adventurer 5M Pro++0.25]", "public sparse AD5M leaf maps to correct model/nozzle choices");
    ++cases;

    auto audit_default = [&](const std::string &vendor, const std::string &owner, const std::string &field,
                             const std::string &name, const std::vector<std::string> &printers,
                             const metadata::Documents &profiles) {
        metadata::DefaultIssue issue = metadata::DefaultIssue::not_found;
        auto lookup = [&](const std::string &candidate) -> const json * {
            auto local = profiles.find(candidate);
            if (local != profiles.end())
                return &local->second;
            auto shared = effective_filaments.at("OrcaFilamentLibrary").find(candidate);
            return field != "default_print_profile" && shared != effective_filaments.at("OrcaFilamentLibrary").end() ? &shared->second : nullptr;
        };
        const json *candidate = lookup(name);
        if (candidate != nullptr && metadata::is_instantiated(*candidate) &&
            candidate->value("compatible_printers", json::array()).empty() &&
            !candidate->value("compatible_printers_condition", std::string()).empty()) {
            conditional.push_back({{"vendor", vendor}, {"owner", owner}, {"field", field}, {"name", name}});
            return;
        }
        for (const std::string &printer : printers) {
            if (metadata::resolve_default(name, lookup, metadata::is_instantiated,
                [&](const json &profile) { return explicit_compatible(profile, printer); }, issue) != nullptr) {
                ++valid_defaults;
                return;
            }
        }
        unresolved.push_back({{"vendor", vendor}, {"owner", owner}, {"field", field}, {"name", name}, {"reason", metadata::default_issue_text(issue)}});
    };
    for (const auto &family : families) {
        for (const auto &entry : effective_machines[family.first]) {
            if (!metadata::is_instantiated(family.second.machine.at(entry.first)))
                continue;
            const std::string print = entry.second.value("default_print_profile", std::string());
            if (!print.empty())
                audit_default(family.first, entry.first, "default_print_profile", print, {entry.first}, effective_processes[family.first]);
            for (const auto &name : entry.second.value("default_filament_profile", json::array()))
                if (!name.get<std::string>().empty())
                    audit_default(family.first, entry.first, "default_filament_profile", name, {entry.first}, effective_filaments[family.first]);
        }
        for (const auto &entry : family.second.manifest.value("machine_model_list", json::array())) {
            const fs::path relative = fs::path("resources") / "profiles" / family.first / entry.at("sub_path").get<std::string>();
            const json model = read_json(source / relative);
            files.push_back(relative.generic_string());
            const std::string model_name = entry.at("name");
            std::vector<std::string> model_printers;
            for (auto it = machines.begin(); it != machines.end(); ++it)
                if (it.value().at("vendor") == family.first && it.value().at("model") == model_name)
                    model_printers.push_back(it.key());
            std::istringstream names(model.value("default_materials", std::string()));
            std::string name;
            while (std::getline(names, name, ';')) {
                const size_t first = name.find_first_not_of(" \t\r\n");
                if (first == std::string::npos)
                    continue;
                name = name.substr(first, name.find_last_not_of(" \t\r\n") - first + 1);
                audit_default(family.first, model_name, "default_materials", name, model_printers, effective_filaments[family.first]);
            }
        }
    }
    return {{"files", files}, {"resolved_profiles", resolved_profiles}, {"inherited_guide_filaments", inherited},
            {"valid_exact_defaults", valid_defaults}, {"unresolved_defaults", unresolved}, {"defaults_requiring_native_condition_evaluation", conditional}};
}

int main(int argc, char **argv)
{
    try {
        inheritance_contracts();
        model_contracts();
        default_contracts();
        json corpus;
        if (argc >= 2)
            corpus = corpus_contracts(argv[1]);
        json result = {{"schema", "orca.profile-metadata-regression.v1"}, {"status", "pass"}, {"cases", cases}, {"assertions", assertions},
                       {"production_scope", "ProfileMetadata.hpp direct behavior; full GuideFrame and PresetBundle not linked"}, {"corpus", corpus}};
        if (argc >= 3) {
            std::ofstream output(argv[2]);
            output << result.dump(2) << '\n';
        }
        std::cout << "PASS " << cases << " cases, " << assertions << " assertions\n";
        return 0;
    } catch (const std::exception &e) {
        std::cerr << "FAIL after " << cases << " cases and " << assertions << " assertions: " << e.what() << '\n';
        return 1;
    }
}
