#include "fixture.hpp"
#include <cstdio>
#include <memory>
#include <wx/app.h>

using namespace device_fixture;
using Machines = std::map<std::string, DeviceObject*>;
using Op = DeviceListUpdateEvent::UpdateType;

static Machines scans(DeviceObjectOpr& opr) {
    Machines result{{"sentinel", nullptr}}; opr.get_scan_machine(result);
    CHECK(!result.count("sentinel")); return result;
}
static Machines locals(DeviceObjectOpr& opr) {
    Machines result{{"sentinel", nullptr}}; opr.get_local_machine(result);
    CHECK(!result.count("sentinel")); return result;
}
static Machines users(DeviceObjectOpr& opr) {
    Machines result{{"sentinel", nullptr}}; opr.get_user_machine(result);
    CHECK(!result.count("sentinel")); return result;
}
static Machines mine(DeviceObjectOpr& opr) {
    Machines result{{"sentinel", nullptr}}; opr.get_my_machine_list(result);
    CHECK(!result.count("sentinel")); return result;
}
static void notice(const Notices& notices, const std::string& id, int connection, Op operation) {
    CHECK(notices.list.size() == 1);
    CHECK(notices.list[0].id == id);
    CHECK(notices.list[0].connection == connection);
    CHECK(notices.list[0].operation == operation);
    // Original Clone reconstructs the event without wx base metadata.
    CHECK(notices.list[0].object == nullptr);
}
static void persisted(const std::string& id, const std::string& code) {
    state.config.values[{"user_access_code", id}] = code;
}

static void object_defaults_and_status() {
    state.reset();
    DeviceObject obj("serial-plain", "Plain");
    CHECK(obj.get_dev_id() == "serial-plain" && obj.get_dev_name() == "Plain");
    CHECK(obj.get_lan_dev_info() == nullptr && obj.device_type() == DT_LOCAL);
    CHECK(!obj.is_online() && !obj.is_connecting() && obj.is_connected_ready());
    CHECK(obj.get_active_state() == NotActive && obj.is_avaliable());
    CHECK(obj.get_dev_ip().empty() && obj.get_dev_port() == 0 && obj.get_dev_pid() == 0);
    CHECK(obj.get_dev_bind_type() == 1 && obj.connectMode() == 0);
    CHECK(obj.get_wan_dev_id().empty() && obj.get_wan_dev_topic().empty());
    CHECK(obj.connection_type().empty() && obj.is_lan_mode_printer() && obj.is_lan_mode_in_scan_print());
    obj.init_lan_obj(); obj.init_wan_obj();
    CHECK(obj.get_dev_id() == "serial-plain" && obj.get_dev_name() == "Plain");
    CHECK(!obj.is_in_printing());
    for (const auto& status : {"PAUSE", "RUNNING", "SLICING", "PREPARE"}) {
        CHECK(DeviceObject::is_in_printing_status(status));
        obj.set_print_state(status); CHECK(obj.is_in_printing());
    }
    for (const auto& status : {"", "FINISH", "INIT", "FAILED", "prepare", "RUNNING "}) {
        CHECK(!DeviceObject::is_in_printing_status(status));
        obj.set_print_state(status); CHECK(!obj.is_in_printing());
    }
    obj.set_active_state(Active); obj.set_online_state(true);
    CHECK(obj.is_online() && obj.get_active_state() == Active);
    obj.set_active_state(UpdateToDate); obj.set_online_state(false);
    CHECK(!obj.is_online() && obj.get_active_state() == NotActive);
    obj.set_connection_type(CONNECTTYPE_LAN); CHECK(obj.is_lan_mode_printer());
    obj.set_connection_type(CONNECTTYPE_CLOUD); CHECK(!obj.is_lan_mode_printer());
    obj.set_connection_type("other"); CHECK(!obj.is_lan_mode_printer() && obj.connection_type() == "other");
    obj.set_connecting(true); CHECK(obj.is_connecting()); obj.set_connecting(false); CHECK(!obj.is_connecting());
    obj.set_connected_ready(false); CHECK(!obj.is_connected_ready());
    obj.set_connected_ready(true); CHECK(obj.is_connected_ready());
    obj.set_device_type(DT_BOTH); CHECK(obj.device_type() == DT_BOTH);
    obj.set_dev_name("Renamed"); CHECK(obj.get_dev_name() == "Renamed");
    obj.reset_update_time(); // No public timestamp observer: execution only for this method.
    std::unique_ptr<BindInfo> info(obj.get_bind_info());
    CHECK(info->dev_id == "serial-plain" && info->dev_name == "Renamed");
    CHECK(info->bind_id.empty() && info->dev_topic.empty() && info->dev_ip.empty());
    CHECK(info->dev_port == 0 && info->dev_pid == 0 && info->dev_bind_type == 1);
    CHECK(info->img == "printer_thumbnail" && obj.get_printer_thumbnail_img_str() == info->img);
    finish("object_defaults_status_and_bind_snapshot");
}

static void object_lan_wan_copy() {
    state.reset();
    auto first = lan("lan-one", "LAN one", 1, 1, 600);
    DeviceObject obj(first);
    CHECK(obj.get_lan_dev_info() != &first);
    CHECK(obj.get_dev_id() == "lan-one" && obj.get_dev_name() == "LAN one");
    CHECK(!obj.is_online() && obj.device_type() == DT_LOCAL);
    CHECK(!obj.is_lan_mode_in_scan_print() && obj.connectMode() == 1);
    CHECK(obj.get_dev_ip() == "192.0.2.17" && obj.get_dev_port() == 8899);
    auto* allocated = obj.get_lan_dev_info();
    auto next = lan("lan-two", "LAN two", 0, 0, 700);
    next.port = 8001; next.vid = 77; next.bindType = 3; std::strcpy(next.ip, "192.0.2.18");
    obj.set_lan_dev_info(next);
    CHECK(obj.get_lan_dev_info() == allocated);
    CHECK(obj.get_dev_id() == "lan-one" && obj.get_dev_name() == "LAN one");
    CHECK(allocated->bindStatus == 0 && allocated->connectMode == 0 && allocated->vid == 77);
    CHECK(allocated->pid == 700 && allocated->port == 8001 && allocated->bindType == 3);
    CHECK(std::string(allocated->ip) == "192.0.2.18");
    CHECK(std::string(allocated->serialNumber) == "lan-two" && std::string(allocated->name) == "LAN two");
    obj.init_lan_obj();
    CHECK(obj.get_dev_id() == "lan-two" && obj.get_dev_name() == "LAN two");
    CHECK(obj.is_lan_mode_in_scan_print() && obj.connectMode() == 0 && obj.is_avaliable());
    device_wan_info cloud{"WAN one", "binding-one", "topic/one", 901, "wan-one"};
    obj.set_wan_dev_info(cloud);
    CHECK(obj.get_dev_pid() == 700); // LAN product id has priority when both records exist.
    CHECK(obj.get_wan_dev_id() == "binding-one" && obj.get_wan_dev_topic() == "topic/one");
    obj.init_wan_obj(); CHECK(obj.get_dev_id() == "wan-one" && obj.device_type() == DT_USER);
    cloud = {"WAN two", "binding-two", "topic/two", 902, "wan-two"};
    obj.set_wan_dev_info(cloud);
    CHECK(obj.get_dev_name() == "WAN one" && obj.get_dev_id() == "wan-one");
    obj.init_wan_obj();
    CHECK(obj.get_dev_name() == "WAN two" && obj.get_dev_id() == "wan-two");
    CHECK(obj.get_wan_dev_id() == "binding-two" && obj.get_wan_dev_topic() == "topic/two");
    std::unique_ptr<BindInfo> bind(obj.get_bind_info());
    CHECK(bind->dev_id == "wan-two" && bind->bind_id == "binding-two" && bind->dev_topic == "topic/two");
    CHECK(bind->dev_name == "WAN two" && bind->dev_pid == 700 && bind->dev_port == 8001);
    CHECK(bind->dev_ip == "192.0.2.18" && bind->dev_bind_type == 3 && bind->img == "printer_thumbnail");
    DeviceObject wan(cloud);
    cloud.name = "Changed input"; cloud.bind_dev_id = "Changed binding";
    CHECK(wan.get_dev_name() == "WAN two" && wan.get_wan_dev_id() == "binding-two");
    CHECK(wan.is_online() && wan.device_type() == DT_USER && wan.get_dev_pid() == 902);
    CHECK(wan.get_lan_dev_info() == nullptr && wan.is_lan_mode_in_scan_print());
    wan.set_lan_dev_info(first); CHECK(wan.get_lan_dev_info() != &first);
    wan.init_lan_obj(); CHECK(wan.device_type() == DT_LOCAL && wan.get_dev_pid() == 600);
    first.pid = 999; CHECK(wan.get_dev_pid() == 600);
    finish("object_deep_copies_refresh_and_lan_field_priority");
}

static void object_access_codes() {
    state.reset(); DeviceObject obj("access", "Access");
    CHECK(obj.get_user_access_code(true).empty() && !obj.has_access_right());
    obj.set_user_access_code("temporary", false);
    CHECK(obj.get_user_access_code(true) == "temporary" && obj.get_user_access_code().empty());
    CHECK(!obj.has_access_right() && state.config.writes == 0);
    obj.set_user_access_code("saved");
    CHECK(obj.get_user_access_code() == "saved" && obj.has_access_right());
    CHECK(state.config.writes == 1 && state.config.saves == 0);
    obj.set_user_access_code("");
    CHECK(obj.get_user_access_code(true) == " " && obj.get_user_access_code() == "saved");
    CHECK(state.config.writes == 1);
    obj.erase_user_access_code();
    CHECK(obj.get_user_access_code(true).empty() && !obj.has_access_right());
    CHECK(state.config.saves == 1 && state.config.erasures == std::vector<std::pair<std::string,std::string>>{{"user_access_code","access"}});
    persisted("access", "stored"); state.app.app_config = nullptr;
    obj.set_user_access_code("no-config");
    CHECK(obj.get_user_access_code(true) == "no-config" && obj.get_user_access_code().empty() && !obj.has_access_right());
    obj.erase_user_access_code(); CHECK(obj.get_user_access_code(true).empty());
    CHECK(state.config.saves == 1 && state.config.writes == 1);
    state.app.app_config = &state.config; CHECK(obj.get_user_access_code() == "stored");
    finish("access_code_cache_persistence_empty_sentinel_and_missing_config");
}

static void original_event_clones() {
    state.reset(); wxEvtHandler owner;
    DeviceListUpdateEvent original(EVT_DEVICE_LIST_UPDATED);
    CHECK(original.GetDeviceId().empty() && original.GetConnectionId() == -1 && original.GetOperator() == Op::UpdateType_Null);
    original.SetDeviceId("event-id"); original.SetConnectionId(77); original.SetOperator(Op::UpdateType_Update);
    original.SetEventObject(&owner); original.SetId(99); original.SetInt(8); original.SetString("base");
    std::unique_ptr<DeviceListUpdateEvent> clone(original.Clone());
    CHECK(clone.get() != &original && clone->GetEventType() == EVT_DEVICE_LIST_UPDATED);
    CHECK(clone->GetDeviceId() == "event-id" && clone->GetConnectionId() == 77 && clone->GetOperator() == Op::UpdateType_Update);
    CHECK(clone->GetEventObject() == nullptr && clone->GetId() == 0 && clone->GetInt() == 0 && clone->GetString().empty());
    original.SetDeviceId("later"); CHECK(clone->GetDeviceId() == "event-id");
    LocalDeviceNameChangeEvent rename(EVT_LOCAL_DEVICE_NAME_CHANGED,"serial","Name");
    rename.SetEventObject(&owner); rename.SetId(100);
    std::unique_ptr<LocalDeviceNameChangeEvent> renamed(rename.Clone());
    CHECK(renamed->GetEventType() == EVT_LOCAL_DEVICE_NAME_CHANGED && renamed->dev_id == "serial" && renamed->dev_name == "Name");
    CHECK(renamed->GetEventObject() == nullptr && renamed->GetId() == 0);
    rename.dev_name = "Later"; CHECK(renamed->dev_name == "Name");
    finish("original_event_clone_fields_and_dropped_base_metadata");
}

static void local_config_loading() {
    state.reset(); state.config.machines = {{{"bad", "ignored"}}, {{"dev_id", "saved"}, {"dev_name", "First"}},
        {{"dev_id", "saved"}, {"dev_name", "Duplicate"}}, {{"dev_id", "nameless"}}};
    persisted("saved", "1234");
    Notices events; DeviceObjectOpr opr; events.bind(opr);
    CHECK(state.config.reads == 1 && !opr.my_machine_empty());
    auto local = locals(opr); CHECK(local.size() == 2);
    CHECK(local.at("saved")->get_dev_name() == "First" && local.at("saved")->get_user_access_code(true) == "1234");
    CHECK(local.at("nameless")->get_dev_name().empty() && local.at("nameless")->get_user_access_code(true).empty());
    CHECK(users(opr).empty() && scans(opr).empty() && mine(opr) == local);
    CHECK(opr.get_selected_machine() == nullptr);
    CHECK(opr.set_selected_machine("missing") && opr.get_selected_machine() == nullptr);
    CHECK(opr.set_selected_machine("saved", true) && opr.get_selected_machine() == local.at("saved"));
    CHECK(state.connects.empty() && state.flushes == 4);
    CHECK(opr.set_selected_machine("nameless", true) && opr.get_selected_machine() == nullptr);
    persisted("nameless", "late"); CHECK(opr.get_selected_machine() == local.at("nameless"));
    state.config.machines = {{{"dev_id", "new"}, {"dev_name", "New"}}, {{"dev_id", "saved"}, {"dev_name", "Reloaded"}}};
    opr.read_local_machine_from_config();
    CHECK(locals(opr).size() == 3 && locals(opr).at("saved") == local.at("saved"));
    CHECK(local.at("saved")->get_dev_name() == "First");
    state.app.app_config = nullptr; opr.read_local_machine_from_config();
    CHECK(state.config.reads == 2 && locals(opr).size() == 3 && opr.get_selected_machine() == nullptr);
    opr.unbind_lan_machine(nullptr); CHECK(state.removed.empty());
    id_connect_mode mode{999,COM_CONNECT_WAN}; CHECK(opr.find_dev_from_id(mode,999).empty() && mode.id == 999 && mode.mode == COM_CONNECT_WAN);
    finish("local_config_dedup_missing_fields_reload_and_selection");
}

static void scans_and_selection() {
    state.reset(); Notices events; DeviceObjectOpr opr; events.bind(opr);
    CHECK(opr.my_machine_empty() && scans(opr).empty());
    state.scanned = {lan("a", "A"),lan("b", "B",1,0),lan("hidden", "Hidden",1,1),lan("c", "C",0,1)};
    opr.update_scan_machine(); auto list=scans(opr);
    CHECK(list.size() == 3 && list.count("a") && list.count("b") && list.count("c") && !list.count("hidden"));
    CHECK(opr.my_machine_empty() && mine(opr).empty());
    auto* a=list.at("a"); auto* b=list.at("b");
    CHECK(a->connection_type() == CONNECTTYPE_LAN && !a->is_connecting());
    CHECK(opr.set_selected_machine("a") && state.connects.empty() && opr.get_selected_machine() == nullptr);
    a->set_user_access_code("trial",false);
    CHECK(opr.set_selected_machine("a") && opr.get_selected_machine() == a && a->is_connecting());
    CHECK(state.connects.size() == 1 && state.connects.back().code == "trial" && std::string(state.connects.back().info.serialNumber) == "a");
    id_connect_mode mode{}; CHECK(opr.find_dev_from_id(mode,100) == "a" && mode.mode == COM_CONNECT_LAN);
    CHECK(opr.set_selected_machine("missing") && opr.get_selected_machine() == a && state.connects.size() == 1);
    b->set_user_access_code("",false); state.nextLanId=110;
    CHECK(opr.set_selected_machine("b") && opr.get_selected_machine() == b);
    CHECK(state.connects.back().code == " " && state.config.writes == 0);
    CHECK(opr.set_selected_machine("a",true) && opr.get_selected_machine() == b && state.connects.size() == 2);
    state.nextLanId=ComInvalidId;
    CHECK(opr.set_selected_machine("a") && opr.get_selected_machine() == a && a->is_connecting());
    CHECK(opr.find_dev_from_id(mode,100) == "a");
    state.nextLanId=101; CHECK(opr.set_selected_machine("a"));
    CHECK(opr.find_dev_from_id(mode,100).empty() && opr.find_dev_from_id(mode,101) == "a" && mode.mode == COM_CONNECT_LAN);
    state.scanned = {lan("a","A refreshed"),lan("c","C")}; opr.update_scan_machine();
    CHECK(scans(opr).at("a") == a && a->get_dev_name() == "A refreshed" && !a->is_connecting());
    CHECK(!scans(opr).count("b"));
    state.scanned = {lan("c","C")}; opr.update_scan_machine();
    CHECK(opr.get_selected_machine() == nullptr && !scans(opr).count("a"));
    state.scanned = {lan("a","A returns"),lan("a","Last duplicate"),lan("b","B returns",1,0)};
    opr.update_scan_machine();
    CHECK(scans(opr).at("a") == a && scans(opr).at("b") == b);
    CHECK(a->get_dev_name() == "Last duplicate" && a->get_user_access_code(true) == "trial");
    CHECK(opr.get_selected_machine() == a);
    state.scanned = {lan("a","Bound WAN",1,1)}; opr.update_scan_machine(); CHECK(scans(opr).empty());
    state.scanResult = COM_ERROR; state.scanned={lan("a","Result retained")}; opr.update_scan_machine();
    CHECK(scans(opr).at("a") == a && a->get_dev_name() == "Result retained"); // Scan error does not discard supplied data.
    opr.clear_scan_machine(); CHECK(scans(opr).empty() && opr.get_selected_machine() == nullptr);
    opr.clear_scan_machine(); CHECK(events.list.empty() && events.names.empty());
    finish("scan_filter_reuse_duplicates_failed_scan_and_connection_selection");
}

static void scan_renames_and_access_propagation() {
    state.reset(); state.config.machines={{{"dev_id","local"},{"dev_name","Old"}},{{"dev_id","empty"},{"dev_name","Empty"}}};
    persisted("local","persist-local"); persisted("cloud","persist-cloud");
    Notices events; DeviceObjectOpr opr; events.bind(opr);
    wanData(250,"cloud"); ready(250); events.clear();
    state.scanned={lan("local","New",1,0,777),lan("empty","Empty"),lan("cloud","Scanned cloud"),lan("new","New scan")};
    opr.update_scan_machine(); pump();
    auto local=locals(opr); auto list=scans(opr);
    CHECK(list.at("local")->connectMode() == 0 && local.at("local")->connectMode() == 0);
    CHECK(list.at("local")->get_user_access_code(true) == "persist-local");
    CHECK(list.at("empty")->get_user_access_code(true) == " " && list.at("cloud")->get_user_access_code(true) == "persist-cloud");
    CHECK(list.at("new")->get_user_access_code(true).empty());
    CHECK(opr.set_selected_machine("empty") && opr.get_selected_machine() == nullptr); // A local entry without persisted access masks its eligible scan entry.
    CHECK(local.at("local")->get_dev_name() == "New" && state.config.bindings.size() == 1);
    auto binding=state.config.bindings.back();
    CHECK(binding.id == "local" && binding.name == "New" && binding.location.empty() && binding.pid == 777 && binding.modifyPlacement);
    CHECK(events.names.size() == 1 && events.names[0].id == "local" && events.names[0].name == "New" && events.names[0].object == nullptr);
    events.clear(); opr.update_scan_machine(); pump(); CHECK(events.names.empty() && state.config.bindings.size() == 1);
    state.scanned={lan("local","Cloud rename",1,1,778),lan("unknown-bound","Hidden",1,1)};
    opr.update_scan_machine(); pump();
    CHECK(scans(opr).empty() && local.at("local")->get_dev_name() == "Cloud rename");
    CHECK(std::string(local.at("local")->get_lan_dev_info()->name) == "New");
    CHECK(state.config.bindings.size() == 2 && !state.config.bindings.back().modifyPlacement && state.config.bindings.back().pid == 778);
    CHECK(events.names.size() == 1 && events.names[0].name == "Cloud rename");
    events.clear(); opr.update_scan_machine(); pump(); CHECK(events.names.empty());
    state.app.app_config=nullptr; state.scanned={lan("local","No config bound",1,1)};
    opr.update_scan_machine(); pump(); CHECK(events.names.size() == 1 && state.config.bindings.size() == 2);
    events.clear(); state.scanned={lan("local","No config LAN")}; opr.update_scan_machine(); pump();
    CHECK(scans(opr).at("local") == list.at("local") && scans(opr).at("local")->get_user_access_code(true) == " ");
    CHECK(events.names.size() == 1 && events.names[0].name == "No config LAN" && state.config.bindings.size() == 2);
    finish("scan_access_propagation_and_both_rename_persistence_modes");
}

static void wan_lifecycle() {
    state.reset(); Notices events; DeviceObjectOpr opr; events.bind(opr);
    auto& data=wanData(300,"wan","Cloud"); ready(300); pump();
    auto* obj=users(opr).at("wan");
    CHECK(!opr.my_machine_empty() && obj->connection_type() == CONNECTTYPE_CLOUD && obj->is_online());
    CHECK(obj->get_wan_dev_id() == "bind-wan" && obj->get_wan_dev_topic() == "topic/wan" && obj->get_dev_pid() == 500);
    CHECK(obj->device_type() == DT_USER && !obj->is_connecting() && obj->is_connected_ready());
    notice(events,"wan",300,Op::UpdateType_Add);
    CHECK(opr.set_selected_machine("wan") && opr.get_selected_machine() == nullptr && state.connects.empty());
    id_connect_mode mode{}; CHECK(opr.find_dev_from_id(mode,300) == "wan" && mode.mode == COM_CONNECT_WAN);
    events.clear(); data.wanDevInfo.name="Duplicate ignored"; data.wanDevInfo.status="offline"; ready(300); pump();
    CHECK(events.list.empty() && users(opr).at("wan") == obj && obj->get_dev_name() == "Cloud" && obj->is_online());
    data.wanDevInfo.name="Cloud"; data.wanDevInfo.status="online"; updated(300); pump(); CHECK(events.list.empty());
    data.wanDevInfo.name="Renamed"; updated(300); pump();
    CHECK(obj->get_dev_name() == "Renamed"); notice(events,"wan",300,Op::UpdateType_Add);
    events.clear(); obj->set_active_state(Active); data.wanDevInfo.status="offline"; updated(300); pump();
    CHECK(!obj->is_online() && obj->get_active_state() == NotActive); notice(events,"wan",300,Op::UpdateType_Update);
    events.clear(); updated(300); pump(); CHECK(events.list.empty());
    data.wanDevInfo.status="OFFLINE"; updated(300); pump(); CHECK(obj->is_online()); notice(events,"wan",300,Op::UpdateType_Add);
    events.clear(); lanData(399,lan("ignored")); updated(399); wanData(398,"unknown"); updated(398); pump(); CHECK(events.list.empty());
    state.unbindResult=COM_ERROR; CHECK(opr.unbind_wan_machine("wan","exact-bind","ignored-topic") == COM_ERROR);
    CHECK(state.unbound.back() == std::pair<std::string,std::string>("wan","exact-bind"));
    CHECK(users(opr).at("wan") == obj && events.list.empty());
    state.unbindResult=COM_OK; CHECK(opr.unbind_wan_machine("wan","exact-bind","unused") == COM_OK); pump();
    CHECK(users(opr).empty() && opr.my_machine_empty() && opr.find_dev_from_id(mode,300).empty()); notice(events,"wan",-1,Op::UpdateType_Remove);
    events.clear(); wanData(301,"wan","Reused","offline"); ready(301); pump();
    CHECK(users(opr).at("wan") == obj && obj->get_dev_name() == "Reused" && !obj->is_online()); notice(events,"wan",301,Op::UpdateType_Add);
    events.clear(); exited(301,COM_ERROR); pump(); CHECK(users(opr).empty()); notice(events,"wan",-1,Op::UpdateType_Remove);
    events.clear(); exited(301,COM_ERROR); exited(999,COM_ERROR); pump(); CHECK(events.list.empty());
    CHECK(opr.unbind_wan_machine("missing","none","none") == COM_OK); pump(); notice(events,"missing",-1,Op::UpdateType_Remove);
    opr.clear_user_machine(); CHECK(users(opr).empty());
    finish("wan_ready_duplicate_update_unbind_reuse_and_exit");
}

static void lan_ready_without_selection() {
    state.reset(); state.config.machines={{{"dev_id","local-only"},{"dev_name","Local only"}}};
    Notices events; DeviceObjectOpr opr; events.bind(opr);
    lanData(200,lan("absent")); ready(200); lanData(201,lan("")); ready(201);
    lanData(202,lan("local-only")); ready(202); pump();
    CHECK(events.list.empty() && locals(opr).size() == 1 && !locals(opr).at("local-only")->is_online());
    state.scanned={lan("new-lan","Scanned",0,0,620)}; opr.update_scan_machine();
    auto* scan=scans(opr).at("new-lan"); scan->set_user_access_code("accepted",false);
    lanData(203,lan("new-lan","Network name",0,0,621)); ready(203); pump();
    auto* local=locals(opr).at("new-lan"); CHECK(local != scan);
    CHECK(local->get_dev_name() == "Scanned" && local->get_dev_pid() == 620 && local->is_online());
    CHECK(!local->is_connecting() && local->is_connected_ready() && local->device_type() == DT_LOCAL);
    CHECK(local->get_user_access_code() == "accepted" && !scan->is_online());
    CHECK(state.config.writes == 1 && state.config.bindings.size() == 1);
    const auto& binding=state.config.bindings[0];
    CHECK(binding.id == "new-lan" && binding.name == "Scanned" && binding.location == "fixture-room" && binding.pid == 620 && binding.modifyPlacement);
    id_connect_mode mode{}; CHECK(opr.find_dev_from_id(mode,203) == "new-lan" && mode.mode == COM_CONNECT_WAN);
    notice(events,"new-lan",203,Op::UpdateType_Add);
    events.clear(); exited(203,COM_ERROR); pump();
    CHECK(local->is_online() && events.list.empty()); // Characterizes the original LAN-ready WAN-mode entry.
    ready(203); pump(); CHECK(locals(opr).at("new-lan") == local && state.config.bindings.size() == 1);
    notice(events,"new-lan",203,Op::UpdateType_Add);
    finish("lan_ready_requires_scan_and_retains_original_wan_mode_bug");
}

static void lan_selected_ready_exit() {
    state.reset(); Notices events; DeviceObjectOpr opr; events.bind(opr);
    state.scanned={lan("selected","Selected")}; opr.update_scan_machine();
    auto* scan=scans(opr).at("selected"); scan->set_user_access_code("code",false);
    state.nextLanId=210; CHECK(opr.set_selected_machine("selected"));
    lanData(211,lan("selected")); ready(211); pump();
    id_connect_mode mode{}; CHECK(opr.find_dev_from_id(mode,210) == "selected" && mode.mode == COM_CONNECT_LAN);
    CHECK(opr.find_dev_from_id(mode,211).empty()); // emplace preserves the earlier selection mapping.
    auto* local=locals(opr).at("selected"); CHECK(opr.get_selected_machine() == local && local->is_online());
    notice(events,"selected",211,Op::UpdateType_Add);
    events.clear(); local->set_active_state(UpdateToDate); exited(210,COM_ERROR); pump();
    CHECK(!local->is_online() && !local->is_connecting() && local->get_active_state() == NotActive);
    notice(events,"selected",210,Op::UpdateType_Update);
    events.clear(); exited(210,COM_OK); pump(); CHECK(events.list.empty());
    local->set_online_state(true); local->set_connection_type(CONNECTTYPE_CLOUD); exited(210,COM_ERROR); pump();
    CHECK(local->is_online() && events.list.empty());
    local->set_connection_type(CONNECTTYPE_LAN); exited(210,COM_VERIFY_LAN_DEV_FAILED); pump();
    CHECK(locals(opr).empty() && scans(opr).at("selected") == scan);
    CHECK(state.removed == std::vector<com_id_t>{210} && state.config.saves == 1);
    CHECK(state.config.machineErasures == std::vector<std::pair<std::string,std::string>>{{"selected","Selected"}});
    CHECK(scan->get_user_access_code().empty() && opr.get_selected_machine() == scan);
    CHECK(opr.find_dev_from_id(mode,210).empty()); notice(events,"selected",-1,Op::UpdateType_Remove);
    finish("lan_selection_mapping_precedence_offline_and_revoked_access");
}

static void lan_ready_from_cloud_without_config() {
    state.reset(); state.app.app_config=nullptr; Notices events; DeviceObjectOpr opr; events.bind(opr);
    wanData(220,"both","Cloud source"); ready(220); events.clear();
    auto* cloud=users(opr).at("both"); CHECK(cloud->get_lan_dev_info() == nullptr);
    cloud->set_user_access_code("cached",false);
    lanData(221,lan("both","LAN source",0,0,650)); ready(221); pump();
    auto* local=locals(opr).at("both");
    CHECK(cloud->get_lan_dev_info() != nullptr && local->get_lan_dev_info() != cloud->get_lan_dev_info());
    CHECK(local->get_dev_name() == "LAN source" && cloud->get_dev_name() == "Cloud source");
    CHECK(local->get_user_access_code(true) == "cached" && local->get_user_access_code().empty());
    CHECK(local->device_type() == DT_BOTH && cloud->device_type() == DT_BOTH && local->is_online());
    CHECK(state.config.writes == 0 && state.config.bindings.empty());
    notice(events,"both",221,Op::UpdateType_Add);
    events.clear(); CHECK(opr.set_selected_machine("both",true) && opr.get_selected_machine() == cloud);
    CHECK(state.connects.back().code == "cached");
    opr.unbind_lan_machine(local); pump();
    CHECK(locals(opr).empty() && users(opr).at("both") == cloud && state.config.saves == 0);
    notice(events,"both",220,Op::UpdateType_Update);
    finish("lan_ready_cloud_fallback_missing_config_and_selected_user_priority");
}

static void scan_exit_dialog_and_error() {
    state.reset(); Notices events; DeviceObjectOpr opr; events.bind(opr);
    state.scanned={lan("pending","Pending")}; opr.update_scan_machine();
    auto* scan=scans(opr).at("pending"); scan->set_user_access_code("trial",false);
    state.nextLanId=400; CHECK(opr.set_selected_machine("pending"));
    exited(400,COM_VERIFY_LAN_DEV_FAILED); pump();
    CHECK(!scan->is_connecting() && state.dialogs == 1 && state.dialogAccessCode && state.focusCalls == 1);
    CHECK(state.dialogDevice == scan && state.jumps.empty() && events.list.empty());
    state.dialogResult=wxID_OK; CHECK(opr.set_selected_machine("pending")); exited(400,COM_VERIFY_LAN_DEV_FAILED); pump();
    CHECK(state.dialogs == 2 && state.focusCalls == 2 && state.jumps == std::vector<std::string>{"pending"});
    exited(400,COM_ERROR); pump();
    CHECK(!scan->is_connected_ready() && state.exits == std::vector<std::string>{"pending"});
    exited(400,COM_OK); pump(); CHECK(state.dialogs == 2 && state.exits.size() == 1 && events.list.empty());
    state.scanned.clear(); opr.update_scan_machine(); exited(400,COM_ERROR); pump();
    CHECK(scans(opr).empty() && state.exits.size() == 1 && events.list.empty());
    finish("first_lan_verification_cancel_accept_error_and_absent_scan_exit");
}

static void scan_exit_with_persisted_access() {
    state.reset(); persisted("scan","persisted"); Notices events; DeviceObjectOpr opr; events.bind(opr);
    state.scanned={lan("scan","Scan")}; opr.update_scan_machine(); auto* scan=scans(opr).at("scan");
    scan->set_user_access_code("persisted",false); state.nextLanId=410; CHECK(opr.set_selected_machine("scan"));
    scan->set_online_state(true); scan->set_active_state(Active); exited(410,COM_ERROR); pump();
    CHECK(!scan->is_online() && scan->get_active_state() == NotActive && state.dialogs == 0);
    notice(events,"scan",-1,Op::UpdateType_Remove);
    events.clear(); exited(410,COM_OK); pump(); CHECK(events.list.empty());
    wanData(411,"scan","Cloud scan"); ready(411); events.clear();
    auto* cloud=users(opr).at("scan"); cloud->set_device_type(DT_BOTH);
    exited(410,COM_VERIFY_LAN_DEV_FAILED); pump();
    CHECK(cloud->device_type() == DT_USER && scan->get_user_access_code(true).empty() && scan->get_user_access_code().empty());
    CHECK(state.removed == std::vector<com_id_t>{410} && state.config.saves == 1 && state.dialogs == 0);
    notice(events,"scan",411,Op::UpdateType_Update);
    events.clear(); CHECK(opr.unbind_wan_machine("scan","bind-scan","topic/scan") == COM_OK); pump();
    persisted("scan","again"); scan->set_user_access_code("again",false); state.nextLanId=412; CHECK(opr.set_selected_machine("scan"));
    events.clear(); exited(412,COM_VERIFY_LAN_DEV_FAILED); pump();
    CHECK(state.removed == std::vector<com_id_t>({410,412}) && state.config.saves == 2);
    notice(events,"scan",-1,Op::UpdateType_Remove);
    finish("persisted_scan_disconnect_and_access_revocation_with_and_without_cloud");
}

static void both_local_cloud_precedence() {
    state.reset(); state.config.machines={{{"dev_id","both"},{"dev_name","Local"}}}; persisted("both","code");
    Notices events; DeviceObjectOpr opr; events.bind(opr);
    state.scanned={lan("both","Local")}; opr.update_scan_machine(); state.nextLanId=500;
    CHECK(opr.set_selected_machine("both")); lanData(500,lan("both","Local")); ready(500); events.clear();
    auto* local=locals(opr).at("both"); CHECK(local->is_online());
    auto& data=wanData(501,"both","Cloud"); ready(501); pump(); auto* cloud=users(opr).at("both");
    CHECK(cloud->device_type() == DT_BOTH && local->device_type() == DT_BOTH);
    CHECK(mine(opr).at("both") == cloud && opr.get_selected_machine() == cloud);
    events.clear(); data.wanDevInfo.status="offline"; updated(501); pump();
    CHECK(mine(opr).at("both") == local && opr.get_selected_machine() == cloud);
    notice(events,"both",500,Op::UpdateType_Update);
    cloud->set_device_type(DT_USER); CHECK(mine(opr).at("both") == cloud); cloud->set_device_type(DT_BOTH);
    events.clear(); exited(500,COM_ERROR); pump(); CHECK(!local->is_online());
    notice(events,"both",501,Op::UpdateType_Update); // Ordinary LAN exit prefers surviving WAN mapping.
    events.clear(); exited(500,COM_VERIFY_LAN_DEV_FAILED); pump();
    CHECK(locals(opr).empty() && cloud->device_type() == DT_USER && mine(opr).at("both") == cloud);
    notice(events,"both",501,Op::UpdateType_Update);
    events.clear(); exited(501,COM_ERROR); pump(); CHECK(users(opr).empty() && opr.my_machine_empty());
    notice(events,"both",-1,Op::UpdateType_Remove);
    finish("local_cloud_list_selection_and_notification_connection_precedence");
}

static void wan_exit_local_and_unmapped_unbind() {
    state.reset(); state.config.machines={{{"dev_id","local"},{"dev_name","Local"}}};
    Notices events; DeviceObjectOpr opr; events.bind(opr);
    auto* local=locals(opr).at("local"); wanData(600,"local"); ready(600); events.clear();
    CHECK(local->device_type() == DT_BOTH); exited(600,COM_OK); pump();
    CHECK(local->device_type() == DT_LOCAL && users(opr).empty()); notice(events,"local",-1,Op::UpdateType_Update);
    events.clear(); CHECK(opr.set_selected_machine("local",true)); CHECK(opr.get_selected_machine() == nullptr);
    opr.unbind_lan_machine(local); pump();
    CHECK(locals(opr).empty() && state.removed == std::vector<com_id_t>{ComInvalidId});
    notice(events,"local",-1,Op::UpdateType_Remove);
    finish("wan_exit_keeps_local_and_unmapped_lan_unbind_uses_invalid_id");
}

static void clear_user_connection_type_retention() {
    state.reset(); Notices events; DeviceObjectOpr opr; events.bind(opr);
    wanData(700,"keep"); ready(700); events.clear(); auto* obj=users(opr).at("keep");
    obj->set_connection_type(CONNECTTYPE_LAN); opr.clear_user_machine();
    CHECK(users(opr).size() == 1 && users(opr).at("keep") == obj);
    obj->set_user_access_code("retained",false);
    CHECK(opr.unbind_wan_machine("keep","binding","topic") == COM_OK); events.clear();
    opr.clear_user_machine(); CHECK(users(opr).empty());
    wanData(701,"keep","Reuse retained"); ready(701); pump();
    CHECK(users(opr).at("keep") == obj && obj->get_user_access_code(true) == "retained");
    CHECK(obj->connection_type() == CONNECTTYPE_CLOUD);
    opr.clear_user_machine(); CHECK(users(opr).empty());
    events.clear(); wanData(702,"delete-old"); ready(702); events.clear(); exited(702,COM_OK); events.clear();
    opr.clear_user_machine(); CHECK(users(opr).empty()); opr.clear_user_machine();
    finish("clear_user_preserves_lan_objects_in_active_and_reuse_maps");
}

static void destroyed_operator_drops_pending_events_and_bindings() {
    state.reset(); Notices events;
    std::unique_ptr<wxEvtHandler> owner(new DeviceObjectOpr);
    auto& opr=*static_cast<DeviceObjectOpr*>(owner.get()); events.bind(opr);
    state.scanned={lan("owned","Owned")}; opr.update_scan_machine();
    wanData(800,"queued"); ready(800);
    CHECK(events.list.empty()); // wxPostEvent is genuinely pending, not an immediate fixture callback.
    owner.reset(); pump(); CHECK(events.list.empty());
    ComConnectionReadyEvent after(COM_CONNECTION_READY_EVENT,800,nullptr,nullptr);
    CHECK(!MultiComMgr::inst()->ProcessEvent(after)); // Real wx removed the destroyed sink's bindings.
    CHECK(!after.GetSkipped());
    finish("virtual_destruction_clears_owned_objects_pending_events_and_bindings");
}

int main(int argc, char** argv) {
    wxApp::SetInstance(new wxAppConsole);
    if (!wxEntryStart(argc,argv)) { std::fprintf(stderr,"FAIL device_data: wx initialization\n"); return 2; }
    int result=0;
    try {
        object_defaults_and_status(); object_lan_wan_copy(); object_access_codes(); original_event_clones();
        local_config_loading(); scans_and_selection(); scan_renames_and_access_propagation(); wan_lifecycle();
        lan_ready_without_selection(); lan_selected_ready_exit(); lan_ready_from_cloud_without_config();
        scan_exit_dialog_and_error(); scan_exit_with_persisted_access(); both_local_cloud_precedence();
        wan_exit_local_and_unmapped_unbind(); clear_user_connection_type_retention();
        destroyed_operator_drops_pending_events_and_bindings();
        pump(); std::printf("PASS device_data cases=%u assertions=%u\n",cases,assertions);
    } catch (const std::exception& error) {
        std::fprintf(stderr,"FAIL device_data: %s\n",error.what()); result=1;
    }
    delete MultiComMgr::inst();
    wxEntryCleanup(); return result;
}
