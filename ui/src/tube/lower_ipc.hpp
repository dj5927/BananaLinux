#pragma once
// Explicit, private lower-screen IPC endpoints. GPL-3.0-only.
#include "frame_mailbox.hpp"
#include <cerrno>
#include <fcntl.h>
#include <new>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>

namespace tube {
constexpr int lowerFrameFd=3, lowerTouchFd=4;
enum class TouchKind:std::uint32_t { move=0, down=1, up=2 };
struct TouchMessage { std::uint64_t generation; TouchKind kind; std::int32_t x,y; std::uint32_t reserved=0; };
static_assert(sizeof(TouchMessage)==24);
inline bool validTouch(const TouchMessage& t,std::uint64_t gen) noexcept {
    return t.generation==gen&&gen&&t.reserved==0&&
        (t.kind==TouchKind::move||t.kind==TouchKind::down||t.kind==TouchKind::up)&&
        t.x>=0&&t.x<static_cast<int>(lowerWidth)&&t.y>=0&&t.y<static_cast<int>(lowerHeight);
}
inline bool markCloexec(int fd) noexcept {
    int f=fcntl(fd,F_GETFD);return f>=0&&fcntl(fd,F_SETFD,f|FD_CLOEXEC)==0;
}
inline FrameMailbox* mapExisting(int fd) noexcept {
    struct stat s{};
    constexpr int seals=F_SEAL_GROW|F_SEAL_SHRINK|F_SEAL_SEAL;
    int actual=fcntl(fd,F_GET_SEALS);
    if(actual<0||(actual&seals)!=seals||fstat(fd,&s)!=0||!S_ISREG(s.st_mode)||s.st_size!=sizeof(FrameMailbox))return nullptr;
    void* m=mmap(nullptr,sizeof(FrameMailbox),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    if(m==MAP_FAILED)return nullptr;
    auto* box=static_cast<FrameMailbox*>(m);
    if(!box->valid()){munmap(m,sizeof(FrameMailbox));return nullptr;}
    return box;
}
inline bool validPeer(int fd) noexcept {
    int type=0;socklen_t n=sizeof(type);
    if(getsockopt(fd,SOL_SOCKET,SO_TYPE,&type,&n)||type!=SOCK_SEQPACKET)return false;
    sockaddr_storage a{};n=sizeof(a);if(getpeername(fd,reinterpret_cast<sockaddr*>(&a),&n)||a.ss_family!=AF_UNIX)return false;
    ucred peer{};n=sizeof(peer);
    return getsockopt(fd,SOL_SOCKET,SO_PEERCRED,&peer,&n)==0&&(peer.uid==0||peer.uid==geteuid());
}
enum class TouchRead { none, event, closed, invalid };
inline TouchRead readTouch(int fd,std::uint64_t generation,TouchMessage& t) noexcept {
    auto n=recv(fd,&t,sizeof(t),MSG_DONTWAIT|MSG_TRUNC);
    if(n==0)return TouchRead::closed;
    if(n<0)return errno==EAGAIN||errno==EWOULDBLOCK||errno==EINTR?TouchRead::none:TouchRead::closed;
    return n==sizeof(t)&&validTouch(t,generation)?TouchRead::event:TouchRead::invalid;
}
// Owner-side fresh private session. Never pass DRM, game or input fd to worker.
class LowerEndpoints {
    int frame_=-1,owner_=-1,worker_=-1;FrameMailbox* box_=nullptr;
public:
    LowerEndpoints()=default;
    LowerEndpoints(const LowerEndpoints&)=delete;LowerEndpoints& operator=(const LowerEndpoints&)=delete;
    ~LowerEndpoints(){reset();}
    bool create(std::uint64_t generation) noexcept {
        if(frame_>=0||!generation)return false;
        frame_=memfd_create("tube-lower-private",MFD_CLOEXEC|MFD_ALLOW_SEALING);
        if(frame_<0||ftruncate(frame_,sizeof(FrameMailbox))||fcntl(frame_,F_ADD_SEALS,F_SEAL_GROW|F_SEAL_SHRINK|F_SEAL_SEAL)<0){reset();return false;}
        void* m=mmap(nullptr,sizeof(FrameMailbox),PROT_READ|PROT_WRITE,MAP_SHARED,frame_,0);
        if(m==MAP_FAILED){reset();return false;}
        box_=new(m)FrameMailbox();
        int s[2];
        if(socketpair(AF_UNIX,SOCK_SEQPACKET|SOCK_CLOEXEC|SOCK_NONBLOCK,0,s)){reset();return false;}
        owner_=s[0];worker_=s[1];if(!box_->open(generation)){reset();return false;}return true;
    }
    FrameMailbox* mailbox() const noexcept{return box_;}
    int frameFd() const noexcept{return frame_;}
    int ownerFd() const noexcept{return owner_;}
    int workerFd() const noexcept{return worker_;}
    void closeWorkerCopy() noexcept{if(worker_>=0){::close(worker_);worker_=-1;}}
    bool sendTouch(TouchMessage t) noexcept {
        if(!box_||!box_->active(t.generation)||!validTouch(t,t.generation))return false;
        // No blocking on game UI. If a press/release fails, owner should close
        // the lower session rather than leave the browser's finger held.
        return send(owner_,&t,sizeof(t),MSG_DONTWAIT|MSG_NOSIGNAL)==sizeof(t);
    }
    void reset() noexcept {
        if(box_){box_->close();munmap(box_,sizeof(FrameMailbox));box_=nullptr;}
        if(worker_>=0){::close(worker_);worker_=-1;}
        if(owner_>=0){::close(owner_);owner_=-1;}
        if(frame_>=0){::close(frame_);frame_=-1;}
    }
};
}
