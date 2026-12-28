#pragma once
// Trusted owner-scoped ALSA config for a single game session. GPL-3.0-only.
// No global configuration, device selection by a browser, or shell evaluation.
#include "audio_service_worker.hpp"
#include "lower_owner.hpp"
#include <memory>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <cerrno>

namespace tube {
class ScopedPcmConfig {
    int dir_=-1;std::string path_,name_;ino_t inode_=0;dev_t device_=0;
    static bool safePath(const std::string& p){
        if(p.empty()||p.front()!='/'||p.back()=='/'||p.find("//")!=std::string::npos)return false;
        for(unsigned char c:p)if(!((c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='/'||c=='_'||c=='-'||c=='.'))return false;
        for(std::size_t i=1;i<p.size();){auto end=p.find('/',i);auto part=p.substr(i,end==std::string::npos?end:end-i);if(part=="."||part=="..")return false;if(end==std::string::npos)break;i=end+1;}
        return true;
    }
    static bool writeAll(int fd,const std::string& s){
        std::size_t at=0;while(at<s.size()){
            auto n=write(fd,s.data()+at,s.size()-at);
            if(n<0&&errno==EINTR)continue;
            if(n<=0)return false;
            at+=static_cast<std::size_t>(n);
        }
        return true;
    }
public:
    ScopedPcmConfig()=default;ScopedPcmConfig(const ScopedPcmConfig&)=delete;
    ScopedPcmConfig& operator=(const ScopedPcmConfig&)=delete;
    ~ScopedPcmConfig(){close();}
    const std::string& path()const{return path_;}
    bool create(const std::string& directory,const std::string& name,uid_t uid,gid_t gid,const std::string& socket,std::uint64_t gen){
        if(dir_>=0||!gen||!safePath(directory)||!safePath(socket)||
           (name!="tube-game.conf"&&name!="tube-video.conf"))return false;
        if(geteuid()!=0&&uid!=geteuid())return false;
        struct stat endpoint{};
        if(lstat(socket.c_str(),&endpoint)<0||!S_ISSOCK(endpoint.st_mode)||endpoint.st_uid!=geteuid())return false;
        int fd=open(directory.c_str(),O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
        if(fd<0)return false;
        struct stat folder{};
        if(fstat(fd,&folder)<0||!S_ISDIR(folder.st_mode)||folder.st_uid!=uid||(folder.st_mode&0777)!=0700){::close(fd);return false;}
        int f=openat(fd,name.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
        if(f<0){::close(fd);return false;}
        // Record the actual inode before mutation, remove only our inode if a
        // later write/ownership check fails; never replace existing configs.
        struct stat made{};
        if(fstat(f,&made)<0){::close(f);::close(fd);return false;}
        dir_=fd;name_=name;device_=made.st_dev;inode_=made.st_ino;path_=directory+"/"+name;
        const std::string body="pcm_type.tubeprivate { lib \"/run/banana/tube-runtime/lib/alsa-lib/libasound_module_pcm_tubeprivate.so\" }\n"
            "pcm.!default { type tubeprivate socket \""+socket+"\" generation "+std::to_string(gen)+" }\n";
        bool ok=(geteuid()!=0||fchown(f,uid,gid)==0)&&fchmod(f,0600)==0&&writeAll(f,body);
        struct stat post{};
        ok=ok&&fstat(f,&post)==0&&post.st_uid==uid&&(post.st_mode&0777)==0600;
        if(::close(f)<0)ok=false;
        if(!ok){close();return false;}
        return true;
    }
    void close(){
        if(dir_>=0){struct stat now{};
            if(!name_.empty()&&fstatat(dir_,name_.c_str(),&now,AT_SYMLINK_NOFOLLOW)==0&&
               S_ISREG(now.st_mode)&&now.st_dev==device_&&now.st_ino==inode_)unlinkat(dir_,name_.c_str(),0);
            ::close(dir_);dir_=-1;
        }
        name_.clear();path_.clear();device_=0;inode_=0;
    }
};

// Called by the actual game-process owner, before launching eligible RA/BF.
// Route is the already-existing trusted physical ALSA route, never web input.
// On failure the caller retains the original game launch path unchanged.
template<class Sink>
class GameAudioSession {
    std::unique_ptr<AudioServiceWorker<Sink>> worker_;
    ScopedPcmConfig game_,video_;
    AudioEndpoint videoEndpoint_;
    std::uint64_t lastVideo_=0;
public:
    ~GameAudioSession(){stop();}
    bool start(const AudioEndpoint& game,const AudioEndpoint& video,const std::string& gameDir,const std::string& route,
               std::uint64_t gameGeneration,std::uint64_t videoFirst){
        if(worker_||!gameGeneration||!videoFirst||videoFirst==UINT64_MAX)return false;
        auto worker=std::make_unique<AudioServiceWorker<Sink>>(gameGeneration,videoFirst);
        if(!worker->start(game,video,route))return false;
        // The game config belongs to the owner of that game process; caller
        // uses the owner-private directory, not the WPE user's directory.
        if(!game_.create(gameDir,"tube-game.conf",game.clientUid,game.clientGid,game.path,gameGeneration)){worker->stop();return false;}
        worker_=std::move(worker);videoEndpoint_=video;lastVideo_=videoFirst-1;return true;
    }
    bool ready()const{
        if(!worker_)return false;
        auto s=worker_->state();return s==AudioWorkerState::waiting||s==AudioWorkerState::playing;
    }
    const std::string& gameConfig()const{return game_.path();}
    bool beginVideo(WorkerProfile& p){
        if(!ready()||!video_.path().empty()||p.uid!=videoEndpoint_.clientUid||p.gid!=videoEndpoint_.clientGid||lastVideo_==UINT64_MAX)return false;
        ++lastVideo_;
        if(!worker_->videoSession(lastVideo_))return false;
        if(!video_.create(p.runtime,"tube-video.conf",p.uid,p.gid,videoEndpoint_.path,lastVideo_)){
            worker_->videoSession(0);return false;
        }
        p.audioConfig=video_.path();return true;
    }
    void endVideo(){
        if(worker_){worker_->videoSession(0);worker_->gains({100,0});}
        video_.close();
    }
    void gains(GainPair pair){if(worker_)worker_->gains(pair);}
    void stop(){endVideo();if(worker_){worker_->stop();worker_.reset();}game_.close();}
};
}
