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
struct Transfer {
    uint64_t id;
    bool started = false;
    PermissionCancellation cancelled = std::make_shared<std::atomic<bool>>(false);
};
struct Lease {
    uint64_t id;
    std::mutex close_mutex;
    unsigned calls = 0;
    bool closing = false;
    bool close_complete = false;
    int close_result = 0;
    std::shared_ptr<Transfer> transfer;
};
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
    std::map<uint64_t, std::shared_ptr<Lease>> leases;
    unsigned calls = 0;
    std::shared_ptr<Transfer> transfer;
    PermissionCancellation setup_cancelled = std::make_shared<std::atomic<bool>>(false);
};
std::mutex registry_mutex;
std::mutex open_mutex;
std::shared_mutex admission_mutex;
std::map<uint64_t, std::shared_ptr<Session>> sessions;
std::atomic<uint64_t> next_id{1};
std::atomic<uint64_t> next_lease{1};
std::atomic<uint64_t> next_transfer{1};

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
    std::shared_ptr<Lease> lease;
    explicit Call(std::shared_ptr<Session> s, std::shared_ptr<Lease> l = {})
        : session(std::move(s)), lease(std::move(l)) {
        std::lock_guard<std::mutex> lock(session->mutex);
        if (session->closing || (lease && lease->closing))
            throw std::runtime_error("Printer-agent lease is stopping");
        ++session->calls;
        if (lease) ++lease->calls;
    }
    ~Call() {
        std::lock_guard<std::mutex> lock(session->mutex);
        --session->calls;
        if (lease) --lease->calls;
        session->changed.notify_all();
    }
};

struct Upload {
    std::shared_ptr<Session> session;
    std::shared_ptr<Lease> lease;
    std::shared_ptr<Transfer> transfer;
    Upload(std::shared_ptr<Session> s, std::shared_ptr<Lease> l, uint64_t id)
        : session(std::move(s)), lease(std::move(l)) {
        std::lock_guard<std::mutex> lock(session->mutex);
        transfer = lease->transfer;
        if (session->closing || lease->closing || !transfer || transfer->id != id
            || session->transfer != transfer || transfer->started)
            throw std::runtime_error("Printer-agent transfer reservation is stale or stopping");
        transfer->started = true;
    }
    ~Upload() {
        std::lock_guard<std::mutex> lock(session->mutex);
        if (session->transfer == transfer) session->transfer.reset();
        if (lease->transfer == transfer) lease->transfer.reset();
        session->changed.notify_all();
    }
};

std::shared_ptr<Lease> find_lease(const std::shared_ptr<Session>& session, uint64_t id)
{
    std::lock_guard<std::mutex> lock(session->mutex);
    const auto it = session->leases.find(id);
    if (it == session->leases.end()) throw std::runtime_error("Printer-agent lease is closed");
    return it->second;
}

void emit(const std::shared_ptr<Session>& session, const json& event,
          const std::shared_ptr<Lease>& only = {})
{
    std::vector<std::shared_ptr<Lease>> recipients;
    if (only) recipients.push_back(only);
    else {
        std::lock_guard<std::mutex> lock(session->mutex);
        for (const auto& item : session->leases)
            if (!item.second->closing) recipients.push_back(item.second);
    }
    const auto listener = host().agent_event;
    if (!listener) return;
    for (const auto& lease : recipients) {
        try {
            Call delivery(session, lease);
            auto owned = event;
            owned["lease"] = lease->id;
            listener(session->id, owned.dump());
        } catch (const std::runtime_error&) {
            // A closing lease cannot receive a late event from another owner.
        }
    }
}

template<class Function>
void receive(const std::weak_ptr<Session>& weak, Function&& function)
{
    const auto session = weak.lock();
    if (!session) return;
    try {
        Call admission(session);
        function(session);
    } catch (const std::runtime_error&) {
        // Callback admission is revoked before the shared connection is closed.
    }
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

int stop(const std::shared_ptr<Session>& session)
{
    std::lock_guard<std::mutex> closer(session->close_mutex);
    std::vector<PermissionCancellation> cancellations{session->setup_cancelled};
    {
        std::lock_guard<std::mutex> lock(session->mutex);
        if (session->close_complete) return session->close_result;
        for (const auto& item : session->leases) {
            item.second->closing = true;
            if (item.second->transfer) cancellations.push_back(item.second->transfer->cancelled);
        }
        session->closing = true;
        for (const auto& cancellation : cancellations) cancellation->store(true);
        session->changed.notify_all();
    }
    // Never hold the session/registry state mutex across plugin I/O or joins.
    for (const auto& cancellation : cancellations) cancel_permission_scope(cancellation);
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
        for (const auto& item : session->leases) {
            if (!item.second->close_complete) {
                item.second->close_result = result;
                item.second->close_complete = true;
            }
        }
        session->changed.notify_all();
    }
    if (result == 0) {
        std::lock_guard<std::mutex> lock(registry_mutex);
        sessions.erase(session->id);
    }
    // A failed shutdown is retained so a repeated close cannot report a false join.
    return result;
}

int close_lease(const std::shared_ptr<Session>& session, const std::shared_ptr<Lease>& lease)
{
    std::lock_guard<std::mutex> closer(lease->close_mutex);
    bool last = true;
    PermissionCancellation cancellation;
    {
        std::lock_guard<std::mutex> lock(session->mutex);
        if (lease->close_complete) return lease->close_result;
        lease->closing = true;
        if (lease->transfer) {
            cancellation = lease->transfer->cancelled;
            cancellation->store(true);
        }
        for (const auto& item : session->leases)
            if (!item.second->closing) { last = false; break; }
        if (last) session->closing = true;
        session->changed.notify_all();
    }
    if (cancellation) cancel_permission_scope(cancellation);
    if (last) return stop(session);
    std::unique_lock<std::mutex> lock(session->mutex);
    const auto joined = session->changed.wait_for(lock, std::chrono::seconds(5), [&] { return lease->calls == 0; });
    if (!lease->close_complete) {
        lease->close_result = joined ? 0 : ORCA_NETWORK_ERR_CAP_NOT_AVAILABLE;
        lease->close_complete = true;
    }
    if (joined && lease->transfer && !lease->transfer->started) {
        if (session->transfer == lease->transfer) session->transfer.reset();
        lease->transfer.reset();
    }
    // Keep failed leases until a later package shutdown also joins their calls.
    // Successful callers retain their close result in PluginPrinterHost.
    if (joined && lease->close_result == 0) session->leases.erase(lease->id);
    return lease->close_result;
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
    std::lock_guard<std::mutex> opening(open_mutex);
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
    auto lease = std::make_shared<Lease>();
    lease->id = next_lease.fetch_add(1);
    std::unique_lock<std::mutex> setup;
    for (auto& candidate : candidates) {
        if (candidate.second->get_agent_info().id != agent_id) continue;
        std::vector<std::shared_ptr<Session>> current_sessions;
        {
            std::lock_guard<std::mutex> lock(registry_mutex);
            for (const auto& item : sessions) current_sessions.push_back(item.second);
        }
        for (const auto& existing : current_sessions) {
            if (existing->agent_id != agent_id) continue;
            std::lock_guard<std::mutex> state(existing->mutex);
            const auto& current = existing->connection;
            if (!existing->ready || existing->closing || current.dev_id != connection.dev_id || current.host != connection.host
                || current.port != connection.port || current.password != connection.password
                || current.username != connection.username || current.use_ssl != connection.use_ssl
                || current.ca_file != connection.ca_file)
                throw std::runtime_error("Printer agent is already attached to another connection or is stopping");
            if (existing->leases.size() >= 256) throw std::runtime_error("Printer-agent lease limit reached");
            existing->leases.emplace(lease->id, lease);
            return {{"handle", existing->id}, {"lease", lease->id}};
        }
        session = std::make_shared<Session>();
        setup = std::unique_lock<std::mutex>(session->close_mutex);
        session->id = next_id.fetch_add(1);
        session->plugin_key = candidate.first;
        session->agent_id = agent_id;
        session->connection = std::move(connection);
        session->agent = std::move(candidate.second);
        session->leases.emplace(lease->id, lease);
        {
            std::lock_guard<std::mutex> lock(registry_mutex);
            if (sessions.size() >= 8) throw std::runtime_error("Printer-agent session limit reached");
            sessions.emplace(session->id, session);
        }
        break;
    }
    if (!session) throw std::runtime_error("Selected printer-agent extension is not loaded");
    try {
        PermissionRequestScope permission_owner(session->setup_cancelled);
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
            receive(weak, [status](const auto& current) {
                {
                    std::lock_guard<std::mutex> lock(current->mutex);
                    current->connection_status = status;
                    current->connected = status == 0;
                    current->changed.notify_all();
                }
                emit(current, {{"kind", "connection"}, {"status", status}});
            });
        }));
        checked(session->agent->set_on_printer_connected_fn([weak](std::string) {
            receive(weak, [](const auto& current) {
                std::lock_guard<std::mutex> lock(current->mutex);
                if (!current->closing) current->connected = true;
                current->changed.notify_all();
            });
        }));
        checked(session->agent->set_on_local_message_fn([weak](std::string, std::string payload) {
            if (payload.size() > 1500000) return;
            receive(weak, [&payload](const auto& current) {
                auto document = json::parse(payload, nullptr, false);
                if (!document.is_object()) return;
                {
                    std::lock_guard<std::mutex> lock(current->mutex);
                    if (document.contains("print")) current->message = std::move(document);
                    current->changed.notify_all();
                }
                emit(current, {{"kind", "state"}});
            });
        }));
        checked(session->agent->set_user_selected_machine(session->connection.dev_id));
        checked(session->agent->connect_printer(session->connection));
        {
            std::lock_guard<std::mutex> lock(session->mutex);
            session->ready = true;
            session->changed.notify_all();
        }
        setup.unlock();
        return {{"handle", session->id}, {"lease", lease->id}};
    } catch (...) {
        if (setup.owns_lock()) setup.unlock();
        stop(session);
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
    const auto lease = find_lease(session, args.at("lease").get<uint64_t>());
    if (operation == "close") {
        checked(close_lease(session, lease));
        return {{"closed", true}};
    }
    Call admission(session, lease);
    if (operation == "upload_prepare") {
        std::lock_guard<std::mutex> lock(session->mutex);
        if (session->closing || lease->closing || session->transfer)
            throw std::runtime_error("A printer-agent transfer is active or stopping");
        auto transfer = std::make_shared<Transfer>();
        transfer->id = next_transfer.fetch_add(1);
        lease->transfer = transfer;
        session->transfer = transfer;
        return {{"transfer", transfer->id}};
    }
    if (operation == "cancel" || operation == "upload_release") {
        PermissionCancellation cancellation;
        {
            std::lock_guard<std::mutex> lock(session->mutex);
            const auto transfer = lease->transfer;
            if (!transfer || transfer->id != args.at("transfer").get<uint64_t>())
                return {{"cancellation_requested", false}};
            cancellation = transfer->cancelled;
            cancellation->store(true);
            if (operation == "upload_release" && !transfer->started) {
                if (session->transfer == transfer) session->transfer.reset();
                lease->transfer.reset();
            }
        }
        cancel_permission_scope(cancellation);
        return {{"cancellation_requested", true}};
    }
    if (operation == "state") {
        auto timeout = args.value("wait_ms", 0);
        if (timeout < 0 || timeout > 1000) throw std::invalid_argument("Invalid state wait deadline");
        std::unique_lock<std::mutex> lock(session->mutex);
        session->changed.wait_for(lock, std::chrono::milliseconds(timeout), [&] {
            return session->closing || lease->closing || !session->message.empty();
        });
        return {{"connected", session->connected}, {"connection_status", session->connection_status},
                {"message", session->message}, {"closing", session->closing || lease->closing}};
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
        Upload transfer(session, lease, args.at("transfer").get<uint64_t>());
        PermissionRequestScope permission_owner(transfer.transfer->cancelled);
        PrintParams params{};
        params.dev_id = session->connection.dev_id;
        params.filename = string_field(args, "filename");
        params.dst_file = string_field(args, "remote_name");
        params.project_name = params.dst_file;
        params.task_name = params.dst_file;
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
        if (transfer.transfer->cancelled->load()) throw std::runtime_error("Printer-agent transfer was cancelled before dispatch");
        const auto transfer_id = transfer.transfer->id;
        auto progress = [session, lease, transfer_id](int stage, int code, std::string) {
            emit(session, {{"kind", "progress"}, {"stage", stage}, {"code", code}, {"transfer", transfer_id}}, lease);
        };
        auto cancelled = [owner = transfer.transfer] { return owner->cancelled->load(); };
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
    for (const auto& session : owned) complete = stop(session) == 0 && complete;
    return complete;
}

bool close_all() { return close_plugin({}); }
} // namespace orca::plugins::agents
