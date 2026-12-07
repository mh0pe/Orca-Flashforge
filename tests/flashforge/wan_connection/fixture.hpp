#pragma once
#include "FlashNetworkIntfc.h"
#include "MultiComDef.hpp"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <mutex>
#include <string>
#include <vector>
namespace wan_fixture {
using namespace Slic3r::GUI;
extern std::atomic<unsigned> assertions;extern unsigned cases;
void require(bool,const char *,int);
#define CHECK(expression) ::wan_fixture::require(bool(expression),#expression,__LINE__)
void finishCase(const char *);
struct Write {int type=-1,qos=-1;const void *payload=nullptr;void *connection=nullptr;std::string topic,text;};
struct Multi {
    int type=-1,qos=-1,dataCount=-1;void *connection=nullptr;bool solePayloadNull=false;
    std::vector<std::string> topics,deviceIds,serials,jobIds;std::vector<int> deviceCounts;std::vector<fnet_clound_job_data_t> jobs;
};
struct Subscription {bool unsubscribe=false;void *connection=nullptr;std::vector<std::string> topics;};
struct State {
    int createResult=FNET_OK,sendResult=FNET_OK,multiResult=FNET_OK,mqttResult=FNET_OK;
    bool nullAllocation=false,failAfterMultiResult=false,holdSends=false,holdSubscription=false,release=false,freedWhileActive=false;
    int creates=0,stops=0,frees=0,activeCallbacks=0,resultFrees=0,mqttFrees=0,stringFrees=0,liveResults=0,liveStrings=0;
    int subAttempts=0,unsubAttempts=0,allocations=0,mqttTimeout=0;
    std::vector<int> subResults{FNET_OK},unsubResults{FNET_OK},failedIndices;
    std::vector<Write> writes;std::vector<Multi> multis;std::vector<Subscription> subscriptions;
    std::string initialClient,mqttClient,mqttToken,allocatedValue;
    fnet_conn_settings_t settings{};void *handle=nullptr;
};
extern State state;extern std::mutex mutex;extern std::condition_variable condition;
extern fnet::FlashNetworkIntfc *managerNetwork;
void reset();bool await(const std::function<bool(const State &)> &,int seconds=15);
void releaseCallbacks();void destroyManager();
}
