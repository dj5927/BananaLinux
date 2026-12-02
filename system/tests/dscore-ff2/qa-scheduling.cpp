#include "banana_ff_scheduling.h"
#include "pacer.h"
#include <cassert>
#include <cerrno>
#include <initializer_list>
static int policy=SCHED_RR,priority=5,sets=0,fail=0;
static Uint64 ticks=1;
static int naps=0;
extern "C" Uint64 SDL_GetPerformanceCounter(){return ticks;}
extern "C" Uint64 SDL_GetPerformanceFrequency(){return 1000000;}
extern "C" int clock_nanosleep(clockid_t,int,const timespec* t,timespec*){
 ++naps;ticks+=static_cast<Uint64>(t->tv_sec)*1000000+t->tv_nsec/1000;return 0;
}
extern "C" int pthread_getschedparam(pthread_t,int* p,sched_param* s) noexcept { *p=policy;s->sched_priority=priority;return 0; }
extern "C" int pthread_setschedparam(pthread_t,int p,const sched_param* s) noexcept {
 ++sets;if(fail)return EPERM;policy=p;priority=s->sched_priority;return 0;
}
int main(){
 for(int original:{SCHED_RR,SCHED_FIFO}) {
  policy=original;priority=7;sets=0;
  {ds::sdl::FastForwardScheduling f;f.update(false);assert(!sets);
   f.update(true);assert(f.demoted()&&policy==SCHED_OTHER&&priority==0&&sets==1);
   for(int i=0;i<10000;++i)f.update(true);assert(sets==1);
   f.update(false);assert(!f.demoted()&&policy==original&&priority==7&&sets==2);
   f.update(true);}
  assert(policy==original&&priority==7&&sets==4);
 }
 policy=SCHED_OTHER;priority=0;sets=0;{ds::sdl::FastForwardScheduling f;f.update(true);f.update(false);}assert(!sets);
 policy=SCHED_RR;priority=5;sets=0;fail=1;{ds::sdl::FastForwardScheduling f;f.update(true);assert(!f.demoted());f.update(false);}assert(sets==1&&policy==SCHED_RR);
 std::puts("PASS RR/FIFO only during FF, exact restoration, no per-frame policy calls, normal tasks and permission failure");
 ds::sdl::Pacer p(16715000);p.set_rt_relief(0.95,1000000000);
 for(int i=0;i<20;++i){ticks+=8000;p.unthrottled();}assert(naps>0);
 const int before=naps;p.suspend_rt_relief(true);
 for(int i=0;i<100;++i){ticks+=8000;p.unthrottled();}assert(naps==before);
 p.suspend_rt_relief(false);for(int i=0;i<20;++i){ticks+=8000;p.unthrottled();}assert(naps>before);
 std::puts("PASS unlimited keeps fallback RT relief; fair FF suspends it and normal mode restores it");
}
