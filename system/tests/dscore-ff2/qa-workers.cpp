#include "core/host_cores.h"
#include <pthread.h>
#include <sched.h>
#include <mutex>
#include <map>
#include <set>
#include <thread>
#include <vector>
#include <atomic>
#include <cassert>
#include <cstdio>
struct Policy{int policy=SCHED_RR,priority=5;};
static std::mutex mock_m;
static std::map<pthread_t,Policy> policies;
static std::set<pthread_t> dead;
extern "C" int sched_getscheduler(pid_t) noexcept{return SCHED_RR;}
extern "C" int sched_getparam(pid_t,sched_param* p) noexcept{p->sched_priority=5;return 0;}
extern "C" int pthread_getschedparam(pthread_t t,int* p,sched_param* s) noexcept{
 std::lock_guard<std::mutex> l(mock_m);assert(!dead.count(t));auto v=policies[t];*p=v.policy;s->sched_priority=v.priority;return 0;
}
extern "C" int pthread_setschedparam(pthread_t t,int p,const sched_param* s) noexcept{
 std::lock_guard<std::mutex> l(mock_m);assert(!dead.count(t));policies[t]={p,s->sched_priority};return 0;
}
static Policy get(pthread_t t){int p;sched_param s{};pthread_getschedparam(t,&p,&s);return {p,s.sched_priority};}
static void born(){std::lock_guard<std::mutex> l(mock_m);dead.erase(pthread_self());policies[pthread_self()]={SCHED_RR,5};}
static void joined(pthread_t t){std::lock_guard<std::mutex> l(mock_m);dead.insert(t);}
int main(){
 ds::latch_worker_sched();std::atomic<int> ready{0};std::atomic<bool> quit{false};
 std::vector<std::thread> threads;std::vector<pthread_t> ids;
 for(auto role:{ds::ThreadRole::Band,ds::ThreadRole::Line,ds::ThreadRole::EngineA,ds::ThreadRole::Aux}){
  threads.emplace_back([&,role]{born();ds::place_current_thread(role);++ready;while(!quit)std::this_thread::yield();});ids.push_back(threads.back().native_handle());
 }
 while(ready<4)std::this_thread::yield();sched_param special{};special.sched_priority=11;pthread_setschedparam(ids[1],SCHED_FIFO,&special);
 ds::set_fast_forward_workers(true);
 for(int i=0;i<3;++i)assert(get(ids[i]).policy==SCHED_OTHER);assert(get(ids[3]).policy==SCHED_RR);
 assert(get(pthread_self()).policy==SCHED_RR);
 threads.emplace_back([&]{born();ds::place_current_thread(ds::ThreadRole::Band,2);++ready;while(!quit)std::this_thread::yield();});ids.push_back(threads.back().native_handle());
 while(ready<5)std::this_thread::yield();assert(get(ids.back()).policy==SCHED_OTHER);
 ds::set_fast_forward_workers(false);assert(get(ids[0]).policy==SCHED_RR&&get(ids[0]).priority==5);
 assert(get(ids[1]).policy==SCHED_FIFO&&get(ids[1]).priority==11);assert(get(ids.back()).policy==SCHED_RR);
 quit=true;for(auto& t:threads)t.join();for(auto t:ids)joined(t);
 for(int n=0;n<50;++n){
  ds::set_fast_forward_workers(true);
  std::thread t([]{born();ds::place_current_thread(ds::ThreadRole::Band);});auto id=t.native_handle();t.join();joined(id);
  ds::set_fast_forward_workers(false);
 }
 std::puts("PASS render-worker demotion, exact RR/FIFO restoration, late workers, Aux/main isolation and50 thread-exit/reuse cycles");
}
