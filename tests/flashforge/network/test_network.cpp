#include "fixture.hpp"
#include <dlfcn.h>
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <string>

namespace {
unsigned cases = 0, checks = 0;
void require(bool value, const char *expression, int line) {
    ++checks;
    if (!value) throw std::runtime_error(std::to_string(line) + ": " + expression);
}
#define CHECK(expression) require(bool(expression), #expression, __LINE__)

struct Module {
    void *handle;
    void (*reset)(int, const char *);
    const PluginState *(*state)();
    explicit Module(const std::string &path) : handle(dlopen(path.c_str(), RTLD_NOW | RTLD_LOCAL)) {
        CHECK(handle != nullptr);
        reset = reinterpret_cast<decltype(reset)>(dlsym(handle, "fixture_reset"));
        state = reinterpret_cast<decltype(state)>(dlsym(handle, "fixture_state"));
        CHECK(reset != nullptr && state != nullptr);
    }
    ~Module() { dlclose(handle); }
};

struct Binding {
    const char *name;
    void *(*value)(const fnet::FlashNetworkIntfc &);
};
const Binding bindings[] = {
#include "bindings.inc"
};

void failure(const std::string &path) {
    const fnet_log_settings_t settings{nullptr, 0, FNET_LOG_LEVEL_OFF};
    fnet::FlashNetworkIntfc target(path.c_str(), nullptr, settings);
    CHECK(!target.isOk());
    ++cases;
}

void omissions(const std::string &directory) {
    const fnet_log_settings_t settings{"fixture-log-directory", 37, FNET_LOG_LEVEL_DEBUG};
    for (std::size_t missing = 0; missing < sizeof(bindings) / sizeof(bindings[0]); ++missing) {
        const std::string path = directory + "/missing-" + std::to_string(missing) + ".so";
        Module plugin(path);
        plugin.reset(FNET_OK, "3.0.0");
        {
            fnet::FlashNetworkIntfc target(path.c_str(), "settings.json", settings);
            CHECK(!target.isOk());
            // Only inspect pointers the original constructor actually assigned.
            for (std::size_t index = 0; index < missing; ++index)
                CHECK(bindings[index].value(target) == dlsym(plugin.handle, bindings[index].name));
            CHECK(bindings[missing].value(target) == nullptr);
            CHECK(plugin.state()->init_calls == 0 && plugin.state()->version_calls == 0);
        }
        CHECK(plugin.state()->uninit_calls == 0);
        ++cases;
    }
}

void initialized(const std::string &path, int result, const char *version, bool accepted, bool null_settings) {
    Module plugin(path);
    plugin.reset(result, version);
    const char *server = null_settings ? nullptr : "server-settings-with-owned-storage.json";
    const fnet_log_settings_t settings{null_settings ? nullptr : "logs-with-owned-storage", -7, FNET_LOG_LEVEL_WARN};
    {
        fnet::FlashNetworkIntfc target(path.c_str(), server, settings);
        CHECK(target.isOk() == accepted);
        CHECK(plugin.state()->init_calls == 1);
        CHECK(plugin.state()->version_calls == (result == FNET_OK ? 1 : 0));
        CHECK(plugin.state()->uninit_calls == 0);
        CHECK(plugin.state()->server == server && plugin.state()->settings == &settings);
        CHECK(plugin.state()->directory == settings.fileDir && plugin.state()->hours == -7);
        CHECK(plugin.state()->level == FNET_LOG_LEVEL_WARN);
        for (const auto &binding : bindings) CHECK(binding.value(target) == dlsym(plugin.handle, binding.name));
    }
    CHECK(plugin.state()->uninit_calls == (accepted ? 1 : 0));
    ++cases;
}
}

int main(int argc, char **argv) {
    try {
        CHECK(argc == 2);
        const std::string directory = argv[1];
        failure(directory + "/absent-library.so");
        failure(directory + "/invalid-library.so");
        omissions(directory);
        initialized(directory + "/complete.so", FNET_OK, "3.0.0", true, false);
        initialized(directory + "/complete.so", FNET_OK, "3.0.0", true, true);
        initialized(directory + "/network-\xC3\xA9.so", FNET_OK, "3.0.0", true, false);
        initialized(directory + "/complete.so", FNET_ERROR, "3.0.0", false, false);
        initialized(directory + "/complete.so", FNET_UNAUTHORIZED, "3.0.0", false, false);
        for (const char *version : {"", "3.0", "3.0.0-extra", "3.0.1", "4.0.0"})
            initialized(directory + "/complete.so", FNET_OK, version, false, false);
        std::printf("PASS network cases=%u assertions=%u symbols=%zu\n", cases, checks, sizeof(bindings)/sizeof(bindings[0]));
        return 0;
    } catch (const std::exception &error) {
        std::fprintf(stderr, "FAIL network: %s\n", error.what());
        return 1;
    }
}
