#pragma once
// Optional verified RG DS profile factory, GPL-3.0-only.
// Firmware provides read-only pin and root-owned runtime receipt; no web or SD
// config chooses a UID, executable, physical ALSA route or session paths.
#include "rgds_game_launch_owner.hpp"
#include <array>
#include <charconv>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <sys/sysmacros.h>
#include <pwd.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <spawn.h>
#include <optional>
#include <sstream>
namespace tube {
struct MountIdentity { std::uint64_t id=0;unsigned major=0,minor=0; };
inline std::optional<MountIdentity> parseRuntimeReceipt(const std::string& text){
    std::istringstream in(text);std::string magic,ids,maj,min,extra;
    if(!(in>>magic>>ids>>maj>>min)||magic!="TUBE1"||(in>>extra))return {};
    MountIdentity result{};
    auto number=[](const std::string& s,auto& value){
        const auto parsed=std::from_chars(s.data(),s.data()+s.size(),value);
        return parsed.ec==std::errc{}&&parsed.ptr==s.data()+s.size();
    };
    if(!number(ids,result.id)||!result.id||!number(maj,result.major)||!number(min,result.minor))return {};
    return result;
}
inline bool parseAwake(const std::string& text){
    std::istringstream in(text);double total=0,since=0;std::string extra;
    return (in>>total>>since)&&!(in>>extra)&&std::isfinite(total)&&std::isfinite(since)&&total>=0&&since==0;
}
inline std::optional<std::string> rootText(const char* path,mode_t maxMode){
    int fd=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);if(fd<0)return {};
    struct stat st{};std::array<char,256> bytes{};
    bool ok=fstat(fd,&st)==0&&S_ISREG(st.st_mode)&&st.st_uid==0&&
        !(st.st_mode&0777&~maxMode)&&st.st_size>0&&st.st_size<static_cast<off_t>(bytes.size());
    auto n=ok?read(fd,bytes.data(),bytes.size()):-1;close(fd);
    if(n<=0||n!=st.st_size)return {};
    return std::string(bytes.data(),static_cast<std::size_t>(n));
}
inline bool ownerAwake(){
    auto text=rootText("/run/banana/away",0644);
    return text&&parseAwake(*text);
}
// Linux's fdinfo mount ID predates statx mount-ID UAPI. The exact
// Bootlin SDK has older UAPI headers than the running 7.2.7 kernel.
inline std::optional<std::uint64_t> fdinfoMountId(const std::string& text){
    std::istringstream stream(text);std::string line;std::optional<std::uint64_t> found;
    while(std::getline(stream,line)){
        if(line.rfind("mnt_id:",0)!=0)continue;
        std::istringstream value(line.substr(7));std::string token,extra;
        if(found||!(value>>token)||(value>>extra))return {};
        std::uint64_t id=0;auto parsed=std::from_chars(token.data(),token.data()+token.size(),id);
        if(parsed.ec!=std::errc{}||parsed.ptr!=token.data()+token.size()||!id)return {};
        found=id;
    }
    return found;
}
inline bool sameRuntime(const MountIdentity& id){
    int fd=open("/run/banana/tube-runtime",O_PATH|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if(fd<0)return false;
    struct stat st{};bool ok=fstat(fd,&st)==0&&S_ISDIR(st.st_mode)&&
        major(st.st_dev)==id.major&&minor(st.st_dev)==id.minor;
    std::array<char,512> buffer{};
    int info=ok?open(("/proc/self/fdinfo/"+std::to_string(fd)).c_str(),O_RDONLY|O_CLOEXEC):-1;
    auto n=info>=0?read(info,buffer.data(),buffer.size()):-1;
    if(info>=0)close(info);
    close(fd);
    if(n<=0||static_cast<std::size_t>(n)==buffer.size())return false;
    auto mid=fdinfoMountId(std::string(buffer.data(),static_cast<std::size_t>(n)));
    return mid&&*mid==id.id;
}
class TrialSessionPaths {
    bool ready_=false;
    uid_t uid_;gid_t gid_;
    std::string base_,game_,video_,home_,run_;
    static bool folder(const std::string& p,uid_t uid,gid_t gid,mode_t mode){
        if(mkdir(p.c_str(),0700)!=0)return false;
        int fd=open(p.c_str(),O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
        if(fd<0)return false;
        bool ok=fchown(fd,uid,gid)==0&&fchmod(fd,mode)==0;close(fd);return ok;
    }
    void clearAppFiles(){
        // Fixed owner-created nonroot directories only. Drop privilege before
        // removing browser scratch files; never recursively remove as root.
        if(home_.empty()||run_.empty())return;
        std::vector<std::string> args={"/usr/bin/setpriv","--reuid",std::to_string(uid_),"--regid",std::to_string(gid_),
            "--clear-groups","--no-new-privs","--","/bin/rm","-rf","--",home_,run_};
        std::vector<char*> av;for(auto& s:args)av.push_back(s.data());av.push_back(nullptr);
        char path[]="PATH=/usr/bin:/bin";char* env[]={path,nullptr};
        posix_spawn_file_actions_t fa;if(posix_spawn_file_actions_init(&fa)!=0)return;
        int rc=posix_spawn_file_actions_addopen(&fa,0,"/dev/null",O_RDONLY,0);
        if(!rc)rc=posix_spawn_file_actions_addopen(&fa,1,"/dev/null",O_WRONLY,0);
        if(!rc)rc=posix_spawn_file_actions_addopen(&fa,2,"/dev/null",O_WRONLY,0);
        if(!rc)rc=posix_spawn_file_actions_addclosefrom_np(&fa,3);
        pid_t child=-1;if(!rc)rc=posix_spawn(&child,av[0],&fa,nullptr,av.data(),env);
        posix_spawn_file_actions_destroy(&fa);
        if(rc||child<=0)return;
        auto until=std::chrono::steady_clock::now()+std::chrono::seconds(2);
        int status=0;
        while(std::chrono::steady_clock::now()<until){
            auto n=waitpid(child,&status,WNOHANG);
            if(n==child||(n<0&&errno!=EINTR))return;
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
        }
        kill(child,SIGKILL);while(waitpid(child,&status,0)<0&&errno==EINTR){}
    }
public:
    TrialSessionPaths(uid_t uid,gid_t gid):uid_(uid),gid_(gid){
        struct stat st{};
        if(geteuid()!=0||!uid||!gid||lstat("/run/banana",&st)!=0||!S_ISDIR(st.st_mode)||
           st.st_uid!=0||(st.st_mode&0022))return;
        char name[]="/run/banana/tube-session-XXXXXX";if(!mkdtemp(name))return;
        base_=name;game_=base_+"/game";video_=base_+"/video";home_=base_+"/home";run_=base_+"/app";
        if(chmod(base_.c_str(),0711)!=0)return;
        ready_=folder(game_,0,0,0700)&&folder(video_,0,gid_,0710)&&
               folder(home_,uid_,gid_,0700)&&folder(run_,uid_,gid_,0700);
    }
    ~TrialSessionPaths(){
        if(base_.empty())return;
        if(ready_)clearAppFiles();
        for(const auto& p:{run_,home_,video_,game_,base_})if(!p.empty())rmdir(p.c_str());
    }
    bool ready()const{return ready_;}
    const std::string& game()const{return game_;}
    const std::string& video()const{return video_;}
    const std::string& home()const{return home_;}
    const std::string& runtime()const{return run_;}
};
inline std::optional<RgdsGameLaunchProfile> verifiedTrialProfile(){
    if(geteuid()!=0||!ownerAwake())return {};
    auto text=rootText("/run/banana/tube-runtime-qualified",0600);
    auto id=text?parseRuntimeReceipt(*text):std::nullopt;
    if(!id||!sameRuntime(*id))return {};
    passwd user{},*result=nullptr;std::array<char,16384> buffer{};
    if(getpwnam_r("banana-tube",&user,buffer.data(),buffer.size(),&result)!=0||!result||!user.pw_uid||!user.pw_gid)return {};
    auto paths=std::make_shared<TrialSessionPaths>(user.pw_uid,user.pw_gid);
    if(!paths->ready())return {};
    RgdsGameLaunchProfile p;
    p.gameDir=paths->game();p.route="default";
    p.game={p.gameDir+"/game.sock",0,0};p.video={paths->video()+"/video.sock",user.pw_uid,user.pw_gid};
    p.gameGeneration=1;p.firstVideoGeneration=2; // listeners private per session
    p.worker={"/run/banana/tube-runtime/app/rgds/lower-launch.sh",paths->home(),paths->runtime(),user.pw_uid,user.pw_gid};
    p.runtimeReady=[id,paths]{return paths->ready()&&sameRuntime(*id);};
    p.awake=[](){return ownerAwake();};
    return p;
}
}
