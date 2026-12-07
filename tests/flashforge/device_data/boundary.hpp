#pragma once
// Explicit uninstrumented collaborators at application/configuration/network
// boundaries. DeviceData and every FlashForge declaration remain original.
#include <map>
#include <string>
#include <vector>
#include <wx/defs.h>
#include "MultiComUtils.hpp"

namespace device_fixture {
struct LogSink { template<class T> LogSink& operator<<(const T&) { return *this; } };
LogSink& log_sink();
}
#define BOOST_LOG_TRIVIAL(level) ::device_fixture::log_sink()

namespace Slic3r {
class AppConfig {
public:
    using Row = std::map<std::string, std::string>;
    struct BindWrite { std::string id, name, location; unsigned short pid; bool modifyPlacement; };
    std::map<std::pair<std::string, std::string>, std::string> values;
    std::vector<Row> machines;
    std::vector<BindWrite> bindings;
    std::vector<std::pair<std::string, std::string>> erasures, machineErasures;
    unsigned writes = 0, saves = 0, reads = 0;
    std::string get(const std::string& section, const std::string& key) const;
    void set_str(const std::string& section, const std::string& key, const std::string& value);
    void erase(const std::string& section, const std::string& key);
    void save();
    void get_local_mahcines(std::vector<Row>& output);
    void save_bind_machine_to_config(const std::string& id, const std::string& name,
                                    const std::string& location, const unsigned short& pid,
                                    bool modifyPlacement = true);
    void erase_local_machine(const std::string& id, const std::string& name);
};
void flush_logs();
namespace GUI {
class DeviceObject;
class MainFrame {
public:
    void jump_to_monitor(const std::string& id);
    void jump_to_monitor_exit(const std::string& id);
};
struct ApplicationBoundary { AppConfig* app_config = nullptr; MainFrame* mainframe = nullptr; };
ApplicationBoundary& wxGetApp();
class ConnectPrinterDialog {
public:
    explicit ConnectPrinterDialog(bool accessCode);
    void SetFocus();
    void set_device_object(DeviceObject* device);
    int ShowModal();
};
}}

