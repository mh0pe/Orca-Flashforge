// Uninstrumented network and application-manager boundaries only.
#include "fixture.hpp"
#include "allocation_fault.hpp"
#include "MultiComMgr.hpp"
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <memory>
#include <stdexcept>
namespace wan_fixture {
std::atomic<unsigned> assertions{0};unsigned cases=0;State state;std::mutex mutex;std::condition_variable condition;
fnet::FlashNetworkIntfc *managerNetwork=nullptr;
void require(bool value,const char *expression,int line){++assertions;if(!value)throw std::runtime_error(std::to_string(line)+": "+expression);}
void reset(){std::lock_guard<std::mutex> lock(mutex);CHECK(state.handle==nullptr && state.liveResults==0 && state.liveStrings==0 && state.activeCallbacks==0);state=State{};}
void finishCase(const char *name){std::lock_guard<std::mutex> lock(mutex);CHECK(state.handle==nullptr && state.liveResults==0 && state.liveStrings==0 && state.activeCallbacks==0 && !state.freedWhileActive);++cases;std::printf("PASS %s\n",name);}
bool await(const std::function<bool(const State &)> &predicate,int seconds)
{std::unique_lock<std::mutex> lock(mutex);return condition.wait_for(lock,std::chrono::seconds(seconds),[&]{return predicate(state);});}
void releaseCallbacks(){std::lock_guard<std::mutex> lock(mutex);state.release=true;condition.notify_all();}
struct Handle {unsigned identity=0x71a9;};
int create(void **out,const fnet_conn_settings_t *settings){std::lock_guard<std::mutex> lock(mutex);++state.creates;state.settings=*settings;state.initialClient=settings->clientId;if(state.createResult==FNET_OK){*out=new Handle;state.handle=*out;}return state.createResult;}
void stop(void *){std::lock_guard<std::mutex> lock(mutex);++state.stops;condition.notify_all();}
void freeConnection(void *handle){std::lock_guard<std::mutex> lock(mutex);state.freedWhileActive|=state.activeCallbacks!=0;delete static_cast<Handle *>(handle);state.handle=nullptr;++state.frees;condition.notify_all();}
int send(void *handle,const fnet_conn_write_data_t *data)
{
    std::unique_lock<std::mutex> lock(mutex);Write e;e.type=data->type;e.qos=data->qos;e.connection=handle;e.payload=data->data;e.topic=data->topic;
    if(data->type==FNET_CONN_WRITE_SYNC_LOGIN && data->data)e.text=static_cast<const char *>(data->data);
    state.writes.push_back(std::move(e));++state.activeCallbacks;condition.notify_all();
    if(state.holdSends)condition.wait(lock,[]{return state.release;});--state.activeCallbacks;return state.sendResult;
}
int sendMulti(void *handle,const fnet_conn_write_multi_data_t *data,fnet_conn_write_multi_result_t **out)
{
    std::lock_guard<std::mutex> lock(mutex);Multi e;e.type=data->type;e.qos=data->qos;e.connection=handle;e.dataCount=data->dataCnt;e.solePayloadNull=data->dataCnt==1 && data->datas[0]==nullptr;
    for(int i=0;i<data->topicCnt;++i)e.topics.emplace_back(data->topics[i]);
    if(data->type==FNET_CONN_WRITE_START_CLOUND_JOB)for(int i=0;i<data->dataCnt;++i){const auto &job=*static_cast<const fnet_clound_job_data_t *>(data->datas[i]);e.jobs.push_back(job);e.deviceCounts.push_back(job.devCnt);if(job.devCnt==1){e.deviceIds.emplace_back(job.devIds[0]);e.serials.emplace_back(job.devSerialNumbers[0]);e.jobIds.emplace_back(job.jobIds[0]);}}
    state.multis.push_back(std::move(e));
    if(state.multiResult==FNET_OK){auto indices=std::make_unique<int[]>(state.failedIndices.size());std::copy(state.failedIndices.begin(),state.failedIndices.end(),indices.get());auto result=std::make_unique<fnet_conn_write_multi_result_t>();result->failedCnt=int(state.failedIndices.size());result->failedIndices=indices.release();*out=result.release();++state.liveResults;if(state.failAfterMultiResult)allocation_fault::arm(0);}
    condition.notify_all();return state.multiResult;
}
void freeResult(const fnet_conn_write_multi_result_t *result){std::lock_guard<std::mutex> lock(mutex);delete[] result->failedIndices;delete result;++state.resultFrees;--state.liveResults;condition.notify_all();}
int subscription(void *handle,const fnet_conn_subscribe_data_t *data,bool unsubscribe)
{
    std::unique_lock<std::mutex> lock(mutex);Subscription e;e.connection=handle;e.unsubscribe=unsubscribe;
    for(int i=0;i<data->topicCnt;++i)e.topics.emplace_back(data->topics[i]);state.subscriptions.push_back(std::move(e));
    int attempt=unsubscribe?state.unsubAttempts++:state.subAttempts++;const auto &results=unsubscribe?state.unsubResults:state.subResults;
    int result=results[std::min(std::size_t(attempt),results.size()-1)];++state.activeCallbacks;condition.notify_all();
    if(state.holdSubscription)condition.wait(lock,[]{return state.release;});--state.activeCallbacks;return result;
}
int subscribe(void *h,const fnet_conn_subscribe_data_t *d){return subscription(h,d,false);}
int unsubscribe(void *h,const fnet_conn_subscribe_data_t *d){return subscription(h,d,true);}
char *copy(const char *data,int length){char *p=new char[length+1];std::memcpy(p,data,length);p[length]='\0';return p;}
char *alloc(const char *data,int length){std::lock_guard<std::mutex> lock(mutex);++state.allocations;state.allocatedValue.assign(data,length);if(state.nullAllocation)return nullptr;char *p=copy(data,length);++state.liveStrings;return p;}
void freeString(const char *data){std::lock_guard<std::mutex> lock(mutex);delete[] data;++state.stringFrees;--state.liveStrings;}
int mqtt(const char *client,const char *token,fnet_mqtt_config_t **out,int timeout)
{std::lock_guard<std::mutex> lock(mutex);state.mqttClient=client;state.mqttToken=token;state.mqttTimeout=timeout;if(state.mqttResult==FNET_OK){*out=new fnet_mqtt_config_t{copy("user-topic",10),new char *[1]{copy("common-topic",12)},1};++state.liveResults;}return state.mqttResult;}
void freeMqtt(fnet_mqtt_config_t *p){std::lock_guard<std::mutex> lock(mutex);for(int i=0;i<p->commonTopicCnt;++i)delete[] p->commonTopics[i];delete[] p->commonTopics;delete[] p->userTopic;delete p;++state.mqttFrees;--state.liveResults;}
void destroyManager(){delete MultiComMgr::inst();}
}
namespace fnet {
FlashNetworkIntfc::FlashNetworkIntfc(const char *,const char *,const fnet_log_settings_t &)
#include "network_initializers.inc"
{
    createConnection=wan_fixture::create;freeConnection=wan_fixture::freeConnection;connectionStop=wan_fixture::stop;connectionSend=wan_fixture::send;
    connectionSendMulti=wan_fixture::sendMulti;freeWriteMultiResult=wan_fixture::freeResult;
    connectionSubscribe=wan_fixture::subscribe;connectionUnsubscribe=wan_fixture::unsubscribe;
    allocString=wan_fixture::alloc;freeString=wan_fixture::freeString;getMqttConfig=wan_fixture::mqtt;freeMqttConfig=wan_fixture::freeMqtt;
}
FlashNetworkIntfc::~FlashNetworkIntfc()=default;
}
namespace Slic3r { namespace GUI {
MultiComMgr::MultiComMgr():m_idNum(0),m_login(false),m_httpOnline(false),m_connOnline(false),m_connFirstConnected(false),m_blockCommandFailedUpdate(false),m_threadExitEvent(false){}
fnet::FlashNetworkIntfc *MultiComMgr::networkIntfc(){return wan_fixture::managerNetwork;}
}}
