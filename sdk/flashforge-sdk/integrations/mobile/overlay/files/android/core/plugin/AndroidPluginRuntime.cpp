#include "AndroidPluginRuntime.hpp"
#include "AndroidPrinterAgentHost.hpp"

#include "PluginManager.hpp"
#include "PluginFsUtils.hpp"
#include "PluginLoader.hpp"
#include "PythonInterpreter.hpp"
#include "pluginTypes/pages/PagesPluginCapability.hpp"
#include "pluginTypes/slicingPipeline/SlicingPipelinePluginCapability.hpp"

#include <libslic3r/PrintConfig.hpp>
#include <libslic3r_version.h>

#include <boost/filesystem.hpp>
#include <boost/log/trivial.hpp>
#include <boost/nowide/cstdlib.hpp>
#include <pybind11/embed.h>

#include <mutex>

using json = nlohmann::json;

namespace orca::plugins {
using namespace Slic3r;

namespace {
std::mutex g_host_mutex;
Host       g_host;
std::mutex g_start_mutex;
bool       g_started = false;

std::string result_status(PluginResult status)
{
    switch (status) {
    case PluginResult::Success: return "success";
    case PluginResult::Skipped: return "skipped";
    case PluginResult::RecoverableError: return "error";
    case PluginResult::FatalError: return "fatal";
    }
    return "unknown";
}

json result_json(const ExecutionResult &r) { return {{"status", result_status(r.status)}, {"message", r.message}, {"data", r.data}}; }

std::shared_ptr<PagesPluginCapability> page(const std::string &plugin_key, const std::string &capability)
{
    auto cap = std::dynamic_pointer_cast<PagesPluginCapability>(
        PluginManager::instance().get_plugin_capability({PluginCapabilityType::Pages, capability, plugin_key}));
    if (!cap)
        throw std::runtime_error("No page '" + capability + "' in plugin " + plugin_key);
    return cap;
}

// CPython's webbrowser module finds no browser on Android; route it to the app instead.
void register_android_browser()
{
    PythonGILState gil;
    if (!gil)
        return;
    try {
        pybind11::exec(R"PY(
import webbrowser, _orca_android
class _AndroidBrowser(webbrowser.BaseBrowser):
    def open(self, url, new=0, autoraise=True):
        _orca_android.open_url(url)
        return True
webbrowser.register("android", None, _AndroidBrowser("android"), preferred=True)
)PY");
    } catch (const std::exception &ex) {
        BOOST_LOG_TRIVIAL(warning) << "webbrowser shim failed: " << ex.what();
    }
}

void load_all()
{
    PluginManager &mgr = PluginManager::instance();
    mgr.discover_plugins(false, false);
    for (const PluginDescriptor &d : mgr.get_plugin_descriptors())
        if (!mgr.is_plugin_loaded(d.plugin_key))
            mgr.load_plugin(d.plugin_key);
}
} // namespace

void set_host(Host host)
{
    std::lock_guard<std::mutex> lock(g_host_mutex);
    g_host = std::move(host);
}

Host host()
{
    std::lock_guard<std::mutex> lock(g_host_mutex);
    return g_host;
}

BundleWriteGuard::BundleWriteGuard() : m_gil(std::make_unique<PythonGILState>())
{
    if (!*m_gil)
        m_gil.reset();
}

BundleWriteGuard::~BundleWriteGuard() = default;

json start(const std::string &cloud_user_id)
{
    std::lock_guard<std::mutex> lock(g_start_mutex);
    agents::ChangeGuard changing;
    PluginManager &mgr = PluginManager::instance();
    mgr.set_cloud_user(cloud_user_id);
    if (!g_started) {
        if (!mgr.initialize())
            return {{"error", "Python failed to start: " + PythonInterpreter::instance().last_error()}};
        register_android_browser();
        g_started = true;
    }
    load_all();
    return list();
}

json install(const std::string &package_path, const std::string &cloud_uuid, const std::string &name, const std::string &version)
{
    agents::ChangeGuard changing;
    PluginManager   &mgr = PluginManager::instance();
    PluginDescriptor descriptor;
    std::string      error;
    // An update replaces the installed package (unloaded first), as PluginManager::update_cloud_plugin.
    if (mgr.try_get_plugin_descriptor(cloud_uuid, descriptor) && !mgr.delete_plugin(cloud_uuid, error))
        return {{"error", error}};
    descriptor         = PluginDescriptor{};
    descriptor.name    = name;
    descriptor.version = version;
    descriptor.cloud   = CloudPluginState{cloud_uuid, true, false, false, false, false};
    if (!mgr.install_plugin(boost::filesystem::path(package_path), descriptor, error))
        return {{"error", error}};
    load_all();
    return list();
}

json remove(const std::string &plugin_key)
{
    agents::ChangeGuard changing;
    std::string error;
    if (!PluginManager::instance().delete_plugin(plugin_key, error))
        return {{"error", error}};
    return list();
}

json install_local(const std::string &package_path)
{
    agents::ChangeGuard changing;
    PluginDescriptor descriptor;
    std::string error;
    bool exists = false;
    if (!plugin_loader::inspect_local_plugin_package(package_path, descriptor, exists, error)) return {{"error", error}};
    if (!descriptor.dependencies.empty())
        return {{"error", "Local extension dependencies must be bundled inside the wheel"}};
    if (exists)
        return {{"error", "Remove the installed extension before installing its replacement"}};
    if (!PluginManager::instance().install_plugin(package_path, descriptor, error))
        return {{"error", error}};
    if (descriptor.is_cloud_plugin())
        return {{"error", "Local installation unexpectedly produced a cloud descriptor"}};
    load_all();
    return list();
}

json list()
{
    PluginManager &mgr     = PluginManager::instance();
    json           plugins = json::array();
    for (const PluginDescriptor &d : mgr.get_plugin_descriptors(true)) {
        json caps = json::array();
        for (const auto &cap : mgr.get_plugin_capabilities(d.plugin_key, PluginCapabilityType::Unknown, false))
            caps.push_back({{"name", cap->name()},
                            {"type", plugin_capability_type_to_string(cap->type())},
                            {"enabled", cap->is_enabled()},
                            {"config_ui", cap->config_ui_available()}});
        plugins.push_back({{"key", d.plugin_key},
                           {"name", d.name},
                           {"version", d.installed_version.empty() ? d.version : d.installed_version},
                           {"cloud_uuid", d.cloud_uuid()},
                           {"loaded", mgr.is_plugin_loaded(d.plugin_key)},
                           {"error", d.normalized_error()},
                           {"capabilities", caps}});
    }
    return {{"plugins", plugins}};
}

json page_open(const std::string &plugin_key, const std::string &capability)
{
    auto cap = page(plugin_key, capability);
    cap->set_message_sender([plugin_key, capability](const std::string &message) {
        const auto &fn = host().page_message;
        if (fn)
            fn(plugin_key, capability, message);
    });
    return {{"html", cap->get_ui()}};
}

json page_message(const std::string &plugin_key, const std::string &capability, const std::string &message)
{
    page(plugin_key, capability)->on_message(message);
    return json::object();
}

void page_close(const std::string &plugin_key, const std::string &capability)
{
    try {
        page(plugin_key, capability)->clear_message_sender();
    } catch (const std::exception &) {}
}

namespace {
std::pair<PluginCapabilityId, std::shared_ptr<PluginCapabilityInterface>> capability_for(const std::string &plugin_key,
                                                                                       const std::string &capability, const std::string &type)
{
    PluginCapabilityId id{plugin_capability_type_from_string(type), capability, plugin_key};
    auto               cap = PluginManager::instance().get_plugin_capability(id, false);
    if (!cap)
        throw std::runtime_error("This capability is no longer available.");
    return {id, cap};
}

json stored_config(const PluginCapabilityId &id)
{
    const auto stored = PluginManager::instance().get_config().get_config(id);
    return stored ? stored->config : json::object();
}
} // namespace

json config_open(const std::string &plugin_key, const std::string &capability, const std::string &type)
{
    auto [id, cap] = capability_for(plugin_key, capability, type);
    json out{{"config", stored_config(id)}, {"custom_html", ""}, {"error", ""}};
    if (cap->config_ui_available()) {
        // As on the desktop, a failing get_config_ui() only costs the custom UI.
        try {
            PythonGILState gil;
            out["custom_html"] = cap->get_config_ui();
        } catch (const std::exception &ex) {
            out["error"] = std::string("The plugin's configuration UI failed to load (") + ex.what() + "). Showing the default editor.";
        }
    }
    return out;
}

json config_save(const std::string &plugin_key, const std::string &capability, const std::string &type, const std::string &config)
{
    auto [id, cap] = capability_for(plugin_key, capability, type);
    json parsed    = json::parse(config, nullptr, /* allow_exceptions */ false);
    if (parsed.is_discarded())
        return {{"ok", false}, {"error", "The configuration is not valid JSON. Your changes were not saved."}};
    if (!PluginManager::instance().get_config().store_capability_config(id, parsed))
        return {{"ok", false}, {"error", "The configuration could not be written to disk. Your changes were not saved."}};
    return {{"ok", true}, {"config", stored_config(id)}, {"error", ""}};
}

json config_restore(const std::string &plugin_key, const std::string &capability, const std::string &type)
{
    auto [id, cap] = capability_for(plugin_key, capability, type);
    json defaults;
    try {
        PythonGILState gil;
        defaults = cap->get_default_config();
    } catch (const std::exception &ex) {
        // Better to restore nothing than to wipe the settings on the strength of a broken plugin.
        return {{"ok", false}, {"error", std::string("The plugin could not supply a default configuration (") + ex.what() + "). Nothing was changed."}};
    }
    if (!PluginManager::instance().get_config().store_capability_config(id, defaults))
        return {{"ok", false}, {"error", "The configuration could not be written to disk. Nothing was changed."}};
    return {{"ok", true}, {"config", stored_config(id)}, {"error", ""}};
}

json run_script(const std::string &plugin_key, const std::string &capability)
{
    std::string     error;
    ExecutionResult r = PluginManager::instance().run_script_capability(plugin_key, capability, error);
    if (!error.empty())
        return {{"error", error}};
    return result_json(r);
}

json post_process(const DynamicPrintConfig &config, const std::string &gcode_path, const std::string &host_name, const std::string &output_name)
{
    const auto *caps = config.opt<ConfigOptionStrings>("slicing_pipeline_plugin");
    if (caps == nullptr || caps->values.empty() || !g_started)
        return {{"messages", json::array()}};
    boost::nowide::setenv("SLIC3R_PP_OUTPUT_NAME", output_name.c_str(), 1);
    json        messages = json::array();
    std::string error;
    execute_capabilities_from_refs<SlicingPipelinePluginCapability>(
        *caps, config.opt<ConfigOptionStrings>("plugins"), PluginCapabilityType::SlicingPipeline,
        [&](std::shared_ptr<SlicingPipelinePluginCapability> cap, const PluginCapabilityRef &ref) {
            if (!error.empty())
                return;
            SlicingPipelineContext ctx;
            ctx.orca_version = SoftFever_VERSION;
            ctx.step         = SlicingPipelineStepPlugin::psGCodePostProcess;
            ctx.gcode_path   = gcode_path;
            ctx.host         = host_name;
            ctx.output_name  = output_name;
            ctx.full_config  = &config;
            ExecutionResult r;
            try {
                PythonGILState gil;
                r = cap->execute(ctx);
            } catch (const std::exception &ex) {
                error = "Post-processing plugin " + ref.capability_name + " raised an exception: " + ex.what();
                return;
            }
            if (r.status == PluginResult::RecoverableError || r.status == PluginResult::FatalError) {
                error = "Post-processing plugin " + ref.capability_name + " failed: " + r.message;
                return;
            }
            if (!boost::filesystem::exists(gcode_path)) {
                error = "Post-processing plugin " + ref.capability_name + " deleted the G-code file";
                return;
            }
            messages.push_back({{"capability", ref.capability_name}, {"result", result_json(r)}});
        });
    if (!error.empty()) {
        BOOST_LOG_TRIVIAL(error) << error;
        return {{"error", error}};
    }
    return {{"messages", messages}};
}

} // namespace orca::plugins

PYBIND11_EMBEDDED_MODULE(_orca_android, m)
{
    m.def("open_url", [](const std::string &url) {
        const auto &fn = orca::plugins::host().open_url;
        if (fn) {
            pybind11::gil_scoped_release release;
            fn(url);
        }
    });
}
