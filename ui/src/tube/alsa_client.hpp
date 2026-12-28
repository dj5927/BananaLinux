#pragma once
// A scoped playback-only ALSA ioplug adapter candidate. GPL-3.0-only.
// Owner supplies a private connected socket. No global ALSA configuration,
// hardware device, captured audio or external content is accessed here.
#include "audio_client.hpp"
#include <alsa/asoundlib.h>
#include <alsa/pcm_external.h>
#include <new>
#include <poll.h>
#include <chrono>

namespace tube {
struct AlsaClient {
    snd_pcm_ioplug_t io{};
    AudioClient client;
    std::uint64_t base=0;
    bool flushNeeded=false,flushSent=false,ownsFd=false;
    int fd=-1;
    explicit AlsaClient(int f,std::uint64_t gen):client(f,gen),fd(f){}
    ~AlsaClient(){if(ownsFd&&fd>=0)::close(fd);}
    static AlsaClient& self(snd_pcm_ioplug_t* p){return *static_cast<AlsaClient*>(p->private_data);}
    static int start(snd_pcm_ioplug_t* p){return self(p).flushNeeded?-EPIPE:0;}
    static int stop(snd_pcm_ioplug_t* p){
        auto& s=self(p);
        // A game menu normally drops a live ALSA stream with queued samples.
        // Never permanently poison the PCM handle just for that operation.
        // Request an ordered, source-local discard before the next prepare.
        s.flushNeeded=true;s.flushSent=s.client.flush();
        return 0;
    }
    static int prepare(snd_pcm_ioplug_t* p){
        auto& s=self(p);
        if(!s.client.refresh())return -EPIPE;
        if(s.flushNeeded){
            using Clock=std::chrono::steady_clock;
            auto until=Clock::now()+std::chrono::milliseconds(160);
            do {
                if(!s.flushSent)s.flushSent=s.client.flush();
                if(!s.client.refresh())return -EPIPE;
                if(s.flushSent&&!s.client.outstanding()){s.flushNeeded=s.flushSent=false;break;}
                if(Clock::now()>=until)return -EPIPE; // bounded retry; not permanently poisoned
                pollfd f{s.fd,static_cast<short>(POLLIN|(s.flushSent?0:POLLOUT)),0};
                if(poll(&f,1,5)<0&&errno!=EINTR)return -EPIPE;
                if(f.revents&(POLLHUP|POLLERR|POLLNVAL))return -EPIPE;
            }while(true);
        }
        if(s.client.outstanding())return -EPIPE;
        s.base=s.client.credited();return 0;
    }
    static snd_pcm_sframes_t pointer(snd_pcm_ioplug_t* p){
        auto& s=self(p);
        if(s.flushNeeded||!s.client.refresh()||!p->buffer_size)return -EPIPE;
        return static_cast<snd_pcm_sframes_t>((s.client.credited()-s.base)%p->buffer_size);
    }
    static snd_pcm_sframes_t transfer(snd_pcm_ioplug_t* p,const snd_pcm_channel_area_t* areas,snd_pcm_uframes_t offset,snd_pcm_uframes_t frames){
        auto& s=self(p);if(s.flushNeeded||!areas||!frames)return -EINVAL;
        // Only interleaved little-endian stereo is negotiated. Explicit copy
        // avoids unaligned reinterpret_cast and any reliance on ABI padding.
        if(p->format!=SND_PCM_FORMAT_S16_LE||p->channels!=2||p->rate!=48000||
            areas[0].step!=32||areas[1].step!=32||areas[0].first%8||areas[1].first%8)return -EINVAL;
        std::array<std::int16_t,audioPeriod*2> samples{};
        auto n=std::min<std::size_t>(frames,audioPeriod);
        for(std::size_t i=0;i<n;++i)for(unsigned ch=0;ch<2;++ch){
            auto* src=static_cast<const std::uint8_t*>(areas[ch].addr)+(areas[ch].first+(offset+i)*areas[ch].step)/8;
            std::memcpy(&samples[i*2+ch],src,2);
        }
        auto accepted=s.client.write(samples.data(),n);
        if(!s.client.good())return -EPIPE;
        return accepted?static_cast<snd_pcm_sframes_t>(accepted):-EAGAIN;
    }
    static int delay(snd_pcm_ioplug_t* p,snd_pcm_sframes_t* out){
        auto& s=self(p);if(!s.client.refresh())return -EPIPE;
        *out=static_cast<snd_pcm_sframes_t>(s.client.outstanding());return 0;
    }
    static int revents(snd_pcm_ioplug_t* p,pollfd* fd,unsigned n,unsigned short* out){
        if(n!=1||!fd||!out)return -EINVAL;
        auto& s=self(p);*out=0;
        if((fd->revents&(POLLERR|POLLHUP|POLLNVAL))||!s.client.refresh()){*out=POLLERR;return 0;}
        if((fd->revents&POLLIN)&&s.client.outstanding()<3840)*out=POLLOUT;
        return 0;
    }
    static int close(snd_pcm_ioplug_t* p){auto* s=static_cast<AlsaClient*>(p->private_data);delete s;return 0;}
    static const snd_pcm_ioplug_callback_t& callbacks(){
        static const auto cb=[](){snd_pcm_ioplug_callback_t c{};c.start=start;c.stop=stop;c.pointer=pointer;c.transfer=transfer;c.prepare=prepare;c.delay=delay;c.poll_revents=revents;c.close=close;return c;}();
        return cb;
    }
    // Caller retains fd/connection ownership and must close it on end/error.
    // This is not yet installed as an external module: the endpoint broker,
    // start/flush ordering and target WPE sandbox route need real qualification.
    static int create(snd_pcm_t** pcm,int fd,std::uint64_t generation,bool ownsFd=false){
        if(!pcm||fd<0||!generation)return -EINVAL;
        *pcm=nullptr;auto* s=new(std::nothrow) AlsaClient(fd,generation);if(!s)return -ENOMEM;
        s->io.version=SND_PCM_IOPLUG_VERSION;s->io.name="Tube private PCM client";s->io.callback=&callbacks();
        s->io.private_data=s;s->io.poll_fd=fd;s->io.poll_events=POLLIN;s->io.flags=SND_PCM_IOPLUG_FLAG_MONOTONIC;
        int r=snd_pcm_ioplug_create(&s->io,"tube-private",SND_PCM_STREAM_PLAYBACK,SND_PCM_NONBLOCK);
        if(r<0){delete s;return r;}
        auto& i=s->io;
        const unsigned access[]={SND_PCM_ACCESS_RW_INTERLEAVED},format[]={SND_PCM_FORMAT_S16_LE},channels[]={2},rate[]={48000};
        if((r=snd_pcm_ioplug_set_param_list(&i,SND_PCM_IOPLUG_HW_ACCESS,1,access))<0||
           (r=snd_pcm_ioplug_set_param_list(&i,SND_PCM_IOPLUG_HW_FORMAT,1,format))<0||
           (r=snd_pcm_ioplug_set_param_list(&i,SND_PCM_IOPLUG_HW_CHANNELS,1,channels))<0||
           (r=snd_pcm_ioplug_set_param_list(&i,SND_PCM_IOPLUG_HW_RATE,1,rate))<0||
           (r=snd_pcm_ioplug_set_param_minmax(&i,SND_PCM_IOPLUG_HW_PERIOD_BYTES,960,3840))<0||
           (r=snd_pcm_ioplug_set_param_minmax(&i,SND_PCM_IOPLUG_HW_BUFFER_BYTES,3840,15360))<0||
           (r=snd_pcm_ioplug_set_param_minmax(&i,SND_PCM_IOPLUG_HW_PERIODS,2,16))<0){
            snd_pcm_ioplug_delete(&i);return r;
        }
        s->ownsFd=ownsFd;*pcm=i.pcm;return 0;
    }
};
}
