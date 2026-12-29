#pragma once
// MD Companion compatibility badge: inspect only requested visible ROMs, one
// low-priority process at a time. No UI-thread archive reads or shell commands.
#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <cerrno>
#include <csignal>
#include <deque>
#include <map>
#include <mutex>
#include <spawn.h>
#include <string>
#include <system_error>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <thread>
#include <unistd.h>
#include <fcntl.h>

extern char **environ;

namespace banana {
class MdDualCache {
    struct Key {
        dev_t dev{}; ino_t ino{}; off_t size{}; timespec modified{}, changed{};
        bool operator==(const Key& y) const {
            return dev==y.dev && ino==y.ino && size==y.size &&
                modified.tv_sec==y.modified.tv_sec && modified.tv_nsec==y.modified.tv_nsec &&
                changed.tv_sec==y.changed.tv_sec && changed.tv_nsec==y.changed.tv_nsec;
        }
    };
    static bool key(const std::string& path, Key& k) {
        struct stat s{};
        if (stat(path.c_str(),&s)!=0 || !S_ISREG(s.st_mode)) return false;
        k={s.st_dev,s.st_ino,s.st_size,s.st_mtim,s.st_ctim}; return true;
    }
    struct Entry { Key key; int status=-1; }; // -1 pending, 0 no badge, 1 confirmed
    struct Job { std::string path; Key key; unsigned generation; };
    mutable std::mutex m;
    std::condition_variable cv;
    std::map<std::string,Entry> cache;
    std::deque<Job> queue;
    std::thread worker;
    std::string binary="/usr/libexec/banana/mdprobe";
    bool done=false, paused=false, running=false, changed=false, resumeNeeded=false;
    unsigned generation=0;

    void discardPending() {
        queue.clear();
        for (auto i=cache.begin();i!=cache.end();) {
            if (i->second.status<0) i=cache.erase(i); else ++i;
        }
    }
    bool cancel(const Job& j) {
        std::lock_guard<std::mutex> lock(m);
        return done || paused || generation!=j.generation;
    }
    int inspect(const Job& j) {
        if(cancel(j)) return -1;
        // Executable fixed by firmware; filename is a literal argv, never parsed by a shell.
        posix_spawn_file_actions_t file;
        if(posix_spawn_file_actions_init(&file)!=0) return 0;
        bool ok=posix_spawn_file_actions_addopen(&file,0,"/dev/null",O_RDONLY,0)==0 &&
                posix_spawn_file_actions_addopen(&file,1,"/dev/null",O_WRONLY,0)==0 &&
                posix_spawn_file_actions_addopen(&file,2,"/dev/null",O_WRONLY,0)==0;
        pid_t child=-1;
        char* args[]={const_cast<char*>(binary.c_str()),const_cast<char*>(j.path.c_str()),nullptr};
        int rc=ok?posix_spawn(&child,binary.c_str(),&file,nullptr,args,environ):EINVAL;
        posix_spawn_file_actions_destroy(&file);
        if(rc!=0) return 0;
        const auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(8);
        int status=0;
        for(;;) {
            pid_t p=waitpid(child,&status,WNOHANG);
            if(p==child) return WIFEXITED(status)&&WEXITSTATUS(status)==0?1:0;
            if(p<0 && errno!=EINTR) return 0;
            const bool cancelled=cancel(j);
            if(cancelled || std::chrono::steady_clock::now()>=deadline) {
                // Only this worker's own subprocess.
                kill(child,SIGKILL);
                while(waitpid(child,&status,0)<0 && errno==EINTR){}
                return cancelled?-1:0;
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(20));
        }
    }
    void loop() {
        setpriority(PRIO_PROCESS,(id_t)syscall(SYS_gettid),10);
        for(;;) {
            Job j;
            {
                std::unique_lock<std::mutex> lock(m);
                cv.wait(lock,[&]{return done||(!paused&&!queue.empty());});
                if(done) return;
                j=std::move(queue.back());queue.pop_back();running=true;
            }
            int result=inspect(j);
            Key after;
            bool same=key(j.path,after)&&after==j.key;
            {
                std::lock_guard<std::mutex> lock(m);
                auto it=cache.find(j.path);
                if(it!=cache.end() && j.generation==generation && it->second.key==j.key) {
                    if(result>=0 && same && !paused) {
                        it->second.status=result;
                        if(result==1) changed=true;
                    } else cache.erase(it);
                }
                running=false;
                cv.notify_all();
            }
        }
    }
public:
    MdDualCache()=default;
    MdDualCache(const MdDualCache&)=delete;
    MdDualCache& operator=(const MdDualCache&)=delete;
    ~MdDualCache() {
        {std::lock_guard<std::mutex> lock(m);done=true;discardPending();}
        cv.notify_all();
        if(worker.joinable()) worker.join();
    }
    // Called only before the first inspection in the headless QA harness.
    void testExecutable(const std::string& p) {
        std::lock_guard<std::mutex> lock(m);
        if(!worker.joinable() && !p.empty() && p.front()=='/') binary=p;
    }
    bool dual(const std::string& path) {
        Key k;
        if(path.empty() || !key(path,k)) return false;
        std::lock_guard<std::mutex> lock(m);
        auto it=cache.find(path);
        if(it!=cache.end() && it->second.key==k) return it->second.status==1;
        if(paused||done||access(binary.c_str(),X_OK)!=0) return false;
        // Replace any outdated request for this path and cap queued work.
        queue.erase(std::remove_if(queue.begin(),queue.end(),[&](const Job& j){return j.path==path;}),queue.end());
        if(queue.size()>=128) { auto p=queue.front().path; queue.pop_front(); auto old=cache.find(p);if(old!=cache.end()&&old->second.status<0) cache.erase(old); }
        cache[path]={k,-1};
        queue.push_back({path,k,generation});
        if(!worker.joinable()) {
            try { worker=std::thread([this]{loop();}); }
            catch(const std::system_error&) { discardPending();return false; }
        }
        cv.notify_one();
        return false;
    }
    // Rescanning invalidates even same-size rewrites on exFAT.
    void reset() {
        std::lock_guard<std::mutex> lock(m);
        ++generation;cache.clear();queue.clear();changed=false;
    }
    bool takeChanged() {
        std::lock_guard<std::mutex> lock(m);
        bool v=changed;changed=false;return v;
    }
    bool busy() const {
        std::lock_guard<std::mutex> lock(m);return running||!queue.empty();
    }
    void pause() {
        std::unique_lock<std::mutex> lock(m);
        paused=true;
        if(running||!queue.empty()) {resumeNeeded=true;++generation;discardPending();}
        // The helper is cancelled at the next 20ms check. Never stall a game
        // transition indefinitely if an SD card is failing.
        cv.wait_for(lock,std::chrono::milliseconds(100),[&]{return !running;});
    }
    void resume() {
        std::lock_guard<std::mutex> lock(m);paused=false;if(resumeNeeded){changed=true;resumeNeeded=false;}
    }
    class Paused {
        MdDualCache& cache;
    public:
        explicit Paused(MdDualCache& c):cache(c){cache.pause();}
        Paused(const Paused&)=delete;
        ~Paused(){cache.resume();}
    };
};
}
