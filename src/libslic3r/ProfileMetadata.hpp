#ifndef slic3r_ProfileMetadata_hpp_
#define slic3r_ProfileMetadata_hpp_

#include <algorithm>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include <nlohmann/json.hpp>

namespace Slic3r { namespace ProfileMetadata {

using Documents = std::map<std::string, nlohmann::json>;

inline std::string add_profile(Documents &profiles, nlohmann::json profile)
{
    auto name = profile.find("name");
    if (!profile.is_object() || name == profile.end() || !name->is_string() || name->get<std::string>().empty())
        throw std::invalid_argument("Profile requires a nonempty runtime name");
    const std::string key = name->get<std::string>();
    if (!profiles.emplace(key, std::move(profile)).second)
        throw std::invalid_argument("Duplicate runtime profile name: " + key);
    return key;
}

struct Resolution {
    nlohmann::json value = nlohmann::json::object();
    std::string error;

    explicit operator bool() const { return error.empty(); }
};

// PresetBundle applies a child's explicitly present values over its parent's
// config. An empty array is an override, not a request to keep the parent array.
// Once a parent is found in the shared library, its own parents must stay in
// that library. A similarly named vendor profile must not change library data.
inline Resolution resolve(const std::string &name, const Documents &local, const Documents &library)
{
    std::vector<const nlohmann::json *> chain;
    std::set<std::pair<bool, std::string>> seen;
    std::string current = name;
    bool in_library = local.find(current) == local.end();

    while (!current.empty()) {
        const Documents &scope = in_library ? library : local;
        auto it = scope.find(current);
        if (it == scope.end() && !in_library) {
            in_library = true;
            it = library.find(current);
        }
        const Documents &resolved_scope = in_library ? library : local;
        if (it == resolved_scope.end())
            return {nlohmann::json::object(), "missing profile or parent: " + current};
        if (!seen.emplace(in_library, current).second)
            return {nlohmann::json::object(), "inheritance cycle at: " + current};
        if (!it->second.is_object())
            return {nlohmann::json::object(), "profile is not an object: " + current};

        const nlohmann::json &profile = it->second;
        chain.push_back(&profile);
        auto parent = profile.find("inherits");
        if (parent == profile.end())
            break;
        if (!parent->is_string())
            return {nlohmann::json::object(), "inherits is not a string: " + current};
        if (parent->get<std::string>().empty())
            return {nlohmann::json::object(), "inherits names an empty parent: " + current};
        current = parent->get<std::string>();
    }

    if (chain.empty())
        return {nlohmann::json::object(), "profile name is empty"};
    Resolution result;
    for (auto it = chain.rbegin(); it != chain.rend(); ++it)
        result.value.update(**it);
    return result;
}

inline Resolution resolve(const std::string &name, const Documents &local)
{
    static const Documents empty;
    return resolve(name, local, empty);
}

inline bool is_instantiated(const nlohmann::json &profile)
{
    auto it = profile.find("instantiation");
    return it != profile.end() && it->is_string() && *it == "true";
}

// The web guide uses an empty model list for a global filament. Do not turn an
// explicit list containing unknown printer names into that global sentinel.
inline Resolution model_list(const nlohmann::json &profile, const nlohmann::json &machines)
{
    auto printers = profile.find("compatible_printers");
    if (printers == profile.end())
        return {"", ""};
    if (!printers->is_array())
        return {"", "compatible_printers is not an array"};
    if (printers->empty())
        return {"", ""};

    std::string result;
    std::set<std::string> emitted;
    for (const auto &printer : *printers) {
        if (!printer.is_string())
            return {"", "compatible_printers contains a non-string name"};
        auto machine = machines.find(printer.get<std::string>());
        if (machine == machines.end())
            continue;
        const std::string key = machine->at("model").get<std::string>() + "++" + machine->at("nozzle").get<std::string>();
        if (emitted.insert(key).second)
            result += "[" + key + "]";
    }
    if (result.empty())
        return {"", "no instantiated printer matches compatible_printers"};
    return {result, ""};
}

enum class DefaultIssue { none, not_found, not_instantiated, incompatible };

inline const char *default_issue_text(DefaultIssue issue)
{
    switch (issue) {
    case DefaultIssue::none: return "resolved";
    case DefaultIssue::not_found: return "missing or non-instantiated preset";
    case DefaultIssue::not_instantiated: return "not an instantiated system preset";
    case DefaultIssue::incompatible: return "incompatible with printer";
    }
    return "invalid default";
}

// Resolve only the exact named preset. Templates, descendants, aliases and the
// first visible preset are not interchangeable default print settings. The
// caller supplies its native compatibility predicate, including conditions and
// library exclusions, instead of reproducing those rules here.
template<class Lookup, class IsInstantiated, class IsCompatible>
auto resolve_default(const std::string &name, Lookup lookup, IsInstantiated instantiated,
                     IsCompatible compatible, DefaultIssue &issue) -> decltype(lookup(name))
{
    auto preset = lookup(name);
    if (preset == nullptr) {
        issue = DefaultIssue::not_found;
        return nullptr;
    }
    if (!instantiated(*preset)) {
        issue = DefaultIssue::not_instantiated;
        return nullptr;
    }
    if (!compatible(*preset)) {
        issue = DefaultIssue::incompatible;
        return nullptr;
    }
    issue = DefaultIssue::none;
    return preset;
}

}} // namespace Slic3r::ProfileMetadata

#endif
