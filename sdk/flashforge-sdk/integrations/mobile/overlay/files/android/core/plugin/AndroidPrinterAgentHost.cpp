// SPDX-License-Identifier: AGPL-3.0-only
// Generic IPrinterAgent host. Vendor protocol translation remains in the plugin.
#include "AndroidPrinterAgentHost.hpp"
#include "AndroidPluginRuntime.hpp"
#include "PluginAuditManager.hpp"
#include "PluginFsUtils.hpp"
#include "PluginManager.hpp"
#include "PythonInterpreter.hpp"
#include "pluginTypes/printerAgent/PrinterAgentPluginCapability.hpp"
#include <slic3r/Utils/IPrinterAgent.hpp>

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <functional>
#include <map>
#include <memory>
#include <mutex>
#include <set>
#include <stdexcept>
#include <vector>

namespace orca::plugins::agents {
using json = nlohmann::json;
using namespace Slic3r;
namespace {
struct Session {
    uint64_t id;
    std::string plugin_key;
    std::string agent_id;
    PrinterConnectionParams connection;
    std::shared_ptr<IPrinterAgent> agent;
    std::mutex mutex;
    std::mutex close_mutex;
    std::condition_variable changed;
    json message = json::object();
    bool closing = false;
    bool ready = false;
    bool close_complete = false;
    int close_result = 0;
    bool connected = false;
    int connection_status = -1;
    unsigned leases = 1;
    unsigned calls = 0;
    bool upload_active = false;
    std::atomic<bool> cancelled{false};
};
std::mutex registry_mutex;
std::shared_mutex admission_mutex;
std::map<uint64_t, std::shared_ptr<Session>> sessions;
std::atomic<uint64_t> next_id{1};

struct MainTask {
    std::weak_ptr<Session> owner;
    std::function<void()> run;
};
std::mutex tasks_mutex;
std::map<uint64_t, MainTask> tasks;
std::atomic<uint64_t> next_task{1};

std::string string_field(const json& args, const char* name, bool allow_empty = false)
{
    const auto value = args.at(name).get<std::string>();
    if ((!allow_empty && value.empty()) || value.size() > 8192 || value.find('\0') != std::string::npos)
        throw std::invalid_argument("Invalid printer-agent argument");
    return value;
}

void checked(int result)
{
    if (result != 0) throw std::runtime_error("Printer agent returned status " + std::to_string(result));
}

std::shared_ptr<Session> find(uint64_t id)
{
    std::lock_guard<std::mutex> lock(registry_mutex);
    const auto it = sessions.find(id);
    if (it == sessions.end()) throw std::runtime_error("Printer-agent handle is closed");
    return it->second;
}

struct Call {
    std::shared_ptr<Session> session;
    explicit Call(std::shared_ptr<Session> s) : session(std::move(s)) {
        std::lock_guard<std::mutex> lock(session->mutex);
        if (session->closing) throw std::runtime_error("Printer-agent handle is stopping");
        ++session->calls;
    }
    ~Call() {
        std::lock_guard<std::mutex> lock(session->mutex);
        --session->calls;
        session->changed.notify_all();
    }
};

struct Upload {
    std::shared_ptr<Session> session;
    explicit Upload(std::shared_ptr<Session> value) : session(std::move(value)) {
        std::lock_guard<std::mutex> lock(session->mutex);
        if (session->closing || session->upload_active)
            throw std::runtime_error("A printer-agent transfer is active or stopping");
        session->upload_active = true;
        session->cancelled.store(false);
    }
    ~Upload() {
        std::lock_guard<std::mutex> lock(session->mutex);
        session->upload_active = false;
        session->changed.notify_all();
    }
};

void emit(const std::shared_ptr<Session>& session, const json& event)
{
    {
        std::lock_guard<std::mutex> lock(session->mutex);
        if (session->closing) return;
    }
    const auto listener = host().agent_event;
    if (listener) listener(session->id, event.dump());
}

void discard_tasks(const std::shared_ptr<Session>& session)
{
    std::vector<std::function<void()>> released;
    {
        std::lock_guard<std::mutex> lock(tasks_mutex);
        for (auto it = tasks.begin(); it != tasks.end();) {
            auto owner = it->second.owner.lock();
            if (!owner || owner == session) {
                released.push_back(std::move(it->second.run));
                it = tasks.erase(it);
            } else ++it;
        }
    }
    // A queued std::function can own a Python callable. Release it with the GIL
    // and without a registry lock, including after a generation is invalidated.
    PythonGILState gil;
    released.clear();
}

int stop(const std::shared_ptr<Session>& session, bool force)
{
    std::lock_guard<std::mutex> closer(session->close_mutex);
    {
        std::lock_guard<std::mutex> lock(session->mutex);
        if (session->close_complete) return session->close_result;
        if (!force && session->leases > 1) {
            --session->leases;
            return 0;
        }
        session->leases = 0;
        session->closing = true;
        session->cancelled.store(true);
        session->changed.notify_all();
    }
    // Never hold the session/registry state mutex across plugin I/O or joins.
    cancel_permission_requests(session->plugin_key);
    int result = 0;
    try {
        session->agent->set_on_local_message_fn(nullptr);
        session->agent->set_on_local_connect_fn(nullptr);
        session->agent->set_on_printer_connected_fn(nullptr);
        session->agent->set_queue_on_main_fn(nullptr);
        result = session->agent->disconnect_printer();
    } catch (...) {
        result = ORCA_NETWORK_ERR_CAP_NOT_AVAILABLE;
    }
    discard_tasks(session);
    {
        std::unique_lock<std::mutex> lock(session->mutex);
        if (!session->changed.wait_for(lock, std::chrono::seconds(5), [&] { return session->calls == 0; }))
            result = ORCA_NETWORK_ERR_CAP_NOT_AVAILABLE;
        session->close_result = result;
        session->close_complete = true;
    }
    if (result == 0) {
        std::lock_guard<std::mutex> lock(registry_mutex);
        sessions.erase(session->id);
    }
    // A failed shutdown is retained so a repeated close cannot report a false join.
    return result;
}

std::vector<std::pair<std::string, std::shared_ptr<IPrinterAgent>>> available()
{
    std::vector<std::pair<std::string, std::shared_ptr<IPrinterAgent>>> result;
    std::set<std::string> identifiers;
    for (const auto& descriptor : PluginManager::instance().get_plugin_descriptors()) {
        for (const auto& capability : PluginManager::instance().get_plugin_capabilities(descriptor.plugin_key, PluginCapabilityType::PrinterConnection)) {
            auto agent = std::dynamic_pointer_cast<IPrinterAgent>(capability);
            if (!agent) continue;
            auto id = agent->get_agent_info().id;
            if (id.empty() || !identifiers.insert(id).second)
                throw std::runtime_error("Printer-agent IDs must be nonempty and unique");
            result.emplace_back(descriptor.plugin_key, std::move(agent));
        }
    }
    return result;
}

json open(const json& args)
{
    std::shared_lock<std::shared_mutex> lifetime(admission_mutex);
    auto agent_id = string_field(args, "agent_id");
    PrinterConnectionParams connection;
    connection.dev_id = string_field(args, "dev_id");
    connection.host = string_field(args, "host");
    connection.port = args.value("port", std::string{});
    connection.username = args.value("username", std::string{});
    connection.password = string_field(args, "password", true);
    connection.use_ssl = args.value("use_ssl", false);
    connection.ca_file = args.value("ca_file", std::string{});
    auto candidates = available();
    std::shared_ptr<Session> session;
    std::unique_lock<std::mutex> setup;
    for (auto& candidate : candidates) {
        if (candidate.second->get_agent_info().id != agent_id) continue;
        std::lock_guard<std::mutex> lock(registry_mutex);
        for (const auto& item : sessions) {
            auto existing = item.second;
            if (existing->agent_id != agent_id) continue;
            std::lock_guard<std::mutex> state(existing->mutex);
            const auto& current = existing->connection;
            if (!existing->ready || existing->closing || current.dev_id != connection.dev_id || current.host != connection.host
                || current.port != connection.port || current.password != connection.password
                || current.username != connection.username || current.use_ssl != connection.use_ssl
                || current.ca_file != connection.ca_file)
                throw std::runtime_error("Printer agent is already attached to another connection or is stopping");
            if (existing->leases >= 256) throw std::runtime_error("Printer-agent lease limit reached");
            ++existing->leases;
            return {{"handle", existing->id}};
        }
        if (sessions.size() >= 8) throw std::runtime_error("Printer-agent session limit reached");
        session = std::make_shared<Session>();
        setup = std::unique_lock<std::mutex>(session->close_mutex);
        session->id = next_id.fetch_add(1);
        session->plugin_key = candidate.first;
        session->agent_id = agent_id;
        session->connection = std::move(connection);
        session->agent = std::move(candidate.second);
        sessions.emplace(session->id, session);
        break;
    }
    if (!session) throw std::runtime_error("Selected printer-agent extension is not loaded");
    try {
        auto address = session->connection.host;
        if (address.find(':') != std::string::npos && address.front() != '[') address = "[" + address + "]";
        if (!session->connection.port.empty()) address += ":" + session->connection.port;
        const auto origin = std::string(session->connection.use_ssl ? "https://" : "http://") + address;
        if (!PluginAuditManager::instance().request_network_permissions(session->plugin_key, {origin}))
            throw std::runtime_error("Printer extension network access was not granted");
        std::weak_ptr<Session> weak = session;
        checked(session->agent->set_queue_on_main_fn([weak](std::function<void()> function) {
            auto owner = weak.lock();
            if (!owner) return;
            const auto id = next_task.fetch_add(1);
            {
                std::lock_guard<std::mutex> state(owner->mutex);
                if (owner->closing) return;
                std::lock_guard<std::mutex> lock(tasks_mutex);
                if (tasks.size() >= 256) throw std::runtime_error("Printer-agent UI queue is full");
                tasks.emplace(id, MainTask{weak, std::move(function)});
            }
            const auto post = host().main_task;
            if (!post || !post(id)) discard_tasks(owner);
        }));
        checked(session->agent->set_on_local_connect_fn([weak](int status, std::string, std::string) {
            auto current = weak.lock();
            if (!current) return;
            {
                std::lock_guard<std::mutex> lock(current->mutex);
                if (current->closing) return;
                current->connection_status = status;
                current->connected = status == 0;
                current->changed.notify_all();
            }
            emit(current, {{"kind", "connection"}, {"status", status}});
        }));
        checked(session->agent->set_on_printer_connected_fn([weak](std::string) {
            if (auto current = weak.lock()) {
                std::lock_guard<std::mutex> lock(current->mutex);
                if (!current->closing) current->connected = true;
                current->changed.notify_all();
            }
        }));
        checked(session->agent->set_on_local_message_fn([weak](std::string, std::string payload) {
            auto current = weak.lock();
            if (!current || payload.size() > 1500000) return;
            auto document = json::parse(payload, nullptr, false);
            if (!document.is_object()) return;
            {
                std::lock_guard<std::mutex> lock(current->mutex);
                if (current->closing) return;
                if (document.contains("print")) current->message = std::move(document);
                current->changed.notify_all();
            }
            emit(current, {{"kind", "state"}});
        }));
        checked(session->agent->set_user_selected_machine(session->connection.dev_id));
        checked(session->agent->connect_printer(session->connection));
        {
            std::lock_guard<std::mutex> lock(session->mutex);
            session->ready = true;
            session->changed.notify_all();
        }
        setup.unlock();
        return {{"handle", session->id}};
    } catch (...) {
        if (setup.owns_lock()) setup.unlock();
        stop(session, true);
        throw;
    }
}
}

void run_main_task(uint64_t id)
{
    PythonGILState gil;
    if (!gil) return;
    MainTask task;
    {
        std::lock_guard<std::mutex> lock(tasks_mutex);
        const auto it = tasks.find(id);
        if (it == tasks.end()) return;
        task = std::move(it->second);
        tasks.erase(it);
    }
    auto owner = task.owner.lock();
    if (!owner) return;
    try {
        Call admission(owner);
        task.run();
    } catch (const std::runtime_error&) {
        // A task dispatched after cancellation has no permission to revive the session.
    }
}

ChangeGuard::ChangeGuard() : lock(admission_mutex)
{
    if (!close_all()) throw std::runtime_error("Printer-agent shutdown did not join; extension registry retained");
}

json call(const std::string& operation, const json& args)
{
    if (!args.is_object()) throw std::invalid_argument("Printer-agent arguments must be an object");
    if (operation == "list") {
        std::shared_lock<std::shared_mutex> lifetime(admission_mutex);
        json result = json::array();
        for (const auto& candidate : available()) {
            const auto info = candidate.second->get_agent_info();
            result.push_back({{"id", info.id}, {"name", info.name}, {"version", info.version},
                              {"description", info.description}, {"plugin_key", candidate.first}});
        }
        return {{"agents", result}};
    }
    if (operation == "open") return open(args);
    const auto session = find(args.at("handle").get<uint64_t>());
    if (operation == "cancel") {
        session->cancelled.store(true);
        return {{"cancellation_requested", true}};
    }
    if (operation == "close") {
        checked(stop(session, false));
        return {{"closed", true}};
    }
    Call admission(session);
    if (operation == "state") {
        auto timeout = args.value("wait_ms", 0);
        if (timeout < 0 || timeout > 1000) throw std::invalid_argument("Invalid state wait deadline");
        std::unique_lock<std::mutex> lock(session->mutex);
        session->changed.wait_for(lock, std::chrono::milliseconds(timeout), [&] {
            return session->closing || !session->message.empty();
        });
        return {{"connected", session->connected}, {"connection_status", session->connection_status},
                {"message", session->message}, {"closing", session->closing}};
    }
    if (operation == "job") {
        const auto action = string_field(args, "action");
        if (action != "pause" && action != "resume" && action != "stop")
            throw std::invalid_argument("Unsupported current-job action");
        checked(session->agent->send_message_to_printer(session->connection.dev_id,
            json{{"print", {{"command", action}}}}.dump(), 0, 0));
        return {{"queued", true}, {"execution_observed", false}};
    }
    if (operation == "upload") {
        Upload transfer(session);
        PrintParams params{};
        params.dev_id = session->connection.dev_id;
        params.filename = string_field(args, "filename");
        // Upload reads dst_file first. Keep it bound to the same local file
        // as the read grant, and send the remote name only as job metadata.
        params.dst_file = params.filename;
        params.project_name = string_field(args, "remote_name");
        params.task_name = params.project_name;
        params.plate_index = args.value("plate_index", 1);
        params.dev_ip = session->connection.host;
        if (!session->connection.port.empty()) params.dev_ip += ":" + session->connection.port;
        params.username = session->connection.username;
        params.password = session->connection.password;
        params.use_ssl_for_ftp = session->connection.use_ssl;
        params.extra_options = args.value("extra_options", std::string{});
        if (params.plate_index < 1 || params.plate_index > 4096)
            throw std::invalid_argument("Invalid selected plate");
        PluginPermissions permission;
        permission.fs_read = {params.filename};
        if (!PluginAuditManager::instance().request_permissions(session->plugin_key, permission))
            throw std::runtime_error("Plugin file permission was not granted");
        if (session->cancelled.load()) throw std::runtime_error("Printer-agent transfer was cancelled before dispatch");
        auto progress = [session](int stage, int code, std::string) {
            emit(session, {{"kind", "progress"}, {"stage", stage}, {"code", code}});
        };
        auto cancelled = [session] { return session->cancelled.load(); };
        const auto result = args.value("start_print", false)
            ? session->agent->start_local_print(params, progress, cancelled)
            : session->agent->start_send_gcode_to_sdcard(params, progress, cancelled, nullptr);
        checked(result);
        return {{"acknowledged", true}, {"execution_observed", false}};
    }
    throw std::invalid_argument("Unsupported printer-agent operation");
}

bool close_plugin(const std::string& key)
{
    std::vector<std::shared_ptr<Session>> owned;
    {
        std::lock_guard<std::mutex> lock(registry_mutex);
        for (const auto& item : sessions)
            if (key.empty() || item.second->plugin_key == key) owned.push_back(item.second);
    }
    bool complete = true;
    for (const auto& session : owned) complete = stop(session, true) == 0 && complete;
    return complete;
}

bool close_all() { return close_plugin({}); }
} // namespace orca::plugins::agents
