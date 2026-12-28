#pragma once
// Bounded client for the private root-owner control socket. GPL-3.0-only.
// Call on a supervisor thread, never on the frame/pad processing thread.
#include <array>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <optional>
#include <string>
#include <string_view>
#include <poll.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>
#include <cerrno>
namespace tube {
enum class NativeOp { begin,state,close,suspend,resume };
struct NativeReceipt {std::uint64_t revision=0;bool opened=false;int game=100,video=0;};
inline std::optional<NativeReceipt> parseNativeReceipt(std::string_view s){
    if(s.size()>128||s.size()<8||s.substr(0,6)!="TUBE1 "||s.back()!='\n')return {};
    s.remove_prefix(6);s.remove_suffix(1);std::array<std::uint64_t,4> values{};
    for(unsigned i=0;i<4;++i){
        auto end=s.find(' ');if(i==3)end=s.size();else if(end==std::string_view::npos)return {};
        auto field=s.substr(0,end);if(field.empty())return {};
        auto rc=std::from_chars(field.data(),field.data()+field.size(),values[i]);
        if(rc.ec!=std::errc{}||rc.ptr!=field.data()+field.size())return {};
        if(i<3)s.remove_prefix(end+1);
    }
    if(values[1]>1||values[2]>100||values[3]>100)return {};
    return NativeReceipt{values[0],values[1]==1,static_cast<int>(values[2]),static_cast<int>(values[3])};
}
class NativeControl {
    std::string path_;uid_t serviceUid_;pid_t servicePid_;
    using Clock=std::chrono::steady_clock;
    static bool wait(int fd,short event,Clock::time_point until){
        while(Clock::now()<until){
            auto remaining=std::chrono::duration_cast<std::chrono::milliseconds>(until-Clock::now()).count();
            pollfd p{fd,event,0};int n=poll(&p,1,static_cast<int>(remaining>0?remaining:1));
            if(n>0)return (p.revents&event)!=0;
            if(n<0&&errno==EINTR)continue;
            return false;
        }return false;
    }
public:
    NativeControl(std::string path,uid_t serviceUid,pid_t servicePid=-1):path_(std::move(path)),serviceUid_(serviceUid),servicePid_(servicePid){}
    std::optional<NativeReceipt> exchange(NativeOp op)const{
        if(geteuid()!=0)return {}; // owner-managed native control is root only
        sockaddr_un a{};a.sun_family=AF_UNIX;struct stat s{};
        if(path_.empty()||path_[0]!='/'||path_.find('\0')!=std::string::npos||path_.size()>=sizeof(a.sun_path)||
           lstat(path_.c_str(),&s)<0||!S_ISSOCK(s.st_mode)||s.st_uid!=serviceUid_||(s.st_mode&0777)!=0600)return {};
        std::memcpy(a.sun_path,path_.c_str(),path_.size()+1);
        int fd=socket(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);if(fd<0)return {};
        struct Close{int fd;~Close(){::close(fd);}} guard{fd};
        auto until=Clock::now()+std::chrono::milliseconds(80);
        if(connect(fd,reinterpret_cast<sockaddr*>(&a),sizeof(a))<0){
            if(errno!=EINPROGRESS||!wait(fd,POLLOUT,until))return {};
            int e=0;socklen_t n=sizeof(e);if(getsockopt(fd,SOL_SOCKET,SO_ERROR,&e,&n)<0||e)return {};
        }
        ucred peer{};socklen_t size=sizeof(peer);
        if(getsockopt(fd,SOL_SOCKET,SO_PEERCRED,&peer,&size)<0||peer.uid!=serviceUid_||(servicePid_>0&&peer.pid!=servicePid_))return {};
        std::string_view req=op==NativeOp::begin?"{\"op\":\"native_begin\"}\n":op==NativeOp::close?"{\"op\":\"native_close\"}\n":op==NativeOp::suspend?"{\"op\":\"native_suspend\"}\n":op==NativeOp::resume?"{\"op\":\"native_resume\"}\n":"{\"op\":\"native_state\"}\n";
        while(!req.empty()){
            if(!wait(fd,POLLOUT,until))return {};
            auto n=send(fd,req.data(),req.size(),MSG_NOSIGNAL|MSG_DONTWAIT);
            if(n>0)req.remove_prefix(static_cast<std::size_t>(n));else if(n<0&&errno!=EINTR&&errno!=EAGAIN&&errno!=EWOULDBLOCK)return {};
        }
        std::array<char,129> out{};std::size_t used=0;
        while(used<128&&wait(fd,POLLIN,until)){
            auto n=recv(fd,out.data()+used,128-used,MSG_DONTWAIT);
            if(n<=0){if(n<0&&(errno==EAGAIN||errno==EINTR))continue;return {};}
            used+=static_cast<std::size_t>(n);
            if(std::memchr(out.data(),'\n',used))return parseNativeReceipt(std::string_view(out.data(),used));
        }
        return {};
    }
};
}
