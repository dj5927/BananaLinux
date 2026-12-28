// Dedicated paced owner for the per-game PCM service. GPL-3.0-only.
#pragma once
#include "audio_service.hpp"
#include <chrono>
#include <condition_variable>
#include <mutex>
#include <thread>

namespace tube {
enum class AudioWorkerState { newSession, waiting, playing, gameEnded, outputFailed, stopped };
template<class Sink>
class AudioServiceWorker {
    AudioService<Sink> service_;
    std::atomic<AudioWorkerState> state_{AudioWorkerState::newSession};
    std::mutex waitMutex_;
    std::condition_variable waitCv_;
    std::atomic<bool> stopRequested_{false};
    std::thread thread_;
    void run(){
        using Clock=std::chrono::steady_clock;
        constexpr auto period=std::chrono::microseconds(audioPeriod*1000000/48000);
        auto next=Clock::now();
        for(;;){
            if(stopRequested_.load(std::memory_order_acquire)) break;
            const auto result=service_.tick();
            if(result==AudioTick::outputFailed||result==AudioTick::gameEnded){
                state_.store(result==AudioTick::gameEnded?AudioWorkerState::gameEnded:AudioWorkerState::outputFailed,std::memory_order_release);
                service_.stop();return;
            }
            state_.store(result==AudioTick::playing?AudioWorkerState::playing:AudioWorkerState::waiting,std::memory_order_release);
            next+=period;
            // A missed deadline (e.g. hardware PCM recovery or suspend)
            // must not trigger a burst of stale blocks or issue fake credits.
            auto now=Clock::now();
            if(next<now)next=now+period;
            std::unique_lock<std::mutex> lock(waitMutex_);
            waitCv_.wait_until(lock,next,[this]{return stopRequested_.load(std::memory_order_acquire);});
        }
        service_.stop();
        state_.store(AudioWorkerState::stopped,std::memory_order_release);
    }
public:
    AudioServiceWorker(uint64_t gameGen,uint64_t videoGen):service_(gameGen,videoGen,true){}
    AudioServiceWorker(const AudioServiceWorker&)=delete;
    AudioServiceWorker& operator=(const AudioServiceWorker&)=delete;
    ~AudioServiceWorker(){stop();}
    // One trusted owner invokes start/stop, before the game is launched and
    // after the GAME PROCESS ends, not merely when its PCM handle is closed.
    // A temporarily closed game PCM may reconnect to the same private listener.
    // Start returns only when both listener sockets and PCM
    // have opened; do not redirect the game on failure.
    bool start(const AudioEndpoint& game,const AudioEndpoint& video,const std::string& route){
        if(state()!=AudioWorkerState::newSession)return false;
        if(!service_.start(game,video,route)){state_.store(AudioWorkerState::outputFailed,std::memory_order_release);return false;}
        state_.store(AudioWorkerState::waiting,std::memory_order_release);
        try{thread_=std::thread([this]{run();});}
        catch(...){service_.stop();state_.store(AudioWorkerState::outputFailed,std::memory_order_release);return false;}
        return true;
    }
    AudioWorkerState state()const{return state_.load(std::memory_order_acquire);}
    bool videoSession(uint64_t generation){
        auto s=state();
        return (s==AudioWorkerState::waiting||s==AudioWorkerState::playing)&&service_.setVideoSession(generation);
    }
    void gains(GainPair pair){service_.setGains(pair);}
    void stop(){
        {std::lock_guard<std::mutex> lock(waitMutex_);stopRequested_.store(true,std::memory_order_release);}
        waitCv_.notify_all();
        if(thread_.joinable())thread_.join();
        // Preserve any real failure/game-end classification.
        if(state()==AudioWorkerState::newSession)state_.store(AudioWorkerState::stopped,std::memory_order_release);
    }
};
}
