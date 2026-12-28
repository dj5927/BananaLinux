// One-device audio broker data plane candidate. GPL-3.0-only.
// No music, media lookup, recording or device open here. Only received PCM.
#pragma once
#include "mix_bus.hpp"
#include <cerrno>
#include <cstring>
#include <sys/socket.h>
#include <unistd.h>

namespace tube {
constexpr std::size_t audioPeriod=240; // 5 ms @ 48 kHz, stereo S16LE
struct PcmPacket {
    std::uint64_t generation=0;
    std::uint32_t frames=0,reserved=0;
    std::array<std::int16_t,audioPeriod*2> samples{};
};
constexpr std::size_t pcmHeader=offsetof(PcmPacket,samples);
constexpr std::uint32_t creditTag=0x54554245; // TUBE
constexpr std::uint32_t pcmFlushTag=0x464c5348; // FLSH, scoped drop marker
struct PcmCredit {std::uint64_t generation,consumed;std::uint32_t tag=creditTag,reserved=0;};
static_assert(sizeof(PcmCredit)==24);
enum class AudioSource { game,video };
enum class AudioReceive { none,packet,closed,invalid,full };
class AudioBroker {
    MixBus<4096,audioPeriod> bus_;
    int game_=-1,video_=-1;
    std::uint64_t generation_=0,videoGeneration_=0;
    std::uint32_t gameBefore_=0,videoBefore_=0;
    std::uint64_t gameCommitted_=0,videoCommitted_=0;
    std::uint64_t gameReceived_=0,videoReceived_=0;
    std::uint32_t pendingGame_=0,pendingVideo_=0;
    bool pending_=false;
public:
    AudioBroker(int gameFd,int videoFd,std::uint64_t generation):game_(gameFd),video_(videoFd),generation_(generation),videoGeneration_(generation){}
    // Broker output thread only. Endpoints are owned/closed by the supervisor.
    bool attachGame(int fd){if(pending_||game_>=0||fd<0)return false;bus_.discardGame();gameCommitted_=gameReceived_=0;game_=fd;return true;}
    bool detachGame(){if(pending_)return false;game_=-1;bus_.discardGame();gameCommitted_=gameReceived_=0;return true;}
    bool attachVideo(int fd,std::uint64_t gen){if(pending_||video_>=0||fd<0||!gen)return false;bus_.discardVideo();video_=fd;videoGeneration_=gen;videoCommitted_=videoReceived_=0;return true;}
    bool detachVideo(){if(pending_)return false;video_=-1;videoGeneration_=0;bus_.discardVideo();videoCommitted_=videoReceived_=0;bus_.setGains({100,0});return true;}
    bool policyGain(int gamePercent,int videoPercent){if(gamePercent<0||gamePercent>100||videoPercent<0||videoPercent>100)return false;bus_.setGains({gamePercent,videoPercent});return true;}
    // Source identity is the separate private owner-supplied endpoint, not a
    // field controllable by the producer. No client may set the gain pair.
    AudioReceive receive(AudioSource source){
        PcmPacket p{};
        int fd=source==AudioSource::game?game_:video_;
        auto n=recv(fd,&p,sizeof(p),MSG_DONTWAIT|MSG_TRUNC);
        if(n<0)return errno==EAGAIN||errno==EWOULDBLOCK||errno==EINTR?AudioReceive::none:AudioReceive::closed;
        if(n==0)return AudioReceive::closed;
        auto gen=source==AudioSource::game?generation_:videoGeneration_;
        // SOCK_SEQPACKET preserves order. Only a producer may discard its
        // own queued PCM; no other stream or owner policy is touched. Credit
        // accounts for discarded frames so ALSA drop/prepare can recover.
        if(n==static_cast<ssize_t>(pcmHeader)&&p.generation==gen&&gen&&p.frames==0&&p.reserved==pcmFlushTag){
            if(pending_)return AudioReceive::invalid;
            if(source==AudioSource::game){bus_.discardGame();gameCommitted_=gameReceived_;}
            else{bus_.discardVideo();videoCommitted_=videoReceived_;}
            return AudioReceive::packet;
        }
        if(n<static_cast<ssize_t>(pcmHeader)||p.generation!=gen||!gen||p.reserved||!p.frames||p.frames>audioPeriod||
            static_cast<std::size_t>(n)!=pcmHeader+p.frames*2*sizeof(std::int16_t))return AudioReceive::invalid;
        auto count=source==AudioSource::game?bus_.writeGame(p.samples.data(),p.frames):bus_.writeVideo(p.samples.data(),p.frames);
        if(source==AudioSource::game)gameReceived_+=count;else videoReceived_+=count;
        return count==p.frames?AudioReceive::packet:AudioReceive::full;
    }
    // Bounded work per tick, never block the UI waiting for an audio client.
    // Return false on invalid/closed input; supervisor decides which stream to
    // detach and restores the normal game device without dropping save data.
    bool drain(AudioSource source,unsigned limit=4){
        for(unsigned i=0;i<limit;++i){
            auto r=receive(source);
            if(r==AudioReceive::none)return true;
            if(r==AudioReceive::closed||r==AudioReceive::invalid)return false;
            if(r==AudioReceive::full)return true;
        }
        return true;
    }
    // Single output thread. Credit only after the sink accepts the entire
    // mixed block. The client must never be paced by the faster packet drain.
    bool prepare(std::int16_t* dst,std::size_t frames){
        if(pending_||!dst||!frames||frames>audioPeriod)return false;
        gameBefore_=bus_.gameConsumed();videoBefore_=bus_.videoConsumed();
        bus_.pump(dst,frames,480);
        pendingGame_=bus_.gameConsumed()-gameBefore_;pendingVideo_=bus_.videoConsumed()-videoBefore_;
        pending_=true;return true;
    }
    bool commit(){
        if(!pending_)return false;
        gameCommitted_+=pendingGame_;videoCommitted_+=pendingVideo_;pending_=false;
        return true;
    }
    // Cumulative credit tolerates a full return socket: next successful credit
    // contains the total. Peer closed or malformed input is an owner failure.
    bool credit(AudioSource source){
        int fd=source==AudioSource::game?game_:video_;
        PcmCredit c{source==AudioSource::game?generation_:videoGeneration_,source==AudioSource::game?gameCommitted_:videoCommitted_};
        auto n=send(fd,&c,sizeof(c),MSG_DONTWAIT|MSG_NOSIGNAL);
        return n==sizeof(c)||(n<0&&(errno==EAGAIN||errno==EWOULDBLOCK||errno==EINTR));
    }
    // Numeric-only unit tests may commit without a real device. Production
    // uses prepare -> write -> commit -> credit, aborts on failed sink write.
    void mix(std::int16_t* dst,std::size_t frames){
        while(frames){auto n=std::min(frames,audioPeriod);if(!prepare(dst,n)||!commit())return;dst+=2*n;frames-=n;}
    }
    uint32_t gameDropped()const{return bus_.gameDropped();}
    uint32_t videoDropped()const{return bus_.videoDropped();}
    uint32_t gameMissing()const{return bus_.gameMissing();}
    uint32_t videoMissing()const{return bus_.videoMissing();}
};
inline bool sendPcm(int fd,std::uint64_t gen,const std::int16_t* samples,std::size_t frames){
    if(!gen||!samples||!frames||frames>audioPeriod)return false;
    PcmPacket p{};p.generation=gen;p.frames=static_cast<std::uint32_t>(frames);
    std::memcpy(p.samples.data(),samples,frames*2*sizeof(std::int16_t));
    auto bytes=pcmHeader+frames*2*sizeof(std::int16_t);
    return send(fd,&p,bytes,MSG_DONTWAIT|MSG_NOSIGNAL)==static_cast<ssize_t>(bytes);
}
inline bool sendPcmFlush(int fd,std::uint64_t gen){
    if(!gen)return false;
    PcmPacket p{};p.generation=gen;p.reserved=pcmFlushTag;
    return send(fd,&p,pcmHeader,MSG_DONTWAIT|MSG_NOSIGNAL)==static_cast<ssize_t>(pcmHeader);
}
}
