// Integration fixture for the actual pinned OrcaSlicer slic3rutils_tests target.
// It is deliberately not a replacement implementation of the Orca API.
#include <catch2/catch_test_macros.hpp>
#include <catch2/catch_message.hpp>
#include <boost/filesystem.hpp>
#include <slic3r/Utils/IPrinterAgent.hpp>
#include <slic3r/Utils/NetworkAgentFactory.hpp>
#include <slic3r/plugin/PluginAuditManager.hpp>
#include <slic3r/plugin/PluginLoader.hpp>
#include <slic3r/plugin/PluginManager.hpp>
#include <slic3r/plugin/PythonInterpreter.hpp>
#include <pybind11/embed.h>
#include "plugin_test_utils.hpp"

#include <chrono>
#include <cstdlib>
#include <memory>
#include <string>

namespace py = pybind11;
using namespace Slic3r;

namespace {
struct FlashforgeHostScope {
    ScopedDataDir data{"flashforge-real-loader"};
    bool initialized{PluginManager::instance().initialize()};
    ~FlashforgeHostScope()
    {
        PluginManager::instance().shutdown();
        PluginAuditManager::set_permission_message_prompt_for_testing(nullptr);
    }
};
}

TEST_CASE("Flashforge wheel loads through the actual Orca printer-agent host", "[FlashforgeOrcaHost][Python]")
{
    const char* wheel_env = std::getenv("FLASHFORGE_ORCA_WHEEL");
    REQUIRE(wheel_env != nullptr);
    REQUIRE(boost::filesystem::is_regular_file(wheel_env));

    FlashforgeHostScope scope;
    INFO(PythonInterpreter::instance().last_error());
    // Missing bundled Python is a failure for this qualification, not a skip.
    REQUIRE(scope.initialized);
    unsigned permission_requests = 0;
    PluginAuditManager::set_permission_message_prompt_for_testing(
        [&permission_requests](const std::string&) { ++permission_requests; return true; });

    PluginDescriptor descriptor;
    std::string error;
    REQUIRE(plugin_loader::install_plugin(wheel_env, "", descriptor, error));
    INFO(error);
    // A self-contained platform wheel must not ask uv to resolve a registry.
    CHECK(descriptor.dependencies.empty());
    CHECK(descriptor.entry_package == "flashforge_orca");

    auto& manager = PluginManager::instance();
    manager.subscribe_on_unload_callback(NetworkAgentFactory::deregister_python_plugin);
    manager.discover_plugins(false, true);
    manager.load_plugin(descriptor.plugin_key, false);
    REQUIRE(manager.wait_for_plugin_load(descriptor.plugin_key, std::chrono::seconds(30), error));
    INFO(error);
    CHECK(permission_requests >= 1);

    const auto capabilities = manager.get_plugin_capabilities(descriptor.plugin_key, PluginCapabilityType::PrinterConnection);
    REQUIRE(capabilities.size() == 1);
    NetworkAgentFactory::register_python_printer_agent(descriptor.plugin_key, capabilities.front()->name());
    CHECK(NetworkAgentFactory::is_printer_agent_registered("io.github.mh0pe.flashforge"));
    auto agent = std::dynamic_pointer_cast<IPrinterAgent>(capabilities.front());
    REQUIRE(agent != nullptr);
    CHECK(agent->get_agent_info().id == "io.github.mh0pe.flashforge");
    CHECK(agent->set_user_selected_machine("synthetic-device") == 0);
    CHECK(agent->get_user_selected_machine() == "synthetic-device");
    CHECK(agent->set_on_local_message_fn(nullptr) == 0);
    CHECK(agent->set_on_local_connect_fn(nullptr) == 0);
    CHECK(agent->set_queue_on_main_fn(nullptr) == 0);
    CHECK(agent->send_message("synthetic-device", "{}", 0, 0) == ORCA_NETWORK_ERR_CMD_NOT_SUPPORTED);
    CHECK(agent->command_auto_leveling("synthetic-device", 1, true) == ORCA_NETWORK_ERR_CMD_NOT_SUPPORTED);
    CHECK(agent->disconnect_printer() == 0);

    {
        PythonGILState gil;
        REQUIRE(static_cast<bool>(gil));
        auto native = py::module_::import("flashforge_sdk_native");
        CHECK(native.attr("API_VERSION").cast<int>() == 1);
        auto client = native.attr("Client")(py::arg("offline") = true);
        auto response = py::module_::import("json").attr("loads")(
            client.attr("dispatch")(R"({"api_version":1,"operation":"sdk.info","args":{}})"));
        CHECK(response["ok"].cast<bool>());
        CHECK_FALSE(response["result"]["network_enabled"].cast<bool>());
        client.attr("close")();
    }

    agent.reset();
    REQUIRE(manager.unload_plugin(descriptor.plugin_key));
    CHECK_FALSE(NetworkAgentFactory::is_printer_agent_registered("io.github.mh0pe.flashforge"));
}
