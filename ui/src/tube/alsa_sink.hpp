#pragma once
// Explicit single ALSA output owner. GPL-3.0-only.
#include <alsa/asoundlib.h>
#include <cstdint>
#include <cstddef>
#include <string>
namespace tube {
class AlsaSink {
    snd_pcm_t* pcm_=nullptr;
public:
    AlsaSink()=default;AlsaSink(const AlsaSink&)=delete;AlsaSink& operator=(const AlsaSink&)=delete;
    ~AlsaSink(){close();}
    void close(){if(pcm_){snd_pcm_drop(pcm_);snd_pcm_close(pcm_);pcm_=nullptr;}}
    // Trusted owner supplies the exact current device before clients are
    // redirected. Do not use this to change the global ALSA config or mixer.
    int open(const std::string& route){
        close();if(route.empty()||route.find('\0')!=std::string::npos)return -EINVAL;
        int r=snd_pcm_open(&pcm_,route.c_str(),SND_PCM_STREAM_PLAYBACK,SND_PCM_NONBLOCK);
        if(r<0){pcm_=nullptr;return r;}
        r=snd_pcm_set_params(pcm_,SND_PCM_FORMAT_S16_LE,SND_PCM_ACCESS_RW_INTERLEAVED,2,48000,0,50000);
        if(r<0)close();
        return r;
    }
    // Called only on a dedicated audio thread. Retain partially written
    // frames and limit recovery/waits; failure goes back to the UI supervisor.
    int write(const std::int16_t* samples,std::size_t frames){
        if(!pcm_||!samples||!frames)return -EINVAL;
        std::size_t done=0;unsigned waits=0;
        while(done<frames){
            auto n=snd_pcm_writei(pcm_,samples+done*2,frames-done);
            if(n>0){done+=static_cast<std::size_t>(n);continue;}
            if(++waits>8)return -ETIMEDOUT;
            if(n==0||n==-EAGAIN){int r=snd_pcm_wait(pcm_,10);if(r<0&&r!=-EINTR)return r;continue;}
            if(n==-EINTR)continue;
            int r=snd_pcm_recover(pcm_,static_cast<int>(n),1);if(r<0)return r;
        }
        return 0;
    }
};
}
