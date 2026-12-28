#pragma once
// BananaUI owner-side lower worker supervisor candidate; GPL-3.0-only.
// The caller must derive policy from its trusted local game/UI state, never WPE.
#include "lower_ipc.hpp"
#include <chrono>
#include <csignal>
#include <spawn.h>
#include <string>
#include <vector>
#include <sys/wait.h>

namespace tube {
struct LowerPolicy {
    bool runtimeQualified=false,gameAlive=false,topLease=false,singleScreen=false;
    bool lowerTouch=false,awake=false,menuOpen=true,modalOpen=true,companionOpen=true;
    bool owned() const noexcept{return runtimeQualified&&gameAlive&&topLease&&singleScreen&&lowerTouch&&awake&&!modalOpen&&!companionOpen;}
    bool allowed() const noexcept{return owned()&&!menuOpen;}
};
struct WorkerProfile {
    // Verified private UID/GID and owner-created 0700 home/runtime directories.
    // These are fixed installation settings, never browser or network input.
    std::string executable,home,runtime;
    uid_t uid=0;gid_t gid=0;
    std::string audioConfig={}; // optional for offline tests; real lower launcher requires scoped route
};
class LowerOwner {
    LowerEndpoints ends_;
    LowerPolicy policy_{};
    pid_t pid_=-1;
    std::uint64_t epoch_=0,sequence_=0;
    bool visible_=false,closing_=false;
    std::chrono::steady_clock::time_point stopAt_{};
    static bool absolute(const std::string& p){return !p.empty()&&p.front()=='/'&&p.find('\0')==std::string::npos;}
    static bool privateDir(const std::string& p,uid_t owner){
        struct stat s{};return absolute(p)&&lstat(p.c_str(),&s)==0&&S_ISDIR(s.st_mode)&&s.st_uid==owner&&(s.st_mode&0777)==0700;
    }
    static bool audioConfigAllowed(const WorkerProfile& p){
        if(p.audioConfig.empty())return true;
        struct stat s{};
        return p.audioConfig==p.runtime+"/tube-video.conf"&&lstat(p.audioConfig.c_str(),&s)==0&&
            S_ISREG(s.st_mode)&&s.st_uid==p.uid&&(s.st_mode&0777)==0600;
    }
    void pollChild() noexcept {
        if(pid_<0)return;
        int st=0;pid_t result=waitpid(pid_,&st,WNOHANG);
        if(result==pid_||(result<0&&errno==ECHILD)){pid_=-1;visible_=false;closing_=false;ends_.reset();return;}
        if(closing_&&std::chrono::steady_clock::now()>=stopAt_){
            // PID is our unreaped child, never a process found by name or reused PID.
            kill(pid_,SIGKILL);
        }
    }
public:
    LowerOwner()=default;LowerOwner(const LowerOwner&)=delete;LowerOwner& operator=(const LowerOwner&)=delete;
    ~LowerOwner(){
        close();if(pid_>0){kill(pid_,SIGKILL);int st;while(waitpid(pid_,&st,0)<0&&errno==EINTR){}pid_=-1;}
    }
    bool visible() const noexcept{return visible_&&policy_.allowed();}
    bool busy() const noexcept{return pid_>0;}
    void close() noexcept {
        visible_=false;sequence_=0;ends_.reset();
        if(pid_>0&&!closing_){closing_=true;stopAt_=std::chrono::steady_clock::now()+std::chrono::milliseconds(250);}
        pollChild();
    }
    // Menu alone is a temporary UI handoff. Retain the private offscreen
    // worker, never present or route touches while the menu owns the panel.
    void updatePolicy(LowerPolicy p) noexcept {policy_=p;if(!p.owned())close();else pollChild();}
    // Invoke only from a direct user tap on the UI's trusted launch button.
    bool start(const WorkerProfile& p) {
        pollChild();if(pid_>0||!policy_.allowed()||!absolute(p.executable)||!p.uid||!p.gid||
            !privateDir(p.home,p.uid)||!privateDir(p.runtime,p.uid)||!audioConfigAllowed(p))return false;
        if(geteuid()!=0&&(p.uid!=geteuid()||p.gid!=getegid()))return false;
        if(epoch_==UINT64_MAX||!ends_.create(++epoch_))return false;
        // Duplicate to >=5 first, so fd3/fd4 ordering cannot alias either end.
        int src=fcntl(ends_.frameFd(),F_DUPFD_CLOEXEC,5), touch=fcntl(ends_.workerFd(),F_DUPFD_CLOEXEC,5);
        if(src<0||touch<0){if(src>=0)::close(src);if(touch>=0)::close(touch);ends_.reset();return false;}
        posix_spawn_file_actions_t actions;bool initialized=posix_spawn_file_actions_init(&actions)==0;
        int rc=initialized?0:EINVAL;
        if(!rc)rc=posix_spawn_file_actions_addopen(&actions,0,"/dev/null",O_RDONLY,0);
        if(!rc)rc=posix_spawn_file_actions_adddup2(&actions,src,lowerFrameFd);
        if(!rc)rc=posix_spawn_file_actions_adddup2(&actions,touch,lowerTouchFd);
        if(!rc)rc=posix_spawn_file_actions_addclosefrom_np(&actions,5);
        // The only privileged executable is the fixed system setpriv. The
        // potentially SD-installed worker is entered after privileges are dropped.
        std::vector<std::string> args;
        if(geteuid()==0)args={"/usr/bin/setpriv","--reuid",std::to_string(p.uid),"--regid",std::to_string(p.gid),"--clear-groups","--no-new-privs","--"};
        args.push_back(p.executable);args.push_back("--rgds-lower-offscreen");args.push_back(std::to_string(epoch_));
        std::vector<char*> argv;for(auto& s:args)argv.push_back(s.data());argv.push_back(nullptr);
        // Explicit clean environment: never inherit a DRM lease, game audio,
        // shell startup, LD_PRELOAD, or WebKit sandbox-disable variables.
        std::vector<std::string> env={"PATH=/usr/bin:/bin","LANG=C.UTF-8","HOME="+p.home,"XDG_RUNTIME_DIR="+p.runtime};
        if(!p.audioConfig.empty())env.push_back("ALSA_CONFIG_PATH="+p.audioConfig);
        std::vector<char*> envp;for(auto& s:env)envp.push_back(s.data());envp.push_back(nullptr);
        pid_t child=-1;if(!rc)rc=posix_spawn(&child,argv[0],&actions,nullptr,argv.data(),envp.data());
        if(initialized)posix_spawn_file_actions_destroy(&actions);
        ::close(src);::close(touch);
        if(rc||child<=0){ends_.reset();return false;}
        pid_=child;ends_.closeWorkerCopy();visible_=true;closing_=false;sequence_=0;return true;
    }
    bool read(std::uint32_t* pixels,std::size_t count) noexcept {
        pollChild();if(!visible()||!ends_.mailbox())return false;
        return ends_.mailbox()->readLatest(epoch_,pixels,count,sequence_)&&visible();
    }
    bool touch(TouchKind kind,int x,int y) noexcept {
        pollChild();if(!visible())return false;
        bool ok=ends_.sendTouch({epoch_,kind,x,y});
        if(!ok&&kind!=TouchKind::move)close();
        return ok;
    }
};
}
