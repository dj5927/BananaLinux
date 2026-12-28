#pragma once
// Optional pre-game audio launch gate. GPL-3.0-only.
// Create before the existing UI fork, start the audio owner only in the
// parent AFTER fork. The child never chooses an audio route from web input.
#include <cerrno>
#include <chrono>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>

namespace tube {
enum class GameLaunch : unsigned char { abort=0, original=1, scoped=2 };
class GameLaunchGate {
    int parent_=-1, child_=-1;
    bool enabled_=false;
    static void closeFd(int& fd){if(fd>=0){::close(fd);fd=-1;}}
public:
    GameLaunchGate()=default;
    GameLaunchGate(const GameLaunchGate&)=delete;
    GameLaunchGate& operator=(const GameLaunchGate&)=delete;
    ~GameLaunchGate(){cancel();}
    // No route or thread opens on failure. Caller can use its original path.
    bool open(){
        if(enabled_)return false;
        int fds[2];if(socketpair(AF_UNIX,SOCK_SEQPACKET|SOCK_CLOEXEC,0,fds)!=0)return false;
        parent_=fds[0];child_=fds[1];enabled_=true;return true;
    }
    bool enabled()const{return enabled_;}
    void cancel(){closeFd(parent_);closeFd(child_);}
    void parentAfterFork(){closeFd(child_);}
    void childAfterFork(){closeFd(parent_);}
    bool release(GameLaunch mode){
        if(parent_<0||child_>=0)return false;
        const auto byte=static_cast<unsigned char>(mode);
        ssize_t n;
        do{n=send(parent_,&byte,1,MSG_NOSIGNAL|MSG_DONTWAIT);}while(n<0&&errno==EINTR);
        closeFd(parent_);
        return n==1;
    }
    // No fallback after a partial preparation: rollback must finish before
    // explicitly releasing original. An absent/failed parent aborts launch.
    template<class Prepare,class Rollback>
    GameLaunch prepare(Prepare prepareScoped,Rollback rollback){
        if(!enabled_)return GameLaunch::original;
        if(parent_<0||child_>=0)return GameLaunch::abort;
        bool scoped=false;
        try{scoped=prepareScoped();}
        catch(...){scoped=false;}
        if(scoped){
            if(release(GameLaunch::scoped))return GameLaunch::scoped;
            try{rollback();}catch(...){}
            return GameLaunch::abort;
        }
        bool restored=false;
        try{restored=rollback();}catch(...){}
        auto mode=restored?GameLaunch::original:GameLaunch::abort;
        return release(mode)?mode:GameLaunch::abort;
    }
    GameLaunch await(int timeoutMs){
        if(!enabled_)return GameLaunch::original;
        if(child_<0||parent_>=0||timeoutMs<=0){cancel();return GameLaunch::abort;}
        using Clock=std::chrono::steady_clock;
        const auto deadline=Clock::now()+std::chrono::milliseconds(timeoutMs);
        GameLaunch mode=GameLaunch::abort;
        while(Clock::now()<deadline){
            auto left=std::chrono::duration_cast<std::chrono::milliseconds>(deadline-Clock::now()).count();
            pollfd p{child_,POLLIN,0};
            int rc=poll(&p,1,static_cast<int>(left>0?left:1));
            if(rc<0&&errno==EINTR)continue;
            if(rc<=0)break;
            if(!(p.revents&POLLIN))break;
            unsigned char byte=0;
            auto n=recv(child_,&byte,1,MSG_TRUNC|MSG_DONTWAIT);
            if(n<0&&errno==EINTR)continue;
            if(n==1&&(byte==1||byte==2))mode=static_cast<GameLaunch>(byte);
            break;
        }
        closeFd(child_);
        return mode;
    }
};
}
