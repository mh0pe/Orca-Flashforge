#include "fixture.hpp"
#include "allocation_fault.hpp"
#include "MultiComHelper.hpp"
#include "MultiComEvent.hpp"
#include "WanDevTokenMgr.hpp"
#include <wx/app.h>
#include <chrono>
#include <thread>
#include <set>
namespace {
using namespace Slic3r::GUI;
using namespace helper_fixture;
using namespace std::chrono_literals;
constexpr int timeout=4173;
constexpr long long requestedId=0x123456789abcdefLL;
constexpr long long pipelineId=0x23456789abcdef0LL;
const std::vector<std::pair<int,ComErrno>> results{{FNET_OK,COM_OK},{FNET_ERROR,COM_ERROR},
    {FNET_UNAUTHORIZED,COM_UNAUTHORIZED},{FNET_ABORTED_BY_CALLBACK,COM_ABORTED_BY_USER}};

void login(MultiComHelper &helper)
{
    std::string client="helper-client-original",uid="helper-user-original";
    helper.loginInit(client,uid);
    client.assign(300,'x');uid.assign(300,'y');
}
void context(const Call &call,const std::string &operation)
{
    CHECK(call.operation==operation && call.timeout==timeout);
    CHECK(call.arguments.size()>=2 && call.arguments[0]=="helper-client-original" && call.arguments[1]=="helper-token");
    CHECK(!call.nullArguments[0] && !call.nullArguments[1]);
}
int progress(long long,long long,void *){return 3;}
enum Op {SignOut,Points,Upload,Pipeline,StartModel,ModelState,AbortModel,ExistingModel,
         StartImage,StartText,StartTextImage,StateImage,StateText,StateTextImage,AbortImage,AbortText,AbortTextImage};
bool isState(Op op){return op==ModelState || op==StateImage || op==StateText || op==StateTextImage;}
bool hasResult(Op op){return op!=SignOut && op!=AbortModel && op!=AbortImage && op!=AbortText && op!=AbortTextImage;}
void synchronous(fnet::FlashNetworkIntfc &network,Op op,bool available,int fnetCode,ComErrno expected,int count)
{
    reset();state.result=fnetCode;state.count=count;managerNetwork=available?&network:nullptr;
    com_user_ai_points_info_t points{-91,-92,-93,-94,-95,-96,-97};
    com_ai_job_pipeline_info_t pipeline{-91,-92};
    com_ai_model_job_result_t model{-91,-92,-93,-94,false};
    com_ai_model_job_state_t modelState{-91,-92,-93,-94,{{"old-type","old-url"}},"old-external"};
    com_ai_general_job_result_t general{-91,-92,-93,-94,-95};
    com_ai_general_job_state_t generalState{-91,-92,-93,-94,{{"old-content","old-url"}},"old-external"};
    std::string url="old-url";int callbackMarker=17;ComErrno actual=COM_ERROR;
    {
        MultiComHelper helper;login(helper);
        switch(op){
        case SignOut:actual=helper.singOut(timeout);break;
        case Points:actual=helper.getUserAiPointsInfo(points,timeout);break;
        case Upload:actual=helper.uploadAiImageClound("image-path","save-name",url,progress,&callbackMarker,timeout);break;
        case Pipeline:actual=helper.createAiJobPipeline("entry-type",pipeline,timeout);break;
        case StartModel:actual=helper.startAiModelJob(13,pipelineId,"image-url","result-format",model,timeout);break;
        case ModelState:actual=helper.getAiModelJobState(requestedId,modelState,timeout);break;
        case AbortModel:actual=helper.abortAiModelJob(requestedId,timeout);break;
        case ExistingModel:actual=helper.getExistingAiModelJob(model,timeout);break;
        case StartImage:actual=helper.startAiImg2imgJob(14,pipelineId,"image-url",general,timeout);break;
        case StartText:actual=helper.startAiTxt2txtJob(15,pipelineId,"prompt-text",general,timeout);break;
        case StartTextImage:actual=helper.startAiTxt2imgJob(16,pipelineId,"prompt-text",general,timeout);break;
        case StateImage:actual=helper.getAiImg2imgJobState(requestedId,generalState,timeout);break;
        case StateText:actual=helper.getAiTxt2txtJobState(requestedId,generalState,timeout);break;
        case StateTextImage:actual=helper.getAiTxt2imgJobState(requestedId,generalState,timeout);break;
        case AbortImage:actual=helper.abortAiImg2imgJob(requestedId,timeout);break;
        case AbortText:actual=helper.abortAiTxt2txtJob(requestedId,timeout);break;
        case AbortTextImage:actual=helper.abortAiTxt2imgJob(requestedId,timeout);break;
        }
    }
    CHECK(actual==(available?expected:COM_ERROR));
    CHECK(state.calls.size()==unsigned(available));
    bool success=available && fnetCode==FNET_OK;
    CHECK(state.frees==unsigned(success && hasResult(op)));
    if(available){
        const auto &call=state.calls[0];
        if(op==SignOut)CHECK(call.operation=="sign-out" && call.arguments==std::vector<std::string>{"helper-token"} && call.timeout==timeout);
        else{
            static const char *names[]={"sign-out","points","upload","pipeline","start-model","model-state","abort-model","existing-model",
                "start-image","start-text","start-text-image","state-image","state-text","state-text-image","abort-image","abort-text","abort-text-image"};
            context(call,names[op]);
            if(op==Upload){CHECK(call.arguments==std::vector<std::string>({"helper-client-original","helper-token","helper-user-original","image-path","save-name"}));CHECK(call.callback==progress && call.callbackData==&callbackMarker);}
            if(op==Pipeline)CHECK(call.arguments[2]=="entry-type");
            if(op==StartModel)CHECK(call.supplier==13 && call.pipeline==pipelineId && call.arguments[2]=="image-url" && call.arguments[3]=="result-format");
            if(op==StartImage)CHECK(call.supplier==14 && call.pipeline==pipelineId && call.arguments[2].empty() && call.arguments[3]=="image-url");
            if(op==StartText || op==StartTextImage)CHECK(call.supplier==(op==StartText?15:16) && call.pipeline==pipelineId && call.arguments[2]=="prompt-text" && call.arguments[3].empty());
            if(isState(op) || op==AbortModel || op==AbortImage || op==AbortText || op==AbortTextImage)CHECK(call.id==requestedId);
        }
    }
    if(op==Points){
        if(success)CHECK(points.totalPoints==101 && points.modelGenPoints==202 && points.img2imgPoints==303 && points.txt2txtPoints==404 && points.txt2imgPoints==505 && points.remainingFreeCount==606 && points.freeRetriesPerProcess==707);
        else CHECK(points.totalPoints==-91 && points.modelGenPoints==-92 && points.img2imgPoints==-93 && points.txt2txtPoints==-94 && points.txt2imgPoints==-95 && points.remainingFreeCount==-96 && points.freeRetriesPerProcess==-97);
    }
    if(op==Upload)CHECK(url==(success?std::string(160,'u'):"old-url"));
    if(op==Pipeline)CHECK(pipeline.id==(success?0x123456789LL:-91) && pipeline.isFree==(success?7:-92));
    if(op==StartModel || op==ExistingModel){
        if(success)CHECK(model.status==3 && model.jobId==0x23456789aLL && model.posInQueue==17 && model.queueLength==21 && model.isOldJob);
        else CHECK(model.status==-91 && model.jobId==-92 && model.posInQueue==-93 && model.queueLength==-94 && !model.isOldJob);
    }
    if(op==ModelState){
        if(success){CHECK(modelState.status==4 && modelState.jobId==0x3456789abLL && modelState.posInQueue==31 && modelState.queueLength==42 && modelState.externalJobId==std::string(180,'e'));
            CHECK(modelState.models.size()==unsigned(count));for(int i=0;i<count;++i)CHECK(modelState.models[i].modelType=="type-"+std::to_string(i) && modelState.models[i].modelUrl=="model-url-"+std::to_string(i));}
        else CHECK(modelState.status==-91 && modelState.jobId==-92 && modelState.posInQueue==-93 && modelState.queueLength==-94 && modelState.externalJobId=="old-external" && modelState.models.size()==1 && modelState.models[0].modelType=="old-type");
    }
    if(op==StartImage || op==StartText || op==StartTextImage){
        if(success)CHECK(general.status==2 && general.jobId==0x456789abcLL && general.posInQueue==51 && general.queueLength==62 && general.remainingFreeRetries==73);
        else CHECK(general.status==-91 && general.jobId==-92 && general.posInQueue==-93 && general.queueLength==-94 && general.remainingFreeRetries==-95);
    }
    if(op==StateImage || op==StateText || op==StateTextImage){
        if(success){CHECK(generalState.status==3 && generalState.jobId==0x56789abcdLL && generalState.posInQueue==81 && generalState.queueLength==92 && generalState.externalJobId==std::string(180,'g'));
            CHECK(generalState.datas.size()==unsigned(count));for(int i=0;i<count;++i)CHECK(generalState.datas[i].content=="content-"+std::to_string(i) && generalState.datas[i].imageUrl=="image-url-"+std::to_string(i));}
        else CHECK(generalState.status==-91 && generalState.jobId==-92 && generalState.posInQueue==-93 && generalState.queueLength==-94 && generalState.externalJobId=="old-external" && generalState.datas.size()==1 && generalState.datas[0].content=="old-content");
    }
    finishCase("synchronous helper routes context and preserves/fills outputs with explicit ownership");
}

struct Event{wxEventType type;int64_t id;ComErrno ret;std::string message,response;int code=0;};
void bindEvents(MultiComHelper &helper,std::vector<Event> &events)
{
    auto capture=[&events](ComBusRequestEvent &e){
        Event entry{e.GetEventType(),e.requestId,e.ret,e.message,"",0};
        if(auto *get=dynamic_cast<ComBusGetRequestEvent *>(&e))entry.response=get->responseData;
        if(auto *post=dynamic_cast<ComBusPostRequestEvent *>(&e))entry.code=post->code;
        events.push_back(std::move(entry));
    };
    helper.Bind(COM_ADD_PRINT_LIST_MODEL_EVENT,capture);
    helper.Bind(COM_REMOVE_PRINT_LIST_MODEL_EVENT,capture);
    helper.Bind(COM_REPORT_MODEL_EVENT,capture);
    helper.Bind(COM_BUS_GET_REQUEST_EVENT,capture);
    helper.Bind(COM_BUS_POST_REQUEST_EVENT,capture);
}
bool pump(std::vector<Event> &events,unsigned count)
{
    auto until=std::chrono::steady_clock::now()+10s;
    while(events.size()<count && std::chrono::steady_clock::now()<until){wxTheApp->ProcessPendingEvents();std::this_thread::sleep_for(1ms);}
    wxTheApp->ProcessPendingEvents();return events.size()==count;
}
enum Request{Add,Remove,Report,Get,GetSystem,Post};
int64_t request(MultiComHelper &helper,Request op,const std::string &first,const std::string &second,const std::string &third)
{
    switch(op){
    case Add:return helper.addPrintListModel(first,second,timeout);
    case Remove:return helper.removePrintListModel(first,timeout);
    case Report:return helper.reportModel(19,first,third,timeout);
    case Get:return helper.doBusGetRequest(first,second,timeout);
    case GetSystem:return helper.doBusGetRequestSystem(first,second,timeout);
    case Post:return helper.doBusPostRequest(first,second,third,timeout);
    }
    return -999;
}
void asynchronous(fnet::FlashNetworkIntfc &network)
{
    for(auto op:{Add,Remove,Report,Get,GetSystem,Post})for(bool available:{false,true})for(bool nullText:{false,true})for(auto result:results){
        if(!available && (nullText || result.first!=FNET_OK))continue;
        reset();state.result=result.first;state.nullText=nullText;managerNetwork=available?&network:nullptr;
        std::vector<Event> events;bool observed=true;int64_t id;
        {
            MultiComHelper helper;login(helper);bindEvents(helper,events);
            std::string first="request-target-original",second="language-original",third="post-or-extra-original";
            id=request(helper,op,first,second,third);first=second=third=std::string(180,'x');
            if(available)observed=pump(events,1);else wxTheApp->ProcessPendingEvents();
        }
        CHECK(observed && id==(available?0:MultiComHelper::InvalidRequestId));
        CHECK(state.calls.size()==unsigned(available) && events.size()==unsigned(available));
        bool ownsText=op==Add || op==Get || op==GetSystem;
        CHECK(state.frees==unsigned(available && ownsText && !nullText));
        CHECK(state.nullFrees==unsigned(available && ownsText && nullText));
        if(available){
            auto &call=state.calls[0];auto &event=events[0];CHECK(call.timeout==timeout && call.arguments[0]=="helper-client-original");
            CHECK(event.id==id && event.ret==result.second);
            if(op==GetSystem)CHECK(call.nullArguments[1] && call.arguments[1].empty());
            else CHECK(!call.nullArguments[1] && call.arguments[1]=="helper-token");
            if(op==Add || op==Get || op==GetSystem)CHECK(call.arguments[2]=="language-original" && call.arguments[3]=="request-target-original");
            if(op==Remove)CHECK(call.operation=="remove" && call.arguments[2]=="request-target-original");
            if(op==Report)CHECK(call.operation=="report" && call.selected==19 && call.arguments[2]=="request-target-original" && call.arguments[3]=="post-or-extra-original");
            if(op==Post)CHECK(call.operation=="post" && call.arguments[2]=="language-original" && call.arguments[3]=="request-target-original" && call.arguments[4]=="post-or-extra-original");
            const std::string text=nullText?"":"response text with UTF-8: \xc3\xa9";
            if(op==Add)CHECK(event.type==COM_ADD_PRINT_LIST_MODEL_EVENT && event.message==text);
            else CHECK(event.message.empty());
            if(op==Remove)CHECK(event.type==COM_REMOVE_PRINT_LIST_MODEL_EVENT);
            if(op==Report)CHECK(event.type==COM_REPORT_MODEL_EVENT);
            if(op==Get || op==GetSystem)CHECK(event.type==COM_BUS_GET_REQUEST_EVENT && event.response==text);
            if(op==Post)CHECK(event.type==COM_BUS_POST_REQUEST_EVENT && event.code==207);
        }
        finishCase("asynchronous request copies inputs and delivers owned response/error event");
    }
    reset();managerNetwork=nullptr;
    std::vector<Event> events;bool observed;int64_t first,second,third;
    {MultiComHelper helper;login(helper);bindEvents(helper,events);
        CHECK(helper.removePrintListModel("unavailable",timeout)==MultiComHelper::InvalidRequestId);
        managerNetwork=&network;
        first=helper.addPrintListModel("model","lang",timeout);second=helper.doBusGetRequest("target","lang",timeout);third=helper.reportModel(1,"model","extra",timeout);
        observed=pump(events,3);}
    CHECK(observed && first==0 && second==1 && third==2);std::set<int64_t> ids;for(auto &event:events)ids.insert(event.id);
    CHECK(ids==std::set<int64_t>({0,1,2}) && state.calls.size()==3 && state.frees==2);
    finishCase("request identifiers increase once per accepted request across concurrent completions");
}

com_tracking_common_data_t commonData(){return {"uid","did","sid","net","oper","ext"};}
com_tracking_event_data_t eventData(const std::string &prefix)
{return {prefix+"type",prefix+"id",prefix+"name",prefix+"page",prefix+"module",prefix+"req",prefix+"exp",prefix+"object-type",prefix+"object-id",prefix+"search",prefix+"time"};}
std::vector<std::string> expectedEvent(const std::string &p)
{return {p+"type",p+"id",p+"name",p+"page",p+"module",p+"req",p+"exp",p+"object-type",p+"object-id",p+"search",p+"time"};}
void telemetry(fnet::FlashNetworkIntfc &network)
{
    for(int kind=0;kind<4;++kind)for(bool available:{false,true})for(int code:{FNET_OK,FNET_ERROR})for(int count:{0,2}){
        if((kind<2 && count==0) || (!available && (code!=FNET_OK || count==0)))continue;
        reset();state.result=code;managerNetwork=available?&network:nullptr;bool observed=true;
        {MultiComHelper helper;login(helper);auto common=commonData();auto event=eventData("one-");std::vector<com_tracking_event_data_t> batch;
            if(count)batch={eventData("one-"),eventData("two-")};
            if(kind==0)helper.userClickCount("source-original",timeout);
            if(kind==1)helper.reportTrackingData(common,event,timeout);
            if(kind==2)helper.reportTrackingDataBatch(common,batch,timeout);
            if(kind==3)helper.reportTrackingDataBatchSync(common,batch,timeout);
            common={};event={};batch.clear();
            if(available && kind<3)observed=waitCalls(1);
        }
        CHECK(observed && state.calls.size()==unsigned(available));
        if(available){auto &call=state.calls[0];CHECK(call.timeout==timeout && call.arguments[0]=="helper-client-original");
            if(kind==0){context(call,"click");CHECK(call.arguments[2]=="source-original");}
            else{CHECK(call.common==std::vector<std::string>({"uid","did","sid","net","oper","ext"}));
                CHECK(call.operation==(kind==1?"tracking":"tracking-batch"));CHECK(call.count==(kind==1?1:count));
                CHECK(call.events.size()==unsigned(kind==1?1:count));if(!call.events.empty())CHECK(call.events[0]==expectedEvent("one-"));if(call.events.size()>1)CHECK(call.events[1]==expectedEvent("two-"));}
        }
        finishCase("telemetry copies all tracking fields and supports empty batches and absent network");
    }
}

void captureAllocationFailures(fnet::FlashNetworkIntfc &network)
{
    for(int kind=0;kind<10;++kind){
        reset();managerNetwork=&network;std::vector<Event> events;bool observed=false;
        {
            MultiComHelper helper;login(helper);bindEvents(helper,events);
            const std::string first(200,'a'),second(201,'b'),third(202,'c');
            com_tracking_common_data_t common{first,second,third,first,second,third};
            com_tracking_event_data_t event{first,second,third,first,second,third,first,second,third,first,second};
            const std::vector<com_tracking_event_data_t> batch{event,event};
            auto invoke=[&]() -> int64_t {
                if(kind==0)helper.userClickCount(first,timeout);
                if(kind==1)helper.reportTrackingData(common,event,timeout);
                if(kind==2)helper.reportTrackingDataBatch(common,batch,timeout);
                if(kind==3)helper.reportTrackingDataBatchSync(common,batch,timeout);
                return kind<4?-1:request(helper,Request(kind-4),first,second,third);
            };
            auto before=allocation_fault::outstanding();bool threw=false;
            allocation_fault::arm(0);
            try{invoke();}catch(const std::bad_alloc &){threw=true;}
            auto fault=allocation_fault::disarm();
            CHECK(threw && fault.triggered);
            CHECK(allocation_fault::outstanding()==before && state.calls.empty());
            // Requests consume their ID before the capture is constructed.
            // Characterize this ordering and prove the same object can retry.
            int64_t retry=invoke();
            if(kind>=4){CHECK(retry==1);observed=pump(events,1);CHECK(events.size()==1 && events[0].id==1);}
            else observed=waitCalls(1);
        }
        CHECK(observed && state.calls.size()==1);
        finishCase("capture/allocation failure unwinds inputs and leaves helper available for retry");
    }
}

void allocationCleanup(fnet::FlashNetworkIntfc &network)
{
    for(auto op:{Upload,ModelState,StateImage,StateText,StateTextImage}){
        bool completed=false;unsigned rejected=0;
        for(int index=0;index<16 && !completed;++index){
            reset();managerNetwork=&network;state.failAfterResult=index;bool threw=false;ComErrno ret=COM_ERROR;
            {
                MultiComHelper helper;login(helper);std::string url;com_ai_model_job_state_t model{};com_ai_general_job_state_t general{};
                try{
                    if(op==Upload)ret=helper.uploadAiImageClound("path","save",url,nullptr,nullptr,timeout);
                    if(op==ModelState)ret=helper.getAiModelJobState(requestedId,model,timeout);
                    if(op==StateImage)ret=helper.getAiImg2imgJobState(requestedId,general,timeout);
                    if(op==StateText)ret=helper.getAiTxt2txtJobState(requestedId,general,timeout);
                    if(op==StateTextImage)ret=helper.getAiTxt2imgJobState(requestedId,general,timeout);
                }catch(const std::bad_alloc &){threw=true;}
                auto fault=allocation_fault::disarm();CHECK(threw==fault.triggered);
                if(!threw){CHECK(ret==COM_OK);completed=true;}else ++rejected;
            }
            CHECK(state.frees==1 && state.live.empty());finishCase("post-response allocation failures release owned helper outputs");
        }
        CHECK(completed && rejected>0);
    }
}
}

int main(int argc,char **argv)
{
    wxApp::SetInstance(new wxAppConsole);if(!wxEntryStart(argc,argv))return 2;int result=0;
    try{
        CHECK(wxTheApp->CallOnInit());const fnet_log_settings_t settings{nullptr,0,FNET_LOG_LEVEL_OFF};fnet::FlashNetworkIntfc network(nullptr,nullptr,settings);
        managerNetwork=&network;WanDevTokenMgr::inst()->initalize({3600,"helper-token","refresh",time(nullptr)},&network);
        for(int n=SignOut;n<=AbortTextImage;++n){auto op=Op(n);synchronous(network,op,false,FNET_OK,COM_OK,2);
            for(auto error:results)synchronous(network,op,true,error.first,error.second,2);if(isState(op))synchronous(network,op,true,FNET_OK,COM_OK,0);}
        asynchronous(network);telemetry(network);captureAllocationFailures(network);allocationCleanup(network);
        reset();delete WanDevTokenMgr::inst();destroyManager();managerNetwork=nullptr;
        std::printf("PASS communication_helper cases=%u assertions=%u\n",cases,assertions.load());
    }catch(const std::exception &error){std::fflush(stdout);std::fprintf(stderr,"FAIL communication_helper: %s\n",error.what());result=1;}
    wxEntryCleanup();return result;
}
