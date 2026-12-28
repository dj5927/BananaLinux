#pragma once
// Owner-managed loopback preview process. GPL-3.0-only.
// Trusted firmware provisioning supplies a verified runtime and dedicated UID.
// No browser, SD-side config, or user text selects executable, UID, or route.
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <spawn.h>
#include <string>
#include <thread>
#include <vector>
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <signal.h>
#include <unistd.h>
#include <cerrno>

namespace tube {
struct PreviewHostProfile {
    std::string home, runtime;
    uid_t uid=0;gid_t gid=0;
};

class PreviewHost {
    using Clock=std::chrono::steady_clock;
    pid_t pid_=-1;
    std::string control_,receipt_;
    uid_t uid_=0;
    int port_=8765;
    bool readyCached_=false;
    Clock::time_point nextCheck_{};
    static bool privateDir(const std::string& path,uid_t uid){
        struct stat st{};
        return !path.empty()&&path.front()=='/'&&lstat(path.c_str(),&st)==0&&
            S_ISDIR(st.st_mode)&&st.st_uid==uid&&(st.st_mode&0777)==0700;
    }
    static bool missing(const std::string& path){
        struct stat st{};return lstat(path.c_str(),&st)<0&&errno==ENOENT;
    }
    bool live(){
        if(pid_<=0)return false;
        int status;pid_t r;
        do{r=waitpid(pid_,&status,WNOHANG);}while(r<0&&errno==EINTR);
        if(r==0)return true;
        pid_=-1;return false;
    }
    bool receiptMatches()const{
        int fd=open(receipt_.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
        if(fd<0)return false;
        struct stat st{};std::array<char,64> buf{};
        bool ok=fstat(fd,&st)==0&&S_ISREG(st.st_mode)&&st.st_uid==uid_&&
            (st.st_mode&0777)==0600&&st.st_size>0&&st.st_size<static_cast<off_t>(buf.size());
        auto n=ok?read(fd,buf.data(),buf.size()-1):-1;close(fd);
        if(n<=0||n!=st.st_size)return false;
        return std::string(buf.data(),static_cast<std::size_t>(n))==
            std::to_string(pid_)+" "+std::to_string(port_)+"\n";
    }
    bool socketMatches()const{
        struct stat st{};sockaddr_un a{};a.sun_family=AF_UNIX;
        if(control_.size()>=sizeof(a.sun_path)||lstat(control_.c_str(),&st)<0||
           !S_ISSOCK(st.st_mode)||st.st_uid!=uid_||(st.st_mode&0777)!=0600)return false;
        std::copy(control_.begin(),control_.end(),a.sun_path);
        int fd=socket(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);
        if(fd<0)return false;
        bool ok=connect(fd,reinterpret_cast<sockaddr*>(&a),sizeof(a))==0;
        ucred peer{};socklen_t len=sizeof(peer);
        ok=ok&&getsockopt(fd,SOL_SOCKET,SO_PEERCRED,&peer,&len)==0&&peer.uid==uid_&&peer.pid==pid_;
        close(fd);return ok;
    }
    bool startImpl(const PreviewHostProfile& p,const std::string& script,int port,bool standalone=false){
        if(pid_>0||!p.uid||!p.gid||(geteuid()!=0&&geteuid()!=p.uid)||
           !privateDir(p.home,p.uid)||!privateDir(p.runtime,p.uid))return false;
        control_=p.runtime+"/control.sock";receipt_=p.runtime+"/preview.ready";
        if(!missing(control_)||!missing(receipt_))return false;
        uid_=p.uid;port_=port;
        std::vector<std::string> args;
        if(geteuid()==0)args={"/usr/bin/setpriv","--reuid",std::to_string(p.uid),"--regid",std::to_string(p.gid),
                             "--clear-groups","--no-new-privs","--"};
        for(const auto& arg:std::vector<std::string>{"/usr/bin/python3","-B",script,"--port",std::to_string(port),
            "--mode",standalone?"standalone":"in-game","--game-panels",standalone?"none":"single","--control-socket",control_,
            "--ready-file",receipt_,"--sd-library"})args.push_back(arg);
        if(!standalone)args.push_back("--owner-managed");
        std::vector<std::string> env={"PATH=/usr/bin:/bin","LANG=C.UTF-8","HOME="+p.home,"XDG_RUNTIME_DIR="+p.runtime};
        std::vector<char*> av,ev;for(auto& s:args)av.push_back(s.data());av.push_back(nullptr);
        for(auto& s:env)ev.push_back(s.data());
        ev.push_back(nullptr);
        posix_spawn_file_actions_t actions;
        if(posix_spawn_file_actions_init(&actions)!=0)return false;
        int rc=posix_spawn_file_actions_addopen(&actions,0,"/dev/null",O_RDONLY,0);
        if(!rc)rc=posix_spawn_file_actions_addopen(&actions,1,"/dev/null",O_WRONLY,0);
        if(!rc)rc=posix_spawn_file_actions_addopen(&actions,2,"/dev/null",O_WRONLY,0);
        if(!rc)rc=posix_spawn_file_actions_addclosefrom_np(&actions,3);
        pid_t child=-1;if(!rc)rc=posix_spawn(&child,av[0],&actions,nullptr,av.data(),ev.data());
        posix_spawn_file_actions_destroy(&actions);
        if(rc||child<=0)return false;
        pid_=child;
        const auto until=Clock::now()+std::chrono::seconds(2);
        while(Clock::now()<until&&live()){
            if(receiptMatches()&&socketMatches()){readyCached_=true;nextCheck_=Clock::now()+std::chrono::seconds(1);return true;}
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
        }
        stop();return false;
    }
public:
    PreviewHost()=default;
    PreviewHost(const PreviewHost&)=delete;PreviewHost& operator=(const PreviewHost&)=delete;
    ~PreviewHost(){stop();}
    // The caller must retain authenticated mount and validated private dirs.
    bool start(const PreviewHostProfile& p){return startImpl(p,"/run/banana/tube-runtime/app/preview.py",8765);}
    bool startStandalone(const PreviewHostProfile& p){return startImpl(p,"/run/banana/tube-runtime/app/preview.py",8765,true);}
#ifdef TUBE_PREVIEW_HOST_FIXTURE
    // Only compiled in the independent nonroot test executable.
    bool testStart(const PreviewHostProfile& p,const std::string& script,int port,bool standalone=false){
        return geteuid()!=0&&port>=1024&&port<=65535&&startImpl(p,script,port,standalone);
    }
#endif
    bool ready(){
        if(!live())return false;
        if(Clock::now()>=nextCheck_){readyCached_=receiptMatches()&&socketMatches();nextCheck_=Clock::now()+std::chrono::seconds(1);}
        return readyCached_;
    }
    pid_t pid()const{return pid_;}
    const std::string& controlPath()const{return control_;}
    void stop(){
        readyCached_=false;
        if(!live())return;
        kill(pid_,SIGTERM);
        const auto until=Clock::now()+std::chrono::seconds(2);
        while(Clock::now()<until&&live())std::this_thread::sleep_for(std::chrono::milliseconds(10));
        if(live()){
            kill(pid_,SIGKILL);
            int status;while(waitpid(pid_,&status,0)<0&&errno==EINTR){}
            pid_=-1;
        }
        // No root-side cleanup of app-controlled paths. The server removes
        // its own receipt/socket; failed sessions require fresh private dirs.
    }
};
}
