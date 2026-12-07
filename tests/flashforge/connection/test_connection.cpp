#include "fixture.hpp"
#include "allocation_fault.hpp"
#include "ComConnection.hpp"
#include "WanDevTokenMgr.hpp"
#include <wx/app.h>
#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <cstring>
#include <memory>
#include <mutex>

namespace {
using namespace Slic3r::GUI;
using namespace fixture;
using namespace std::chrono_literals;
struct Event {
    wxEventType type=wxEVT_NULL;
    int id=ComInvalidId,command=ComInvalidCommandId,product=0,pid=0,lanCount=0,wanCount=0,videos=0,width=0;
    ComErrno ret=COM_OK;bool fatal=false;
    double fraction=0,printingTime=0,now=0,total=0;
    std::vector<char> bytes;
};
class Connection:public ComConnection {
public:
    using ComConnection::ComConnection;
    bool stopOnDetail=false;
    std::function<void()> onReady;
    ~Connection() override {if(started && !joined){disconnect(0);joinThread();}}
    void start(){connect();started=true;}
    void finish(){joinThread();joined=true;}
    void timedStop(){disconnect(10000);joined=true;}
    bool waitReady(){std::unique_lock<std::mutex> lock(mutex);return condition.wait_for(lock,10s,[&]{return std::any_of(events.begin(),events.end(),[](auto &e){return e.type==COM_CONNECTION_READY_EVENT;});});}
    std::vector<Event> captured()const{std::lock_guard<std::mutex> lock(mutex);return events;}
    void QueueEvent(wxEvent *raw) override {
        std::unique_ptr<wxEvent> owner(raw);Event e;e.type=raw->GetEventType();
        if(auto p=dynamic_cast<ComConnectionEvent *>(raw)){e.id=p->id;e.command=p->commandId;}
        if(auto p=dynamic_cast<ComConnectionReadyEvent *>(raw)){
            if(p->devProduct){e.product=p->devProduct->externalFanCtrlState;managerNetwork->freeDevProduct(p->devProduct);}
            if(p->devDetail){e.pid=p->devDetail->pid;e.fraction=p->devDetail->printProgress;managerNetwork->freeDevDetail(p->devDetail);}
        }else if(auto p=dynamic_cast<ComConnectionExitEvent *>(raw))e.ret=p->ret;
        else if(auto p=dynamic_cast<CommandFailedEvent *>(raw)){e.ret=p->ret;e.fatal=p->fatalError;}
        else if(auto p=dynamic_cast<ComDevDetailUpdateEvent *>(raw)){
            if(p->devDetail){e.pid=p->devDetail->pid;e.fraction=p->devDetail->printProgress;managerNetwork->freeDevDetail(p->devDetail);}
        }else if(auto p=dynamic_cast<ComGetDevGcodeListEvent *>(raw)){
            e.ret=p->ret;e.lanCount=p->lanGcodeList.gcodeCnt;e.wanCount=p->wanGcodeList.gcodeCnt;
            for(auto list:{p->lanGcodeList,p->wanGcodeList})if(list.gcodeDatas){if(list.gcodeCnt)e.printingTime=list.gcodeDatas[0].printingTime;managerNetwork->freeGcodeList(list.gcodeDatas,list.gcodeCnt);}
        }else if(auto p=dynamic_cast<ComGetGcodeThumbEvent *>(raw)){e.ret=p->ret;e.bytes=p->thumbData;}
        else if(auto p=dynamic_cast<ComGetTimeLapseVideoListEvent *>(raw)){
            e.ret=p->ret;auto list=p->wanTimeLapseVideoList;e.videos=list.videoCnt;
            if(list.videoDatas){if(list.videoCnt)e.width=list.videoDatas[0].width;managerNetwork->freeTimeLapseVideoList(list.videoDatas,list.videoCnt);}
        }else if(auto p=dynamic_cast<ComDeleteTimeLapseVideoEvent *>(raw))e.ret=p->ret;
        else if(auto p=dynamic_cast<ComStartJobEvent *>(raw))e.ret=p->ret;
        else if(auto p=dynamic_cast<ComSendGcodeProgressEvent *>(raw)){e.now=p->now;e.total=p->total;}
        else if(auto p=dynamic_cast<ComSendGcodeFinishEvent *>(raw))e.ret=p->ret;
        else throw std::runtime_error("unrecognized connection event");
        {std::lock_guard<std::mutex> lock(mutex);events.push_back(std::move(e));}
        if(raw->GetEventType()==COM_CONNECTION_READY_EVENT && onReady)onReady();
        if(raw->GetEventType()==COM_DEV_DETAIL_UPDATE_EVENT && stopOnDetail)disconnect(0);
        condition.notify_all();
    }
private:
    bool started=false,joined=false;mutable std::mutex mutex;std::condition_variable condition;std::vector<Event> events;
};
struct Context {
    ComConnectMode mode=COM_CONNECT_LAN;fnet::FlashNetworkIntfc *network=nullptr;unsigned port=0;bool tokenNull=true;
    std::string ip,serial,check,client,token,device,topic;
};
class Outcome:public ComCommand {
public:
    Outcome(int label,ComErrno ret,std::vector<int> &executed,Context *context=nullptr):label(label),ret(ret),executed(executed),context(context){}
    ComErrno exec(const com_command_exec_data_t &d) override {
        executed.push_back(label);
        if(context){context->mode=d.connectMode;context->network=d.networkIntfc;context->port=d.port;context->tokenNull=d.accessToken==nullptr;
            context->ip=d.ip;context->serial=d.serialNumber;context->check=d.checkCode;context->client=d.clientId;
            context->token=d.accessToken?d.accessToken:"";context->device=d.devId;context->topic=d.devTopic;}
        return ret;
    }
private:int label;ComErrno ret;std::vector<int> &executed;Context *context;
};
class Other:public Outcome{public:using Outcome::Outcome;};
class Stop:public ComCommand {
public:Stop(Connection &connection,bool &ran):connection(connection),ran(ran){}
    ComErrno exec(const com_command_exec_data_t &) override{ran=true;connection.disconnect(0);return COM_OK;}
private:Connection &connection;bool &ran;
};
fnet_lan_dev_info_t info(){fnet_lan_dev_info_t d{};std::strcpy(d.serialNumber,"serial-connection");std::strcpy(d.ip,"192.0.2.71");d.port=2391;return d;}
std::unique_ptr<Connection> make(ComConnectMode mode,fnet::FlashNetworkIntfc &network)
{
    if(mode==COM_CONNECT_LAN)return std::make_unique<Connection>(731,"check-connection",info(),&network);
    return std::make_unique<Connection>(732,"client-connection","serial-connection","device-connection","topic-connection",&network);
}
std::vector<Event> select(const Connection &conn,wxEventType type)
{auto events=conn.captured();events.erase(std::remove_if(events.begin(),events.end(),[=](auto &e){return e.type!=type;}),events.end());return events;}
void checkEvents(const Connection &conn,bool ready,ComErrno ret)
{
    auto events=conn.captured();CHECK(!events.empty());CHECK(events.back().type==COM_CONNECTION_EXIT_EVENT && events.back().ret==ret);
    CHECK(events.back().command==ComInvalidCommandId && select(conn,COM_CONNECTION_EXIT_EVENT).size()==1);
    auto initial=select(conn,COM_CONNECTION_READY_EVENT);CHECK(initial.size()==unsigned(ready));
    if(ready){CHECK(events.front().type==COM_CONNECTION_READY_EVENT);CHECK(initial[0].product==6 && initial[0].pid==173 && initial[0].fraction==.375);CHECK(initial[0].command==ComInvalidCommandId);}
    for(auto &e:events)if(e.type!=COMMAND_FAILED_EVENT)CHECK(e.id==conn.id());
}
void allocationFailures(fnet::FlashNetworkIntfc &network)
{
    for(auto mode:{COM_CONNECT_LAN,COM_CONNECT_WAN}){
        state.reset();const std::string a(180,'a'),b(181,'b'),c(182,'c'),d(183,'d');bool complete=false;unsigned failures=0;
        for(std::size_t i=0;i<64 && !complete;++i){bool threw=false;auto before=allocation_fault::outstanding();allocation_fault::arm(i);
            try{if(mode==COM_CONNECT_LAN){Connection conn(731,a,info(),&network);}else{Connection conn(732,a,b,c,d,&network);}}
            catch(const std::bad_alloc &){threw=true;}
            auto fault=allocation_fault::disarm();CHECK(fault.triggered==threw);CHECK(allocation_fault::outstanding()==before);
            if(threw)++failures;else complete=true;
        }
        CHECK(complete && failures>0);finishCase("connection construction unwinds ordinary allocations");
    }
    state.reset();auto conn=make(COM_CONNECT_LAN,network);bool failed=false;allocation_fault::arm(0);
    try{conn->start();}catch(const std::bad_alloc &){failed=true;}
    auto fault=allocation_fault::disarm();CHECK(failed && fault.triggered);CHECK(conn->captured().empty() && !conn->isDisconnect());
    bool stopped=false;conn->putCommand(std::make_shared<Stop>(*conn,stopped));conn->start();conn->finish();
    CHECK(stopped);checkEvents(*conn,true,COM_OK);finishCase("failed worker allocation permits subsequent start");
}
void lifecycle(fnet::FlashNetworkIntfc &network)
{
    for(auto mode:{COM_CONNECT_LAN,COM_CONNECT_WAN}){
        state.reset();auto d=info();std::string check="check-connection",client="client-connection",serial="serial-connection",device="device-connection",topic="topic-connection";
        std::unique_ptr<Connection> conn;
        if(mode==COM_CONNECT_LAN)conn=std::make_unique<Connection>(731,check,d,&network);
        else conn=std::make_unique<Connection>(732,client,serial,device,topic,&network);
        check=client=serial=device=topic=std::string(180,'x');std::memset(&d,0,sizeof(d));
        CHECK(conn->connectMode()==mode && conn->serialNumber()=="serial-connection");
        CHECK(conn->devId()==(mode==COM_CONNECT_WAN?"device-connection":""));CHECK(conn->devTopic()==(mode==COM_CONNECT_WAN?"topic-connection":""));CHECK(!conn->isDisconnect());
        Context observed;std::vector<int> executed;bool stopped=false;
        conn->putCommand(std::make_shared<Outcome>(1,COM_OK,executed,&observed));conn->putCommand(std::make_shared<Stop>(*conn,stopped));conn->start();conn->finish();
        CHECK(stopped && conn->isDisconnect() && executed==std::vector<int>{1});CHECK(observed.mode==mode && observed.network==&network);
        CHECK(observed.serial=="serial-connection");CHECK(observed.port==(mode==COM_CONNECT_LAN?2391u:0u));
        CHECK(observed.ip==(mode==COM_CONNECT_LAN?"192.0.2.71":"") && observed.check==(mode==COM_CONNECT_LAN?"check-connection":""));
        CHECK(observed.client==(mode==COM_CONNECT_WAN?"client-connection":"") && observed.device==(mode==COM_CONNECT_WAN?"device-connection":""));
        CHECK(observed.topic==(mode==COM_CONNECT_WAN?"topic-connection":"") && observed.token==(mode==COM_CONNECT_WAN?"access-connection":""));
        CHECK(observed.tokenNull==(mode==COM_CONNECT_LAN));checkEvents(*conn,true,COM_OK);CHECK(conn->captured().size()==2);
        CHECK(state.productFrees==1 && state.detailFrees==1);finishCase("copied connection context, real worker and normal exit");
    }
    state.reset();auto conn=make(COM_CONNECT_LAN,network);conn->start();bool ready=conn->waitReady();conn->timedStop();
    CHECK(ready && conn->isDisconnect());checkEvents(*conn,true,COM_OK);finishCase("positive timed disconnect joins idle worker");
}
decltype(fnet::FlashNetworkIntfc::getLanDevDetail) realDetail=nullptr;
int failDetail(const char *ip,unsigned short port,const char *serial,const char *check,fnet_dev_detail_t **out,int timeout)
{state.result=FNET_ERROR;return realDetail(ip,port,serial,check,out,timeout);}
decltype(fnet::FlashNetworkIntfc::getWanDevProductDetail) realPair=nullptr;
std::vector<int> initialResults;std::size_t attempt=0;Connection *cancelInitial=nullptr;
int initialPair(const char *client,const char *token,const char *device,fnet_dev_product_t **p,fnet_dev_detail_t **d,int timeout)
{state.result=initialResults.at(attempt++);int ret=realPair(client,token,device,p,d,timeout);if(cancelInitial)cancelInitial->disconnect(0);return ret;}
void initialization(fnet::FlashNetworkIntfc &network)
{
    state.reset();state.result=FNET_VERIFY_LAN_DEV_FAILED;
    {auto conn=make(COM_CONNECT_LAN,network);conn->start();conn->finish();checkEvents(*conn,false,COM_VERIFY_LAN_DEV_FAILED);CHECK(state.calls==1 && conn->captured().size()==1);}
    finishCase("failed LAN product produces only exit");
    state.reset();realDetail=network.getLanDevDetail;network.getLanDevDetail=failDetail;
    {auto conn=make(COM_CONNECT_LAN,network);conn->start();conn->finish();network.getLanDevDetail=realDetail;checkEvents(*conn,false,COM_ERROR);
        CHECK(state.calls==2 && conn->captured().size()==1);CHECK(state.liveObjects==1 && state.lastProduct && state.productFrees==0 && state.detailFrees==0);
        network.freeDevProduct(state.lastProduct);}
    finishCase("LAN detail failure leaves product unowned; fixture reclaims observed leak");
    struct Scenario{std::vector<int> results;bool cancel;ComErrno ret;bool ready;};
    realPair=network.getWanDevProductDetail;
    for(const auto &s:std::vector<Scenario>{{{FNET_ERROR,FNET_OK},false,COM_OK,true},{{FNET_ERROR,FNET_ERROR,FNET_ERROR},false,COM_ERROR,false},{{FNET_UNAUTHORIZED},false,COM_UNAUTHORIZED,false},{{FNET_ERROR},true,COM_ERROR,false}}){
        state.reset();initialResults=s.results;attempt=0;auto conn=make(COM_CONNECT_WAN,network);cancelInitial=s.cancel?conn.get():nullptr;
        network.getWanDevProductDetail=initialPair;bool stopped=false;conn->putCommand(std::make_shared<Stop>(*conn,stopped));auto began=std::chrono::steady_clock::now();
        conn->start();conn->finish();auto elapsed=std::chrono::steady_clock::now()-began;network.getWanDevProductDetail=realPair;cancelInitial=nullptr;
        CHECK(attempt==s.results.size() && state.calls==int(s.results.size()) && stopped==s.ready);
        CHECK(state.initialCloudArguments==std::vector<std::string>({"client-connection","access-connection","device-connection"}) && state.timeout==ComTimeoutWanB);
        checkEvents(*conn,s.ready,s.ret);auto failures=select(*conn,COMMAND_FAILED_EVENT);CHECK(failures.size()==unsigned(!s.ready));
        if(!s.ready)CHECK(failures[0].ret==s.ret && !failures[0].fatal);if(s.results.size()==2)CHECK(elapsed>=1s);if(s.results.size()==3)CHECK(elapsed>=4s);
        finishCase("WAN retry, unauthorized and cancelled initialization");
    }
}
void errorSequence(fnet::FlashNetworkIntfc &network,ComConnectMode mode,const std::vector<ComErrno> &results,unsigned count,bool stop,ComErrno exit,const std::vector<ComErrno> &notices)
{
    state.reset();auto conn=make(mode,network);std::vector<int> executed;bool stopped=false;
    for(unsigned i=0;i<results.size();++i)conn->putCommand(std::make_shared<Outcome>(i,results[i],executed));
    conn->putCommand(std::make_shared<Stop>(*conn,stopped));conn->start();conn->finish();
    CHECK(executed.size()==count && stopped==stop);for(unsigned i=0;i<executed.size();++i)CHECK(executed[i]==int(i));checkEvents(*conn,true,exit);
    auto failures=select(*conn,COMMAND_FAILED_EVENT);CHECK(failures.size()==notices.size());for(unsigned i=0;i<notices.size();++i)CHECK(failures[i].ret==notices[i] && !failures[i].fatal);
    finishCase("error threshold, resets, exclusions and mode-specific notifications");
}
void errors(fnet::FlashNetworkIntfc &network)
{
    errorSequence(network,COM_CONNECT_LAN,std::vector<ComErrno>(5,COM_ERROR),5,true,COM_OK,{});
    errorSequence(network,COM_CONNECT_LAN,std::vector<ComErrno>(7,COM_ERROR),6,false,COM_ERROR,{});
    for(auto reset:{COM_OK,COM_DEVICE_IS_BUSY}){std::vector<ComErrno> seq(5,COM_ERROR);seq.push_back(reset);seq.insert(seq.end(),5,COM_ERROR);errorSequence(network,COM_CONNECT_LAN,seq,seq.size(),true,COM_OK,{});}
    std::vector<ComErrno> seq(5,COM_ERROR);seq.insert(seq.end(),{COM_ABORTED_BY_USER,COM_UNSUPPORTED,COM_ERROR});errorSequence(network,COM_CONNECT_LAN,seq,seq.size(),false,COM_ERROR,{});
    for(auto fatal:{COM_VERIFY_LAN_DEV_FAILED,COM_UNAUTHORIZED})errorSequence(network,COM_CONNECT_LAN,{fatal,COM_OK},1,false,fatal,{});
    errorSequence(network,COM_CONNECT_WAN,std::vector<ComErrno>(11,COM_ERROR),11,true,COM_OK,{COM_ERROR});
    seq.assign(6,COM_CONN_SEND_ERROR);seq.push_back(COM_ERROR);errorSequence(network,COM_CONNECT_WAN,seq,seq.size(),true,COM_OK,{COM_ERROR});
    errorSequence(network,COM_CONNECT_WAN,{COM_UNAUTHORIZED,COM_VERIFY_LAN_DEV_FAILED,COM_OK},3,true,COM_OK,{COM_UNAUTHORIZED,COM_VERIFY_LAN_DEV_FAILED});
}
void queue(fnet::FlashNetworkIntfc &network)
{
    state.reset();auto conn=make(COM_CONNECT_LAN,network);std::vector<int> executed;bool stopped=false;
    auto first=std::make_shared<Outcome>(1,COM_OK,executed);conn->putCommand(first,5,true);conn->putCommand(std::make_shared<Other>(2,COM_OK,executed),3,true);
    conn->putCommand(std::make_shared<Outcome>(3,COM_ERROR,executed),1,true);conn->putCommand(std::make_shared<Outcome>(4,COM_ERROR,executed),7,true);
    conn->putCommand(std::make_shared<Stop>(*conn,stopped),9);bool missing=conn->abortSendGcode(-999),wrong=conn->abortSendGcode(first->commandId());
    conn->start();conn->finish();CHECK(!missing && !wrong && stopped && executed==std::vector<int>({1,2}));checkEvents(*conn,true,COM_OK);
    CHECK(!conn->abortSendGcode(first->commandId()));finishCase("duplicate queue promotion preserves original command identity");
}
com_send_gcode_data_t sendData(){com_send_gcode_data_t d{};d.gcodeFilePath="part.gcode";d.gcodeDstName="printer-part.gcode";return d;}
void events(fnet::FlashNetworkIntfc &network)
{
    enum Route{List,Thumb,Videos,DeleteVideo,Job,Send,Detail};
    for(auto mode:{COM_CONNECT_LAN,COM_CONNECT_WAN})for(bool success:{true,false})for(auto route:{List,Thumb,Videos,DeleteVideo,Job,Send,Detail}){
        state.reset();state.job=[](const auto &){};state.send=[](const auto &){};state.progress={{10,100},{100,100}};
        auto conn=make(mode,network);conn->onReady=[=]{state.result=success?FNET_OK:FNET_ERROR;};ComCommandPtr command;wxEventType type=wxEVT_NULL;
        switch(route){
        case List:command=std::make_shared<ComGetDevGcodeList>();type=COM_GET_DEV_GCODE_LIST_EVENT;break;
        case Thumb:command=std::make_shared<ComGetGcodeThumb>("thumb-or-url");type=COM_GET_GCODE_THUMB_EVENT;break;
        case Videos:command=std::make_shared<ComGetTimeLapseVideoList>();type=COM_GET_TIME_LAPSE_VIDEO_LIST_EVENT;break;
        case DeleteVideo:command=std::make_shared<ComDeleteTimeLapseVideo>(std::vector<std::string>{"job-1","job-2"});type=COM_DELETE_TIME_LAPSE_VIDEO_EVENT;break;
        case Job:{com_local_job_data_t d{};d.fileName="job-file.gcode";command=std::make_shared<ComStartJob>(d);type=COM_START_JOB_EVENT;break;}
        case Send:command=std::make_shared<ComSendGcode>(sendData());type=COM_SEND_GCODE_FINISH_EVENT;break;
        case Detail:command=std::make_shared<ComGetDevDetail>();type=COM_DEV_DETAIL_UPDATE_EVENT;break;
        }
        bool stopped=false;conn->putCommand(command);conn->putCommand(std::make_shared<Stop>(*conn,stopped));conn->start();conn->finish();CHECK(stopped);checkEvents(*conn,true,COM_OK);
        bool supported=!((mode==COM_CONNECT_LAN && (route==Videos || route==DeleteVideo)) || (mode==COM_CONNECT_WAN && (route==Send || route==Detail)));
        auto expected=!supported?COM_UNSUPPORTED:success?COM_OK:COM_ERROR;auto found=select(*conn,type);
        if(route==Detail && expected!=COM_OK)CHECK(found.empty());else{
            CHECK(found.size()==1);auto &e=found[0];CHECK(e.ret==expected && e.command==command->commandId());
            if(route==List){CHECK(e.lanCount==(success && mode==COM_CONNECT_LAN?state.listCount:0));CHECK(e.wanCount==(success && mode==COM_CONNECT_WAN?state.listCount:0));CHECK(state.listFrees==int(success));if(success)CHECK(e.printingTime==.5);}
            if(route==Thumb){CHECK(e.bytes==(success?state.bytes:std::vector<char>{}));CHECK(static_cast<ComGetGcodeThumb *>(command.get())->thumbData().empty());CHECK(state.fileFrees==int(success));}
            if(route==Videos){CHECK(e.videos==(success && supported?state.listCount:0));CHECK(state.videoFrees==int(success && supported));if(success && supported)CHECK(e.width==1920);}
            if(route==DeleteVideo && supported)CHECK(state.jobIds==std::vector<std::string>({"job-1","job-2"}));
            if(route==Detail)CHECK(e.pid==173 && e.fraction==.375 && state.detailFrees==2);
        }
        auto progress=select(*conn,COM_SEND_GCODE_PROGRESS_EVENT);CHECK(progress.size()==(route==Send && mode==COM_CONNECT_LAN && success?2u:0u));
        for(unsigned i=0;i<progress.size();++i)CHECK(progress[i].command==command->commandId() && progress[i].now==(i?100:10) && progress[i].total==100);
        finishCase("typed command completion and payload ownership for both modes and failures");
    }
}
void cancellation(fnet::FlashNetworkIntfc &network)
{
    for(bool active:{false,true}){
        state.reset();auto conn=make(COM_CONNECT_LAN,network);std::mutex mutex;std::condition_variable condition;bool entered=false,released=false;
        state.send=[&](const auto &){if(!active)return;std::unique_lock<std::mutex> lock(mutex);entered=true;condition.notify_all();condition.wait(lock,[&]{return released;});};
        state.progress={{10,100},{100,100}};auto send=std::make_shared<ComSendGcode>(sendData());bool stopped=false;
        conn->putCommand(send);conn->putCommand(std::make_shared<Stop>(*conn,stopped));bool found=false,didEnter=true;
        if(!active)found=conn->abortSendGcode(send->commandId());conn->start();
        if(active){std::unique_lock<std::mutex> lock(mutex);didEnter=condition.wait_for(lock,10s,[&]{return entered;});if(didEnter){found=conn->abortSendGcode(send->commandId());conn->disconnect(1);}released=true;condition.notify_all();}
        conn->finish();CHECK(didEnter && found && stopped==!active);checkEvents(*conn,true,COM_OK);
        auto sent=select(*conn,COM_SEND_GCODE_FINISH_EVENT);CHECK(sent.size()==1 && sent[0].ret==COM_ABORTED_BY_USER && sent[0].command==send->commandId());
        CHECK(state.callbackResults==std::vector<int>{1} && select(*conn,COM_SEND_GCODE_PROGRESS_EVENT).size()==1);
        CHECK(!conn->abortSendGcode(send->commandId()));finishCase("queued and active cancellation with stable queue membership");
    }
}
void polling(fnet::FlashNetworkIntfc &network)
{
    state.reset();auto conn=make(COM_CONNECT_LAN,network);conn->stopOnDetail=true;auto began=std::chrono::steady_clock::now();conn->start();conn->finish();
    checkEvents(*conn,true,COM_OK);auto found=select(*conn,COM_DEV_DETAIL_UPDATE_EVENT);CHECK(found.size()==1 && found[0].command!=ComInvalidCommandId);
    CHECK(found[0].pid==173 && found[0].fraction==.375);CHECK(state.calls==3 && state.detailFrees==2 && state.productFrees==1);
    CHECK(std::chrono::steady_clock::now()-began>=3s && conn->isDisconnect());finishCase("real idle detail polling interval and shutdown");
}
}
int main(int argc,char **argv)
{
    wxApp::SetInstance(new wxAppConsole);if(!wxEntryStart(argc,argv))return 2;int result=0;
    try{CHECK(wxTheApp->CallOnInit());const fnet_log_settings_t settings{nullptr,0,FNET_LOG_LEVEL_OFF};fnet::FlashNetworkIntfc network(nullptr,nullptr,settings);managerNetwork=&network;
        WanDevTokenMgr::inst()->initalize({3600,"access-connection","refresh-connection",time(nullptr)},&network);
        allocationFailures(network);lifecycle(network);initialization(network);errors(network);queue(network);events(network);cancellation(network);polling(network);
        state.reset();delete WanDevTokenMgr::inst();destroySingletons();managerNetwork=nullptr;std::printf("PASS connection cases=%u assertions=%u\n",cases,assertions);
    }catch(const std::exception &error){std::fflush(stdout);std::fprintf(stderr,"FAIL connection: %s\n",error.what());result=1;}
    wxEntryCleanup();return result;
}
