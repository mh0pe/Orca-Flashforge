// SPDX-License-Identifier: AGPL-3.0-only
#pragma once
#include <cstdint>
#include <string>
#include <mutex>
#include <shared_mutex>
#include <nlohmann/json.hpp>

namespace orca::plugins::agents {
// Prevents new capability/session acquisition while the package registry changes.
class ChangeGuard {
public:
    ChangeGuard();
private:
    std::unique_lock<std::shared_mutex> lock;
};
nlohmann::json call(const std::string& operation, const nlohmann::json& arguments);
void run_main_task(uint64_t id);
bool close_plugin(const std::string& plugin_key);
bool close_all();
}
