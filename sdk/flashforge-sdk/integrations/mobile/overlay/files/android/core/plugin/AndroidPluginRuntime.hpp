#pragma once
// The Orca plugin runtime as the Android app sees it: one embedded CPython, the plugins installed
// under <data dir>/orca_plugins, and the calls the app makes into them. Every function is safe to
// call from any thread; Python work is serialized by the GIL.

#include <functional>
#include <atomic>
#include <cstdint>
#include <memory>
#include <string>

#include <nlohmann/json.hpp>

namespace Slic3r {
class DynamicPrintConfig;
class PresetBundle;
class PythonGILState;
} // namespace Slic3r

namespace orca::plugins {

// What the plugin host needs from the app.
struct Host
{
    std::function<Slic3r::PresetBundle *()>                                      preset_bundle;
    std::function<std::string()>                                                 language;
    // A Pages capability posted a message to its open page (window.orca.onMessage).
    std::function<void(const std::string &plugin_key, const std::string &capability, const std::string &json)> page_message;
    // Python's webbrowser.open() (a plugin's sign-in in the real browser).
    std::function<void(const std::string &url)> open_url;
    // The real Android dialog answers through permission_result(). An absent
    // listener, rejected request or timeout denies permission.
    std::function<bool(uint64_t, const std::string &, const std::string &)> permission_prompt;
    std::function<void(const std::string &, const std::string &)> permission_notice;
    std::function<bool()> ui_thread;
    std::function<void(uint64_t, const std::string &)> agent_event;
    std::function<bool(uint64_t)> main_task;
};
void set_host(Host host);
Host host();

bool request_permission(const std::string &plugin_key, const std::string &message);
bool is_ui_thread();
void post_permission_request(const std::string &plugin_key, const std::string &message,
                             std::function<void(bool)> callback);
void report_permission_denied(const std::string &plugin_key, const std::string &message);
void permissions_changed(const std::string &plugin_key);
void permission_result(uint64_t request_id, bool granted);
void cancel_permission_requests(const std::string &plugin_key = {});

// A synchronous host operation can own its prompts independently of other
// users of the same plugin. Cancellation also rejects a prompt enqueued later
// by that operation, so closing one printer lease cannot revoke another's UI.
using PermissionCancellation = std::shared_ptr<std::atomic<bool>>;
class PermissionRequestScope
{
public:
    explicit PermissionRequestScope(PermissionCancellation cancellation);
    ~PermissionRequestScope();
    PermissionRequestScope(const PermissionRequestScope &) = delete;
    PermissionRequestScope &operator=(const PermissionRequestScope &) = delete;
private:
    PermissionCancellation previous;
};
void cancel_permission_scope(const PermissionCancellation &cancellation);

// Plugins read the preset bundle that Host::preset_bundle hands out without the engine lock, from
// their own Python threads, and may keep the pointer. Python only touches it with the GIL held, so
// the engine changes or replaces the bundle inside one of these: it holds the GIL while Python is
// running and does nothing otherwise. Take it with the engine lock already held, never the other
// way round (plugin code holding the GIL never waits for the engine lock). Nesting is fine.
class BundleWriteGuard
{
public:
    BundleWriteGuard();
    ~BundleWriteGuard();
    BundleWriteGuard(const BundleWriteGuard &)            = delete;
    BundleWriteGuard &operator=(const BundleWriteGuard &) = delete;

    // True while Python is running: a plugin may still hold a pointer to the current bundle.
    bool python_running() const { return m_gil != nullptr; }

private:
    std::unique_ptr<Slic3r::PythonGILState> m_gil;
};

// Starts Python (home <data dir>/python, extracted by the app) and loads every installed plugin
// of the signed-in Orca Cloud user. Returns {"plugins": [...]} or {"error": "..."}.
nlohmann::json start(const std::string &cloud_user_id);
// Installs a downloaded package (.py or .whl) for `cloud_uuid` and loads it.
nlohmann::json install(const std::string &package_path, const std::string &cloud_uuid, const std::string &name, const std::string &version);
nlohmann::json install_local(const std::string &package_path);
// Unloads a plugin and deletes its package; returns list() or {"error": "..."}.
nlohmann::json remove(const std::string &plugin_key);
// Installed plugins with their capabilities and load errors.
nlohmann::json list();

// Pages: the page's HTML (get_ui), messages from the page (on_message), and closing it.
nlohmann::json page_open(const std::string &plugin_key, const std::string &capability);
nlohmann::json page_message(const std::string &plugin_key, const std::string &capability, const std::string &json);
void           page_close(const std::string &plugin_key, const std::string &capability);

// Capability settings (the desktop Plugins dialog's config pane, PluginConfig.cpp
// get_config_response / save_config_response / restore_config_response) in the global layer:
// {"config", "custom_html", "error"} and {"ok", "config", "error"}. `type` is the type key
// (plugin_capability_type_to_string).
nlohmann::json config_open(const std::string &plugin_key, const std::string &capability, const std::string &type);
nlohmann::json config_save(const std::string &plugin_key, const std::string &capability, const std::string &type, const std::string &config);
nlohmann::json config_restore(const std::string &plugin_key, const std::string &capability, const std::string &type);

nlohmann::json run_script(const std::string &plugin_key, const std::string &capability);

// Runs the slicing-pipeline plugins the print config selects at Step.psGCodePostProcess on an
// exported G-code file, in place (PostProcessor.cpp run_post_process_plugins). Returns
// {"messages": [...]} or {"error": "..."}.
nlohmann::json post_process(const Slic3r::DynamicPrintConfig &config, const std::string &gcode_path, const std::string &host_name,
                            const std::string &output_name);

} // namespace orca::plugins
