// SPDX-License-Identifier: GPL-3.0-or-later
// Actual audio.cpp, deterministic SDL sink with 2048-frame device periods.
#include "audio.h"
#include "core/nds.h"
#include <cassert>
#include <cmath>
#include <deque>
#include <fstream>
#include <iostream>
#include <string>
static double clock_us=0,next_period=0;
static std::deque<std::int16_t> queued;
static std::vector<std::int16_t> played;
static bool paused=false,stopped=false;
static SDL_AudioCallback callback=nullptr;
static void* callback_user=nullptr;
extern "C" {
Uint64 SDL_GetPerformanceCounter(){return static_cast<Uint64>(clock_us);}
Uint64 SDL_GetPerformanceFrequency(){return 1000000;}
const char* SDL_GetCurrentAudioDriver(){return "alsa";}
const char* SDL_GetError(){return "mock";}
SDL_AudioDeviceID SDL_OpenAudioDevice(const char*,int,const SDL_AudioSpec* want,SDL_AudioSpec* got,int){
  *got=*want; got->freq=48000; got->samples=2048;
  callback=want->callback;callback_user=want->userdata; return 1;
}
void SDL_CloseAudioDevice(SDL_AudioDeviceID){}
int SDL_GetDefaultAudioInfo(char**,SDL_AudioSpec*,int){return -1;}
void SDL_PauseAudioDevice(SDL_AudioDeviceID,int p){paused=p!=0;}
void SDL_ClearQueuedAudio(SDL_AudioDeviceID){queued.clear();}
Uint32 SDL_GetQueuedAudioSize(SDL_AudioDeviceID){return queued.size()*2;}
SDL_AudioStatus SDL_GetAudioDeviceStatus(SDL_AudioDeviceID){return stopped?SDL_AUDIO_STOPPED:SDL_AUDIO_PLAYING;}
int SDL_QueueAudio(SDL_AudioDeviceID,const void* p,Uint32 bytes){
  auto* v=static_cast<const std::int16_t*>(p); queued.insert(queued.end(),v,v+bytes/2); return 0;
}
int SDL_GetNumAudioDevices(int){return 0;}
const char* SDL_GetAudioDeviceName(int,int){return "mock";}
Uint32 SDL_DequeueAudio(SDL_AudioDeviceID,void*,Uint32){return 0;}
}
int main(int argc,char** argv){
  assert(argc>=5);
  const std::string mode=argv[1],dest=argv[4];
  const double actual=std::atof(argv[2]);
  const double seconds=std::atof(argv[3]);
  ds::sdl::Audio audio; ds::NDS nds; assert(audio.open());
  audio.set_buffer_ms(50.2);
  const double frame_us=audio.FRAME_MS*1000;
  double generated=0; std::uint64_t input_n=0;
  std::ofstream trace(dest+".csv");
  unsigned frames=0;
  while(clock_us<seconds*1000000){
    const bool ff=mode!="normal" && (mode!="transition" || (clock_us>=2000000 && clock_us<6000000));
    const double speed=ff?actual:1.0;
    // Alternate 1/15-ms work bursts; the average emulated clock stays exact.
    const double jitter=mode=="jitter" ? (frames%2 ? 0.2:1.8) : 1.0;
    clock_us+=frame_us/speed*jitter;
    while(next_period<=clock_us){
      if(!paused) {
        if(callback){
          std::int16_t period[2048*2];
          callback(callback_user,reinterpret_cast<Uint8*>(period),sizeof period);
          played.insert(played.end(),period,period+2048*2);
        }else for(unsigned i=0;i<2048*2;++i){
          played.push_back(queued.empty()?0:queued.front());
          if(!queued.empty())queued.pop_front();
        }
      }
      next_period+=2048.0/48000*1000000;
    }
    generated+=nds.spu.hz*frame_us/1000000;
    const auto n=static_cast<std::uint64_t>(generated)-input_n;
    nds.spu.pcm.resize(n*2); nds.spu.pos=0;
    for(std::size_t i=0;i<n;++i){
      const auto value=static_cast<std::int16_t>(18000*std::sin(2*3.141592653589793*440*(input_n+i)/nds.spu.hz));
      nds.spu.pcm[2*i]=value; nds.spu.pcm[2*i+1]=-value;
    }
    input_n+=n;
#if defined(BASELINE)
    audio.push(nds,ff);
#else
    audio.push(nds,mode=="uncapped",ff && mode!="uncapped"?2.0:0.0);
#endif
    trace<<clock_us<<","<<audio.queued_frames()<<","<<audio.rate_trim_ppm()<<","<<audio.stats().dropped<<"\n";
    ++frames;
  }
  std::ofstream out(dest,std::ios::binary);
  out.write(reinterpret_cast<const char*>(played.data()),played.size()*2);
  std::cout<<"frames="<<frames<<" dropped="<<audio.stats().dropped<<" dry="<<audio.stats().dry<<" max_queue="<<audio.stats().max_depth<<"\n";
}
