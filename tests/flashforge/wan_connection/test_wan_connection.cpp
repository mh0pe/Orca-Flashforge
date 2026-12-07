#include "fixture.hpp"
#include "allocation_fault.hpp"
#include "ComWanConn.hpp"
#include "WanDevTokenMgr.hpp"
#include <wx/app.h>
#include <chrono>
#include <cstring>
#include <set>
#include <thread>
namespace {
using namespace Slic3r::GUI;
using namespace wan_fixture;
using namespace std::chrono_literals;
class Connection:public ComWanConn {public:~Connection()override{releaseCallbacks();freeConn();}};

void creationAndCallbacks(fnet::FlashNetworkIntfc &network)
{
    for(const auto &error:{std::pair<int,ComErrno>{FNET_ERROR,COM_ERROR},{FNET_UNAUTHORIZED,COM_UNAUTHORIZED},{FNET_VERIFY_LAN_DEV_FAILED,COM_VERIFY_LAN_DEV_FAILED}}){
        reset();state.createResult=error.first;
        {Connection conn;conn.freeConn();CHECK(conn.createConn(&network,"caller-client")==error.second);CHECK(state.creates==1 && state.handle==nullptr);
            CHECK(conn.sendHomingCtrl("topic")==COM_ERROR);conn.freeConn();CHECK(state.stops==0 && state.frees==0 && state.writes.empty());}
        finishCase("failed WAN creation maps errors and leaves sends disconnected");
    }
    reset();
    {
        Connection conn;std::string client="client-owned-by-caller";CHECK(conn.createConn(&network,client.c_str())==COM_OK);
        auto callbacks=state.settings;CHECK(callbacks.statusCallback && callbacks.readCallback && callbacks.updateCallback);
        CHECK(callbacks.statusCallbackData==&conn && callbacks.readCallbackData==&conn && callbacks.updateCallbackData==&conn);
        CHECK(state.initialClient==client);CHECK(conn.createConn(&network,"second-client")==COM_ERROR && state.creates==1);client.assign(180,'x');
        std::vector<fnet_conn_status_t> statuses;
        conn.Bind(WAN_CONN_STATUS_EVENT,[&](WanConnStatusEvent &e){statuses.push_back(e.status);});
        callbacks.statusCallback(FNET_CONN_STATUS_CONNECTED,callbacks.statusCallbackData);
        callbacks.statusCallback(FNET_CONN_STATUS_DISCONNECTED,callbacks.statusCallbackData);
        CHECK(statuses.empty());wxTheApp->ProcessPendingEvents();CHECK(statuses==std::vector<fnet_conn_status_t>({FNET_CONN_STATUS_CONNECTED,FNET_CONN_STATUS_DISCONNECTED}));
        char *payload=network.allocString("payload-copy",12),*topic=network.allocString("event-topic",11);int received=0;
        conn.Bind(WAN_CONN_READ_EVENT,[&](WanConnReadEvent &e){++received;CHECK(e.readData.type==FNET_CONN_READ_SYS_NOTIFY && e.readData.data==payload && e.readData.topic==topic);
            CHECK(std::strcmp(static_cast<const char *>(e.readData.data),"payload-copy")==0 && std::strcmp(e.readData.topic,"event-topic")==0);
            network.freeString(static_cast<const char *>(e.readData.data));network.freeString(e.readData.topic);});
        fnet_conn_read_data_t read{FNET_CONN_READ_SYS_NOTIFY,payload,topic};callbacks.readCallback(&read,callbacks.readCallbackData);read={};
        CHECK(received==0 && state.liveStrings==2);wxTheApp->ProcessPendingEvents();CHECK(received==1 && state.liveStrings==0);
        const char *updated=nullptr;CHECK(callbacks.updateCallback(&updated,callbacks.updateCallbackData)==0);
        CHECK(updated && std::strcmp(updated,"client-owned-by-caller")==0);
        CHECK(state.mqttClient=="client-owned-by-caller" && state.mqttToken=="wan-token");CHECK(state.mqttTimeout==ComTimeoutWanB && state.mqttFrees==1);network.freeString(updated);
        state.mqttResult=FNET_UNAUTHORIZED;const char *sentinel="unchanged";updated=sentinel;int allocations=state.allocations;
        CHECK(callbacks.updateCallback(&updated,callbacks.updateCallbackData)==1);CHECK(updated==sentinel && state.allocations==allocations && state.mqttFrees==1);
        state.mqttResult=FNET_OK;state.nullAllocation=true;updated=sentinel;
        // Preserve the observed bug: the source checks the parameter after
        // assigning its pointee, so failed allocation is reported as success.
        CHECK(callbacks.updateCallback(&updated,callbacks.updateCallbackData)==0);CHECK(updated==nullptr && state.mqttFrees==2);
        state.nullAllocation=false;conn.freeConn();conn.freeConn();CHECK(state.stops==1 && state.frees==1);
    }
    finishCase("actual queued wx callbacks, token context and null-allocation success defect");
}

template<class T>
void control(fnet::FlashNetworkIntfc &network,ComErrno(ComWanConn::*method)(const char *,const T &),fnet_conn_write_data_type_t type)
{
    reset();
    {Connection conn;T payload{};const char *topic="control-topic";CHECK((conn.*method)(topic,payload)==COM_ERROR && state.writes.empty());
        CHECK(conn.createConn(&network,"control-client")==COM_OK);void *handle=state.handle;
        const std::vector<std::pair<int,ComErrno>> results{{FNET_OK,COM_OK},{FNET_ERROR,COM_ERROR},{FNET_ABORTED_BY_CALLBACK,COM_ABORTED_BY_USER},{FNET_DIVICE_IS_BUSY,COM_DEVICE_IS_BUSY},{FNET_CONN_SEND_ERROR,COM_CONN_SEND_ERROR}};
        for(auto result:results){state.sendResult=result.first;CHECK((conn.*method)(topic,payload)==result.second);auto &sent=state.writes.back();CHECK(sent.connection==handle && sent.payload==&payload);CHECK(sent.type==type && sent.qos==1 && sent.topic==topic);}
        CHECK(state.writes.size()==results.size());conn.freeConn();CHECK((conn.*method)(topic,payload)==COM_ERROR && state.writes.size()==results.size());}
    finishCase("typed control preserves payload identity, message type, QoS, topic and status");
}
void controls(fnet::FlashNetworkIntfc &network)
{
    control(network,&ComWanConn::sendStartJob,FNET_CONN_WRITE_START_JOB);
    control(network,&ComWanConn::sendTempCtrl,FNET_CONN_WRITE_TEMP_CTRL);
    control(network,&ComWanConn::sendLightCtrl,FNET_CONN_WRITE_LIGHT_CTRL);
    control(network,&ComWanConn::sendAirFilterCtrl,FNET_CONN_WRITE_AIR_FILTER_CTRL);
    control(network,&ComWanConn::sendClearFanCtrl,FNET_CONN_WRITE_CLEAR_FAN_CTRL);
    control(network,&ComWanConn::sendMoveCtrl,FNET_CONN_WRITE_MOVE_CTRL);
    control(network,&ComWanConn::sendExtrudeCtrl,FNET_CONN_WRITE_EXTRUDE_CTRL);
    control(network,&ComWanConn::sendMatlStationCtrl,FNET_CONN_WRITE_MATL_STATION_CTRL);
    control(network,&ComWanConn::sendIndepMatlCtrl,FNET_CONN_WRITE_INDEP_MATL_CTRL);
    control(network,&ComWanConn::sendPrintCtrl,FNET_CONN_WRITE_PRINT_CTRL);
    control(network,&ComWanConn::sendJobCtrl,FNET_CONN_WRITE_JOB_CTRL);
    control(network,&ComWanConn::sendStateCtrl,FNET_CONN_WRITE_STATE_CTRL);
    control(network,&ComWanConn::sendErrorCodeCtrl,FNET_CONN_WRITE_ERROR_CODE_CTRL);
    control(network,&ComWanConn::sendPlateDetectCtrl,FNET_CONN_WRITE_PLATE_DETECT_CTRL);
    control(network,&ComWanConn::sendFirstLayerDetectCtrl,FNET_CONN_WRITE_FIRST_LAYER_DETECT_CTRL);
    control(network,&ComWanConn::sendCameraStreamCtrl,FNET_CONN_WRITE_CAMERA_STREAM_CTRL);
    control(network,&ComWanConn::sendMatlStationConfig,FNET_CONN_WRITE_MATL_STATION_CONFIG);
    control(network,&ComWanConn::sendIndepMatlConfig,FNET_CONN_WRITE_INDEP_MATL_CONFIG);
    reset();
    {Connection conn;CHECK(conn.sendHomingCtrl("home-topic")==COM_ERROR);CHECK(conn.createConn(&network,"client")==COM_OK);
        for(int code:{FNET_OK,FNET_CONN_SEND_ERROR}){state.sendResult=code;CHECK(conn.sendHomingCtrl("home-topic")== (code==FNET_OK?COM_OK:COM_CONN_SEND_ERROR));
            auto &sent=state.writes.back();CHECK(sent.type==FNET_CONN_WRITE_HOMING_CTRL && sent.payload==nullptr && sent.topic=="home-topic" && sent.qos==1 && sent.connection==state.handle);}
        conn.freeConn();CHECK(conn.sendHomingCtrl("home-topic")==COM_ERROR && state.writes.size()==2);}
    finishCase("homing preserves its distinct null-payload contract");
}

void cloudJobs(fnet::FlashNetworkIntfc &network)
{
    reset();
    {
        Connection conn;const char *ids[]={"dev-a","dev-b","dev-c"},*serials[]={"serial-a","serial-b","serial-c"},*jobs[]={"job-a","job-b","job-c"};
        fnet_material_mapping_t mapping{};fnet_clound_job_data_t job{};job.devIds=ids;job.devSerialNumbers=serials;job.jobIds=jobs;job.devCnt=3;
        job.gcodeName="gcode-name";job.gcodeType="3mf";job.gcodeMd5="gcode-md5";job.gcodeSize=123;
        job.thumbName="thumb-name";job.thumbType="png";job.thumbMd5="thumb-md5";job.thumbSize=456;
        job.bucketName="bucket";job.endpoint="endpoint";job.gcodeStorageKey="gcode-key";job.gcodeStorageUrl="gcode-url";job.thumbStorageKey="thumb-key";job.thumbStorageUrl="thumb-url";
        job.printNow=1;job.levelingBeforePrint=2;job.flowCalibration=3;job.firstLayerInspection=4;job.timeLapseVideo=5;job.useMatlStation=6;job.gcodeToolCnt=1;job.materialMappings=&mapping;
        const std::vector<std::string> topics{"topic-a","topic-b","topic-c"};std::set<int> failed{9};
        CHECK(conn.sendStartCloundJob(topics,job,failed)==COM_ERROR && state.multis.empty() && failed==std::set<int>{9});
        CHECK(conn.createConn(&network,"client")==COM_OK);state.failedIndices={2,0,2};CHECK(conn.sendStartCloundJob(topics,job,failed)==COM_OK);
        CHECK(failed==std::set<int>({0,2,9}) && state.resultFrees==1 && state.liveResults==0);auto &sent=state.multis.back();
        CHECK(sent.type==FNET_CONN_WRITE_START_CLOUND_JOB && sent.qos==1 && sent.dataCount==3 && sent.topics==topics);
        CHECK(sent.deviceCounts==std::vector<int>({1,1,1}));CHECK(sent.deviceIds==std::vector<std::string>({"dev-a","dev-b","dev-c"}));
        CHECK(sent.serials==std::vector<std::string>({"serial-a","serial-b","serial-c"}) && sent.jobIds==std::vector<std::string>({"job-a","job-b","job-c"}));
        for(auto &one:sent.jobs){
            CHECK(one.gcodeName==job.gcodeName && one.gcodeType==job.gcodeType && one.gcodeMd5==job.gcodeMd5 && one.gcodeSize==123);
            CHECK(one.thumbName==job.thumbName && one.thumbType==job.thumbType && one.thumbMd5==job.thumbMd5 && one.thumbSize==456);
            CHECK(one.bucketName==job.bucketName && one.endpoint==job.endpoint && one.gcodeStorageKey==job.gcodeStorageKey && one.gcodeStorageUrl==job.gcodeStorageUrl);
            CHECK(one.thumbStorageKey==job.thumbStorageKey && one.thumbStorageUrl==job.thumbStorageUrl);
            CHECK(one.printNow==1 && one.levelingBeforePrint==2 && one.flowCalibration==3 && one.firstLayerInspection==4 && one.timeLapseVideo==5 && one.useMatlStation==6);
            CHECK(one.gcodeToolCnt==1 && one.materialMappings==&mapping);
        }
        state.multiResult=FNET_UNAUTHORIZED;CHECK(conn.sendStartCloundJob(topics,job,failed)==COM_ERROR && failed==std::set<int>({0,2,9}) && state.resultFrees==1);
        state.multiResult=FNET_OK;state.failedIndices.clear();CHECK(conn.sendStartCloundJob({},job,failed)==COM_OK);CHECK(state.multis.back().topics.empty() && state.multis.back().dataCount==0 && state.resultFrees==2);
        state.failedIndices={1};state.failAfterMultiResult=true;bool threw=false;try{conn.sendStartCloundJob(topics,job,failed);}catch(const std::bad_alloc &){threw=true;}
        auto fault=allocation_fault::disarm();state.failAfterMultiResult=false;CHECK(threw && fault.triggered);
        CHECK(state.resultFrees==3 && state.liveResults==0 && failed==std::set<int>({0,2,9}));conn.freeConn();
    }
    finishCase("cloud jobs split per device and clean up results during failed-index insertion");
}

void asyncWrites(fnet::FlashNetworkIntfc &network)
{
    for(int result:{FNET_OK,FNET_ERROR}){
        reset();state.sendResult=result;state.multiResult=result;
        {Connection conn;CHECK(conn.createConn(&network,"async-client")==COM_OK);std::string topic="original-topic";std::vector<std::string> topics{"original-a","original-b"};
            conn.syncLogin(topic);conn.updateDetail(topics);topic.assign(200,'x');topics.assign(2,std::string(200,'x'));
            bool observed=await([](const State &v){return v.writes.size()==1 && v.multis.size()==1;});conn.freeConn();CHECK(observed);
            CHECK(state.writes[0].type==FNET_CONN_WRITE_SYNC_LOGIN && state.writes[0].qos==1 && state.writes[0].topic=="original-topic" && state.writes[0].text=="async-client");
            CHECK(state.multis[0].type==FNET_CONN_WRITE_UPDATE_DETAIL && state.multis[0].qos==1 && state.multis[0].topics==std::vector<std::string>({"original-a","original-b"}));
            CHECK(state.multis[0].dataCount==1 && state.multis[0].solePayloadNull && state.resultFrees==(result==FNET_OK?1:0));}
        finishCase("real asynchronous login/detail sends copy caller input and release results");
    }
    reset();
    {Connection conn;conn.syncLogin("disconnected");conn.updateDetail({"disconnected"});conn.subscribe({"disconnected"});conn.unsubscribe({"disconnected"});
        // Public API has no disconnected drain. Actual branch execution is
        // measured, not inferred from this short scheduling opportunity.
        std::this_thread::sleep_for(50ms);}
    CHECK(state.writes.empty() && state.multis.empty() && state.subscriptions.empty());finishCase("disconnected asynchronous calls make no network requests");
    reset();
    {Connection conn;CHECK(conn.createConn(&network,"empty-topic-client")==COM_OK);conn.subscribe({});conn.unsubscribe({});conn.updateDetail({});
        bool observed=await([](const State &v){return v.subscriptions.size()==1 && v.multis.size()==1;});conn.freeConn();
        CHECK(observed && state.subAttempts==0 && state.unsubAttempts==1 && state.subscriptions[0].unsubscribe && state.subscriptions[0].topics.empty());
        CHECK(state.multis[0].topics.empty() && state.multis[0].dataCount==1 && state.multis[0].solePayloadNull);}
    finishCase("empty subscribe skips work while other empty-topic calls retain existing behavior");
}

void subscriptions(fnet::FlashNetworkIntfc &network)
{
    for(bool unsubscribe:{false,true})for(auto results:{std::vector<int>{FNET_OK},std::vector<int>{FNET_ERROR,FNET_OK},std::vector<int>{FNET_ERROR,FNET_ERROR,FNET_ERROR}}){
        reset();if(unsubscribe)state.unsubResults=results;else state.subResults=results;
        {Connection conn;CHECK(conn.createConn(&network,"subscription-client")==COM_OK);std::vector<std::string> topics{"subscription-a","subscription-b"};auto began=std::chrono::steady_clock::now();
            if(unsubscribe)conn.unsubscribe(topics);else conn.subscribe(topics);topics.assign(2,"changed");
            bool observed=await([&](const State &v){return v.subscriptions.size()==results.size();},12);conn.freeConn();auto elapsed=std::chrono::steady_clock::now()-began;
            CHECK(observed && state.subscriptions.size()==results.size());CHECK(state.subAttempts==(unsubscribe?0:int(results.size())) && state.unsubAttempts==(unsubscribe?int(results.size()):0));
            for(auto &request:state.subscriptions)CHECK(request.unsubscribe==unsubscribe && request.topics==std::vector<std::string>({"subscription-a","subscription-b"}));
            if(results.size()>=2)CHECK(elapsed>=3s);if(results.size()==3)CHECK(elapsed>=6s);}
        finishCase("subscribe/unsubscribe success, retry, exhaustion and copied topics");
    }
}
void shutdown(fnet::FlashNetworkIntfc &network)
{
    reset();state.holdSends=true;
    {Connection conn;CHECK(conn.createConn(&network,"shutdown-client")==COM_OK);for(int i=0;i<5;++i)conn.syncLogin("held-"+std::to_string(i));
        bool entered=await([](const State &v){return v.activeCallbacks==5;});std::thread closing([&]{conn.freeConn();});bool stopped=await([](const State &v){return v.stops==1;});
        bool held;{std::lock_guard<std::mutex> lock(mutex);held=state.activeCallbacks==5 && state.frees==0;}
        releaseCallbacks();closing.join();CHECK(entered && stopped && held && state.writes.size()==5 && state.frees==1 && !state.freedWhileActive);
        CHECK(conn.sendHomingCtrl("after-shutdown")==COM_ERROR);}
    finishCase("shutdown waits for all five held callbacks before freeing connection");
    for(bool unsubscribe:{false,true}){
        reset();state.holdSubscription=true;state.subResults={FNET_ERROR};state.unsubResults={FNET_ERROR};
        {Connection conn;CHECK(conn.createConn(&network,"cancel-retry-client")==COM_OK);if(unsubscribe)conn.unsubscribe({"topic"});else conn.subscribe({"topic"});
            bool entered=await([](const State &v){return v.activeCallbacks==1;});std::thread closing([&]{conn.freeConn();});bool stopped=await([](const State &v){return v.stops==1;});
            releaseCallbacks();closing.join();CHECK(entered && stopped && state.subscriptions.size()==1 && state.frees==1);}
        finishCase("shutdown interrupts subscription retry and joins active callback");
    }
}
}
int main(int argc,char **argv)
{
    wxApp::SetInstance(new wxAppConsole);if(!wxEntryStart(argc,argv))return 2;int result=0;
    try{CHECK(wxTheApp->CallOnInit());const fnet_log_settings_t settings{nullptr,0,FNET_LOG_LEVEL_OFF};fnet::FlashNetworkIntfc network(nullptr,nullptr,settings);managerNetwork=&network;
        WanDevTokenMgr::inst()->initalize({3600,"wan-token","refresh",time(nullptr)},&network);
        creationAndCallbacks(network);controls(network);cloudJobs(network);asyncWrites(network);subscriptions(network);shutdown(network);
        reset();delete WanDevTokenMgr::inst();destroyManager();managerNetwork=nullptr;std::printf("PASS wan_connection cases=%u assertions=%u\n",cases,assertions.load());
    }catch(const std::exception &error){std::fflush(stdout);std::fprintf(stderr,"FAIL wan_connection: %s\n",error.what());result=1;}
    wxEntryCleanup();return result;
}
