// SPDX-License-Identifier: AGPL-3.0-only
// UI transport only. Permission matching and persistence remain upstream policy.
#include "AndroidPluginRuntime.hpp"

#include <atomic>
#include <chrono>
#include <future>
#include <map>
#include <mutex>
#include <vector>
#include <boost/log/trivial.hpp>

namespace orca::plugins {
namespace {
struct Pending {
    std::string plugin_key;
    std::function<void(bool)> callback;
    std::chrono::steady_clock::time_point deadline;
    PermissionCancellation owner;
};
std::mutex permission_mutex;
std::map<uint64_t, Pending> pending;
std::atomic<uint64_t> next_request{1};
thread_local PermissionCancellation current_scope;

uint64_t enqueue(const std::string& key, const std::string& message, std::function<void(bool)> callback)
{
    std::vector<std::function<void(bool)>> expired;
    uint64_t id = 0;
    {
        std::lock_guard<std::mutex> lock(permission_mutex);
        const auto now = std::chrono::steady_clock::now();
        for (auto it = pending.begin(); it != pending.end();) {
            if (it->second.deadline <= now) {
                expired.push_back(std::move(it->second.callback));
                it = pending.erase(it);
            } else ++it;
        }
        if ((!current_scope || !current_scope->load()) && pending.size() < 32 && !key.empty()
            && key.size() <= 1024 && message.size() <= 65536) {
            id = next_request.fetch_add(1);
            pending.emplace(id, Pending{key, std::move(callback), now + std::chrono::seconds(45), current_scope});
        }
    }
    for (const auto& notify : expired) { try { notify(false); } catch (...) {} }
    if (id == 0) {
        callback(false);
        return 0;
    }
    try {
        const auto prompt = host().permission_prompt;
        if (!prompt || !prompt(id, key, message)) permission_result(id, false);
    } catch (...) {
        permission_result(id, false);
    }
    return id;
}
}

PermissionRequestScope::PermissionRequestScope(PermissionCancellation cancellation)
    : previous(std::move(current_scope))
{
    current_scope = std::move(cancellation);
}

PermissionRequestScope::~PermissionRequestScope() { current_scope = std::move(previous); }

void cancel_permission_scope(const PermissionCancellation& cancellation)
{
    if (!cancellation) return;
    cancellation->store(true);
    std::vector<std::function<void(bool)>> callbacks;
    {
        std::lock_guard<std::mutex> lock(permission_mutex);
        for (auto item = pending.begin(); item != pending.end();) {
            if (item->second.owner == cancellation) {
                callbacks.push_back(std::move(item->second.callback));
                item = pending.erase(item);
            } else ++item;
        }
    }
    for (const auto& callback : callbacks) { try { callback(false); } catch (...) {} }
}

bool is_ui_thread()
{
    const auto check = host().ui_thread;
    return !check || check();
}

void permission_result(uint64_t id, bool granted)
{
    std::function<void(bool)> callback;
    {
        std::lock_guard<std::mutex> lock(permission_mutex);
        auto it = pending.find(id);
        if (it == pending.end()) return;
        granted = granted && std::chrono::steady_clock::now() < it->second.deadline
            && (!it->second.owner || !it->second.owner->load());
        callback = std::move(it->second.callback);
        pending.erase(it);
    }
    try { callback(granted); } catch (...) { BOOST_LOG_TRIVIAL(error) << "Plugin permission completion failed"; }
}

bool request_permission(const std::string& key, const std::string& message)
{
    if (is_ui_thread()) return false;
    auto promise = std::make_shared<std::promise<bool>>();
    auto result = promise->get_future();
    const auto id = enqueue(key, message, [promise](bool granted) { promise->set_value(granted); });
    if (result.wait_for(std::chrono::seconds(45)) != std::future_status::ready) {
        permission_result(id, false);
        return false;
    }
    return result.get();
}

void post_permission_request(const std::string& key, const std::string& message, std::function<void(bool)> callback)
{
    enqueue(key, message, std::move(callback));
}

void report_permission_denied(const std::string& key, const std::string& message)
{
    const auto report = host().permission_notice;
    if (report) report(key, message);
}

void permissions_changed(const std::string& key)
{
    (void) key;
    BOOST_LOG_TRIVIAL(info) << "Android plugin permissions changed";
}

void cancel_permission_requests(const std::string& key)
{
    std::vector<std::function<void(bool)>> callbacks;
    {
        std::lock_guard<std::mutex> lock(permission_mutex);
        for (auto item = pending.begin(); item != pending.end();) {
            if (key.empty() || item->second.plugin_key == key) {
                callbacks.push_back(std::move(item->second.callback));
                item = pending.erase(item);
            } else ++item;
        }
    }
    for (const auto& callback : callbacks) { try { callback(false); } catch (...) {} }
}
} // namespace orca::plugins
