#include "fixture.hpp"
#include <algorithm>
#include <cstdio>
#include <wx/app.h>

namespace device_fixture {
State state;
unsigned cases = 0, assertions = 0;
LogSink& log_sink() { static LogSink sink; return sink; }
void State::reset() {
    *this = State{};
    app.app_config = &config;
    app.mainframe = &frame;
}
void require(bool condition, const char* expression, int line) {
    ++assertions;
    if (!condition) throw std::runtime_error(std::to_string(line) + ": " + expression);
}
void pump() { wxTheApp->ProcessPendingEvents(); }
void finish(const char* name) { pump(); ++cases; std::printf("CASE %s\n", name); }
fnet_lan_dev_info lan(const std::string& id, const std::string& name, unsigned short mode,
                      unsigned short bound, unsigned short pid) {
    fnet_lan_dev_info info{};
    CHECK(id.size() < sizeof(info.serialNumber)); CHECK(name.size() < sizeof(info.name));
    std::strcpy(info.serialNumber, id.c_str()); std::strcpy(info.name, name.c_str());
    std::strcpy(info.ip, "192.0.2.17"); info.port = 8899; info.pid = pid; info.vid = 42;
    info.connectMode = mode; info.bindStatus = bound; info.bindType = 1;
    return info;
}
static fnet_dev_detail_t detail() {
    fnet_dev_detail_t value{};
    value.pid = 500; value.location = const_cast<char*>("fixture-room");
    return value;
}
com_dev_data_t& lanData(com_id_t id, const fnet_lan_dev_info& info) {
    static fnet_dev_detail_t details = detail();
    auto& value = state.devices[id]; value = com_dev_data_t{};
    value.connectMode = COM_CONNECT_LAN; value.lanDevInfo = info; value.devDetail = &details;
    return value;
}
com_dev_data_t& wanData(com_id_t id, const std::string& serial, const std::string& name, const std::string& status) {
    static fnet_dev_detail_t details = detail();
    auto& value = state.devices[id]; value = com_dev_data_t{};
    value.connectMode = COM_CONNECT_WAN; value.devDetail = &details;
    value.wanDevInfo.serialNumber = serial; value.wanDevInfo.name = name; value.wanDevInfo.status = status;
    value.wanDevInfo.devId = "bind-" + serial; value.wanDevInfo.devTopic = "topic/" + serial;
    return value;
}
void ready(com_id_t id) { ComConnectionReadyEvent event(COM_CONNECTION_READY_EVENT, id, nullptr, nullptr); MultiComMgr::inst()->ProcessEvent(event); CHECK(event.GetSkipped()); }
void exited(com_id_t id, ComErrno result) { ComConnectionExitEvent event(COM_CONNECTION_EXIT_EVENT, id, result); MultiComMgr::inst()->ProcessEvent(event); CHECK(event.GetSkipped()); }
void updated(com_id_t id) { ComWanDevInfoUpdateEvent event(COM_WAN_DEV_INFO_UPDATE_EVENT, id); MultiComMgr::inst()->ProcessEvent(event); CHECK(event.GetSkipped()); }
void Notices::bind(DeviceObjectOpr& opr) {
    opr.Bind(EVT_DEVICE_LIST_UPDATED, [this](DeviceListUpdateEvent& event) {
        list.push_back({event.GetDeviceId(), event.GetConnectionId(), event.GetOperator(), event.GetEventObject()});
    });
    opr.Bind(EVT_LOCAL_DEVICE_NAME_CHANGED, [this](LocalDeviceNameChangeEvent& event) {
        names.push_back({event.dev_id, event.dev_name, event.GetEventObject()});
    });
}
void Notices::clear() { pump(); list.clear(); names.clear(); }
}

namespace Slic3r {
std::string AppConfig::get(const std::string& section, const std::string& key) const {
    auto found = values.find({section, key}); return found == values.end() ? std::string() : found->second;
}
void AppConfig::set_str(const std::string& section, const std::string& key, const std::string& value) {
    ++writes; values[{section, key}] = value;
}
void AppConfig::erase(const std::string& section, const std::string& key) {
    erasures.emplace_back(section, key); values.erase({section, key});
}
void AppConfig::save() { ++saves; }
void AppConfig::get_local_mahcines(std::vector<Row>& output) { ++reads; output = machines; }
void AppConfig::save_bind_machine_to_config(const std::string& id, const std::string& name,
        const std::string& location, const unsigned short& pid, bool modifyPlacement) {
    bindings.push_back({id, name, location, pid, modifyPlacement});
}
void AppConfig::erase_local_machine(const std::string& id, const std::string& name) { machineErasures.emplace_back(id, name); }
void flush_logs() { ++device_fixture::state.flushes; }
namespace GUI {
ApplicationBoundary& wxGetApp() { return device_fixture::state.app; }
void MainFrame::jump_to_monitor(const std::string& id) { device_fixture::state.jumps.push_back(id); }
void MainFrame::jump_to_monitor_exit(const std::string& id) { device_fixture::state.exits.push_back(id); }
ConnectPrinterDialog::ConnectPrinterDialog(bool accessCode) {
    ++device_fixture::state.dialogs; device_fixture::state.dialogAccessCode = accessCode;
}
void ConnectPrinterDialog::SetFocus() { ++device_fixture::state.focusCalls; }
void ConnectPrinterDialog::set_device_object(DeviceObject* value) { device_fixture::state.dialogDevice = value; }
int ConnectPrinterDialog::ShowModal() { return device_fixture::state.dialogResult; }
MultiComMgr::MultiComMgr()
    : m_idNum(0), m_login(false), m_httpOnline(false), m_connOnline(false), m_connFirstConnected(false),
      m_blockCommandFailedUpdate(false), m_threadExitEvent(false) {}
com_id_t MultiComMgr::addLanDev(const fnet_lan_dev_info_t& info, const std::string& code) {
    device_fixture::state.connects.push_back({info, code}); return device_fixture::state.nextLanId;
}
void MultiComMgr::removeLanDev(com_id_t id) { device_fixture::state.removed.push_back(id); }
ComErrno MultiComMgr::unbindWanDev(const std::string& serial, const std::string& id) {
    device_fixture::state.unbound.emplace_back(serial, id); return device_fixture::state.unbindResult;
}
const com_dev_data_t& MultiComMgr::devData(com_id_t id, bool* valid) {
    auto it = device_fixture::state.devices.find(id);
    if (valid) *valid = it != device_fixture::state.devices.end();
    if (it == device_fixture::state.devices.end()) throw std::runtime_error("unexpected fixture device lookup");
    return it->second;
}
ComErrno MultiComUtils::getLanDevList(std::vector<fnet_lan_dev_info>& output) {
    ++device_fixture::state.scans; output = device_fixture::state.scanned; return device_fixture::state.scanResult;
}
}}
