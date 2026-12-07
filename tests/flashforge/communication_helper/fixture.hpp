#pragma once
#include "FlashNetworkIntfc.h"
#include "MultiComDef.hpp"
#include <atomic>
#include <condition_variable>
#include <map>
#include <mutex>
#include <string>
#include <vector>
namespace helper_fixture {
using namespace Slic3r::GUI;
extern std::atomic<unsigned> assertions;
extern unsigned cases;
void require(bool,const char *,int);
#define CHECK(expression) ::helper_fixture::require(bool(expression),#expression,__LINE__)
struct Call {
    std::string operation;
    std::vector<std::string> arguments;
    std::vector<bool> nullArguments;
    int timeout=0,supplier=0,selected=0,count=0;
    long long id=0,pipeline=0;
    fnet_progress_callback_t callback=nullptr;
    void *callbackData=nullptr;
    std::vector<std::string> common;
    std::vector<std::vector<std::string>> events;
};
struct State {
    int result=FNET_OK,count=2,code=207;
    bool nullText=false,badFree=false;
    int failAfterResult=-1;
    unsigned frees=0,nullFrees=0;
    std::vector<Call> calls;
    std::map<const void *,std::string> live;
};
extern State state;
extern std::mutex mutex;
extern std::condition_variable condition;
extern std::atomic<fnet::FlashNetworkIntfc *> managerNetwork;
void reset();
void finishCase(const char *);
bool waitCalls(unsigned expected);
void destroyManager();
}
