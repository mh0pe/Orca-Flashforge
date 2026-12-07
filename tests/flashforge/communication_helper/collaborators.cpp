// Typed ABI and manager boundaries only. No helper, utility or worker method
// under test is replaced. This translation unit is not instrumented.
#include "fixture.hpp"
#include "allocation_fault.hpp"
#include "MultiComMgr.hpp"
#include <chrono>
#include <cstdio>
#include <cstring>
#include <stdexcept>
namespace helper_fixture {
std::atomic<unsigned> assertions{0};unsigned cases=0;State state;std::mutex mutex;std::condition_variable condition;
std::atomic<fnet::FlashNetworkIntfc *> managerNetwork{nullptr};
void require(bool ok,const char *expression,int line){++assertions;if(!ok)throw std::runtime_error(std::to_string(line)+": "+expression);}
void reset(){std::lock_guard<std::mutex> lock(mutex);CHECK(state.live.empty() && !state.badFree);state=State{};}
void finishCase(const char *name){std::lock_guard<std::mutex> lock(mutex);CHECK(state.live.empty() && !state.badFree);++cases;std::printf("PASS %s\n",name);}
bool waitCalls(unsigned count){std::unique_lock<std::mutex> lock(mutex);return condition.wait_for(lock,std::chrono::seconds(10),[&]{return state.calls.size()>=count;});}
char *copy(const std::string &value){char *p=new char[value.size()+1];std::memcpy(p,value.c_str(),value.size()+1);return p;}
Call &record(const char *operation,std::initializer_list<const char *> args,int timeout)
{
    Call call;call.operation=operation;call.timeout=timeout;
    for(const char *arg:args){call.arguments.emplace_back(arg?arg:"");call.nullArguments.push_back(arg==nullptr);}
    state.calls.push_back(std::move(call));condition.notify_all();return state.calls.back();
}
template<class T>T *own(T *value,const char *kind){state.live.emplace(value,kind);return value;}
bool release(const void *value)
{
    if(!value){++state.nullFrees;return false;}
    if(state.live.erase(value)!=1){state.badFree=true;return false;}
    ++state.frees;return true;
}
void arm(){if(state.failAfterResult>=0)allocation_fault::arm(std::size_t(state.failAfterResult));}
int click(const char *client,const char *token,const char *source,int timeout)
{std::lock_guard<std::mutex> lock(mutex);record("click",{client,token,source},timeout);return state.result;}
std::vector<std::string> common(const fnet_tracking_common_data_t &v)
{return {v.uid,v.did,v.sid,v.netType,v.oper,v.ext};}
std::vector<std::string> event(const fnet_tracking_event_data_t &v)
{return {v.eventType,v.eventId,v.eventName,v.pageId,v.moduleId,v.reqId,v.expIds,v.objectType,v.objectId,v.searchKeyword,v.timestamp};}
int tracking(const char *client,const fnet_tracking_common_data_t *c,const fnet_tracking_event_data_t *e,int timeout)
{std::lock_guard<std::mutex> lock(mutex);auto &call=record("tracking",{client},timeout);call.common=common(*c);call.events={event(*e)};call.count=1;return state.result;}
int trackingBatch(const char *client,const fnet_tracking_common_data_t *c,const fnet_tracking_event_data_t *events,int count,int timeout)
{std::lock_guard<std::mutex> lock(mutex);auto &call=record("tracking-batch",{client},timeout);call.common=common(*c);call.count=count;for(int i=0;i<count;++i)call.events.push_back(event(events[i]));return state.result;}
void textResult(char **out,const char *kind)
{*out=state.nullText?nullptr:own(copy("response text with UTF-8: \xc3\xa9"),kind);}
int add(const char *client,const char *token,const char *language,const char *model,char **out,int timeout)
{std::lock_guard<std::mutex> lock(mutex);record("add",{client,token,language,model},timeout);textResult(out,"message");return state.result;}
int remove(const char *client,const char *token,const char *model,int timeout)
{std::lock_guard<std::mutex> lock(mutex);record("remove",{client,token,model},timeout);return state.result;}
int report(const char *client,const char *token,const fnet_report_model_data_t *data,int timeout)
{std::lock_guard<std::mutex> lock(mutex);auto &call=record("report",{client,token,data->modelId,data->extraMessage},timeout);call.selected=data->selectedOptionId;return state.result;}
int busGet(const char *client,const char *token,const char *language,const char *target,char **out,int timeout)
{std::lock_guard<std::mutex> lock(mutex);record("get",{client,token,language,target},timeout);textResult(out,"response");return state.result;}
int busPost(const char *client,const char *token,const char *language,const char *target,const char *body,int *code,int timeout)
{std::lock_guard<std::mutex> lock(mutex);record("post",{client,token,language,target,body},timeout);*code=state.code;return state.result;}
void freeString(const char *value){std::lock_guard<std::mutex> lock(mutex);if(release(value))delete[] value;condition.notify_all();}
int signOut(const char *token,int timeout){std::lock_guard<std::mutex> lock(mutex);record("sign-out",{token},timeout);return state.result;}
int points(const char *client,const char *token,fnet_user_ai_points_info_t **out,int timeout)
{std::lock_guard<std::mutex> lock(mutex);record("points",{client,token},timeout);if(state.result==FNET_OK){*out=own(new fnet_user_ai_points_info_t{101,202,303,404,505,606,707},"points");arm();}return state.result;}
void freePoints(fnet_user_ai_points_info_t *p){std::lock_guard<std::mutex> lock(mutex);if(release(p))delete p;}
int upload(const char *client,const char *token,const char *uid,const fnet_upload_file_data_t *data,fnet_clound_file_data_t **out,int timeout)
{
    std::lock_guard<std::mutex> lock(mutex);auto &call=record("upload",{client,token,uid,data->filePath,data->saveName},timeout);call.callback=data->callback;call.callbackData=data->callbackData;
    if(state.result==FNET_OK){auto p=new fnet_clound_file_data_t{copy("bucket"),copy("endpoint"),copy("key"),copy(std::string(160,'u'))};*out=own(p,"upload");arm();}return state.result;
}
void freeUpload(fnet_clound_file_data_t *p){std::lock_guard<std::mutex> lock(mutex);if(release(p)){delete[] p->bucketName;delete[] p->endpoint;delete[] p->storageKey;delete[] p->storageUrl;delete p;}}
int pipeline(const char *client,const char *token,const char *entry,fnet_ai_job_pipeline_info_t **out,int timeout)
{std::lock_guard<std::mutex> lock(mutex);record("pipeline",{client,token,entry},timeout);if(state.result==FNET_OK){*out=own(new fnet_ai_job_pipeline_info_t{0x123456789LL,7},"pipeline");arm();}return state.result;}
void freePipeline(fnet_ai_job_pipeline_info_t *p){std::lock_guard<std::mutex> lock(mutex);if(release(p))delete p;}
fnet_start_ai_model_job_result_t *modelResult(){return own(new fnet_start_ai_model_job_result_t{3,0x23456789aLL,17,21,2},"model-result");}
int startModel(const char *client,const char *token,const fnet_start_ai_model_job_data_t *data,fnet_start_ai_model_job_result_t **out,int timeout)
{std::lock_guard<std::mutex> lock(mutex);auto &call=record("start-model",{client,token,data->imageUrl,data->resultFormat},timeout);call.supplier=data->supplier;call.pipeline=data->pipelineId;if(state.result==FNET_OK){*out=modelResult();arm();}return state.result;}
int existingModel(const char *client,const char *token,fnet_start_ai_model_job_result_t **out,int timeout)
{std::lock_guard<std::mutex> lock(mutex);record("existing-model",{client,token},timeout);if(state.result==FNET_OK){*out=modelResult();arm();}return state.result;}
void freeModelResult(fnet_start_ai_model_job_result_t *p){std::lock_guard<std::mutex> lock(mutex);if(release(p))delete p;}
int modelState(const char *client,const char *token,long long id,fnet_ai_model_job_state_t **out,int timeout)
{
    std::lock_guard<std::mutex> lock(mutex);record("model-state",{client,token},timeout).id=id;
    if(state.result==FNET_OK){auto models=new fnet_ai_model_data_t[state.count]{};for(int i=0;i<state.count;++i){models[i].modelType=copy("type-"+std::to_string(i));models[i].modelUrl=copy("model-url-"+std::to_string(i));}
        *out=own(new fnet_ai_model_job_state_t{4,0x3456789abLL,31,42,state.count,models,copy(std::string(180,'e'))},"model-state");arm();}return state.result;
}
void freeModelState(fnet_ai_model_job_state_t *p){std::lock_guard<std::mutex> lock(mutex);if(release(p)){for(int i=0;i<p->modelCnt;++i){delete[] p->models[i].modelType;delete[] p->models[i].modelUrl;}delete[] p->models;delete[] p->externalJobId;delete p;}}
int abort(const char *op,const char *client,const char *token,long long id,int timeout)
{std::lock_guard<std::mutex> lock(mutex);record(op,{client,token},timeout).id=id;return state.result;}
int abortModel(const char *c,const char *t,long long id,int timeout){return abort("abort-model",c,t,id,timeout);}
int startGeneral(const char *op,const char *client,const char *token,const fnet_start_ai_general_job_data_t *data,fnet_start_ai_general_job_result_t **out,int timeout)
{
    std::lock_guard<std::mutex> lock(mutex);auto &call=record(op,{client,token,data->prompt,data->imageUrl},timeout);call.supplier=data->supplier;call.pipeline=data->pipelineId;
    if(state.result==FNET_OK){*out=own(new fnet_start_ai_general_job_result_t{2,0x456789abcLL,51,62,73},"general-result");arm();}return state.result;
}
void freeGeneralResult(fnet_start_ai_general_job_result_t *p){std::lock_guard<std::mutex> lock(mutex);if(release(p))delete p;}
int generalState(const char *op,const char *client,const char *token,long long id,fnet_ai_general_job_state_t **out,int timeout)
{
    std::lock_guard<std::mutex> lock(mutex);record(op,{client,token},timeout).id=id;
    if(state.result==FNET_OK){auto values=new fnet_ai_general_job_data_t[state.count]{};for(int i=0;i<state.count;++i){values[i].content=copy("content-"+std::to_string(i));values[i].imageUrl=copy("image-url-"+std::to_string(i));}
        *out=own(new fnet_ai_general_job_state_t{3,0x56789abcdLL,81,92,state.count,values,copy(std::string(180,'g'))},"general-state");arm();}return state.result;
}
void freeGeneralState(fnet_ai_general_job_state_t *p){std::lock_guard<std::mutex> lock(mutex);if(release(p)){for(int i=0;i<p->dataCnt;++i){delete[] p->datas[i].content;delete[] p->datas[i].imageUrl;}delete[] p->datas;delete[] p->externalJobId;delete p;}}
#define GENERAL(Name, Label) \
int start##Name(const char *c,const char *t,const fnet_start_ai_general_job_data_t *d,fnet_start_ai_general_job_result_t **o,int m){return startGeneral("start-" Label,c,t,d,o,m);} \
int state##Name(const char *c,const char *t,long long id,fnet_ai_general_job_state_t **o,int m){return generalState("state-" Label,c,t,id,o,m);} \
int abort##Name(const char *c,const char *t,long long id,int m){return abort("abort-" Label,c,t,id,m);}
GENERAL(Image,"image")
GENERAL(Text,"text")
GENERAL(TextImage,"text-image")
#undef GENERAL
void destroyManager(){delete MultiComMgr::inst();}
}
namespace fnet {
FlashNetworkIntfc::FlashNetworkIntfc(const char *,const char *,const fnet_log_settings_t &)
#include "network_initializers.inc"
{
    userClickCount=helper_fixture::click;reportTrackingData=helper_fixture::tracking;reportTrackingDataBatch=helper_fixture::trackingBatch;
    addPrintListModel=helper_fixture::add;removePrintListModel=helper_fixture::remove;reportModel=helper_fixture::report;
    doBusGetRequest=helper_fixture::busGet;doBusPostRequest=helper_fixture::busPost;freeString=helper_fixture::freeString;signOut=helper_fixture::signOut;
    getUserAiPointsInfo=helper_fixture::points;freeUserAiPointsInfo=helper_fixture::freePoints;uploadAiImageClound=helper_fixture::upload;freeCloundFileData=helper_fixture::freeUpload;
    createAiJobPipeline=helper_fixture::pipeline;freeAiJobPipelineInfo=helper_fixture::freePipeline;startAiModelJob=helper_fixture::startModel;getExistingAiModelJob=helper_fixture::existingModel;
    freeStartAiModelJobResult=helper_fixture::freeModelResult;getAiModelJobState=helper_fixture::modelState;freeAiModelJobState=helper_fixture::freeModelState;abortAiModelJob=helper_fixture::abortModel;
    startAiImg2imgJob=helper_fixture::startImage;startAiTxt2txtJob=helper_fixture::startText;startAiTxt2imgJob=helper_fixture::startTextImage;
    freeStartAiGeneralJobResult=helper_fixture::freeGeneralResult;getAiImg2imgJobState=helper_fixture::stateImage;getAiTxt2txtJobState=helper_fixture::stateText;
    getAiTxt2imgJobState=helper_fixture::stateTextImage;freeAiGeneralJobState=helper_fixture::freeGeneralState;
    abortAiImg2imgJob=helper_fixture::abortImage;abortAiTxt2txtJob=helper_fixture::abortText;abortAiTxt2imgJob=helper_fixture::abortTextImage;
}
FlashNetworkIntfc::~FlashNetworkIntfc()=default;
}
namespace Slic3r { namespace GUI {
MultiComMgr::MultiComMgr():m_idNum(0),m_login(false),m_httpOnline(false),m_connOnline(false),m_connFirstConnected(false),m_blockCommandFailedUpdate(false),m_threadExitEvent(false){}
fnet::FlashNetworkIntfc *MultiComMgr::networkIntfc(){return helper_fixture::managerNetwork.load();}
}}
