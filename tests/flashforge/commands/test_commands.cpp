// Reconstructed contract tests for the unchanged production command header.
#include "fixture.hpp"
#include "allocation_fault.hpp"
#include "ComCommand.hpp"
#include <wx/app.h>
#include <memory>
#include <cstring>
#include <utility>
#include <typeinfo>

namespace {
using namespace Slic3r::GUI;
using namespace fixture;
using Command = std::unique_ptr<ComCommand>;
const std::vector<std::pair<int,ComErrno>> errors{
    {FNET_OK,COM_OK},{FNET_ERROR,COM_ERROR},{FNET_ABORTED_BY_CALLBACK,COM_ABORTED_BY_USER},
    {FNET_DIVICE_IS_BUSY,COM_DEVICE_IS_BUSY},{FNET_GCODE_NOT_FOUND,COM_GCODE_NOT_FOUND},
    {FNET_VERIFY_LAN_DEV_FAILED,COM_VERIFY_LAN_DEV_FAILED},{FNET_UNAUTHORIZED,COM_UNAUTHORIZED},
    {FNET_INVALID_VALIDATION,COM_INVALID_VALIDATION},{FNET_DEVICE_HAS_BEEN_BOUND,COM_DEVICE_HAS_BEEN_BOUND},
    {FNET_ABORT_AI_JOB_FAILED,COM_ABORT_AI_JOB_FAILED},{FENT_AI_JOB_NOT_ENOUGH_POINTS,COM_AI_JOB_NOT_ENOUGH_POINTS},
    {FNET_NO_EXISTING_AI_MODEL_JOB,COM_NO_EXISTING_AI_MODEL_JOB},{FNET_INPUT_FAILED_THE_REVIEW,COM_INPUT_FAILED_THE_REVIEW},
    {FNET_PRINT_LIST_MODEL_COUNT_EXCEEDED,COM_PRINT_LIST_MODEL_COUNT_EXCEEDED},{FNET_CONN_SEND_ERROR,COM_CONN_SEND_ERROR},
    {777777,COM_ERROR}};
com_command_exec_data_t context(fnet::FlashNetworkIntfc &network,ComConnectMode mode)
{ return {mode,&network,"192.0.2.17",2345,"serial-command","check-command","client-command","token-command","device-command","topic-command"}; }
void lanRoute(int timeout=ComTimeoutLanA)
{ CHECK(state.route=="lan" && state.calls==1 && state.wanCalls==0); CHECK(state.arguments.size()>=3);
  CHECK(state.arguments[0]=="192.0.2.17" && state.arguments[1]=="serial-command" && state.arguments[2]=="check-command");
  CHECK(state.port==2345 && state.timeout==timeout); }
void cloudRoute(int timeout=ComTimeoutWanA)
{ CHECK(state.route=="cloud" && state.calls==1); CHECK(state.arguments==std::vector<std::string>({"client-command","token-command","device-command"})); CHECK(state.timeout==timeout); }
void wanRoute() { CHECK(state.route=="wan" && state.arguments==std::vector<std::string>{"topic-command"} && state.wanCalls==1); }

std::vector<com_material_mapping_t> mappings()
{ return {{2,3,"material-a","#123456","#654321"},{7,9,"material-b","#abcdef","#fedcba"}}; }
void mappingCheck(const fnet_material_mapping_t *items,int count)
{
    CHECK(count==2 && items); CHECK(items[0].toolId==2 && items[0].slotId==3);
    CHECK(std::string(items[0].materialName)=="material-a");
    CHECK(std::string(items[0].toolMaterialColor)=="#123456" && std::string(items[0].slotMaterialColor)=="#654321");
    CHECK(items[1].toolId==7 && items[1].slotId==9 && std::string(items[1].materialName)=="material-b");
}
com_local_job_data_t jobData()
{ return {"original-file.gcode",true,false,true,false,true,false,mappings()}; }
com_send_gcode_data_t sendData()
{ return {"original-path.gcode","original-thumb.png","original-destination.gcode",true,false,true,false,true,false,mappings()}; }

std::vector<std::function<Command()>> factories()
{
    return {
        [] { state.temp=[](const auto &v){CHECK(v.platformTemp==11 && v.rightTemp==22 && v.leftTemp==33 && v.chamberTemp==44);CHECK(v.nozzlesCnt==0 && v.nozzlesTemp==nullptr);}; return Command(new ComTempCtrl(11,22,33,44)); },
        [] { state.temp=[](const auto &v){CHECK(v.nozzlesCnt==3 && v.nozzlesTemp[0]==12 && v.nozzlesTemp[1]==34 && v.nozzlesTemp[2]==56);}; auto p=new ComTempCtrl(11,22,33,44); std::vector<double> v{12,34,56};p->addNozzlesTemp(v);v.assign(100,99);return Command(p); },
        [] { std::string s="light-original-long-string";auto p=new ComLightCtrl(s);s="changed";state.light=[](const auto &v){CHECK(std::string(v.lightStatus)=="light-original-long-string");};return Command(p); },
        [] { std::string a="internal-original-long",b="external-original-long";auto p=new ComAirFilterCtrl(a,b);a=b="changed";state.air=[](const auto &v){CHECK(std::string(v.internalFanStatus)=="internal-original-long" && std::string(v.externalFanStatus)=="external-original-long");};return Command(p); },
        [] { std::string a="clear-original-long-string";auto p=new ComClearFanCtrl(a);a="changed";state.clear=[](const auto &v){CHECK(std::string(v.clearFanStatus)=="clear-original-long-string");};return Command(p); },
        [] { std::string a="move-axis-original";auto p=new ComMoveCtrl(a,-12.5);a="changed";state.move=[](const auto &v){CHECK(std::string(v.axis)=="move-axis-original" && v.delta==-12.5);};return Command(p); },
        [] { std::string a="extrude-axis-original";auto p=new ComExtrudeCtrl(a,4.25);a="changed";state.extrude=[](const auto &v){CHECK(std::string(v.axis)=="extrude-axis-original" && v.delta==4.25);};return Command(p); },
        [] { return Command(new ComHomingCtrl); },
        [] { state.station=[](const auto &v){CHECK(v.slotId==7 && v.action==12);};return Command(new ComMatlStationCtrl(7,12)); },
        [] { state.independent=[](const auto &v){CHECK(v.action==23);};return Command(new ComIndepMatlCtrl(23)); },
        [] { state.print=[](const auto &v){CHECK(v.zAxisCompensation==1.5 && v.printSpeedAdjust==2.5 && v.coolingFanSpeed==3.5 && v.coolingFanLeftSpeed==4.5 && v.chamberFanSpeed==5.5);};return Command(new ComPrintCtrl(1.5,2.5,3.5,4.5,5.5)); },
        [] { std::string a="job-original-long",b="action-original-long";auto p=new ComJobCtrl(a,b);a=b="changed";state.jobControl=[](const auto &v){CHECK(std::string(v.jobId)=="job-original-long" && std::string(v.action)=="action-original-long");};return Command(p); },
        [] { std::string a="state-action-original";auto p=new ComStateCtrl(a);a="changed";state.stateControl=[](const auto &v){CHECK(std::string(v.action)=="state-action-original");};return Command(p); },
        [] { std::string a="error-action-original",b="error-code-original";auto p=new ComErrorCodeCtrl(a,b);a=b="changed";state.error=[](const auto &v){CHECK(std::string(v.action)=="error-action-original" && std::string(v.errorCode)=="error-code-original");};return Command(p); },
        [] { std::string a="plate-action-original";auto p=new ComPlateDetectCtrl(a);a="changed";state.plate=[](const auto &v){CHECK(std::string(v.action)=="plate-action-original");};return Command(p); },
        [] { std::string a="first-layer-original";auto p=new ComFirstLayerDetectCtrl(a);a="changed";state.firstLayer=[](const auto &v){CHECK(std::string(v.action)=="first-layer-original");};return Command(p); },
        [] { std::string a="camera-action-original";auto p=new ComCameraStreamCtrl(a);a="changed";state.camera=[](const auto &v){CHECK(std::string(v.action)=="camera-action-original");};return Command(p); },
        [] { std::string a="station-material-original",b="station-color-original";auto p=new ComMatlStationConfig(17,a,b);a=b="changed";state.stationConfig=[](const auto &v){CHECK(v.slotId==17 && std::string(v.materialName)=="station-material-original" && std::string(v.materialColor)=="station-color-original");};return Command(p); },
        [] { std::string a="independent-material-original",b="independent-color-original";auto p=new ComIndepMatlConfig(a,b);a=b="changed";state.independentConfig=[](const auto &v){CHECK(std::string(v.materialName)=="independent-material-original" && std::string(v.materialColor)=="independent-color-original");};return Command(p); },
    };
}

void controls(fnet::FlashNetworkIntfc &network)
{
    for(auto mode:{COM_CONNECT_LAN,COM_CONNECT_WAN})for(auto error:errors)for(auto make:factories()) {
        state.reset();state.result=error.first;state.wanResult=error.second;auto command=make();
        bool unsupported=mode==COM_CONNECT_LAN && dynamic_cast<ComCameraStreamCtrl *>(command.get());
        CHECK(command->exec(context(network,mode))==(unsupported?COM_UNSUPPORTED:error.second));
        if(unsupported)CHECK(state.calls==0 && state.wanCalls==0);else if(mode==COM_CONNECT_LAN)lanRoute();else wanRoute();
        finishCase("control copies caller input, preserves wire fields and routes every error");
    }
    state.reset();ComTempCtrl temperature(1,2,3,4);temperature.addNozzlesTemp({});
    state.temp=[](const auto &v){CHECK(v.nozzlesCnt==0);};CHECK(temperature.exec(context(network,COM_CONNECT_LAN))==COM_OK);
    ComHomingCtrl one,two;ComMoveCtrl other("x",1);CHECK(one.commandId()!=two.commandId());
    CHECK(one.isDup(&two));CHECK(!one.isDup(&other));finishCase("base command identity and empty nozzle list");
}

void constructorFailures()
{
    state.reset();
    const std::string a(160,'a'),b(161,'b');
    auto job=jobData();auto send=sendData();
    const std::vector<std::function<Command()>> constructors{
        []{return Command(new ComGetDevProduct);},[]{return Command(new ComGetDevDetail);},
        []{return Command(new ComGetDevProductDetail);},[]{return Command(new ComGetDevGcodeList);},
        [&]{return Command(new ComGetGcodeThumb(a));},[]{return Command(new ComGetTimeLapseVideoList);},
        [&]{return Command(new ComDeleteTimeLapseVideo({a,b}));},[&]{return Command(new ComStartJob(job));},
        [&]{return Command(new ComSendGcode(send));},[]{return Command(new ComTempCtrl(1,2,3,4));},
        [&]{return Command(new ComLightCtrl(a));},[&]{return Command(new ComAirFilterCtrl(a,b));},
        [&]{return Command(new ComClearFanCtrl(a));},[&]{return Command(new ComMoveCtrl(a,1));},
        [&]{return Command(new ComExtrudeCtrl(a,1));},[]{return Command(new ComHomingCtrl);},
        []{return Command(new ComMatlStationCtrl(1,2));},[]{return Command(new ComIndepMatlCtrl(1));},
        []{return Command(new ComPrintCtrl(1,2,3,4,5));},[&]{return Command(new ComJobCtrl(a,b));},
        [&]{return Command(new ComStateCtrl(a));},[&]{return Command(new ComErrorCodeCtrl(a,b));},
        [&]{return Command(new ComPlateDetectCtrl(a));},[&]{return Command(new ComFirstLayerDetectCtrl(a));},
        [&]{return Command(new ComCameraStreamCtrl(a));},[&]{return Command(new ComMatlStationConfig(1,a,b));},
        [&]{return Command(new ComIndepMatlConfig(a,b));},
    };
    for(const auto &make:constructors){
        bool completed=false;unsigned rejected=0;
        for(std::size_t index=0;index<100 && !completed;++index){
            bool threw=false;auto before=allocation_fault::outstanding();allocation_fault::arm(index);
            try{auto command=make();}catch(const std::bad_alloc &){threw=true;}
            auto fault=allocation_fault::disarm();CHECK(threw==fault.triggered);
            CHECK(allocation_fault::outstanding()==before);
            if(threw)++rejected;else completed=true;
        }
        CHECK(completed && rejected>0);finishCase("constructor allocation sweep releases partial ordinary allocations");
    }
}

void firstWanSingletonFailure(fnet::FlashNetworkIntfc &network)
{
    state.reset();state.job=[](const auto &){};state.failAllocationAfterJobResult=true;
    ComStartJob command(jobData());bool failed=false;
    try{command.exec(context(network,COM_CONNECT_WAN));}catch(const std::bad_alloc &){failed=true;}
    auto fault=allocation_fault::disarm();CHECK(failed && fault.triggered && state.jobFrees==1 && state.liveJobResult==nullptr);
    finishCase("first WAN singleton allocation failure releases successful cloud job result");
}

void exceptionLifetimes(fnet::FlashNetworkIntfc &network)
{
    state.reset();ComHomingCtrl base;bool failed=false;
    try{base.isDup(nullptr);}catch(const std::bad_typeid &){failed=true;}
    CHECK(failed);finishCase("polymorphic typeid reports null duplicate operand");
    state.reset();state.throwBeforeThumbResult=true;ComGetGcodeThumb thumb("thumb");failed=false;
    try{thumb.exec(context(network,COM_CONNECT_LAN));}catch(const InjectedFailure &){failed=true;}
    CHECK(failed && state.fileFrees==0);finishCase("thumbnail boundary exception propagates before result ownership");
    state.reset();ComDeleteTimeLapseVideo deletion({"job-one","job-two"});failed=false;allocation_fault::arm(0);
    try{deletion.exec(context(network,COM_CONNECT_WAN));}catch(const std::bad_alloc &){failed=true;}
    auto fault=allocation_fault::disarm();CHECK(failed && fault.triggered && state.calls==0);
    finishCase("deletion pointer-vector allocation failure prevents network call");
    state.reset();state.throwDeletingVideos=true;failed=false;
    try{deletion.exec(context(network,COM_CONNECT_WAN));}catch(const InjectedFailure &){failed=true;}
    CHECK(failed && state.jobIds==std::vector<std::string>({"job-one","job-two"}));finishCase("deletion boundary exception unwinds temporary pointer vector");
    state.reset();state.job=[](const auto &){throw InjectedFailure{};};ComStartJob before(jobData());failed=false;
    try{before.exec(context(network,COM_CONNECT_WAN));}catch(const InjectedFailure &){failed=true;}
    CHECK(failed && state.jobFrees==0);finishCase("cloud add-job exception before result allocation propagates");
    state.reset();int callbacks=0;state.job=[&](const auto &){if(++callbacks==2)throw InjectedFailure{};};ComStartJob after(jobData());failed=false;
    try{after.exec(context(network,COM_CONNECT_WAN));}catch(const InjectedFailure &){failed=true;}
    CHECK(failed && callbacks==2 && state.jobFrees==1 && state.liveJobResult==nullptr);finishCase("WAN send exception releases cloud job result");
}

void retrieval(fnet::FlashNetworkIntfc &network)
{
    for(auto mode:{COM_CONNECT_LAN,COM_CONNECT_WAN})for(auto error:errors) {
        auto data=context(network,mode);
        state.reset();state.result=error.first;ComGetDevProduct product;CHECK(product.devProduct()==nullptr);
        CHECK(product.exec(data)==(mode==COM_CONNECT_WAN?COM_UNSUPPORTED:error.second));
        if(mode==COM_CONNECT_LAN){lanRoute();if(error.first==FNET_OK){CHECK(product.devProduct()==state.lastProduct);CHECK(product.devProduct()->externalFanCtrlState==6);network.freeDevProduct(product.devProduct());}}
        else CHECK(state.calls==0);finishCase("product getters and unsupported mode");
        state.reset();state.result=error.first;ComGetDevDetail detail;CHECK(detail.devDetail()==nullptr);
        CHECK(detail.exec(data)==(mode==COM_CONNECT_WAN?COM_UNSUPPORTED:error.second));
        if(mode==COM_CONNECT_LAN){lanRoute();if(error.first==FNET_OK){CHECK(detail.devDetail()==state.lastDetail && detail.devDetail()->pid==173);network.freeDevDetail(detail.devDetail());}}
        else CHECK(state.calls==0);finishCase("detail getters and unsupported mode");
        state.reset();state.result=error.first;ComGetDevProductDetail pair;
        CHECK(pair.devProduct()==nullptr && pair.devDetail()==nullptr);
        CHECK(pair.exec(data)==(mode==COM_CONNECT_LAN?COM_UNSUPPORTED:error.second));
        if(mode==COM_CONNECT_WAN){cloudRoute(ComTimeoutWanB);if(error.first==FNET_OK){CHECK(pair.devProduct()==state.lastProduct && pair.devDetail()==state.lastDetail);network.freeDevProduct(pair.devProduct());network.freeDevDetail(pair.devDetail());}}
        else CHECK(state.calls==0);finishCase("cloud product/detail result ownership");
        for(int count:{0,2}) {
            state.reset();state.result=error.first;state.listCount=count;ComGetDevGcodeList list;
            CHECK(list.lanGcodeList().gcodeDatas==nullptr && list.wanGcodeList().gcodeDatas==nullptr);
            CHECK(list.exec(data)==error.second);
            auto result=mode==COM_CONNECT_LAN?list.lanGcodeList():list.wanGcodeList();
            auto unused=mode==COM_CONNECT_LAN?list.wanGcodeList():list.lanGcodeList();
            CHECK(unused.gcodeCnt==0 && unused.gcodeDatas==nullptr);
            CHECK(result.gcodeCnt==(error.first==FNET_OK?count:0));
            if(error.first==FNET_OK){CHECK(result.gcodeDatas==state.lastList);if(count)CHECK(result.gcodeDatas[0].printingTime==.5);network.freeGcodeList(result.gcodeDatas,count);}
            if(mode==COM_CONNECT_LAN)lanRoute();else cloudRoute();finishCase("LAN/cloud list payload and empty results");
            state.reset();state.result=error.first;state.listCount=count;ComGetTimeLapseVideoList videos;
            CHECK(videos.wanTimeLapseVideoList().videoCnt==0 && videos.wanTimeLapseVideoList().videoDatas==nullptr);
            CHECK(videos.exec(data)==(mode==COM_CONNECT_LAN?COM_UNSUPPORTED:error.second));
            if(mode==COM_CONNECT_WAN){cloudRoute();CHECK(state.limit==15);auto v=videos.wanTimeLapseVideoList();if(error.first==FNET_OK){CHECK(v.videoCnt==count && v.videoDatas==state.lastVideos);if(count)CHECK(v.videoDatas[0].width==1920);network.freeTimeLapseVideoList(v.videoDatas,count);}}
            else CHECK(state.calls==0);finishCase("video request limit and owned output");
        }
    }
}

void thumbsAndDeletion(fnet::FlashNetworkIntfc &network)
{
    for(auto mode:{COM_CONNECT_LAN,COM_CONNECT_WAN})for(auto error:errors)for(bool empty:{false,true}) {
        state.reset();state.result=error.first;if(empty)state.bytes.clear();std::string source="original-thumb-name-or-url";
        ComGetGcodeThumb thumb(source);source="changed";CHECK(thumb.thumbData().empty());CHECK(thumb.exec(context(network,mode))==error.second);
        CHECK(thumb.thumbData()==(error.first==FNET_OK?state.bytes:std::vector<char>{}));CHECK(state.fileFrees==int(error.first==FNET_OK));
        if(mode==COM_CONNECT_LAN){lanRoute(ComTimeoutLanB);CHECK(state.arguments[3]=="original-thumb-name-or-url");}
        else{CHECK(state.route=="download" && state.arguments==std::vector<std::string>{"original-thumb-name-or-url"});CHECK(state.timeout==ComTimeoutWanB && state.connectTimeout==ComTimeoutWanB);}
        finishCase("thumbnail byte fidelity, error handling and result release");
        state.reset();state.result=error.first;std::vector<std::string> ids=empty?std::vector<std::string>{}:std::vector<std::string>{"job-a","job-b"};auto expected=ids;
        ComDeleteTimeLapseVideo deletion(ids);ids.assign(100,"changed");CHECK(deletion.exec(context(network,mode))==(mode==COM_CONNECT_LAN?COM_UNSUPPORTED:error.second));
        if(mode==COM_CONNECT_WAN){CHECK(state.jobIds==expected);CHECK(state.arguments==std::vector<std::string>({"client-command","token-command"}));CHECK(state.timeout==ComTimeoutWanA);}
        else CHECK(state.calls==0);finishCase("video deletion owns job identifiers and preserves empty input");
    }
    state.reset();state.failAllocationAfterFileResult=true;ComGetGcodeThumb thumb("name");bool failed=false;
    try{thumb.exec(context(network,COM_CONNECT_LAN));}catch(const std::bad_alloc &){failed=true;}
    auto fault=allocation_fault::disarm();CHECK(failed && fault.triggered && state.fileFrees==1);finishCase("thumbnail allocation failure releases original file result");
}

void jobs(fnet::FlashNetworkIntfc &network)
{
    for(auto mode:{COM_CONNECT_LAN,COM_CONNECT_WAN})for(auto error:errors) {
        state.reset();state.result=error.first;state.wanResult=COM_DEVICE_IS_BUSY;
        auto source=jobData();ComStartJob command(source);source.fileName="changed";source.materialMappings.clear();
        int callbacks=0;
        state.job=[&](const auto &v){CHECK(std::string(v.fileName)=="original-file.gcode");CHECK(v.printNow && !v.levelingBeforePrint && v.flowCalibration && !v.firstLayerInspection && v.timeLapseVideo && !v.useMatlStation);mappingCheck(v.materialMappings,v.gcodeToolCnt);
            if(callbacks++==0)CHECK(v.jobId==nullptr && v.thumbUrl==nullptr);else CHECK(v.jobId && v.thumbUrl);};
        auto expected=mode==COM_CONNECT_WAN && error.first==FNET_OK?COM_DEVICE_IS_BUSY:error.second;
        CHECK(command.exec(context(network,mode))==expected);
        CHECK(callbacks==(mode==COM_CONNECT_WAN && error.first==FNET_OK?2:1));
        if(mode==COM_CONNECT_LAN)lanRoute();else{CHECK(state.jobFrees==int(error.first==FNET_OK));CHECK(state.initialCloudArguments==std::vector<std::string>({"client-command","token-command","device-command"}));if(error.first==FNET_OK)wanRoute();}
        finishCase("start-job maps fields and transfers cloud result through WAN send before RAII release");
    }
}

struct Progress { int id, command; double now,total; };
class Sink:public wxEvtHandler {
public:
    std::vector<Progress> events;bool throwNext=false;
    void QueueEvent(wxEvent *raw) override {
        std::unique_ptr<wxEvent> owner(raw);
        if(throwNext){throwNext=false;throw InjectedFailure{};}
        auto *event=dynamic_cast<ComSendGcodeProgressEvent *>(raw);CHECK(event!=nullptr);
        events.push_back({event->id,event->commandId,event->now,event->total});
    }
};

void sends(fnet::FlashNetworkIntfc &network)
{
    for(auto mode:{COM_CONNECT_LAN,COM_CONNECT_WAN})for(auto error:errors) {
        state.reset();state.result=error.first;auto source=sendData();ComSendGcode command(source);source.gcodeFilePath="changed";source.materialMappings.clear();Sink sink;command.setConectionData(71,&sink);
        state.send=[](const auto &v){CHECK(std::string(v.gcodeFilePath)=="original-path.gcode" && std::string(v.thumbFilePath)=="original-thumb.png" && std::string(v.gcodeDstName)=="original-destination.gcode");CHECK(v.printNow && !v.levelingBeforePrint && v.flowCalibration && !v.firstLayerInspection && v.timeLapseVideo && !v.useMatlStation);mappingCheck(v.materialMappings,v.gcodeToolCnt);};
        state.progress={{1,40},{2,40},{0,0},{100,100}};
        CHECK(command.exec(context(network,mode))==(mode==COM_CONNECT_WAN?COM_UNSUPPORTED:error.second));
        if(mode==COM_CONNECT_LAN){lanRoute(ComTimeoutLanB);if(error.first==FNET_OK){CHECK(sink.events.size()==2);CHECK(sink.events[0].now==2 && sink.events[0].total==40);CHECK(sink.events[1].now==100);for(auto e:sink.events)CHECK(e.id==71 && e.command==command.commandId());}else CHECK(sink.events.empty());}
        else CHECK(state.calls==0);finishCase("send-G-code field fidelity, threshold, zero total and completion error");
    }
    state.reset();ComSendGcode command(sendData());fnet_send_gcode_data_t wire{};state.send=[&](const auto &v){wire=v;};
    CHECK(command.exec(context(network,COM_CONNECT_LAN))==COM_OK);CHECK(wire.callback && wire.callbackData==&command);
    CHECK(wire.callback(1,1,wire.callbackData)==0); // no event recipient
    Sink sink;command.setConectionData(72,&sink);CHECK(wire.callback(1,40,wire.callbackData)==0 && sink.events.empty());
    allocation_fault::arm(0);bool failed=false;
    try{wire.callback(1,2,wire.callbackData);}catch(const std::bad_alloc &){failed=true;}
    auto fault=allocation_fault::disarm();CHECK(failed && fault.triggered && sink.events.empty());
    CHECK(wire.callback(1,2,wire.callbackData)==0 && sink.events.size()==1);
    sink.throwNext=true;failed=false;try{wire.callback(3,4,wire.callbackData);}catch(const InjectedFailure &){failed=true;}
    CHECK(failed);CHECK(wire.callback(3,4,wire.callbackData)==0 && sink.events.size()==2);
    command.abort();CHECK(wire.callback(0,0,wire.callbackData)==1);CHECK(wire.callback(1,1,wire.callbackData)==1);
    finishCase("progress state survives failed allocation/delivery and atomic cancellation reaches callback");
    state.reset();ComSendGcode queued(sendData());Sink events;queued.setConectionData(99,&events);queued.abort();state.send=[](const auto &){};state.progress={{1,100},{100,100}};
    CHECK(queued.exec(context(network,COM_CONNECT_LAN))==COM_ABORTED_BY_USER);CHECK(state.callbackResults==std::vector<int>{1});finishCase("already-cancelled send stops at first network progress callback");
    state.reset();ComSendGcode delivered(sendData());wxEvtHandler actual;std::vector<Progress> received;
    actual.Bind(COM_SEND_GCODE_PROGRESS_EVENT,[&](ComSendGcodeProgressEvent &event){received.push_back({event.id,event.commandId,event.now,event.total});});
    delivered.setConectionData(123,&actual);state.send=[](const auto &){};state.progress={{10,100},{100,100}};
    CHECK(delivered.exec(context(network,COM_CONNECT_LAN))==COM_OK);CHECK(received.empty());wxTheApp->ProcessPendingEvents();
    CHECK(received.size()==2 && received[0].id==123 && received[1].command==delivered.commandId());finishCase("actual wx event ownership and pending delivery");
}
}

int main(int argc,char **argv)
{
    wxApp::SetInstance(new wxAppConsole);if(!wxEntryStart(argc,argv))return 2;int result=0;
    try{
        CHECK(wxTheApp->CallOnInit());const fnet_log_settings_t settings{nullptr,0,FNET_LOG_LEVEL_OFF};
        fnet::FlashNetworkIntfc network(nullptr,nullptr,settings);managerNetwork=&network;
        constructorFailures();firstWanSingletonFailure(network);controls(network);retrieval(network);thumbsAndDeletion(network);jobs(network);sends(network);exceptionLifetimes(network);
        state.reset();destroySingletons();managerNetwork=nullptr;
        std::printf("PASS commands cases=%u assertions=%u\n",cases,assertions);
    }catch(const std::exception &error){std::fflush(stdout);std::fprintf(stderr,"FAIL commands: %s\n",error.what());result=1;}
    wxEntryCleanup();return result;
}
