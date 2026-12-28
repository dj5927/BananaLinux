// Bounded, read-only observation of the trusted frontend's existing menu log.
// GPL-3.0-only. Used solely to pause/resume the already-owned Tube worker.
#pragma once
#include <array>
#include <string>
#include <string_view>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <cerrno>
namespace tube {
struct FrontendMenuState {
    bool open=false;
    std::string pending;
    bool discard=false;
    void feed(std::string_view b){
        for(char c:b){
            if(c=='\n'){
                if(!discard){
                    if(!pending.empty()&&pending.back()=='\r')pending.pop_back();
                    if(pending=="bananafront: [menu] open" || pending=="[menu] open")open=true;
                    else if(pending=="bananafront: [menu] closed" || pending=="[menu] closed")open=false;
                }
                pending.clear();discard=false;
            }else if(!discard){if(pending.size()<512)pending.push_back(c);else {pending.clear();discard=true;}}
        }
    }
};
class FrontendMenuLog {
    const char* path_;
    dev_t oldDev_=0;ino_t oldInode_=0;
    int fd_=-1;off_t offset_=0;
    FrontendMenuState state_{};
public:
    explicit FrontendMenuLog(const char* p):path_(p){struct stat st{};if(lstat(path_,&st)==0&&S_ISREG(st.st_mode)){oldDev_=st.st_dev;oldInode_=st.st_ino;}}
    FrontendMenuLog(const FrontendMenuLog&)=delete;FrontendMenuLog& operator=(const FrontendMenuLog&)=delete;
    ~FrontendMenuLog(){if(fd_>=0)::close(fd_);}
    bool menuOpen(){
        if(fd_<0){
            struct stat st{};if(lstat(path_,&st)!=0||!S_ISREG(st.st_mode)||(st.st_dev==oldDev_&&st.st_ino==oldInode_))return false;
            int fd=::open(path_,O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);if(fd<0)return false;
            struct stat read{};if(fstat(fd,&read)!=0||!S_ISREG(read.st_mode)||st.st_dev!=read.st_dev||st.st_ino!=read.st_ino){::close(fd);return false;}
            fd_=fd;
        }
        // Keep startup backlog bounded. Normal runtime log messages are small.
        std::array<char,4096> bytes{};for(int i=0;i<4;++i){
            auto n=pread(fd_,bytes.data(),bytes.size(),offset_);
            if(n<=0)break;
            offset_+=n;state_.feed({bytes.data(),static_cast<size_t>(n)});
            if(n<static_cast<ssize_t>(bytes.size()))break;
        }
        return state_.open;
    }
    bool bananafront() const noexcept{return fd_>=0;}
};
}
