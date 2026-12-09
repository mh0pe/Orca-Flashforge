// Integration fixture for the actual pinned OrcaSlicer slic3rutils_tests target.
// It is deliberately not a replacement implementation of the Orca API.
#include <catch2/catch_test_macros.hpp>
#include <catch2/catch_message.hpp>
#include <boost/filesystem.hpp>
#include <slic3r/Utils/IPrinterAgent.hpp>
#include <slic3r/Utils/NetworkAgentFactory.hpp>
#include <slic3r/plugin/PluginAuditManager.hpp>
#include <slic3r/plugin/PluginConfig.hpp>
#include <slic3r/plugin/PluginFsUtils.hpp>
#include <slic3r/plugin/PluginLoader.hpp>
#include <slic3r/plugin/PluginManager.hpp>
#include <slic3r/plugin/PythonInterpreter.hpp>
#include <slic3r/plugin/pluginTypes/pages/PagesPluginCapability.hpp>
#include <slic3r/plugin/pluginTypes/slicingPipeline/SlicingPipelinePluginCapability.hpp>
#include <pybind11/embed.h>
#include <boost/nowide/fstream.hpp>
#include "plugin_test_utils.hpp"

#include <chrono>
#include <atomic>
#include <condition_variable>
#include <cstdint>
#include <cstdlib>
#include <memory>
#include <mutex>
#include <deque>
#include <string>
#include <stdexcept>
#include <thread>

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

struct LoopbackPeer {
    PyObject* state = nullptr;
    unsigned port = 0;
    LoopbackPeer() {
        PythonGILState gil;
        py::dict globals;
        globals["__name__"] = "flashforge_host_fixture";
        py::exec(R"PY(
import http.server, json, threading
requests = []
detail = {"name":"Synthetic loopback", "status":"ready", "printProgress":0.5,
          "estimatedTime":121, "rightTemp":210, "rightTargetTemp":210,
          "leftTargetTemp":0, "platTemp":55, "platTargetTemp":60,
          "chamberTargetTemp":0, "remainingDiskSpace":2, "nozzleCnt":1,
          "nozzleTemps":[210], "nozzleTargetTemps":[210]}
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_POST(self):
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= 65536: self.send_error(400); return
        body = json.loads(self.rfile.read(size))
        requests.append((self.path, body))
        data = json.dumps({"code":0,"detail":detail}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Type", "application/json")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
server.daemon_threads = True
worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval":0.02}, daemon=True)
worker.start()
)PY", globals);
        port = globals["server"].attr("server_port").cast<unsigned>();
        state = globals.release().ptr();
    }
    ~LoopbackPeer() {
        if (!state) return;
        PythonGILState gil;
        try {
            auto globals = py::reinterpret_borrow<py::dict>(state);
            globals["server"].attr("shutdown")();
            globals["server"].attr("server_close")();
            globals["worker"].attr("join")(3);
        } catch (...) { PyErr_Clear(); }
        Py_DECREF(state);
    }
    bool saw_detail() const {
        PythonGILState gil;
        auto globals = py::reinterpret_borrow<py::dict>(state);
        auto requests = globals["requests"].cast<py::list>();
        return !requests.empty() && requests[0].cast<py::tuple>()[0].cast<std::string>() == "/detail";
    }
};

struct CallbackPump {
    std::shared_ptr<IPrinterAgent> agent;
    std::mutex mutex;
    std::deque<std::function<void()>> pending;
    nlohmann::json message;
    explicit CallbackPump(std::shared_ptr<IPrinterAgent> value) : agent(std::move(value)) {
        if (agent->set_queue_on_main_fn([this](std::function<void()> fn) {
            std::lock_guard<std::mutex> lock(mutex); pending.push_back(std::move(fn));
        }) != 0) throw std::runtime_error("Host queue callback rejected");
        if (agent->set_on_local_message_fn([this](std::string id, std::string payload) {
            if (id == "synthetic-device") message = nlohmann::json::parse(payload);
        }) != 0) throw std::runtime_error("Host message callback rejected");
    }
    ~CallbackPump() {
        try {
            agent->set_on_local_message_fn(nullptr);
            agent->set_queue_on_main_fn(nullptr);
            agent->disconnect_printer();
            PythonGILState gil;
            pending.clear();
        } catch (...) {}
    }
    bool receive() {
        const auto until = std::chrono::steady_clock::now() + std::chrono::seconds(5);
        while (std::chrono::steady_clock::now() < until) {
            std::deque<std::function<void()>> ready;
            { std::lock_guard<std::mutex> lock(mutex); ready.swap(pending); }
            { PythonGILState gil; for (auto& fn : ready) fn(); ready.clear(); }
            if (message.contains("print")) return true;
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
        }
        return false;
    }
};

// Exercise the actual Pages trampoline and asynchronous host message sender.
// The shared inbox also keeps a copied sender safe during teardown.
struct PagesInbox {
    struct State {
        std::mutex mutex;
        std::condition_variable ready;
        std::deque<std::string> messages;
    };
    std::shared_ptr<PagesPluginCapability> page;
    std::shared_ptr<State> state = std::make_shared<State>();
    std::string session;
    std::uint64_t next_id = 0;

    explicit PagesInbox(std::shared_ptr<PagesPluginCapability> value) : page(std::move(value)) {
        const std::string html = page->get_ui();
        const std::string marker = "const config=";
        const auto start = html.find(marker);
        if (start == std::string::npos) throw std::runtime_error("Pages bootstrap is missing");
        const auto begin = start + marker.size();
        const auto end = html.find(';', begin);
        if (end == std::string::npos) throw std::runtime_error("Pages bootstrap is incomplete");
        const auto bootstrap = nlohmann::json::parse(html.substr(begin, end - begin));
        session = bootstrap.at("session").get<std::string>();
        next_id = bootstrap.at("next_id").get<std::uint64_t>();
        page->set_message_sender([inbox = state](const std::string& message) {
            { std::lock_guard<std::mutex> lock(inbox->mutex); inbox->messages.push_back(message); }
            inbox->ready.notify_one();
        });
    }
    ~PagesInbox() { page->clear_message_sender(); }

    nlohmann::json request(const std::string& operation, const nlohmann::json& args = nlohmann::json::object()) {
        const auto id = next_id++;
        page->on_message(nlohmann::json{{"v", 1}, {"session", session}, {"id", id},
                                      {"op", operation}, {"args", args}}.dump());
        std::unique_lock<std::mutex> lock(state->mutex);
        if (!state->ready.wait_for(lock, std::chrono::seconds(10), [this] { return !state->messages.empty(); }))
            throw std::runtime_error("Pages host response timed out");
        const auto response = nlohmann::json::parse(state->messages.front());
        state->messages.pop_front();
        if (response.at("id") != id || response.at("session") != session || response.at("op") != operation)
            throw std::runtime_error("Pages host response correlation failed");
        return response;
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
    std::atomic<unsigned> permission_requests{0};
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
    CHECK(permission_requests.load() >= 1);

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

    REQUIRE(manager.get_config().store_capability_config(capabilities.front()->identity(),
        {{"schema_version", 1}, {"allow_plaintext", true}, {"poll_interval_seconds", 0.2}}));
    {
        LoopbackPeer peer;
        REQUIRE(PluginAuditManager::instance().request_network_permissions(descriptor.plugin_key,
            {"http://127.0.0.1:" + std::to_string(peer.port)}));
        CallbackPump callbacks(agent);
        PrinterConnectionParams connection;
        connection.dev_id = "synthetic-device";
        connection.host = "127.0.0.1";
        connection.port = std::to_string(peer.port);
        connection.password = "synthetic-pairing";
        connection.use_ssl = false;
        REQUIRE(agent->connect_printer(connection) == 0);
        REQUIRE(callbacks.receive());
        CHECK(callbacks.message["print"]["nozzle_temper"] == 210);
        CHECK(callbacks.message["print"]["mc_print_percent"] == 50);
        CHECK(peer.saw_detail());
        CHECK(agent->disconnect_printer() == 0);
    }

    const auto pages = manager.get_plugin_capabilities(descriptor.plugin_key, PluginCapabilityType::Pages);
    REQUIRE(pages.size() == 1);
    auto page = std::dynamic_pointer_cast<PagesPluginCapability>(pages.front());
    REQUIRE(page != nullptr);
    CHECK(page->name() == "Flashforge Devices");
    CHECK_FALSE(page->get_ui().empty());

    {
        PagesInbox inbox(page);
        const auto selected_before = agent->get_user_selected_machine();
        const auto initial = manager.get_config().get_config(page->identity());
        const auto initial_json = initial ? initial->config : nlohmann::json::object();
        const std::string source = R"({"local_machines":[{"dev_id":"legacy-fixture-1","dev_name":"Fixture machine","dev_placement":"Bench","dev_pid":"43","password":"discard-device-secret"}],"access_token":"discard-account-secret"})";
        const auto preview = inbox.request("saved.preview", {{"payload", source}});
        REQUIRE(preview.at("ok").get<bool>());
        CHECK(preview.at("result").at("added") == 1);
        const auto after_preview = manager.get_config().get_config(page->identity());
        CHECK((after_preview ? after_preview->config : nlohmann::json::object()) == initial_json);
        const auto saved = inbox.request("saved.apply", {{"preview_id", preview.at("result").at("preview_id")}});
        REQUIRE(saved.at("ok").get<bool>());
        CHECK(saved.at("result").at("saved").get<bool>());

        // Reload from the real host configuration file, not its in-memory store.
        PluginConfig reloaded;
        reloaded.load();
        const auto persisted = reloaded.get_config(page->identity());
        REQUIRE(persisted.has_value());
        const auto& devices = persisted->config.at("saved_device_metadata");
        REQUIRE(devices.size() == 1);
        const nlohmann::json expected_device{{"device_id", "legacy-fixture-1"}, {"name", "Fixture machine"},
                                             {"placement", "Bench"}, {"product_id", 43}};
        CHECK(devices.at(0) == expected_device);
        CHECK(persisted->config.dump().find("discard-device-secret") == std::string::npos);
        CHECK(persisted->config.dump().find("discard-account-secret") == std::string::npos);
        CHECK(agent->get_user_selected_machine() == selected_before);

        const auto reused = inbox.request("saved.apply", {{"preview_id", preview.at("result").at("preview_id")}});
        CHECK_FALSE(reused.at("ok").get<bool>());
        const auto repeated = inbox.request("saved.preview", {{"payload", source}});
        REQUIRE(repeated.at("ok").get<bool>());
        CHECK(repeated.at("result").at("added") == 0);
        CHECK(repeated.at("result").at("unchanged") == 1);
        const auto cancelled = inbox.request("cancel");
        REQUIRE(cancelled.at("ok").get<bool>());
        const auto late = inbox.request("saved.apply", {{"preview_id", repeated.at("result").at("preview_id")}});
        CHECK_FALSE(late.at("ok").get<bool>());
    }

    const auto metadata = manager.get_plugin_capabilities(descriptor.plugin_key, PluginCapabilityType::SlicingPipeline);
    REQUIRE(metadata.size() == 1);
    auto postprocess = std::dynamic_pointer_cast<SlicingPipelinePluginCapability>(metadata.front());
    REQUIRE(postprocess != nullptr);
    CHECK(postprocess->name() == "Flashforge G-code metadata");
    const auto export_path = scope.data.dir / "synthetic-export.gcode";
    const std::string original = "; HEADER_BLOCK_START\n; HEADER_BLOCK_END\n\n; EXECUTABLE_BLOCK_START\nG1 X1\n; EXECUTABLE_BLOCK_END\n; CONFIG_BLOCK_START\n; fixture = true\n; CONFIG_BLOCK_END\n; filament used [mm] = 1\n";
    { boost::nowide::ofstream stream(export_path.string(), std::ios::binary); stream << original; REQUIRE(stream.good()); }
    PluginPermissions files;
    files.fs_readwrite = {(scope.data.dir / "*").string()};
    REQUIRE(PluginAuditManager::instance().request_permissions(descriptor.plugin_key, files));
    DynamicPrintConfig config;
    config.set_key_value("printer_agent", new ConfigOptionString("io.github.mh0pe.flashforge"));
    SlicingPipelineContext context;
    context.step = SlicingPipelineStepPlugin::psGCodePostProcess;
    context.gcode_path = export_path.string();
    context.full_config = &config;
    const auto prepared = postprocess->execute(context);
    INFO(prepared.message);
    REQUIRE(prepared.status == PluginResult::Success);
    boost::nowide::ifstream changed(export_path.string(), std::ios::binary);
    const std::string exported((std::istreambuf_iterator<char>(changed)), std::istreambuf_iterator<char>());
    CHECK(exported.find("; filament used [mm] = 1") < exported.find("; EXECUTABLE_BLOCK_START"));
    CHECK(exported.find("G1 X1\n") != std::string::npos);
    CHECK(postprocess->execute(context).status == PluginResult::Success);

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
    page.reset();
    postprocess.reset();
    REQUIRE(manager.unload_plugin(descriptor.plugin_key));
    CHECK_FALSE(NetworkAgentFactory::is_printer_agent_registered("io.github.mh0pe.flashforge"));
}
