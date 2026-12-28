// PCM data client for a future ALSA ioplug. GPL-3.0-only.
// Bounded outstanding frames, cumulative broker feedback; no audio generation.
#pragma once
#include "audio_broker.hpp"

namespace tube {
class AudioClient {
    static constexpr std::uint64_t maxOutstanding=3840; // below 4096-frame broker ring
    int fd_=-1;
    std::uint64_t gen_=0,sent_=0,credited_=0;
    bool failed_=false;
public:
    AudioClient(int fd,std::uint64_t generation):fd_(fd),gen_(generation){if(fd<0||!generation)failed_=true;}
    bool good()const noexcept{return !failed_;}
    std::uint64_t submitted()const noexcept{return sent_;}
    std::uint64_t credited()const noexcept{return credited_;}
    std::uint64_t outstanding()const noexcept{return sent_-credited_;}
    bool flush(){
        if(!refresh())return false;
        if(sendPcmFlush(fd_,gen_))return true;
        if(errno!=EAGAIN&&errno!=EWOULDBLOCK&&errno!=EINTR)failed_=true;
        return false;
    }
    bool refresh(){
        if(failed_)return false;
        // Each iteration drains at most 64 credits. No indefinite wait.
        for(unsigned i=0;i<64;++i){
            PcmCredit a{};auto n=recv(fd_,&a,sizeof(a),MSG_DONTWAIT|MSG_TRUNC);
            if(n<0&&(errno==EAGAIN||errno==EWOULDBLOCK||errno==EINTR))return true;
            if(n!=sizeof(a)||a.tag!=creditTag||a.reserved||a.generation!=gen_||a.consumed<credited_||a.consumed>sent_){failed_=true;return false;}
            credited_=a.consumed;
        }
        return true;
    }
    // Return actual accepted frames; never claim an unsent packet was written.
    // Caller can retry partial acceptance on credit/poll wake.
    std::size_t write(const std::int16_t* p,std::size_t frames){
        if(!p||!frames||!refresh())return 0;
        auto n=std::min<std::size_t>({frames,audioPeriod,static_cast<std::size_t>(maxOutstanding-outstanding())});
        if(!n)return 0;
        if(!sendPcm(fd_,gen_,p,n)){
            if(errno!=EAGAIN&&errno!=EWOULDBLOCK&&errno!=EINTR)failed_=true;
            return 0;
        }
        sent_+=n;return n;
    }
};
}
