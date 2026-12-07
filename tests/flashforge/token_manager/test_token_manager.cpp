// Reconstructed after workspace loss from retained fixture fragments and case
// descriptions. The original token manager and support TUs remain unchanged.
#include "WanDevTokenMgr.hpp"
#include "MultiComEvent.hpp"
#include "MultiComUtils.hpp"
#include <wx/app.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <future>
#include <mutex>
#include <new>
#include <optional>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

using namespace Slic3r::GUI;
using namespace std::chrono_literals;
extern "C" time_t __real_time(time_t *) noexcept;
extern "C" int __real_pthread_cond_timedwait(pthread_cond_t *,pthread_mutex_t *,const struct timespec *);

namespace fixture {
unsigned checks=0,cases=0;
thread_local bool managerWorker=false;
constexpr time_t Epoch=123456;
void require(bool condition,const char *expression,int line) {
    ++checks;
    if(!condition) throw std::runtime_error(std::to_string(line)+": "+expression);
}
#define CHECK(...) fixture::require(bool((__VA_ARGS__)),#__VA_ARGS__,__LINE__)
[[noreturn]] void fatal(const char *message) {
    std::fprintf(stderr,"FAIL token_manager coordination: %s\n",message);std::fflush(stderr);std::_Exit(3);
}

namespace allocation {
struct Trace { int failAt=-1;unsigned attempts=0;bool triggered=false;std::array<std::size_t,64> sizes{}; };
thread_local Trace trace;
thread_local bool enabled=false;
void arm(int failAt) {trace=Trace{};trace.failAt=failAt;enabled=true;}
Trace disarm() {enabled=false;return trace;}
void before(std::size_t size) {
    if(!enabled) return;
    unsigned index=trace.attempts++;
    if(index<trace.sizes.size()) trace.sizes[index]=size;
    if(trace.failAt>=0 && index==unsigned(trace.failAt)) {trace.triggered=true;enabled=false;throw std::bad_alloc();}
}
struct Pause {
    bool previous=enabled;
    Pause(){enabled=false;}
    ~Pause(){enabled=previous;}
};
}
struct ExternalScope {
    bool previous=managerWorker;
    ExternalScope(){managerWorker=false;}
    ~ExternalScope(){managerWorker=previous;}
};

struct ManualClock {
    std::mutex mutex;
    std::condition_variable changed;
    std::vector<time_t> values;
    unsigned calls=0,released=0;
    bool enabled=false,open=false;
    void reset(std::vector<time_t> samples={}) {
        std::lock_guard<std::mutex> lock(mutex);
        values=std::move(samples);calls=released=0;enabled=!values.empty();open=false;
    }
    bool await(unsigned count,std::chrono::milliseconds timeout=2500ms) {
        std::unique_lock<std::mutex> lock(mutex);
        return changed.wait_for(lock,timeout,[&]{return calls>=count;});
    }
    void release(unsigned count) {std::lock_guard<std::mutex> lock(mutex);released=count;changed.notify_all();}
    void releaseAll() {std::lock_guard<std::mutex> lock(mutex);open=true;changed.notify_all();}
    time_t read(time_t *output) {
        ExternalScope external;
        std::unique_lock<std::mutex> lock(mutex);
        if(!enabled) return __real_time(output);
        const unsigned index=calls++;
        changed.notify_all();
        if(!changed.wait_for(lock,10s,[&]{return open || released>index;})) fatal("clock sample was not released");
        const time_t value=values[std::min<std::size_t>(index,values.size()-1)];
        if(output) *output=value;
        return value;
    }
} clock;

struct WaitObserver {
    std::mutex mutex;
    std::condition_variable changed;
    unsigned entered=0;
    std::vector<int> results;
    void reset(){std::lock_guard<std::mutex> lock(mutex);entered=0;results.clear();}
    void before(){ExternalScope external;std::lock_guard<std::mutex> lock(mutex);++entered;changed.notify_all();}
    void after(int result){ExternalScope external;std::lock_guard<std::mutex> lock(mutex);results.push_back(result);changed.notify_all();}
    bool await(unsigned count,std::chrono::milliseconds timeout=2500ms) {
        std::unique_lock<std::mutex> lock(mutex);
        return changed.wait_for(lock,timeout,[&]{return entered>=count;});
    }
    bool sawTimeout(){std::lock_guard<std::mutex> lock(mutex);return std::find(results.begin(),results.end(),ETIMEDOUT)!=results.end();}
} waits;

com_token_data_t data(std::string access="initial-access",std::string refresh="initial-refresh",int expires=3600,time_t start=Epoch) {
    return {expires,std::move(access),std::move(refresh),start};
}
struct Refresh {
    std::mutex mutex;
    std::condition_variable changed;
    com_token_data_t output=data("new-access","new-refresh");
    ComErrno result=COM_OK;
    bool throws=false;
    int failAllocation=-1;
    unsigned calls=0;
    std::vector<std::string> inputs;
    std::vector<int> timeouts;
    void reset(com_token_data_t reply=data("new-access","new-refresh"),ComErrno code=COM_OK) {
        std::lock_guard<std::mutex> lock(mutex);
        output=std::move(reply);result=code;throws=false;failAllocation=-1;calls=0;inputs.clear();timeouts.clear();
    }
    ComErrno invoke(const std::string &input,com_token_data_t &value,int timeout) {
        ComErrno code;
        int fault;
        {
            ExternalScope external;
            std::lock_guard<std::mutex> lock(mutex);
            ++calls;inputs.push_back(input);timeouts.push_back(timeout);changed.notify_all();
            if(throws) throw std::runtime_error("fixture refresh exception");
            // Failure outputs are intentionally fully initialized. This tests
            // the manager contract without pretending the real error helper's
            // untouched scalar output is defined behavior.
            value=output;code=result;fault=failAllocation;
        }
        if(fault>=0) allocation::arm(fault);
        return code;
    }
    bool await(unsigned count,std::chrono::milliseconds timeout=2500ms) {
        std::unique_lock<std::mutex> lock(mutex);
        return changed.wait_for(lock,timeout,[&]{return calls>=count;});
    }
} refresh;

class Manager:public WanDevTokenMgr {
public:
    void QueueEvent(wxEvent *event) override {
        // Framework allocation failures previously exposed wx queue UB.
        // Keep normal real queue semantics, pausing injected faults inside wx.
        allocation::Pause pause;
        wxEvtHandler::QueueEvent(event);
    }
};
struct Events {
    std::vector<com_token_data_t> values;
    std::vector<ComErrno> results;
    void bind(Manager &manager) {
        manager.Bind(COM_REFRESH_TOKEN_EVENT,[&](ComRefreshTokenEvent &event){
            values.push_back(event.tokenData);results.push_back(event.ret);
        });
    }
};
struct Running {
    Manager &manager;
    bool started=false;
    explicit Running(Manager &value):manager(value){}
    void start(){manager.start();started=true;}
    void close(){if(started){clock.releaseAll();manager.exit();started=false;}}
    ~Running(){close();}
};
bool pump(const std::function<bool()> &done,std::chrono::milliseconds timeout=2500ms) {
    auto until=std::chrono::steady_clock::now()+timeout;
    do {wxTheApp->ProcessPendingEvents();if(done())return true;std::this_thread::sleep_for(1ms);}
    while(std::chrono::steady_clock::now()<until);
    wxTheApp->ProcessPendingEvents();return done();
}
void finish(const char *name) {
    allocation::disarm();wxTheApp->ProcessPendingEvents();
    CHECK(std::all_of(refresh.timeouts.begin(),refresh.timeouts.end(),[](int n){return n==ComTimeoutWanB;}));
    ++cases;std::printf("PASS %s\n",name);std::fflush(stdout);
}
void reset() {allocation::disarm();clock.reset();waits.reset();refresh.reset();wxTheApp->ProcessPendingEvents();}

void initialization() {
    reset();Events events;Manager manager;events.bind(manager);
    const auto original=data(std::string("abc\0def",7),"refresh-one");
    manager.initalize(original,nullptr);
    {auto token=manager.getScopedToken();CHECK(token.accessToken()==original.accessToken);}
    CHECK(events.results.empty());CHECK(refresh.calls==0);
    manager.initalize(data("other","refresh-two"),nullptr);
    {auto token=manager.getScopedToken();CHECK(token.accessToken()=="other");}
    finish("initialization, embedded null and replacement");
}
void explicitSuccess() {
    reset();Events events;Manager manager;events.bind(manager);manager.initalize(data(),nullptr);
    auto token=manager.getScopedToken();CHECK(manager.refreshToken(token)==COM_OK);
    CHECK(token.accessToken()=="new-access");CHECK(events.values.empty());
    CHECK(pump([&]{return events.values.size()==1;}));
    CHECK(events.results[0]==COM_OK);CHECK(events.values[0].accessToken=="new-access");
    CHECK(events.values[0].refreshToken=="new-refresh");CHECK(events.values[0].expiresIn==3600);
    CHECK(events.values[0].startTime==Epoch);CHECK(refresh.inputs==std::vector<std::string>{"initial-refresh"});
    finish("explicit refresh cache, token guard and queued event");
}
void definedErrors() {
    for(ComErrno result:{COM_ERROR,COM_UNAUTHORIZED,COM_ABORTED_BY_USER}) {
        reset();refresh.reset(data("error-payload","error-refresh",20,42),result);
        Events events;Manager manager;events.bind(manager);manager.initalize(data(),nullptr);
        auto token=manager.getScopedToken();CHECK(manager.refreshToken(token)==result);
        CHECK(token.accessToken()=="initial-access");
        {auto current=manager.getScopedToken();CHECK(current.accessToken()=="initial-access");}
        CHECK(pump([&]{return events.values.size()==1;}));
        CHECK(events.results[0]==result);CHECK(events.values[0].accessToken=="error-payload");
        CHECK(events.values[0].expiresIn==20 && events.values[0].startTime==42);
        finish("defined failure payload preserves cached access token");
    }
}
void sharedGuard() {
    reset();Events events;Manager manager;events.bind(manager);manager.initalize(data(),nullptr);
    auto other=manager.getScopedToken();
    std::promise<void> ready;
    auto future=std::async(std::launch::async,[&]{auto token=manager.getScopedToken();ready.set_value();return manager.refreshToken(token);});
    ready.get_future().wait();
    CHECK(future.wait_for(50ms)==std::future_status::timeout);
    {std::lock_guard<std::mutex> lock(refresh.mutex);CHECK(refresh.calls==0);}
    other.unlockToken();
    CHECK(future.wait_for(2500ms)==std::future_status::ready);CHECK(future.get()==COM_OK);
    CHECK(pump([&]{return events.values.size()==1;}));
    finish("another shared guard blocks refresh until released");
}
void helperException() {
    reset();refresh.throws=true;Events events;Manager manager;events.bind(manager);manager.initalize(data(),nullptr);
    auto token=manager.getScopedToken();bool threw=false;
    try{manager.refreshToken(token);}catch(const std::runtime_error &error){threw=std::string(error.what())=="fixture refresh exception";}
    CHECK(threw);CHECK(events.values.empty());
    refresh.throws=false;
    auto next=manager.getScopedToken();CHECK(next.accessToken()=="initial-access");
    CHECK(manager.refreshToken(next)==COM_OK);CHECK(next.accessToken()=="new-access");
    CHECK(pump([&]{return events.values.size()==1;}));finish("helper exception releases lock and permits retry");
}
void repeatedRefresh() {
    reset();Events events;Manager manager;events.bind(manager);manager.initalize(data(),nullptr);
    auto first=manager.getScopedToken();CHECK(manager.refreshToken(first)==COM_OK);first.unlockToken();
    refresh.output=data(std::string("x\0y",3),"third-refresh",700,Epoch+5);
    auto second=manager.getScopedToken();CHECK(manager.refreshToken(second)==COM_OK);
    CHECK(second.accessToken()==std::string("x\0y",3));second.unlockToken();
    refresh.output=data("","",800,Epoch+9);
    auto third=manager.getScopedToken();CHECK(manager.refreshToken(third)==COM_OK);CHECK(third.accessToken().empty());
    CHECK(pump([&]{return events.values.size()==3;}));
    CHECK(refresh.inputs==std::vector<std::string>({"initial-refresh","new-refresh","third-refresh"}));
    CHECK(events.values[0].accessToken=="new-access" && events.values[0].expiresIn==3600);
    CHECK(events.values[1].accessToken==std::string("x\0y",3) && events.values[1].startTime==Epoch+5);
    CHECK(events.values[2].accessToken.empty() && events.values[2].refreshToken.empty());
    finish("repeated refresh forwards tokens and owns isolated event payloads");
}
void scopedCopyAllocationFailure() {
    reset();Events events;Manager manager;events.bind(manager);manager.initalize(data(std::string(320,'a'),"r"),nullptr);
    allocation::arm(0);bool threw=false;
    try{auto token=manager.getScopedToken();}catch(const std::bad_alloc &){threw=true;}
    auto trace=allocation::disarm();CHECK(threw && trace.triggered);
    auto token=manager.getScopedToken();CHECK(token.accessToken()==std::string(320,'a'));
    CHECK(manager.refreshToken(token)==COM_OK);CHECK(token.accessToken()=="new-access");
    CHECK(pump([&]{return events.values.size()==1;}));finish("scoped token allocation failure leaves lock usable");
}
void threadConstructionAllocationFailure() {
    for(int failure:{0,1}) {
        reset();Events events;Manager manager;events.bind(manager);manager.initalize(data(),nullptr);
        allocation::arm(failure);bool threw=false;
        try{manager.start();}catch(const std::bad_alloc &){threw=true;}
        auto trace=allocation::disarm();CHECK(threw && trace.triggered);
        clock.reset({Epoch,Epoch});Running worker(manager);worker.start();CHECK(clock.await(1));
        clock.release(1);CHECK(waits.await(1));worker.close();
        CHECK(refresh.calls==0);finish("thread allocation failure followed by real start and join");
    }
}
void refreshAllocationFailures() {
    for(int failure=0;failure<6;++failure) {
        reset();const std::string oldAccess(192,'a'),oldRefresh(128,'r'),newAccess(320,'b'),newRefresh(300,'s');
        refresh.output=data(newAccess,newRefresh,500,Epoch+10);refresh.failAllocation=failure;
        Events events;Manager manager;events.bind(manager);manager.initalize(data(oldAccess,oldRefresh),nullptr);
        auto token=manager.getScopedToken();bool threw=false;
        try{manager.refreshToken(token);}catch(const std::bad_alloc &){threw=true;}
        auto trace=allocation::disarm();CHECK(threw && trace.triggered);
        CHECK(token.accessToken()==oldAccess);
        {auto current=manager.getScopedToken();CHECK(current.accessToken()==(failure==0?oldAccess:newAccess));}
        wxTheApp->ProcessPendingEvents();CHECK(events.values.size()==std::size_t(failure==5));
        if(failure==5)CHECK(events.values[0].accessToken==newAccess);
        refresh.failAllocation=-1;
        auto retry=manager.getScopedToken();CHECK(manager.refreshToken(retry)==COM_OK);CHECK(retry.accessToken()==newAccess);
        CHECK(refresh.inputs.back()==(failure<=1?oldRefresh:newRefresh));
        CHECK(pump([&]{return events.values.size()==std::size_t(1+(failure==5));}));
        finish("cache, event construction or reacquisition allocation failure with retry");
    }
}
void workerExpiry() {
    for(int expires:{300,299,0,-1}) {
        reset();Events events;Manager manager;events.bind(manager);manager.initalize(data("a","r",expires),nullptr);
        clock.reset({Epoch,Epoch});Running worker(manager);worker.start();CHECK(clock.await(1));clock.release(1);
        CHECK(pump([&]{return events.values.size()==1;}));worker.close();
        CHECK(refresh.calls==1 && events.results[0]==COM_OK);
        {auto token=manager.getScopedToken();CHECK(token.accessToken()=="new-access");}
        finish("worker exact boundary and expired lifetimes refresh");
    }
}
void backwardClock() {
    reset();Events events;Manager manager;events.bind(manager);manager.initalize(data("a","r",300),nullptr);
    clock.reset({Epoch-1,Epoch-1});Running worker(manager);worker.start();CHECK(clock.await(1));clock.release(1);
    CHECK(waits.await(1));worker.close();CHECK(refresh.calls==0);CHECK(events.values.empty());
    finish("backward clock defers expiry");
}
void realTimeout() {
    reset();refresh.output=data("new-access","new-refresh",3600,Epoch+1);
    Events events;Manager manager;events.bind(manager);manager.initalize(data("a","r",301),nullptr);
    clock.reset({Epoch,Epoch+1,Epoch+1});Running worker(manager);worker.start();CHECK(clock.await(1));clock.release(1);
    CHECK(waits.await(1));CHECK(clock.await(2,4500ms));CHECK(waits.sawTimeout());clock.release(2);
    CHECK(pump([&]{return events.values.size()==1;}));worker.close();CHECK(refresh.calls==1);
    finish("real three-second timeout reaches token expiry");
}
void exitWakeup() {
    reset();Events events;Manager manager;events.bind(manager);manager.initalize(data("a","r",301),nullptr);
    clock.reset({Epoch,Epoch+1});Running worker(manager);worker.start();CHECK(clock.await(1));clock.release(1);
    CHECK(waits.await(1));worker.close();CHECK(pump([&]{return events.values.size()==1;}));CHECK(refresh.calls==1);
    finish("exit wakeup still completes expiry refresh in current iteration");
}
void restart() {
    reset();Events events;Manager manager;events.bind(manager);
    for(int i=0;i<2;++i) {
        clock.reset({Epoch,Epoch});waits.reset();manager.initalize(data("a","r",3600),nullptr);
        Running worker(manager);worker.start();CHECK(clock.await(1));clock.release(1);CHECK(waits.await(1));worker.close();
    }
    CHECK(refresh.calls==0 && events.values.empty());finish("reinitialize and restart after completed join");
}
}

void *operator new(std::size_t size) {
    fixture::allocation::before(size);if(void *p=std::malloc(size?size:1))return p;throw std::bad_alloc();
}
void *operator new[](std::size_t size){return ::operator new(size);}
void operator delete(void *p) noexcept{std::free(p);}
void operator delete[](void *p) noexcept{std::free(p);}
void operator delete(void *p,std::size_t) noexcept{std::free(p);}
void operator delete[](void *p,std::size_t) noexcept{std::free(p);}
extern "C" time_t __wrap_time(time_t *output) noexcept {
    fixture::managerWorker=true;return fixture::clock.read(output);
}
extern "C" int __wrap_pthread_cond_timedwait(pthread_cond_t *condition,pthread_mutex_t *mutex,const struct timespec *deadline) {
    bool observe=fixture::managerWorker;
    if(observe)fixture::waits.before();
    int result=__real_pthread_cond_timedwait(condition,mutex,deadline);
    if(observe)fixture::waits.after(result);
    return result;
}
ComErrno Slic3r::GUI::MultiComUtils::refreshToken(const std::string &token,com_token_data_t &output,int timeout) {
    return fixture::refresh.invoke(token,output,timeout);
}
int main(int argc,char **argv) {
    wxApp::SetInstance(new wxAppConsole);
    if(!wxEntryStart(argc,argv))return 2;
    int result=0;
    try {
        CHECK(wxTheApp->CallOnInit());
        fixture::initialization();fixture::explicitSuccess();fixture::definedErrors();fixture::sharedGuard();
        fixture::helperException();fixture::repeatedRefresh();fixture::scopedCopyAllocationFailure();
        fixture::threadConstructionAllocationFailure();fixture::refreshAllocationFailures();
        fixture::workerExpiry();fixture::backwardClock();fixture::realTimeout();fixture::exitWakeup();fixture::restart();
        std::printf("PASS token_manager cases=%u assertions=%u\n",fixture::cases,fixture::checks);
    }catch(const std::exception &error){
        fixture::allocation::disarm();std::fprintf(stderr,"FAIL token_manager: %s\n",error.what());result=1;
    }
    wxEntryCleanup();return result;
}
