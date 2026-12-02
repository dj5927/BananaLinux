// SPDX-License-Identifier: GPL-3.0-or-later
#include "banana_ff_output.h"
#include "banana_ff_clock.h"
#include <cassert>
#include <thread>
#include <chrono>
#include <limits>
int main(){
  using namespace ds::sdl;
  AudioOutputQueue q;
  const std::int16_t one[2]={42,-42};
  for(unsigned i=0;i<q.capacity;++i)assert(q.push(one,1));
  assert(!q.push(one,1));assert(q.size()==q.capacity);
  q.clear();assert(q.size()==0);
  std::int16_t p[2];assert(q.pop(p,1)==0); // consumer acknowledges discard before reuse
  assert(q.push(one,1));assert(q.pop(p,1)==1 && p[0]==42 && p[1]==-42);
  q.reset();
  constexpr unsigned count=300000;
  std::thread consumer([&]{
    for(unsigned i=0;i<count;){
      if(!q.pop(p,1)){std::this_thread::yield();continue;}
      assert(p[0]==static_cast<std::int16_t>(i) && p[1]==static_cast<std::int16_t>(~i));++i;
    }
  });
  for(unsigned i=0;i<count;){
    const std::int16_t v[2]={static_cast<std::int16_t>(i),static_cast<std::int16_t>(~i)};
    if(q.push(v,1))++i;else std::this_thread::yield();
  }
  consumer.join();assert(q.size()==0);
  // A stalled consumer fills a bounded queue; the producer returns immediately.
  for(unsigned i=0;i<q.capacity;++i)assert(q.push(one,1));
  auto start=std::chrono::steady_clock::now();
  for(unsigned i=0;i<1000000;++i)assert(!q.push(one,1));
  assert(std::chrono::steady_clock::now()-start<std::chrono::seconds(2));
  for(unsigned f=0;f<65536;++f){
    const auto x=continuous_audio_lerp(-32768,32767,f);
    assert(x==static_cast<std::int16_t>(-32768+((std::int64_t(65535)*f)>>16)));
  }
  FastForwardClock clock;
  assert(clock.frame(2,100,16715)>0);
  assert(clock.frame(0,200,16715)==0);
  assert(clock.frame(std::numeric_limits<double>::quiet_NaN(),300,16715)==0);
  for(unsigned i=0;i<3000;++i)assert(clock.frame(2,1000+i*8358ull,16715)>0);
}
