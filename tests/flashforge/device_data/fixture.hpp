#pragma once
#include "DeviceData.hpp"
#include "MultiComMgr.hpp"
#include "boundary.hpp"
#include <stdexcept>

namespace device_fixture {
using namespace Slic3r;
using namespace Slic3r::GUI;
struct LanCall { fnet_lan_dev_info info; std::string code; };
struct State {
    AppConfig config;
    MainFrame frame;
    ApplicationBoundary app;
    std::vector<fnet_lan_dev_info> scanned;
    unsigned scans = 0, flushes = 0, dialogs = 0, focusCalls = 0;
    ComErrno scanResult = COM_OK, unbindResult = COM_OK;
    com_id_t nextLanId = 100;
    std::vector<LanCall> connects;
    std::vector<com_id_t> removed;
    std::vector<std::pair<std::string, std::string>> unbound;
    std::map<com_id_t, com_dev_data_t> devices;
    std::vector<std::string> jumps, exits;
    int dialogResult = wxID_CANCEL;
    bool dialogAccessCode = false;
    DeviceObject* dialogDevice = nullptr;
    void reset();
};
extern State state;
extern unsigned cases, assertions;
void require(bool condition, const char* expression, int line);
#define CHECK(...) ::device_fixture::require(bool((__VA_ARGS__)), #__VA_ARGS__, __LINE__)
void finish(const char* name);
void pump();
fnet_lan_dev_info lan(const std::string& id, const std::string& name = "Printer", unsigned short mode = 0,
                      unsigned short bound = 0, unsigned short pid = 500);
void ready(com_id_t id);
void exited(com_id_t id, ComErrno result);
void updated(com_id_t id);
com_dev_data_t& lanData(com_id_t id, const fnet_lan_dev_info& info);
com_dev_data_t& wanData(com_id_t id, const std::string& serial, const std::string& name = "Cloud",
                        const std::string& status = "online");
struct Notices {
    struct List { std::string id; int connection; DeviceListUpdateEvent::UpdateType operation; wxObject* object; };
    struct Rename { std::string id, name; wxObject* object; };
    std::vector<List> list;
    std::vector<Rename> names;
    void bind(DeviceObjectOpr& opr);
    void clear();
};
}

