// Whole original worker translation units are compiled separately. This file
// supplies typed local network collaborators and uses real wx/Boost lifetimes.
#include "WanDevMaintainThd.hpp"
#include "WanDevSendGcodeThd.hpp"
#include "WanDevTokenMgr.hpp"
#include "MultiComMgr.hpp"
#include "ComWanConn.hpp"
#include "MultiComEvent.hpp"
#include <wx/app.h>
#include <openssl/md5.h>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cerrno>
#include <condition_variable>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <future>
#include <mutex>
#include <stdexcept>
#include <thread>

using namespace Slic3r::GUI;
using namespace std::chrono_literals;

namespace fixture {
unsigned checks = 0, cases = 0;
std::filesystem::path directory;
fnet::FlashNetworkIntfc *network = nullptr;
thread_local bool failMd5Init = false;
thread_local bool observedMaintenanceThread = false;
std::atomic<unsigned> maintenanceTimeouts{0};
void require(bool value, const char *expression, int line) {
    ++checks;
    if (!value) throw std::runtime_error(std::to_string(line) + ": " + expression);
}
#define CHECK(...) fixture::require(bool((__VA_ARGS__)), #__VA_ARGS__, __LINE__)

struct Gate {
    std::mutex mutex;
    std::condition_variable changed;
    bool entered = false, opened = false;
    void pause() {
        std::unique_lock<std::mutex> lock(mutex);
        entered = true; changed.notify_all();
        if (!changed.wait_for(lock, 10s, [&] { return opened; })) {
            std::fprintf(stderr, "FAIL wan_workers: collaborator gate timeout\n");
            std::_Exit(3);
        }
    }
    void await() {
        std::unique_lock<std::mutex> lock(mutex);
        CHECK(changed.wait_for(lock, 3s, [&] { return entered; }));
    }
    void open() { std::lock_guard<std::mutex> lock(mutex); opened = true; changed.notify_all(); }
    void reset() { std::lock_guard<std::mutex> lock(mutex); entered = opened = false; }
};

struct JobSnapshot {
    std::vector<std::string> devices, serials, jobs, topics;
    std::string client, access, name, type, md5, thumbName, thumbType, thumbMd5;
    std::string bucket, endpoint, gcodeKey, thumbKey;
    long long bytes = 0, thumbBytes = 0;
    std::vector<int> flags;
    std::vector<com_material_mapping_t> materials;
};
JobSnapshot snapshot(const fnet_clound_job_data_t &job) {
    JobSnapshot result;
    for (int i = 0; i < job.devCnt; ++i) {
        result.devices.emplace_back(job.devIds[i]);
        if (job.devSerialNumbers) result.serials.emplace_back(job.devSerialNumbers[i]);
        if (job.jobIds) result.jobs.emplace_back(job.jobIds[i]);
    }
    result.name = job.gcodeName; result.type = job.gcodeType; result.md5 = job.gcodeMd5;
    result.thumbName = job.thumbName; result.thumbType = job.thumbType; result.thumbMd5 = job.thumbMd5;
    result.bytes = job.gcodeSize; result.thumbBytes = job.thumbSize;
    result.bucket = job.bucketName; result.endpoint = job.endpoint;
    result.gcodeKey = job.gcodeStorageKey; result.thumbKey = job.thumbStorageKey;
    result.flags = {job.printNow, job.levelingBeforePrint, job.flowCalibration,
                    job.firstLayerInspection, job.timeLapseVideo, job.useMatlStation};
    for (int i = 0; i < job.gcodeToolCnt; ++i) {
        auto &m = job.materialMappings[i];
        result.materials.push_back({m.toolId, m.slotId, m.materialName, m.toolMaterialColor, m.slotMaterialColor});
    }
    return result;
}

struct State {
    std::mutex mutex;
    Gate gate;
    std::string pauseOperation;
    int pauseCall = 1;
    std::vector<int> profileResults{FNET_OK}, listResults{FNET_OK};
    int uploadResult = FNET_OK, jobResult = FNET_OK, resultDelta = 0;
    bool wrongDevice = false, reverseResults = false;
    ComErrno sendResult = COM_OK;
    std::set<int> failedIndices;
    std::vector<fnet_add_clound_job_error_t> jobErrors;
    std::vector<std::pair<long long,long long>> progress;
    std::vector<int> callbackResults;
    int profileCalls=0, listCalls=0, refreshCalls=0, uploadCalls=0, jobCalls=0;
    int profileFrees=0, listFrees=0, nullListFrees=0, tokenFrees=0, cloudFrees=0, nullCloudFrees=0, jobFrees=0;
    int live=0;
    std::vector<std::string> profileTokens, listTokens, clients;
    std::vector<std::pair<int64_t,int64_t>> headers;
    std::vector<int> timeouts;
    std::vector<JobSnapshot> jobs, sends;
    std::vector<int> uploadFlags;
    std::vector<com_material_mapping_t> uploadMaterials;
    std::vector<std::string> uploadPaths;
    void reset() {
        CHECK(live == 0);
        pauseOperation.clear(); pauseCall=1; gate.reset();
        profileResults={FNET_OK}; listResults={FNET_OK};
        uploadResult=jobResult=FNET_OK; resultDelta=0; wrongDevice=reverseResults=false;
        sendResult=COM_OK; failedIndices.clear(); jobErrors.clear(); progress.clear(); callbackResults.clear();
        profileCalls=listCalls=refreshCalls=uploadCalls=jobCalls=0;
        profileFrees=listFrees=nullListFrees=tokenFrees=cloudFrees=nullCloudFrees=jobFrees=0;
        profileTokens.clear(); listTokens.clear(); clients.clear(); headers.clear(); timeouts.clear();
        jobs.clear(); sends.clear(); uploadFlags.clear(); uploadMaterials.clear(); uploadPaths.clear();
    }
    void pause(const char *operation, int call) {
        if (pauseOperation == operation && pauseCall == call) gate.pause();
    }
} state;

char *copy(const std::string &text) {
    char *output = new char[text.size()+1]; std::memcpy(output,text.c_str(),text.size()+1); return output;
}
int profile(const char *access, fnet_user_profile_t **output, int timeout) {
    observedMaintenanceThread=true;
    int call, result;
    {
        std::lock_guard<std::mutex> lock(state.mutex);
        call = ++state.profileCalls;
        state.profileTokens.emplace_back(access); state.timeouts.push_back(timeout);
        result = state.profileResults[std::min<std::size_t>(call-1,state.profileResults.size()-1)];
        *output = nullptr;
        if (result == FNET_OK) {
            *output = new fnet_user_profile_t{copy("user-1"),copy("Nickname"),copy("image"),copy("user@example.invalid")};
            ++state.live;
        }
    }
    state.pause("profile",call); return result;
}
void freeProfile(fnet_user_profile_t *value) {
    std::lock_guard<std::mutex> lock(state.mutex);
    delete[] value->uid; delete[] value->nickname; delete[] value->headImgUrl; delete[] value->email;
    delete value; ++state.profileFrees; --state.live;
}
int refresh(const char *, const char *, fnet_token_data_t **output, char **, int timeout) {
    int call;
    {
        std::lock_guard<std::mutex> lock(state.mutex);
        call=++state.refreshCalls; state.timeouts.push_back(timeout);
        *output=new fnet_token_data_t{3600,copy("new-access"),copy("new-refresh")}; ++state.live;
    }
    state.pause("refresh",call); return FNET_OK;
}
void freeToken(fnet_token_data_t *value) {
    std::lock_guard<std::mutex> lock(state.mutex);
    delete[] value->accessToken; delete[] value->refreshToken; delete value; ++state.tokenFrees; --state.live;
}
int list(const char *client, const char *access, long long app, long long platform,
         fnet_wan_dev_info_t **output, int *count, int timeout) {
    observedMaintenanceThread=true;
    int call, result;
    {
        std::lock_guard<std::mutex> lock(state.mutex);
        call=++state.listCalls; state.clients.emplace_back(client); state.listTokens.emplace_back(access);
        state.headers.emplace_back(app,platform); state.timeouts.push_back(timeout);
        result=state.listResults[std::min<std::size_t>(call-1,state.listResults.size()-1)];
        *output=nullptr; *count=0;
        if (result==FNET_OK) {
            *count=2; *output=new fnet_wan_dev_info_t[2]{};
            (*output)[0].devId=copy("device-a"); (*output)[1].devId=copy("device-b"); ++state.live;
        }
    }
    state.pause("list",call); return result;
}
void freeList(fnet_wan_dev_info_t *value, int count) {
    std::lock_guard<std::mutex> lock(state.mutex);
    if (!value) { ++state.nullListFrees; return; }
    for (int i=0;i<count;++i) delete[] value[i].devId;
    delete[] value; ++state.listFrees; --state.live;
}
int upload(const char *client, const char *access, const fnet_send_gcode_data_t *data,
           fnet_clound_gcode_data_t **output, int timeout) {
    int call;
    {
        std::lock_guard<std::mutex> lock(state.mutex);
        call=++state.uploadCalls; state.clients.emplace_back(client); state.listTokens.emplace_back(access);
        state.timeouts.push_back(timeout);
        state.uploadPaths={data->gcodeFilePath,data->thumbFilePath,data->gcodeDstName};
        state.uploadFlags={data->printNow,data->levelingBeforePrint,data->flowCalibration,
            data->firstLayerInspection,data->timeLapseVideo,data->useMatlStation};
        for(int i=0;i<data->gcodeToolCnt;++i) {
            auto &m=data->materialMappings[i];
            state.uploadMaterials.push_back({m.toolId,m.slotId,m.materialName,m.toolMaterialColor,m.slotMaterialColor});
        }
        *output=nullptr;
    }
    state.pause("upload",call);
    for(auto [now,total]:state.progress) {
        int result=data->callback(now,total,data->callbackData);
        { std::lock_guard<std::mutex> lock(state.mutex); state.callbackResults.push_back(result); }
        if(result!=0) return FNET_ABORTED_BY_CALLBACK;
    }
    if(state.uploadResult==FNET_OK) {
        std::lock_guard<std::mutex> lock(state.mutex);
        *output=new fnet_clound_gcode_data_t{copy("bucket"),copy("endpoint"),copy("gcode-key"),copy("gcode-url"),copy("thumb-key"),copy("thumb-url")};
        ++state.live;
    }
    return state.uploadResult;
}
void freeCloud(fnet_clound_gcode_data_t *value) {
    std::lock_guard<std::mutex> lock(state.mutex);
    if(!value) { ++state.nullCloudFrees; return; }
    delete[] value->bucketName; delete[] value->endpoint; delete[] value->gcodeStorageKey;
    delete[] value->gcodeStorageUrl; delete[] value->thumbStorageKey; delete[] value->thumbStorageUrl;
    delete value; ++state.cloudFrees; --state.live;
}
int addJob(const char *client,const char *access,const fnet_clound_job_data_t *data,
           fnet_add_clound_job_result_t **output,int *count,int timeout) {
    std::lock_guard<std::mutex> lock(state.mutex);
    ++state.jobCalls; state.timeouts.push_back(timeout);
    auto record=snapshot(*data); record.client=client; record.access=access; state.jobs.push_back(record);
    *output=nullptr; *count=0;
    if(state.jobResult!=FNET_OK) return state.jobResult;
    *count=std::max(0,data->devCnt+state.resultDelta);
    *output=new fnet_add_clound_job_result_t[std::max(1,*count)]{}; ++state.live;
    for(int i=0;i<*count;++i) {
        int j=state.reverseResults ? *count-i-1:i;
        std::string id=state.wrongDevice ? "unknown-device" : (j<data->devCnt ? data->devIds[j] : "extra-device");
        (*output)[i]={i<int(state.jobErrors.size()) ? state.jobErrors[i]:FNET_ADD_CLOUND_JOB_OK,
                      copy(id),copy("job-"+id)};
    }
    return FNET_OK;
}
void freeJobs(fnet_add_clound_job_result_t *value,int count) {
    std::lock_guard<std::mutex> lock(state.mutex);
    for(int i=0;i<count;++i) { delete[] value[i].devId; delete[] value[i].jobId; }
    delete[] value; ++state.jobFrees; --state.live;
}

// Explicit-instantiation access bridges invoke original private helper bodies.
// They do not change the class definition, member visibility, or object layout.
template<class Tag, typename Tag::type Member> struct Access {
    friend typename Tag::type member(Tag) { return Member; }
};
struct Md5Tag { using type=std::string(WanDevSendGcodeThd::*)(const char*); friend type member(Md5Tag); };
template struct Access<Md5Tag,&WanDevSendGcodeThd::getFileMd5>;
struct ErrorTag { using type=ComCloundJobErrno(WanDevSendGcodeThd::*)(fnet_add_clound_job_error_t); friend type member(ErrorTag); };
template struct Access<ErrorTag,&WanDevSendGcodeThd::convertError>;
struct ExitTag { using type=std::atomic_bool WanDevMaintainThd::*; friend type member(ExitTag); };
template struct Access<ExitTag,&WanDevMaintainThd::m_exitThread>;
struct SendExitTag { using type=std::atomic_bool WanDevSendGcodeThd::*; friend type member(SendExitTag); };
template struct Access<SendExitTag,&WanDevSendGcodeThd::m_exitThread>;
struct SendReadyTag { using type=WaitEvent WanDevSendGcodeThd::*; friend type member(SendReadyTag); };
template struct Access<SendReadyTag,&WanDevSendGcodeThd::m_sendGcodeEvent>;
struct UpdateDevicesTag { using type=void(WanDevMaintainThd::*)(const std::string &,int64_t &,int64_t &,const std::string &); friend type member(UpdateDevicesTag); };
template struct Access<UpdateDevicesTag,&WanDevMaintainThd::updateWanDev>;
struct UpdateProfileTag { using type=void(WanDevMaintainThd::*)(const std::string &); friend type member(UpdateProfileTag); };
template struct Access<UpdateProfileTag,&WanDevMaintainThd::updateUserProfile>;

template<class T> struct Worker {
    T object{network}; bool closed=false;
    void close() { if(!closed) { state.gate.open(); object.exit(); closed=true; } }
    ~Worker() { close(); }
};

bool pump(const std::function<bool()> &done,std::chrono::milliseconds timeout=6500ms) {
    auto until=std::chrono::steady_clock::now()+timeout;
    do { wxTheApp->ProcessPendingEvents(); if(done()) return true; std::this_thread::sleep_for(1ms); }
    while(std::chrono::steady_clock::now()<until);
    wxTheApp->ProcessPendingEvents(); return done();
}
void reset() {
    wxTheApp->ProcessPendingEvents(); state.reset();
    WanDevTokenMgr::inst()->initalize({3600,"old-access","old-refresh",time(nullptr)},network);
}
void finish(const char *name) {
    wxTheApp->ProcessPendingEvents(); CHECK(state.live==0);
    CHECK(std::all_of(state.timeouts.begin(),state.timeouts.end(),[](int n){return n==ComTimeoutWanB;}));
    ++cases; std::printf("PASS %s\n",name); std::fflush(stdout);
}
struct MaintenanceEvents {
    std::vector<ComErrno> relogins,lists,profiles;
    std::vector<std::string> clients,tokens,names;
    std::vector<int> deviceCounts;
    void bind(WanDevMaintainThd &worker) {
        worker.Bind(RELOGIN_HTTP_EVENT,[&](ReloginHttpEvent &event) {
            relogins.push_back(event.ret); clients.push_back(event.clientId); tokens.push_back(event.accessToken);
            names.push_back(event.userProfile.nickname); deviceCounts.push_back(event.devCnt);
            if(event.devInfos) CHECK(std::string(event.devInfos[0].devId)=="device-a");
            network->freeWanDevList(event.devInfos,event.devCnt);
        });
        worker.Bind(GET_WAN_DEV_EVENT,[&](GetWanDevEvent &event) {
            lists.push_back(event.ret); clients.push_back(event.clientId); deviceCounts.push_back(event.devCnt);
            network->freeWanDevList(event.devInfos,event.devCnt);
        });
        worker.Bind(COM_GET_USER_PROFILE_EVENT,[&](ComGetUserProfileEvent &event) {
            profiles.push_back(event.ret); names.push_back(event.userProfile.nickname);
        });
    }
};
void maintainSuccessAndPriority() {
    reset(); state.pauseOperation="profile";
    MaintenanceEvents events; Worker<WanDevMaintainThd> worker; events.bind(worker.object);
    worker.object.setReqHeaders("client-old",11,22); worker.object.setReloginHttp(); state.gate.await();
    worker.object.setReqHeaders("client-new",33,44);
    worker.object.setUpdateWanDev(); worker.object.setUpdateUserProfile(); state.gate.open();
    CHECK(pump([&]{return events.relogins.size()==1 && events.lists.size()==1 && events.profiles.size()==1;}));
    worker.close();
    CHECK(events.relogins==std::vector<ComErrno>{COM_OK}); CHECK(events.lists==std::vector<ComErrno>{COM_OK});
    CHECK(events.profiles==std::vector<ComErrno>{COM_OK});
    CHECK(state.clients==std::vector<std::string>({"client-old","client-new"}));
    CHECK(state.headers==std::vector<std::pair<int64_t,int64_t>>({{11,22},{33,44}}));
    CHECK(state.profileFrees==2 && state.listFrees==2); CHECK(events.names[0]=="Nickname");
    finish("maintenance relogin priority, queued updates, header snapshots and ownership");
}
void maintainRefresh() {
    for(int result:{FNET_OK,FNET_UNAUTHORIZED}) {
        reset(); state.profileResults={FNET_UNAUTHORIZED,result};
        MaintenanceEvents events; Worker<WanDevMaintainThd> worker; events.bind(worker.object);
        worker.object.setReqHeaders("client",1,2); worker.object.setReloginHttp();
        CHECK(pump([&]{return events.relogins.size()==1;})); worker.close();
        CHECK(state.profileTokens==std::vector<std::string>({"old-access","new-access"}));
        CHECK(state.listTokens==(result==FNET_OK?std::vector<std::string>{"new-access"}:std::vector<std::string>{}));
        CHECK(state.refreshCalls==1 && state.tokenFrees==1);
        CHECK(events.tokens==std::vector<std::string>{"new-access"});
        CHECK(events.relogins[0]==(result==FNET_OK?COM_OK:COM_UNAUTHORIZED));
        finish("maintenance unauthorized refresh retries once with renewed token");
    }
}
void maintainReloginFailures() {
    for(bool listFailure:{false,true}) {
        reset(); if(listFailure) state.listResults={FNET_ERROR}; else state.profileResults={FNET_ERROR};
        MaintenanceEvents events; Worker<WanDevMaintainThd> worker; events.bind(worker.object);
        worker.object.setReqHeaders("client",1,2); worker.object.setReloginHttp();
        CHECK(pump([&]{return events.relogins.size()==1;})); worker.object.stop(); worker.close();
        CHECK(events.relogins[0]==COM_ERROR); CHECK(events.deviceCounts[0]==0);
        CHECK(state.profileCalls==1 && state.listCalls==int(listFailure));
        finish(listFailure?"maintenance device-list relogin failure":"maintenance profile relogin failure");
    }
}
void maintainCancel() {
    for(const std::string operation:{"profile","refresh","list"}) {
        reset(); state.pauseOperation=operation;
        if(operation=="refresh") state.profileResults={FNET_UNAUTHORIZED,FNET_OK};
        MaintenanceEvents events; Worker<WanDevMaintainThd> worker; events.bind(worker.object);
        worker.object.setReqHeaders("client",1,2); worker.object.setReloginHttp(); state.gate.await();
        worker.object.stop(); state.gate.open(); worker.close(); wxTheApp->ProcessPendingEvents();
        CHECK(events.relogins.empty()); CHECK(state.listFrees==int(operation=="list"));
        CHECK(state.nullListFrees==int(operation!="list"));
        CHECK(state.profileCalls==1); CHECK(state.refreshCalls==int(operation=="refresh"));
        finish(("maintenance cancellation during "+operation).c_str());
    }
}
void maintainRetries() {
    for(bool user:{false,true}) for(const std::vector<int> results:{std::vector<int>{FNET_ERROR,FNET_OK},
            std::vector<int>{FNET_ERROR,FNET_ERROR,FNET_ERROR},std::vector<int>{FNET_UNAUTHORIZED}}) {
        reset(); if(user) state.profileResults=results; else state.listResults=results;
        MaintenanceEvents events; Worker<WanDevMaintainThd> worker; events.bind(worker.object);
        worker.object.setReqHeaders("client",5,6);
        if(user) worker.object.setUpdateUserProfile(); else worker.object.setUpdateWanDev();
        CHECK(pump([&]{return user ? !events.profiles.empty():!events.lists.empty();})); worker.close();
        CHECK((user?state.profileCalls:state.listCalls)==int(results.size()));
        ComErrno expected=results.back()==FNET_OK?COM_OK:results.back()==FNET_UNAUTHORIZED?COM_UNAUTHORIZED:COM_ERROR;
        CHECK((user?events.profiles:events.lists)[0]==expected);
        finish(user?"maintenance profile retry policy":"maintenance device-list retry policy");
    }
}
void maintainExitInFlight() {
    for(bool user:{false,true}) for(int result:{FNET_OK,FNET_ERROR}) {
        reset(); state.pauseOperation=user?"profile":"list";
        if(user) state.profileResults={result}; else state.listResults={result};
        MaintenanceEvents events; Worker<WanDevMaintainThd> worker; events.bind(worker.object);
        worker.object.setReqHeaders("client",1,2);
        if(user) worker.object.setUpdateUserProfile(); else worker.object.setUpdateWanDev();
        state.gate.await();
        auto exit=std::async(std::launch::async,[&]{worker.object.exit();});
        CHECK(pump([&]{return (worker.object.*member(ExitTag{})).load();},1000ms));
        state.gate.open(); CHECK(exit.wait_for(2s)==std::future_status::ready); exit.get(); worker.closed=true;
        wxTheApp->ProcessPendingEvents(); CHECK(events.lists.empty() && events.profiles.empty());
        CHECK(state.listFrees==int(!user && result==FNET_OK)); CHECK(state.profileFrees==int(user && result==FNET_OK));
        finish(user?"maintenance exit during profile request":"maintenance exit during device-list request");
    }
}
void maintainAlreadyExited() {
    reset(); MaintenanceEvents events; Worker<WanDevMaintainThd> worker; events.bind(worker.object); worker.close();
    int64_t app=1,platform=2;
    (worker.object.*member(UpdateDevicesTag{}))("client",app,platform,"access");
    (worker.object.*member(UpdateProfileTag{}))("access");
    wxTheApp->ProcessPendingEvents(); CHECK(events.profiles.empty() && events.lists.empty());
    CHECK(state.profileCalls==0 && state.listCalls==0 && state.nullListFrees==1);
    finish("original update helpers with exit already set skip requests and events");
}
void maintainStopInFlight() {
    for(bool user:{false,true}) {
        reset(); state.pauseOperation=user?"profile":"list";
        MaintenanceEvents events; Worker<WanDevMaintainThd> worker; events.bind(worker.object);
        worker.object.setReqHeaders("client",1,2);
        if(user) worker.object.setUpdateUserProfile(); else worker.object.setUpdateWanDev();
        state.gate.await(); worker.object.stop(); state.gate.open();
        CHECK(pump([&]{return user?!events.profiles.empty():!events.lists.empty();})); worker.close();
        CHECK((user?events.profiles:events.lists)==std::vector<ComErrno>{COM_OK});
        finish("stop clears flags but an in-flight update still publishes its result");
    }
}
void maintainIdleTimeout() {
    reset(); MaintenanceEvents events; Worker<WanDevMaintainThd> worker; events.bind(worker.object);
    worker.object.setReqHeaders("client",1,2); worker.object.setUpdateUserProfile();
    CHECK(pump([&]{return events.profiles.size()==1;}));
    const auto before=maintenanceTimeouts.load();
    CHECK(pump([&]{return maintenanceTimeouts.load()>before;},6500ms));
    worker.close(); CHECK(events.profiles.size()==1 && state.profileCalls==1 && state.listCalls==0);
    finish("maintenance genuine five-second idle timeout does not repeat completed work");
}

struct SendEvents {
    std::vector<std::pair<double,double>> progress;
    std::vector<ComErrno> finishes;
    std::map<std::string,ComCloundJobErrno> errors;
    void bind(WanDevSendGcodeThd &worker) {
        worker.Bind(COM_SEND_GCODE_PROGRESS_EVENT,[&](ComSendGcodeProgressEvent &event) {
            CHECK(event.id==ComInvalidId && event.commandId==ComInvalidCommandId);
            progress.emplace_back(event.now,event.total);
        });
        worker.Bind(COM_SEND_GCODE_FINISH_EVENT,[&](ComSendGcodeFinishEvent &event) {
            CHECK(event.id==ComInvalidId && event.commandId==ComInvalidCommandId);
            finishes.push_back(event.ret); errors=event.errorMap;
        });
    }
};
com_send_gcode_data_t sendData(bool invert=false) {
    return {(directory/"input.3mf").string(),(directory/"thumb.png").string(),"destination.3mf",
        !invert,invert,!invert,invert,!invert,invert,{{2,3,"PLA","#112233","#445566"}}};
}
bool start(WanDevSendGcodeThd &worker,int count=2) {
    std::vector<std::string> ids,serials,topics;
    for(int i=0;i<count;++i) {ids.push_back("device-"+std::to_string(i));serials.push_back("serial-"+std::to_string(i));topics.push_back("topic-"+std::to_string(i));}
    return worker.startSendGcode("client",ids,serials,topics,sendData());
}
void sendSuccessAndProgress() {
    reset(); state.pauseOperation="upload";
    state.progress={{0,0},{0,1000},{25,1000},{26,1000},{40,1000},{60,1000},{1000,1000}};
    SendEvents events; Worker<WanDevSendGcodeThd> worker; events.bind(worker.object);
    CHECK(!worker.object.abortSendGcode()); CHECK(start(worker.object)); state.gate.await(); CHECK(!start(worker.object));
    state.gate.open(); CHECK(pump([&]{return events.finishes.size()==1;})); worker.close();
    CHECK(events.finishes[0]==COM_OK && events.errors.size()==2);
    CHECK(events.errors.at("device-0")==COM_CLOUND_JOB_OK);
    CHECK(events.progress==std::vector<std::pair<double,double>>({{26,1000},{60,1000},{1000,1000}}));
    CHECK(state.callbackResults==std::vector<int>(7,0));
    CHECK(state.uploadFlags==std::vector<int>({1,0,1,0,1,0}));
    CHECK(state.uploadMaterials.size()==1 && state.uploadMaterials[0].toolId==2 && state.uploadMaterials[0].slotId==3);
    CHECK(state.uploadMaterials[0].materialName=="PLA" && state.uploadMaterials[0].toolMaterialColor=="#112233");
    CHECK(state.jobs.size()==1 && state.sends.size()==1);
    auto &job=state.jobs[0]; auto &send=state.sends[0];
    CHECK(job.client=="client" && job.access=="old-access" && job.name=="destination.3mf");
    CHECK(job.type=="3mf" && job.thumbType=="png" && job.thumbName=="destination.3mf");
    CHECK(job.bytes==3 && job.thumbBytes==0 && job.md5=="900150983cd24fb0d6963f7d28e17f72");
    CHECK(job.thumbMd5=="d41d8cd98f00b204e9800998ecf8427e");
    CHECK(job.bucket=="bucket" && job.endpoint=="endpoint" && job.gcodeKey=="gcode-key" && job.thumbKey=="thumb-key");
    CHECK(job.flags==state.uploadFlags && job.materials[0].slotMaterialColor=="#445566");
    CHECK(send.serials==std::vector<std::string>({"serial-0","serial-1"}));
    CHECK(send.jobs==std::vector<std::string>({"job-device-0","job-device-1"}));
    CHECK(send.topics==std::vector<std::string>({"topic-0","topic-1"}));
    CHECK(state.cloudFrees==1 && state.jobFrees==1);
    finish("send success, exact progress threshold, flags, hashes and cleanup");
}
void sendAbortAndFailures() {
    for(int variant=0;variant<5;++variant) {
        reset();
        if(variant==0) {state.pauseOperation="upload";state.progress={{1,100}};}
        if(variant==1) state.uploadResult=FNET_ERROR;
        if(variant==2) state.jobResult=FNET_UNAUTHORIZED;
        if(variant==3) state.resultDelta=-1;
        if(variant==4) state.wrongDevice=true;
        SendEvents events; Worker<WanDevSendGcodeThd> worker; events.bind(worker.object);
        CHECK(start(worker.object));
        if(variant==0) {state.gate.await();CHECK(worker.object.abortSendGcode());state.gate.open();}
        CHECK(pump([&]{return events.finishes.size()==1;})); worker.close();
        CHECK(events.finishes[0]==(variant==0?COM_ABORTED_BY_USER:variant==2?COM_UNAUTHORIZED:COM_ERROR));
        CHECK(events.errors.empty() && state.sends.empty());
        CHECK(state.cloudFrees==int(variant>=2)); CHECK(state.nullCloudFrees==int(variant<2));
        CHECK(state.jobFrees==int(variant>=3));
        finish(("send aborted/error result variant "+std::to_string(variant)).c_str());
    }
}
void sendBatchesAndErrors() {
    reset(); state.reverseResults=true;
    state.jobErrors={FNET_ADD_CLOUND_JOB_DEVICE_BUSY,FNET_ADD_CLOUND_JOB_DEVICE_NOT_FOUND,
        FNET_ADD_CLOUND_JOB_SERVER_INTERNAL_ERROR,static_cast<fnet_add_clound_job_error_t>(99)};
    state.failedIndices={0};
    SendEvents events; Worker<WanDevSendGcodeThd> worker; events.bind(worker.object);
    CHECK(start(worker.object,65)); CHECK(pump([&]{return !events.finishes.empty();})); worker.close();
    CHECK(events.finishes[0]==COM_OK && events.errors.size()==65);
    CHECK(events.errors.at("device-64")==COM_CLOUND_JOB_DEVICE_BUSY);
    CHECK(events.errors.at("device-63")==COM_CLOUND_JOB_DEVICE_NOT_FOUND);
    CHECK(events.errors.at("device-62")==COM_CLOUND_JOB_SERVER_INTERNAL_ERROR);
    CHECK(events.errors.at("device-61")==COM_CLOUND_JOB_UNKNOWN_ERROR);
    CHECK(state.sends.size()==3);
    CHECK(state.sends[0].devices.size()==26 && state.sends[1].devices.size()==30 && state.sends[2].devices.size()==5);
    for(auto &send:state.sends) for(std::size_t i=0;i<send.devices.size();++i) {
        CHECK(send.topics[i]=="topic-"+send.devices[i].substr(7));
        CHECK(send.serials[i]=="serial-"+send.devices[i].substr(7));
        CHECK(events.errors.at(send.devices[i])==(i==0?COM_CLOUND_JOB_CONN_SEND_ERROR:COM_CLOUND_JOB_OK));
    }
    finish("send batches of thirty, result ordering and per-device errors");
    reset(); state.sendResult=COM_ERROR;
    SendEvents failed; Worker<WanDevSendGcodeThd> next; failed.bind(next.object);
    CHECK(start(next.object)); CHECK(pump([&]{return !failed.finishes.empty();})); next.close();
    CHECK(failed.errors.size()==2);
    CHECK(std::all_of(failed.errors.begin(),failed.errors.end(),[](auto &p){return p.second==COM_CLOUND_JOB_CONN_SEND_ERROR;}));
    finish("send connection failure maps every dispatched device");
}
void sendEmptyAndIdle() {
    reset(); {Worker<WanDevSendGcodeThd> worker; CHECK(!worker.object.abortSendGcode()); worker.close();}
    finish("idle sender wake and join");
    reset(); SendEvents events; Worker<WanDevSendGcodeThd> worker; events.bind(worker.object);
    CHECK(start(worker.object,0)); CHECK(pump([&]{return !events.finishes.empty();})); worker.close();
    CHECK(events.finishes[0]==COM_OK && events.errors.empty()); CHECK(state.sends.empty() && state.jobFrees==1);
    finish("empty device submission behavior and result cleanup");
}
void sendExitInFlight() {
    reset(); state.pauseOperation="upload"; state.progress={{50,100}};
    SendEvents events; Worker<WanDevSendGcodeThd> worker; events.bind(worker.object);
    CHECK(start(worker.object)); state.gate.await();
    auto exit=std::async(std::launch::async,[&]{worker.object.exit();});
    CHECK(pump([&]{return (worker.object.*member(SendExitTag{})).load();},1000ms));
    state.gate.open(); CHECK(exit.wait_for(2s)==std::future_status::ready); exit.get(); worker.closed=true;
    wxTheApp->ProcessPendingEvents();
    CHECK(events.finishes==std::vector<ComErrno>{COM_ABORTED_BY_USER});
    CHECK(state.callbackResults==std::vector<int>{1}); CHECK(state.jobCalls==0 && state.nullCloudFrees==1);
    finish("sender exit aborts in-flight upload and still queues its finish event");
}
void sendRepeatedRequests() {
    reset(); SendEvents events; Worker<WanDevSendGcodeThd> worker; events.bind(worker.object);
    CHECK(start(worker.object)); CHECK(pump([&]{return !events.finishes.empty();}));
    CHECK(pump([&]{return !(worker.object.*member(SendReadyTag{})).get();}));
    reset();
    auto data=sendData(true);data.materialMappings.clear();data.gcodeDstName="second.3mf";
    CHECK(worker.object.startSendGcode("other-client",{"new-device"},{"new-serial"},{"new-topic"},data));
    CHECK(pump([&]{return events.finishes.size()==2;})); worker.close();
    CHECK(events.errors.size()==1 && events.errors.at("new-device")==COM_CLOUND_JOB_OK);
    CHECK(state.uploadFlags==std::vector<int>({0,1,0,1,0,1}) && state.uploadMaterials.empty());
    CHECK(state.jobs[0].client=="other-client" && state.jobs[0].name=="second.3mf");
    CHECK(state.sends[0].serials==std::vector<std::string>{"new-serial"});
    CHECK(state.sends[0].topics==std::vector<std::string>{"new-topic"});
    finish("repeated sender request replaces identifiers, maps, flags and materials");
}
void sendAbortRequiresCallback() {
    reset(); state.pauseOperation="upload";
    SendEvents events; Worker<WanDevSendGcodeThd> worker; events.bind(worker.object);
    CHECK(start(worker.object)); state.gate.await(); CHECK(worker.object.abortSendGcode()); state.gate.open();
    CHECK(pump([&]{return !events.finishes.empty();})); worker.close();
    CHECK(state.callbackResults.empty() && state.jobCalls==1);
    CHECK(events.finishes==std::vector<ComErrno>{COM_OK}); CHECK(events.errors.size()==2);
    finish("abort without a later upload callback still starts cloud jobs");
}
void privateHelpers() {
    reset(); Worker<WanDevSendGcodeThd> worker; worker.close();
    auto hash=[&](const char *name){return (worker.object.*member(Md5Tag{}))((directory/name).c_str());};
    CHECK(hash("absent.3mf").empty()); failMd5Init=true; CHECK(hash("input.3mf").empty());
    CHECK(!failMd5Init); CHECK(hash("input.3mf")=="900150983cd24fb0d6963f7d28e17f72");
    CHECK(hash("exact.3mf")=="21a199c53f422a380e20b162fb6ebe9c");
    CHECK(hash("long.3mf")=="8cfc1a0bd8cd76599e76e5e721c6e62e");
    auto convert=[&](fnet_add_clound_job_error_t e){return (worker.object.*member(ErrorTag{}))(e);};
    CHECK(convert(FNET_ADD_CLOUND_JOB_OK)==COM_CLOUND_JOB_OK);
    finish("original private hash and error helpers on a joined real worker");
}
} // namespace fixture

extern "C" int __real_MD5_Init(MD5_CTX *);
extern "C" int __wrap_MD5_Init(MD5_CTX *context) {
    if(fixture::failMd5Init) {fixture::failMd5Init=false;return 0;}
    return __real_MD5_Init(context);
}
extern "C" int __real_pthread_cond_timedwait(pthread_cond_t *,pthread_mutex_t *,const struct timespec *);
extern "C" int __wrap_pthread_cond_timedwait(pthread_cond_t *condition,pthread_mutex_t *mutex,const struct timespec *deadline) {
    const int result=__real_pthread_cond_timedwait(condition,mutex,deadline);
    if(result==ETIMEDOUT && fixture::observedMaintenanceThread) ++fixture::maintenanceTimeouts;
    return result;
}
namespace fnet {
FlashNetworkIntfc::FlashNetworkIntfc(const char *,const char *,const fnet_log_settings_t &)
#include "network_initializers.inc"
{
    getUserProfile=fixture::profile;freeUserProfile=fixture::freeProfile;
    refreshToken=fixture::refresh;freeToken=fixture::freeToken;
    getWanDevList=fixture::list;freeWanDevList=fixture::freeList;
    wanDevSendGcodeClound=fixture::upload;freeCloundGcodeData=fixture::freeCloud;
    wanDevAddCloundJob=fixture::addJob;freeAddCloudJobResults=fixture::freeJobs;
}
FlashNetworkIntfc::~FlashNetworkIntfc()=default;
}
namespace Slic3r { namespace GUI {
MultiComMgr::MultiComMgr():m_idNum(0),m_login(false),m_httpOnline(false),m_connOnline(false),
    m_connFirstConnected(false),m_blockCommandFailedUpdate(false),m_threadExitEvent(false){}
fnet::FlashNetworkIntfc *MultiComMgr::networkIntfc(){return fixture::network;}
ComWanConn::ComWanConn():m_networkIntfc(nullptr),m_conn(nullptr),m_threadPool(1,1),m_threadExitEvent(false){}
ComErrno ComWanConn::sendStartCloundJob(const std::vector<std::string> &topics,
    const fnet_clound_job_data_t &data,std::set<int> &failed) {
    std::lock_guard<std::mutex> lock(fixture::state.mutex);
    auto record=fixture::snapshot(data);record.topics=topics;fixture::state.sends.push_back(record);
    failed=fixture::state.failedIndices;return fixture::state.sendResult;
}
}}

int main(int argc,char **argv) {
    if(argc!=2 && argc!=3) return 2;
    const std::string selection=argc==3?argv[2]:"all";
    fixture::directory=argv[1];
    std::filesystem::create_directories(fixture::directory);
    std::ofstream(fixture::directory/"input.3mf",std::ios::binary)<<"abc";
    std::ofstream(fixture::directory/"thumb.png",std::ios::binary);
    std::ofstream(fixture::directory/"exact.3mf",std::ios::binary)<<std::string(4096,'a');
    std::ofstream(fixture::directory/"long.3mf",std::ios::binary)<<std::string(4097,'a');
    wxApp::SetInstance(new wxAppConsole);
    int wxargc=1; char *wxargv[]={argv[0],nullptr};
    if(!wxEntryStart(wxargc,wxargv)) return 2;
    int result=0;
    try {
        CHECK(wxTheApp->CallOnInit());
        fnet::FlashNetworkIntfc network("","",{});fixture::network=&network;
        MultiComMgr::inst();ComWanConn::inst();WanDevTokenMgr::inst();
        if(selection=="all" || selection=="maintenance-priority") fixture::maintainSuccessAndPriority();
        if(selection=="all") {
            fixture::maintainRefresh();fixture::maintainReloginFailures();
            fixture::maintainCancel();fixture::maintainRetries();fixture::maintainExitInFlight();
            fixture::maintainAlreadyExited();fixture::maintainStopInFlight();fixture::maintainIdleTimeout();
        }
        if(selection=="all" || selection=="send-progress") fixture::sendSuccessAndProgress();
        if(selection=="all" || selection=="send-batches") fixture::sendBatchesAndErrors();
        if(selection=="all") {
            fixture::sendAbortAndFailures();fixture::sendEmptyAndIdle();fixture::sendExitInFlight();
            fixture::sendRepeatedRequests();fixture::sendAbortRequiresCallback();fixture::privateHelpers();
        }
        std::printf("PASS wan_workers cases=%u assertions=%u\n",fixture::cases,fixture::checks);
    } catch(const std::exception &error) {
        std::fprintf(stderr,"FAIL wan_workers: %s\n",error.what());result=1;
    }
    delete WanDevTokenMgr::inst();delete ComWanConn::inst();delete MultiComMgr::inst();
    wxEntryCleanup();return result;
}
