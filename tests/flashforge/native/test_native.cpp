#include "ComThreadPool.hpp"
#include "ComCommandQue.hpp"
#include "WaitEvent.hpp"
#include "FreeInDestructor.h"
#include "Singleton.hpp"
#include "WanDevTokenMgr.hpp"
#include <atomic>
#include <chrono>
#include <cstdio>
#include <future>
#include <mutex>
#include <stdexcept>
#include <thread>
#include <typeinfo>
#include <vector>

using namespace Slic3r::GUI;
using namespace std::chrono_literals;

namespace fixture {
unsigned cases=0, checks=0;
void require(bool value,const char *text,int line) {
    ++checks;
    if (!value) throw std::runtime_error(std::to_string(line)+": "+text);
}
#define CHECK(expression) fixture::require(bool(expression),#expression,__LINE__)
void done(const char *name) { ++cases; std::printf("PASS native %s\n",name); }
thread_local bool observe_wait=false;
std::atomic<bool> wait_entered{false};
void await_entry() {
    const auto until=std::chrono::steady_clock::now()+2s;
    while (!wait_entered.load() && std::chrono::steady_clock::now()<until) std::this_thread::yield();
    CHECK(wait_entered.load());
}
struct Instance : Singleton<Instance> {
    static std::atomic<unsigned> constructed;
    int value=73;
    Instance() { ++constructed; }
};
std::atomic<unsigned> Instance::constructed{0};

void cleanup() {
    int first=1, second=2, calls=0; int *pointer=&first;
    { fnet::FreeInDestructor guard(pointer,[&](int *value){ CHECK(value==&first); ++calls; }); pointer=&second; }
    CHECK(calls==1 && pointer==&second); done("cleanup captures its input pointer by value");
    calls=0;
    { fnet::FreeInDestructor guard(static_cast<int*>(nullptr),[&](int *value){ CHECK(value==nullptr); ++calls; }); }
    CHECK(calls==1); done("null cleanup callback is still invoked");
    int argument=3; calls=0;
    { fnet::FreeInDestructorArg guard(&first,[&](int *value,int arg){CHECK(value==&first && arg==3);++calls;},argument); argument=7; }
    CHECK(argument==7 && calls==1); done("cleanup extra argument is copied");
    calls=0;
    try { fnet::FreeInDestructor guard(&first,[&](int *value){CHECK(value==&first);++calls;}); throw std::runtime_error("fixture exception"); }
    catch (const std::runtime_error &error) { CHECK(std::string(error.what())=="fixture exception"); }
    CHECK(calls==1); done("cleanup executes exactly once during stack unwinding");
}

void singleton() {
    std::vector<std::future<Instance*>> futures;
    std::promise<void> start; auto ready=start.get_future().share();
    for (int i=0;i<12;++i) futures.push_back(std::async(std::launch::async,[ready]{ready.wait();return Instance::inst();}));
    start.set_value(); Instance *value=nullptr;
    for (auto &future:futures) { CHECK(future.wait_for(2s)==std::future_status::ready); auto *current=future.get(); CHECK(current!=nullptr); if(value)CHECK(value==current);value=current; }
    CHECK(value->value==73 && Instance::constructed==1 && Instance::inst()==value);
    delete value; done("concurrent singleton initialization produces one actual instance");
}

void thread_pool() {
    { ComThreadPool pool(0,10); std::atomic<int> calls{0}; pool.wait(); pool.post([&]{++calls;}); pool.clear(); pool.wait(); CHECK(calls==0); }
    done("zero worker capacity retains tasks until clear; empty wait completes");
    {
        ComThreadPool pool(1,5000); std::promise<void> entered,release; auto gate=release.get_future().share();
        std::vector<int> order; pool.post([&]{entered.set_value();gate.wait();order.push_back(1);});
        CHECK(entered.get_future().wait_for(2s)==std::future_status::ready);
        pool.post([&]{order.push_back(2);}); pool.post([&]{order.push_back(3);});
        auto waiting=std::async(std::launch::async,[&]{pool.wait();});
        CHECK(waiting.wait_for(20ms)==std::future_status::timeout); release.set_value();
        CHECK(waiting.wait_for(2s)==std::future_status::ready); waiting.get(); CHECK(order==std::vector<int>({1,2,3}));
        pool.post([&]{order.push_back(4);}); pool.wait(); CHECK(order==std::vector<int>({1,2,3,4}));
    }
    done("single worker preserves FIFO, wait blocks for active work and idle workers wake");
    {
        ComThreadPool pool(1,5000); std::promise<void> entered,release; auto gate=release.get_future().share(); std::atomic<int> queued{0};
        pool.post([&]{entered.set_value();gate.wait();}); CHECK(entered.get_future().wait_for(2s)==std::future_status::ready);
        pool.post([&]{++queued;}); pool.post([&]{++queued;}); pool.clear(); release.set_value(); pool.wait(); CHECK(queued==0);
    }
    done("clear discards pending tasks while active work finishes");
    {
        ComThreadPool pool(2,5000); std::promise<void> release;auto gate=release.get_future().share();std::atomic<int> entered{0},finished{0};
        for(int i=0;i<2;++i)pool.post([&]{++entered;gate.wait();++finished;});
        const auto until=std::chrono::steady_clock::now()+2s;while(entered<2 && std::chrono::steady_clock::now()<until)std::this_thread::yield();
        CHECK(entered==2 && finished==0);release.set_value();pool.wait();CHECK(finished==2);
    }
    done("configured worker capacity permits two simultaneous tasks");
    {
        ComThreadPool pool(1,5);std::atomic<int> calls{0};pool.post([&]{++calls;});pool.wait();std::this_thread::sleep_for(40ms);pool.post([&]{++calls;});pool.wait();CHECK(calls==2);
    }
    done("a later task runs after the worker expiry interval");
    {
        auto pool=std::make_unique<ComThreadPool>(1,5000);std::promise<void> entered,release;auto gate=release.get_future().share();std::atomic<int> queued{0};
        pool->post([&]{entered.set_value();gate.wait();});CHECK(entered.get_future().wait_for(2s)==std::future_status::ready);pool->post([&]{++queued;});
        auto destroying=std::async(std::launch::async,[owner=std::move(pool)]()mutable{owner.reset();});
        CHECK(destroying.wait_for(20ms)==std::future_status::timeout);release.set_value();CHECK(destroying.wait_for(2s)==std::future_status::ready);destroying.get();CHECK(queued==0);
    }
    done("destructor waits for active work and cancels pending work");
}

void wait_event() {
    WaitEvent event;CHECK(!event.get());event.set(false);CHECK(!event.waitTrue(15));event.set(true);CHECK(event.get());event.set(true);CHECK(event.waitTrue(0));event.set(false);CHECK(!event.get());
    done("wait state, same-state updates and actual timeout");
    wait_entered=false;
    auto worker=std::async(std::launch::async,[&]{observe_wait=true;bool value=event.waitTrue(2000);observe_wait=false;return value;});
    await_entry();event.set(true);CHECK(worker.wait_for(2s)==std::future_status::ready);CHECK(worker.get() && event.get());
    done("state update wakes the real Boost condition wait");
}

std::atomic<int> destroyed{0};
template<int Kind> struct Command : ComCommand {
    ~Command()override{++destroyed;}
    ComErrno exec(const com_command_exec_data_t &)override{return COM_OK;}
};
void queues() {
    ComCommandQue queue;CHECK(!queue.get(999));CHECK(!queue.getFront(0));queue.pop(999);queue.clear();
    auto a=std::make_shared<Command<1>>();auto b=std::make_shared<Command<2>>();auto c=std::make_shared<Command<3>>();
    CHECK(a->commandId()!=b->commandId());CHECK(!a->isDup(b.get()));auto same=std::make_shared<Command<1>>();CHECK(a->isDup(same.get()));
    bool threw=false;try{a->isDup(nullptr);}catch(const std::bad_typeid&){threw=true;}CHECK(threw);
    queue.pushBack(c,30);queue.pushBack(a,10);queue.pushBack(b,10);CHECK(queue.getFront(0)==a);queue.pop(a->commandId());CHECK(queue.getFront(0)==b);queue.pop(b->commandId());CHECK(queue.getFront(0)==c);queue.pop(c->commandId());CHECK(!queue.getFront(0));
    done("queue handles absent IDs, ascending stable priority and real RTTI duplicate policy");
    queue.pushBack(a,10);queue.pushBack(b,20);queue.pushBack(c,30);auto dup=std::make_shared<Command<3>>();
    queue.pushBack(dup,35,true);CHECK(!queue.get(dup->commandId()));CHECK(queue.getFront(0)==a);
    queue.pushBack(dup,25,true);CHECK(queue.getFront(0)==a);queue.pushBack(dup,5,true);CHECK(queue.getFront(0)==c);
    queue.pushBack(dup,5,true);CHECK(queue.getFront(0)==c);queue.pop(c->commandId());CHECK(queue.getFront(0)==a);
    queue.pushBack(same,0,true);CHECK(queue.getFront(0)==a && !queue.get(same->commandId()));queue.clear();
    done("duplicate priority only improves and preserves the originally queued object");
    wait_entered=false;
    auto waiting=std::async(std::launch::async,[&]{observe_wait=true;auto front=queue.getFront(2000);observe_wait=false;return front;});
    await_entry();queue.pushBack(b,-17);CHECK(waiting.wait_for(2s)==std::future_status::ready);CHECK(waiting.get()==b);CHECK(queue.get(b->commandId())==b);queue.clear();
    done("producer insertion wakes the actual queue wait");
    const int before=destroyed;{auto owned=std::make_shared<Command<4>>();queue.pushBack(owned,3);owned.reset();CHECK(destroyed==before);queue.clear();CHECK(destroyed==before+1);}
    done("queue clear releases its shared ownership");
}

void scoped_tokens() {
    boost::shared_mutex first,second;std::string source="original-access-token-with-owned-storage";
    {ScopedWanDevToken token(source,first);source="changed";CHECK(token.accessToken()=="original-access-token-with-owned-storage");CHECK(!first.try_lock());token.unlockToken();CHECK(first.try_lock());first.unlock();}
    done("scoped token copies string and explicitly releases its shared lock");
    {ScopedWanDevToken token(source,first);ScopedWanDevToken moved(std::move(token));CHECK(moved.accessToken()==source);CHECK(!first.try_lock());}
    CHECK(first.try_lock());first.unlock();done("move construction transfers shared-lock ownership");
    {ScopedWanDevToken left("left",first),right("right",second);left=std::move(right);CHECK(left.accessToken()=="right");CHECK(first.try_lock());first.unlock();CHECK(!second.try_lock());}
    CHECK(second.try_lock());second.unlock();done("move assignment releases the prior mutex and transfers the new guard");
}
}

extern "C" int __real_pthread_cond_timedwait(pthread_cond_t*,pthread_mutex_t*,const timespec*);
extern "C" int __wrap_pthread_cond_timedwait(pthread_cond_t *condition,pthread_mutex_t *mutex,const timespec *deadline) {
    if(fixture::observe_wait)fixture::wait_entered.store(true);
    return __real_pthread_cond_timedwait(condition,mutex,deadline);
}
int main() {
    try {fixture::cleanup();fixture::singleton();fixture::thread_pool();fixture::wait_event();fixture::queues();fixture::scoped_tokens();
        std::printf("PASS native cases=%u assertions=%u\n",fixture::cases,fixture::checks);return 0;}
    catch(const std::exception &error){std::fprintf(stderr,"FAIL native: %s\n",error.what());return 1;}
}
