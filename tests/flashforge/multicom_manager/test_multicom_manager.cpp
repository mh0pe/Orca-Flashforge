#include <wx/app.h>
#include <wx/event.h>
#include <wx/utils.h>
#include <dlfcn.h>
#include <atomic>
#include <chrono>
#include <cstring>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <functional>
#include <stdexcept>
#include <string>
#include <set>
#include "MultiComMgr.hpp"
#include "plugin_state.hpp"

using namespace Slic3r::GUI;
class ManagerFixtureApp : public wxApp { public: bool OnInit() override { return true; } };
wxIMPLEMENT_APP_NO_MAIN(ManagerFixtureApp);

namespace {
unsigned cases=0, assertions=0, previous_case_assertions=0;
void require(bool value,const char *label,int line) {
    ++assertions;
    if(!value)throw std::runtime_error(std::to_string(line)+": "+label);
}
#define CHECK(x) require(bool(x),#x,__LINE__)
void complete(const char *name) {
    ++cases; std::printf("CASE %s\nCASE_ASSERTIONS %s %u\n",name,name,assertions-previous_case_assertions);
    previous_case_assertions=assertions; std::fflush(stdout);
}
void pump() { wxTheApp->ProcessPendingEvents(); wxTheApp->Yield(true); }
void wait_for(const std::function<bool()> &predicate,const char *label) {
    const auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(8);
    while(!predicate() && std::chrono::steady_clock::now()<deadline) { pump(); wxMilliSleep(1); }
    pump(); require(predicate(),label,__LINE__);
}
std::atomic_int destroyed{0};
class OwnedCommand : public ComCommand {
public: ~OwnedCommand() override { ++destroyed; }
    ComErrno exec(const com_command_exec_data_t &) override { return COM_OK; }
};
fnet_lan_dev_info_t device(const char *serial,unsigned short port) {
    fnet_lan_dev_info_t result{};
    std::strcpy(result.serialNumber,serial); std::strcpy(result.ip,"127.0.0.1");
    std::strcpy(result.name,"Fixture printer"); result.port=port; result.pid=173;
    return result;
}
}

int main(int argc,char **argv) {
    std::setvbuf(stdout,nullptr,_IONBF,0);
    if(argc!=3)return 2;
    const std::string plugin=argv[1], run_dir=argv[2];
    void *library=dlopen(plugin.c_str(),RTLD_NOW|RTLD_LOCAL);
    if(!library){std::fprintf(stderr,"HARNESS_ERROR dlopen: %s\n",dlerror());return 2;}
    auto snapshot_fn=reinterpret_cast<void(*)(ManagerPluginState*)>(dlsym(library,"fixture_snapshot"));
    auto init_result=reinterpret_cast<void(*)(int)>(dlsym(library,"fixture_init_result"));
    auto profile_result=reinterpret_cast<void(*)(int)>(dlsym(library,"fixture_profile_result"));
    if(!snapshot_fn||!init_result||!profile_result)return 2;
    auto snapshot=[&](){ManagerPluginState s{};snapshot_fn(&s);return s;};
    int wxargc=1; char name[]="manager-fixture"; char *wxargv[]={name,nullptr};
    if(!wxEntryStart(wxargc,wxargv)||!wxTheApp->CallOnInit())return 2;
    wxSetAssertHandler([](const wxString&,int,const wxString&,const wxString&,const wxString&){std::fprintf(stderr,"WX_ASSERT\n");std::_Exit(86);});
    MultiComMgr *manager=nullptr;
    try {
        manager=MultiComMgr::inst();
        CHECK(manager->networkIntfc()==nullptr);
        CHECK(manager->getReadyDevList().empty()); CHECK(manager->getDevUnupdateList().empty());
        bool valid=true; const auto &absent=manager->devData(971,&valid); CHECK(!valid);
        CHECK(&absent==&manager->devData(ComInvalidId));
        CHECK(absent.connectMode==COM_CONNECT_LAN && absent.devProduct==nullptr && absent.devDetail==nullptr);
        CHECK(absent.lanGcodeList.gcodeCnt==0 && absent.lanGcodeList.gcodeDatas==nullptr);
        CHECK(absent.wanGcodeList.gcodeCnt==0 && absent.wanGcodeList.gcodeDatas==nullptr);
        CHECK(absent.wanTimeLapseVideoList.videoCnt==0 && absent.wanTimeLapseVideoList.videoDatas==nullptr);
        fnet_lan_dev_info_t zero{}; CHECK(std::memcmp(&absent.lanDevInfo,&zero,sizeof(zero))==0);
        complete("constructor_and_invalid_device_sentinel");

        auto info=device("SERIAL_A",8811); com_token_data_t token{}; com_add_wan_dev_data_t add{}; com_send_gcode_data_t send{};
        CHECK(manager->addLanDev(info,"secret")==ComInvalidId);
        CHECK(manager->addWanDev(token,false,add,1,0)==COM_ERROR);
        CHECK(manager->bindWanDev("127.0.0.1",8811,"s",173,"n",0)==COM_ERROR);
        CHECK(manager->unbindWanDev("s","id")==COM_ERROR);
        CHECK(!manager->wanSendGcode({}, {}, send));
        CHECK(!manager->abortSendGcode(771,0)); manager->removeLanDev(771);
        manager->removeWanDev(); manager->uninitalize(); CHECK(manager->networkIntfc()==nullptr);
        complete("uninitialized_public_guards");

        CHECK(!manager->putCommand(771,new OwnedCommand)); CHECK(destroyed==1);
        complete("invalid_command_ownership");
        CHECK(!manager->initalize(run_dir+"/nonexistent.so",run_dir)); CHECK(manager->networkIntfc()==nullptr);
        complete("missing_library_rollback");

        init_result(FNET_ERROR); CHECK(!manager->initalize(plugin,run_dir));
        CHECK(manager->networkIntfc()==nullptr); CHECK(snapshot().init_calls==1);
        init_result(FNET_OK); complete("failed_external_initialization_rollback");
        CHECK(manager->initalize(plugin,run_dir)); CHECK(manager->networkIntfc()!=nullptr);
        auto start=snapshot(); CHECK(start.init_calls==2); CHECK(start.user_agent_calls==1);
        CHECK(start.hours==72 && start.level==FNET_LOG_LEVEL_INFO);
        CHECK(std::string(start.directory)==run_dir+"/FlashNetwork");
        CHECK(std::string(start.server)==std::filesystem::path(argv[0]).parent_path().string()+"/resources/data/FLASHNETWORK7.DAT");
        CHECK(std::string(start.user_agent).find("Orca-Flashforge/1.7.0 (PC; ")==0);
        complete("real_loader_and_worker_initialization");
        CHECK(!manager->initalize(plugin,run_dir)); CHECK(snapshot().init_calls==2);
        complete("duplicate_initialization_guard");

        int ready_events=0, exit_events=0;
        std::vector<com_id_t> ready_ids, exit_ids;
        std::set<std::pair<com_id_t,int>> detail_deliveries,list_deliveries;
        bool list_result_ok=true;
        manager->Bind(COM_CONNECTION_READY_EVENT,[&](ComConnectionReadyEvent &event){++ready_events;ready_ids.push_back(event.id);});
        manager->Bind(COM_CONNECTION_EXIT_EVENT,[&](ComConnectionExitEvent &event){++exit_events;exit_ids.push_back(event.id);});
        manager->Bind(COM_DEV_DETAIL_UPDATE_EVENT,[&](ComDevDetailUpdateEvent &event){detail_deliveries.emplace(event.id,event.commandId);});
        manager->Bind(COM_GET_DEV_GCODE_LIST_EVENT,[&](ComGetDevGcodeListEvent &event){list_deliveries.emplace(event.id,event.commandId);list_result_ok=list_result_ok && event.ret==COM_OK;});
        const auto a=manager->addLanDev(info,"check-A"); CHECK(a==ComInvalidId+1);
        valid=false; const auto &before_ready=manager->devData(a,&valid); CHECK(valid);
        CHECK(std::memcmp(&before_ready.lanDevInfo,&info,sizeof(info))==0);
        CHECK(!before_ready.devDetailUpdated);
        wait_for([&](){return ready_events==1;},"first actual queued ready event");
        CHECK(ready_ids==std::vector<com_id_t>{a}); CHECK(manager->getReadyDevList()==std::vector<com_id_t>{a});
        const auto &data=manager->devData(a); CHECK(data.devProduct && data.devDetail);
        CHECK(data.devDetail->pid==173 && data.devDetail->printProgress==0.375);
        auto first=snapshot(); CHECK(first.product_calls==1 && first.detail_calls==1);
        CHECK(std::string(first.serial)=="SERIAL_A" && std::string(first.ip)=="127.0.0.1");
        CHECK(std::string(first.check_code)=="check-A" && first.last_port==8811 && first.last_timeout==ComTimeoutLanA);
        complete("actual_lan_worker_and_ready_event");

        auto info_b=device("SERIAL_B",9922); const auto b=manager->addLanDev(info_b,"check-B"); CHECK(b==a+1);
        wait_for([&](){return ready_events==2;},"second actual queued ready event");
        CHECK(manager->getReadyDevList()==(std::vector<com_id_t>{a,b}));
        CHECK(manager->devData(a).devDetail!=manager->devData(b).devDetail);
        CHECK(snapshot().live_products==2 && snapshot().live_details==2);
        complete("distinct_device_identity_and_order");

        auto *detail_command=new ComGetDevDetail; const int detail_command_id=detail_command->commandId();
        CHECK(manager->putCommand(a,detail_command));
        wait_for([&](){return detail_deliveries.count({a,detail_command_id})==1;},"matching device and command detail update forwarding");
        CHECK(manager->devData(a).devDetailUpdated);
        CHECK(snapshot().detail_frees>=1 && snapshot().live_details==2);
        complete("replacement_detail_ownership_and_forwarding");
        auto *list_command=new ComGetDevGcodeList;const int first_list_id=list_command->commandId();
        CHECK(manager->putCommand(a,list_command));
        wait_for([&](){return list_deliveries.count({a,first_list_id})==1;},"first matching device and command gcode list event");
        CHECK(list_result_ok);
        CHECK(manager->devData(a).lanGcodeList.gcodeCnt==2);
        CHECK(manager->devData(a).lanGcodeList.gcodeDatas[0].printingTime==12.5);
        CHECK(manager->devData(a).lanGcodeList.gcodeDatas[1].printingTime==25.0);
        list_command=new ComGetDevGcodeList;const int second_list_id=list_command->commandId();
        CHECK(manager->putCommand(a,list_command));
        wait_for([&](){return list_deliveries.count({a,second_list_id})==1;},"replacement matching device and command gcode list event");
        CHECK(list_result_ok);
        CHECK(snapshot().list_calls==2 && snapshot().list_frees==1 && snapshot().live_lists==1);
        complete("gcode_list_replacement_and_forwarding");

        CHECK(manager->abortSendGcode(a,987654)); CHECK(!manager->abortSendGcode(971,987654));
        CHECK(!manager->putCommand(971,new OwnedCommand)); CHECK(destroyed==2);
        CHECK(manager->putCommand(b,new OwnedCommand));
        wait_for([&](){return destroyed==3;},"accepted command deletion by actual queue");
        complete("command_ownership_and_abort_id_policy");

        const int profile_before=snapshot().profile_calls;
        CHECK(manager->addWanDev(token,false,add,0,0)==COM_ERROR); CHECK(snapshot().profile_calls==profile_before);
        profile_result(FNET_UNAUTHORIZED); CHECK(manager->addWanDev(token,false,add,3,0)==COM_UNAUTHORIZED);
        CHECK(snapshot().profile_calls==profile_before+1);
        profile_result(FNET_ERROR); CHECK(manager->addWanDev(token,false,add,3,0)==COM_ERROR);
        CHECK(snapshot().profile_calls==profile_before+4);
        CHECK(manager->getDevUnupdateList().empty());
        complete("wan_profile_retry_and_unauthorized_policy");

        manager->removeLanDev(971); CHECK(manager->getReadyDevList().size()==2);
        manager->removeLanDev(a); wait_for([&](){return exit_events==1;},"first actual queued exit event");
        CHECK(exit_ids==std::vector<com_id_t>{a}); CHECK(manager->getReadyDevList()==std::vector<com_id_t>{b});
        valid=true; CHECK(&manager->devData(a,&valid)==&absent); CHECK(!valid);
        CHECK(snapshot().live_products==1 && snapshot().live_details==1 && snapshot().live_lists==0);
        complete("one_device_exit_releases_only_owned_data");
        manager->removeLanDev(b); wait_for([&](){return exit_events==2;},"second actual queued exit event");
        CHECK(manager->getReadyDevList().empty()); CHECK(snapshot().live_products==0 && snapshot().live_details==0);
        CHECK(snapshot().invalid_frees==0); manager->uninitalize(); pump();
        CHECK(manager->networkIntfc()==nullptr); const int closed=snapshot().uninit_calls;
        manager->uninitalize(); CHECK(snapshot().uninit_calls==closed);
        complete("actual_worker_shutdown_and_idempotent_uninitialization");

        const auto marker=std::filesystem::path(argv[0]).parent_path()/"FLASHNETWORK_DEBUG";
        CHECK(!std::filesystem::exists(marker)); {std::ofstream out(marker);out<<"fixture\n";}
        CHECK(manager->initalize(plugin,run_dir)); CHECK(snapshot().level==FNET_LOG_LEVEL_DEBUG);
        CHECK(!manager->abortWanSendGcode()); manager->uninitalize();
        std::filesystem::remove(marker); CHECK(manager->networkIntfc()==nullptr);
        complete("debug_file_policy_and_idle_send_abort");

        delete manager; manager=nullptr; delete ComWanConn::inst(); delete WanDevTokenMgr::inst();
        pump(); wxTheApp->OnExit(); wxEntryCleanup(); dlclose(library);
        std::printf("PASS multicom_manager cases=%u assertions=%u\n",cases,assertions); return 0;
    } catch(const std::exception &error) {
        // An assertion failure is terminal for this fresh process. Do not run
        // cleanup through potentially mutated manager code or fabricate passes.
        std::fprintf(stderr,"FAIL multicom_manager: %s\n",error.what());
        std::fprintf(stderr,"REJECT_CENSUS cases=%u assertions=%u\n",cases,assertions);
        std::fflush(nullptr); std::_Exit(1);
    }
}
