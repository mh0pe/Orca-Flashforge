// The complete original FFDownloadTool.cpp and MultiComUtils.cpp are linked.
// This fixture controls the SDK boundary and uses real files, wx and threads.
#include "FFDownloadTool.hpp"
#include "FlashNetworkIntfc.h"
#include "MultiComMgr.hpp"
#include "MultiComDef.hpp"
#include "allocation_fault.hpp"
#include <wx/app.h>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <future>
#include <iterator>
#include <map>
#include <mutex>
#include <stdexcept>
#include <thread>

using namespace Slic3r::GUI;
using namespace std::chrono_literals;
namespace fixture {
unsigned checks=0,cases=0;
fnet::FlashNetworkIntfc *network=nullptr;
std::filesystem::path directory;
void require(bool value,const char *expression,int line) {
    ++checks;if(!value)throw std::runtime_error(std::to_string(line)+": "+expression);
}
#define CHECK(...) fixture::require(bool((__VA_ARGS__)),#__VA_ARGS__,__LINE__)
struct Gate {
    std::mutex mutex;std::condition_variable changed;bool entered=false,opened=false;
    void pause(){std::unique_lock<std::mutex> lock(mutex);entered=true;changed.notify_all();
        if(!changed.wait_for(lock,10s,[&]{return opened;})){std::fprintf(stderr,"FAIL download coordination timeout\n");std::_Exit(3);}}
    void await(){std::unique_lock<std::mutex> lock(mutex);CHECK(changed.wait_for(lock,3s,[&]{return entered;}));}
    void open(){std::lock_guard<std::mutex> lock(mutex);opened=true;changed.notify_all();}
    void reset(){std::lock_guard<std::mutex> lock(mutex);entered=opened=false;}
};
struct Call {std::string url,path;int connectTimeout=0,timeout=0;fnet_progress_callback_t callback=nullptr;void *callbackData=nullptr;};
struct State {
    std::mutex mutex;Gate gate;std::string gatedUrl;
    int result=FNET_OK,live=0,frees=0;
    bool empty=false;
    std::vector<Call> calls;std::vector<int> callbackResults;
    std::vector<char> bytes{'A','\0',char(0xff),'Z'};
    void reset(){CHECK(live==0);calls.clear();callbackResults.clear();gatedUrl.clear();result=FNET_OK;empty=false;frees=0;gate.reset();}
} state;
int perform(Call call) {
    {std::lock_guard<std::mutex> lock(state.mutex);state.calls.push_back(call);}
    if(call.url==state.gatedUrl)state.gate.pause();
    const int callback=call.callback(50,100,call.callbackData);
    {std::lock_guard<std::mutex> lock(state.mutex);state.callbackResults.push_back(callback);}
    return callback?FNET_ABORTED_BY_CALLBACK:state.result;
}
int memory(const char *url,fnet_file_data_t **output,fnet_progress_callback_t callback,
           void *data,int connectTimeout,int timeout) {
    *output=nullptr;
    int result=perform({url,"",connectTimeout,timeout,callback,data});
    if(result==FNET_OK){std::lock_guard<std::mutex> lock(state.mutex);
        unsigned size=state.empty?0:state.bytes.size();
        *output=new fnet_file_data_t{new char[std::max(1u,size)],size};
        if(size)std::copy(state.bytes.begin(),state.bytes.end(),(*output)->data);++state.live;}
    return result;
}
void freeFile(fnet_file_data_t *data){std::lock_guard<std::mutex> lock(state.mutex);delete[] data->data;delete data;++state.frees;--state.live;}
int disk(const char *url,const char *path,fnet_progress_callback_t callback,void *data,int connectTimeout,int timeout) {
    int result=perform({url,path,connectTimeout,timeout,callback,data});
    if(result==FNET_OK){std::ofstream stream(path,std::ios::binary);stream.write(state.bytes.data(),state.bytes.size());
        if(!stream)return FNET_ERROR;}
    return result;
}
struct Events {
    std::map<int,bool> succeeded;std::map<int,std::vector<char>> bytes;
    void bind(FFDownloadTool &tool){tool.Bind(EVT_FF_DOWNLOAD_FINISHED,[&](FFDownloadFinishedEvent &event){
        CHECK(!succeeded.count(event.taskId));succeeded[event.taskId]=event.succeed;bytes[event.taskId]=event.data;});}
};
bool pump(const std::function<bool()> &done,std::chrono::milliseconds timeout=3000ms) {
    auto until=std::chrono::steady_clock::now()+timeout;
    do{wxTheApp->ProcessPendingEvents();if(done())return true;std::this_thread::sleep_for(1ms);}while(std::chrono::steady_clock::now()<until);
    wxTheApp->ProcessPendingEvents();return done();
}
void reset(){allocation_fault::disarm();wxTheApp->ProcessPendingEvents();state.reset();}
void finish(const char *description){CHECK(state.live==0);++cases;std::printf("PASS %s\n",description);std::fflush(stdout);}
void memoryResults(){
    for(int variant=0;variant<3;++variant){
        reset();state.empty=variant==1;state.result=variant==2?FNET_UNAUTHORIZED:FNET_OK;
        Events events;FFDownloadTool tool(2,20);events.bind(tool);
        int id=tool.downloadMem("memory://payload",123,456);CHECK(id==0);tool.wait(false);
        CHECK(pump([&]{return events.succeeded.size()==1;}));CHECK(events.succeeded[id]==(variant!=2));
        CHECK(events.bytes[id]==(variant==0?state.bytes:std::vector<char>{}));
        CHECK(state.calls.size()==1 && state.calls[0].url=="memory://payload");
        CHECK(state.calls[0].connectTimeout==123 && state.calls[0].timeout==456);
        CHECK(state.callbackResults==std::vector<int>{0});CHECK(state.frees==int(variant!=2));
        CHECK(!tool.abort(id));CHECK(!tool.abort(FFDownloadTool::InvalidTaskId));
        finish("memory success, empty payload or SDK error with real ownership");
    }
}
void diskResults(){
    for(bool success:{true,false}){
        reset();state.result=success?FNET_OK:FNET_ERROR;
        auto target=directory/(success?"résultat.bin":"failed.bin");std::filesystem::remove(target);
        Events events;FFDownloadTool tool(1,20);events.bind(tool);
        int id=tool.downloadDisk("disk://payload",wxString::FromUTF8(target.string()),77,88);tool.wait(false);
        CHECK(pump([&]{return events.succeeded.size()==1;}));CHECK(events.succeeded[id]==success);CHECK(events.bytes[id].empty());
        CHECK(state.calls[0].path==target.string());CHECK(state.calls[0].connectTimeout==77 && state.calls[0].timeout==88);
        if(success){std::ifstream file(target,std::ios::binary);std::vector<char> bytes((std::istreambuf_iterator<char>(file)),{});CHECK(bytes==state.bytes);}
        else CHECK(!std::filesystem::exists(target));
        CHECK(state.frees==0);finish("disk completion, Unicode filename and real file bytes");
    }
}
void activeAndQueuedAbort(){
    reset();state.gatedUrl="memory://first";Events events;FFDownloadTool tool(1,20);events.bind(tool);
    int first=tool.downloadMem(state.gatedUrl,1,2);state.gate.await();
    int queued=tool.downloadMem("memory://queued",3,4);CHECK(first==0 && queued==1);
    CHECK(!tool.abort(queued));CHECK(tool.abort(first));CHECK(tool.abort(first));state.gate.open();tool.wait(false);
    CHECK(pump([&]{return events.succeeded.size()==2;}));CHECK(!events.succeeded[first]);CHECK(events.succeeded[queued]);
    CHECK(events.bytes[first].empty() && events.bytes[queued]==state.bytes);CHECK(state.frees==1);
    CHECK(state.callbackResults==std::vector<int>({1,0}));CHECK(!tool.abort(first) && !tool.abort(queued));
    finish("active abort succeeds while queued task has no abort flag yet");
}
void waitAbort(){
    reset();state.gatedUrl="memory://first";Events events;FFDownloadTool tool(1,20);events.bind(tool);
    int first=tool.downloadMem(state.gatedUrl,1,2);state.gate.await();int queued=tool.downloadMem("memory://queued",3,4);
    Call active;{std::lock_guard<std::mutex> lock(state.mutex);active=state.calls.at(0);}
    auto waiter=std::async(std::launch::async,[&]{tool.wait(true);});
    CHECK(pump([&]{return active.callback(10,100,active.callbackData)==1;}));
    state.gate.open();CHECK(waiter.wait_for(3s)==std::future_status::ready);waiter.get();
    CHECK(pump([&]{return events.succeeded.size()==1;}));CHECK(!events.succeeded[first]);CHECK(!events.succeeded.count(queued));
    CHECK(state.calls.size()==1 && state.frees==0);CHECK(!tool.abort(queued));
    finish("wait with abort cancels active work and drops queued work without an event");
}
void waitWithoutAbort(){
    reset();state.gatedUrl="memory://hold";Events events;FFDownloadTool tool(1,20);events.bind(tool);
    int first=tool.downloadMem(state.gatedUrl,1,2);state.gate.await();
    auto waiter=std::async(std::launch::async,[&]{tool.wait(false);});CHECK(waiter.wait_for(40ms)==std::future_status::timeout);
    state.gate.open();CHECK(waiter.wait_for(3s)==std::future_status::ready);waiter.get();
    CHECK(pump([&]{return events.succeeded.size()==1;}));CHECK(events.succeeded[first]);CHECK(state.callbackResults==std::vector<int>{0});
    tool.wait(true);tool.wait(false);finish("wait without abort blocks until completion and empty waits return");
}
void concurrentIds(){
    reset();Events events;FFDownloadTool tool(4,20);events.bind(tool);
    std::vector<std::future<std::vector<int>>> producers;
    for(int thread=0;thread<4;++thread)producers.push_back(std::async(std::launch::async,[&,thread]{
        std::vector<int> ids;for(int i=0;i<5;++i)ids.push_back(tool.downloadMem("memory://"+std::to_string(thread)+"/"+std::to_string(i),10+thread,20+i));return ids;}));
    std::vector<int> ids;for(auto &producer:producers){auto result=producer.get();ids.insert(ids.end(),result.begin(),result.end());}
    tool.wait(false);CHECK(pump([&]{return events.succeeded.size()==20;}));std::sort(ids.begin(),ids.end());
    for(int i=0;i<20;++i){CHECK(ids[i]==i);CHECK(events.succeeded[i]);CHECK(events.bytes[i]==state.bytes);CHECK(!tool.abort(i));}
    CHECK(state.calls.size()==20 && state.frees==20);finish("concurrent producers receive unique consecutive IDs and complete independent payloads");
}
void allocationFailure(){
    for(bool toDisk:{false,true}){
        reset();Events events;FFDownloadTool tool(1,20);events.bind(tool);std::string url(512,'u');
        const wxString path=wxString::FromUTF8((directory/"allocation.bin").string());
        allocation_fault::arm(0);bool threw=false;
        try{if(toDisk)tool.downloadDisk(url,path,1,2);else tool.downloadMem(url,1,2);}catch(const std::bad_alloc &){threw=true;}
        auto fault=allocation_fault::disarm();CHECK(threw && fault.triggered);CHECK(state.calls.empty());
        int id=tool.downloadMem("memory://retry",1,2);CHECK(id==1);tool.wait(false);
        CHECK(pump([&]{return events.succeeded.size()==1;}));CHECK(events.succeeded[id]);CHECK(!events.succeeded.count(0));
        finish("lambda capture allocation failure consumes ID but starts no task, then retry succeeds");
    }
}
void destructionWaits(){
    reset();state.gatedUrl="memory://destructor";Events events;
    auto tool=std::make_unique<FFDownloadTool>(1,20);events.bind(*tool);
    tool->downloadMem(state.gatedUrl,1,2);state.gate.await();std::atomic<bool> completed{false};
    auto release=std::async(std::launch::async,[&]{std::this_thread::sleep_for(40ms);bool blocked=!completed.load();state.gate.open();return blocked;});
    tool.reset();completed=true;CHECK(release.get());wxTheApp->ProcessPendingEvents();
    CHECK(state.calls.size()==1 && state.frees==1);CHECK(events.succeeded.empty());
    finish("destructor waits for running task and removes its undelivered event");
}
void zeroWorkers(){
    reset();Events events;FFDownloadTool tool(0,20);events.bind(tool);int id=tool.downloadMem("memory://never-starts",1,2);
    CHECK(id==0 && !tool.abort(id));auto waiting=std::async(std::launch::async,[&]{tool.wait(false);});
    CHECK(waiting.wait_for(40ms)==std::future_status::timeout);tool.wait(true);
    CHECK(waiting.wait_for(3s)==std::future_status::ready);waiting.get();wxTheApp->ProcessPendingEvents();
    CHECK(state.calls.empty() && events.succeeded.empty());finish("zero worker capacity queues forever until explicit clear");
}
}
namespace fnet {
FlashNetworkIntfc::FlashNetworkIntfc(const char *,const char *,const fnet_log_settings_t &)
#include "network_initializers.inc"
{downloadFileMem=fixture::memory;downloadFileDisk=fixture::disk;freeFileData=fixture::freeFile;}
FlashNetworkIntfc::~FlashNetworkIntfc()=default;
}
namespace Slic3r {namespace GUI {
MultiComMgr::MultiComMgr():m_idNum(0),m_login(false),m_httpOnline(false),m_connOnline(false),
    m_connFirstConnected(false),m_blockCommandFailedUpdate(false),m_threadExitEvent(false){}
fnet::FlashNetworkIntfc *MultiComMgr::networkIntfc(){return fixture::network;}
}}
int main(int argc,char **argv){
    if(argc!=2)return 2;fixture::directory=argv[1];std::filesystem::create_directories(fixture::directory);
    int wxargc=1;char *wxargv[]={argv[0],nullptr};wxApp::SetInstance(new wxAppConsole);if(!wxEntryStart(wxargc,wxargv))return 2;
    int result=0;
    try{CHECK(wxTheApp->CallOnInit());fnet::FlashNetworkIntfc network("","",{});fixture::network=&network;MultiComMgr::inst();
        fixture::memoryResults();fixture::diskResults();fixture::activeAndQueuedAbort();fixture::waitAbort();
        fixture::waitWithoutAbort();fixture::concurrentIds();fixture::allocationFailure();fixture::destructionWaits();fixture::zeroWorkers();
        std::printf("PASS download_tool cases=%u assertions=%u\n",fixture::cases,fixture::checks);
    }catch(const std::exception &error){allocation_fault::disarm();std::fprintf(stderr,"FAIL download_tool: %s\n",error.what());result=1;}
    delete MultiComMgr::inst();wxEntryCleanup();return result;
}
