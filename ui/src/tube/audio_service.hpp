// Pre-game single-output PCM service candidate. GPL-3.0-only.
// Source endpoints may be reconnected without reopening the game device.
// No global ALSA config, audio capture, network or media access.
#pragma once
#include "audio_broker.hpp"
#include <atomic>
#include <cstdio>
#include <string>
#include <sys/stat.h>
#include <sys/un.h>

namespace tube {
struct AudioEndpoint {std::string path;uid_t clientUid=0;gid_t clientGid=0;};
class AudioListener {
    int fd_=-1;std::string path_;ino_t inode_=0;uid_t clientUid_=0;
public:
    AudioListener()=default;AudioListener(const AudioListener&)=delete;AudioListener& operator=(const AudioListener&)=delete;
    ~AudioListener(){close();}
    bool open(const AudioEndpoint& endpoint){
        sockaddr_un addr{};addr.sun_family=AF_UNIX;
        const auto& path=endpoint.path;auto slash=path.rfind('/');
        if(fd_>=0||path.empty()||path[0]!='/'||path.find('\0')!=std::string::npos||path.size()>=sizeof(addr.sun_path)||slash==0||slash==std::string::npos)return false;
        std::string parent=path.substr(0,slash);struct stat p{},old{};
        // Owner-created private directory; do not reuse or unlink a caller's
        // existing path, symlink or another session's socket.
        if(lstat(parent.c_str(),&p)<0||!S_ISDIR(p.st_mode)||p.st_uid!=geteuid())return false;
        if(endpoint.clientUid==geteuid()){if((p.st_mode&0777)!=0700)return false;}
        else if(geteuid()!=0||!endpoint.clientUid||!endpoint.clientGid||p.st_gid!=endpoint.clientGid||(p.st_mode&0777)!=0710)return false;
        if(lstat(path.c_str(),&old)==0||errno!=ENOENT)return false;
        fd_=socket(AF_UNIX,SOCK_SEQPACKET|SOCK_CLOEXEC|SOCK_NONBLOCK,0);if(fd_<0)return false;
        std::memcpy(addr.sun_path,path.c_str(),path.size()+1);
        if(bind(fd_,reinterpret_cast<sockaddr*>(&addr),sizeof(addr))<0){close();return false;}
        struct stat made{};
        if(lstat(path.c_str(),&made)<0||!S_ISSOCK(made.st_mode)){close();return false;}
        path_=path;inode_=made.st_ino;clientUid_=endpoint.clientUid;
        if(endpoint.clientUid==geteuid()){
            if(chmod(path.c_str(),0600)<0){close();return false;}
        }else{
            // App's primary group only. Socket remains owned by the broker so
            // the external ALSA module can verify the server credentials.
            if(geteuid()!=0||!endpoint.clientUid||!endpoint.clientGid||chown(path.c_str(),0,endpoint.clientGid)<0||chmod(path.c_str(),0660)<0){close();return false;}
        }
        if(listen(fd_,1)<0){close();return false;}
        return true;
    }
    int acceptPeer(){
        if(fd_<0)return -1;
        int c=accept4(fd_,nullptr,nullptr,SOCK_CLOEXEC|SOCK_NONBLOCK);if(c<0)return -1;
        ucred peer{};socklen_t n=sizeof peer;
        if(getsockopt(c,SOL_SOCKET,SO_PEERCRED,&peer,&n)<0||peer.uid!=clientUid_){::close(c);return -1;}
        return c;
    }
    void close(){
        if(fd_>=0){::close(fd_);fd_=-1;}
        if(!path_.empty()){struct stat s{};if(lstat(path_.c_str(),&s)==0&&S_ISSOCK(s.st_mode)&&s.st_ino==inode_&&s.st_uid==geteuid())unlink(path_.c_str());path_.clear();}
    }
};
enum class AudioTick { idle,playing,gameEnded,outputFailed };
template<class Sink>
class AudioService {
    Sink sink_;
    AudioListener gameListener_,videoListener_;
    AudioBroker broker_;
    int game_=-1,video_=-1;
    std::uint64_t activeVideoGeneration_=0;
    std::atomic<std::uint64_t> latestVideoGeneration_,requestedVideoGeneration_{0};
    std::atomic<uint32_t> desired_{100u<<16};
    bool started_=false,used_=false,gameValid_=false,reconnectGame_=false;
    uint32_t lastLoggedGain_=UINT32_MAX;
    std::array<int16_t,audioPeriod*2> output_{};
    void closeGame(){if(game_>=0){::close(game_);game_=-1;broker_.detachGame();}}
    void closeVideo(){
        if(video_>=0){::close(video_);video_=-1;activeVideoGeneration_=0;broker_.detachVideo();}
    }
public:
    AudioService(std::uint64_t gameGeneration,std::uint64_t videoGeneration,bool reconnectGame=false):broker_(-1,-1,gameGeneration),latestVideoGeneration_(videoGeneration?videoGeneration-1:UINT64_MAX),gameValid_(gameGeneration!=0),reconnectGame_(reconnectGame){}
    ~AudioService(){stop();}
    bool start(const AudioEndpoint& game,const AudioEndpoint& video,const std::string& originalRoute){
        if(started_||used_||!gameValid_||latestVideoGeneration_==UINT64_MAX||game.path==video.path)return false;
        used_=true;
        if(!gameListener_.open(game)||!videoListener_.open(video)||sink_.open(originalRoute)<0){stop();return false;}
        started_=true;return true;
    }
    // Trusted single owner thread: fresh epoch for each native panel opening;
    // zero invalidates pending/old connections.
    bool setVideoSession(std::uint64_t gen){
        if(!gen){requestedVideoGeneration_.store(0,std::memory_order_release);return true;}
        auto previous=latestVideoGeneration_.load(std::memory_order_acquire);
        if(gen<=previous)return false;
        latestVideoGeneration_.store(gen,std::memory_order_relaxed);
        requestedVideoGeneration_.store(gen,std::memory_order_release);return true;
    }
    void setGains(GainPair p){desired_.store((static_cast<uint32_t>(std::clamp(p.game,0,100))<<16)|static_cast<uint32_t>(std::clamp(p.video,0,100)),std::memory_order_release);}
    // Single dedicated paced audio thread calls tick once per 5ms. No wait
    // for an absent video client. Game remains on the same physical route.
    AudioTick tick(){
        if(!started_)return AudioTick::outputFailed;
        if(game_<0){game_=gameListener_.acceptPeer();if(game_>=0){if(!broker_.attachGame(game_))return AudioTick::outputFailed;std::fprintf(stderr,"Tube audio: game PCM attached\n");}}
        auto gen=requestedVideoGeneration_.load(std::memory_order_acquire);
        if(video_>=0&&activeVideoGeneration_!=gen)closeVideo();
        if(!gen){
            for(int i=0;i<4;++i){int fd=videoListener_.acceptPeer();if(fd<0)break;::close(fd);}
        }else if(video_<0){
            int fd=videoListener_.acceptPeer();
            if(fd>=0){if(broker_.attachVideo(fd,gen)){video_=fd;activeVideoGeneration_=gen;std::fprintf(stderr,"Tube audio: video PCM attached\n");}else ::close(fd);}
        }
        if(game_>=0&&!broker_.drain(AudioSource::game)){
            closeGame();if(!reconnectGame_){stop();return AudioTick::gameEnded;}
        }
        if(video_>=0&&!broker_.drain(AudioSource::video)){closeVideo();}
        if(game_<0&&video_<0)return AudioTick::idle;
        auto pair=desired_.load(std::memory_order_acquire);
        // Panel-open policy applies even before the video decoder connects,
        // while paused, buffering, or after a transient PCM disconnect.
        // Only closing/revoking the entire panel restores the default game gain.
        const auto effective=gen?pair:100u<<16;
        broker_.policyGain(static_cast<int>(effective>>16),static_cast<int>(effective&65535U));
        if(lastLoggedGain_!=effective){lastLoggedGain_=effective;std::fprintf(stderr,"Tube audio: applied game=%u video=%u\n",effective>>16,effective&65535U);}
        if(!broker_.prepare(output_.data(),audioPeriod)||sink_.write(output_.data(),audioPeriod)<0||!broker_.commit()){
            stop();return AudioTick::outputFailed;
        }
        if(game_>=0&&!broker_.credit(AudioSource::game)){
            closeGame();if(!reconnectGame_){stop();return AudioTick::gameEnded;}
        }
        if(video_>=0&&!broker_.credit(AudioSource::video))closeVideo();
        return game_>=0?AudioTick::playing:AudioTick::idle;
    }
    void stop(){closeVideo();closeGame();gameListener_.close();videoListener_.close();sink_.close();started_=false;}
    const auto& lastBlockForTest()const{return output_;}
};
}
