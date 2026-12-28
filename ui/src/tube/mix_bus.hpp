// Tube-AIO Banana: bounded per-stream buffering for a future single PCM owner.
// Each source is single-producer, single-consumer; the output thread never waits.
#pragma once
#include "audio_mix.hpp"
#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <type_traits>

namespace tube {
template<std::size_t CapacityFrames>
class PcmRing {
    static_assert(CapacityFrames>=2 && CapacityFrames<(1u<<30));
    static_assert((CapacityFrames & (CapacityFrames-1))==0);
    static_assert(std::atomic<uint32_t>::is_always_lock_free);
    std::array<int16_t,CapacityFrames*2> data_{};
    alignas(64) std::atomic<uint32_t> read_{0};
    alignas(64) std::atomic<uint32_t> write_{0};
    std::atomic<uint32_t> dropped_{0}, missing_{0};
public:
    std::size_t push(const int16_t* src,std::size_t frames){
        if(!src)return 0;
        uint32_t w=write_.load(std::memory_order_relaxed),r=read_.load(std::memory_order_acquire);
        const std::size_t available=CapacityFrames-static_cast<uint32_t>(w-r);
        const auto n=std::min(frames,available);
        for(std::size_t i=0;i<n;++i){const auto idx=(static_cast<size_t>(w)+i)%CapacityFrames;data_[idx*2]=src[i*2];data_[idx*2+1]=src[i*2+1];}
        write_.store(w+static_cast<uint32_t>(n),std::memory_order_release);
        if(frames>n)dropped_.fetch_add(static_cast<uint32_t>(std::min(frames-n,size_t(UINT32_MAX))),std::memory_order_relaxed);
        return n;
    }
    std::size_t pull(int16_t* dst,std::size_t frames){
        if(!dst)return 0;
        uint32_t r=read_.load(std::memory_order_relaxed), w=write_.load(std::memory_order_acquire);
        const auto n=std::min(frames,static_cast<std::size_t>(static_cast<uint32_t>(w-r)));
        for(std::size_t i=0;i<n;++i){const auto idx=(static_cast<size_t>(r)+i)%CapacityFrames;dst[i*2]=data_[idx*2];dst[i*2+1]=data_[idx*2+1];}
        std::fill(dst+n*2,dst+frames*2,0);
        read_.store(r+static_cast<uint32_t>(n),std::memory_order_release);
        if(frames>n)missing_.fetch_add(static_cast<uint32_t>(std::min(frames-n,size_t(UINT32_MAX))),std::memory_order_relaxed);
        return n;
    }
    // Consumer only; call after producer is disconnected/quiescent.
    void discard(){read_.store(write_.load(std::memory_order_acquire),std::memory_order_release);}
    uint32_t consumed()const{return read_.load(std::memory_order_acquire);}
    uint32_t dropped()const{return dropped_.load(std::memory_order_relaxed);}
    uint32_t missing()const{return missing_.load(std::memory_order_relaxed);}
};

// 48 kHz stereo, 4096-frame (~85 ms) hard bound per input; actual launch shall tune
// queue target and measure underruns/input latency instead of assuming safe performance.
// Gains are published atomically as one packed pair. Only output thread owns AudioMix.
template<std::size_t CapacityFrames=4096, std::size_t PeriodFrames=240>
class MixBus {
    static_assert(PeriodFrames>0 && PeriodFrames<=CapacityFrames);
    static_assert((CapacityFrames & (CapacityFrames-1))==0,"power-of-two ring keeps uint32 wrap indices continuous");
    PcmRing<CapacityFrames> game_,video_;
    std::array<int16_t,PeriodFrames*2> g_{},v_{};
    std::atomic<uint32_t> gains_{(100u<<16)|100u};
    uint32_t last_=gains_.load();
    AudioMix mixer_;
public:
    std::size_t writeGame(const int16_t* p,std::size_t frames){return game_.push(p,frames);}
    std::size_t writeVideo(const int16_t* p,std::size_t frames){return video_.push(p,frames);}
    void setGains(GainPair pair){
        auto g=static_cast<uint32_t>(std::clamp(pair.game,0,100));auto v=static_cast<uint32_t>(std::clamp(pair.video,0,100));
        gains_.store((g<<16)|v,std::memory_order_release);
    }
    void pump(int16_t* out,std::size_t frames,unsigned ramp=480){
        if(!out)return;
        const uint32_t next=gains_.load(std::memory_order_acquire);
        if(next!=last_){mixer_.set({int(next>>16),int(next&65535u)},ramp);last_=next;}
        while(frames){auto n=std::min(frames,PeriodFrames);game_.pull(g_.data(),n);video_.pull(v_.data(),n);
            mixer_.mix(g_.data(),v_.data(),out,n,2);frames-=n;out+=n*2;}
    }
    void discardGame(){game_.discard();}
    void discardVideo(){video_.discard();}
    uint32_t gameConsumed()const{return game_.consumed();} uint32_t videoConsumed()const{return video_.consumed();}
    uint32_t gameDropped()const{return game_.dropped();} uint32_t videoDropped()const{return video_.dropped();}
    uint32_t gameMissing()const{return game_.missing();} uint32_t videoMissing()const{return video_.missing();}
};
}
