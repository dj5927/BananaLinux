// Nonblocking UI-side command/state bridge. GPL-3.0-only.
#pragma once
#include "native_control.hpp"
#include <condition_variable>
#include <mutex>
#include <thread>

namespace tube {
struct ControlSnapshot {bool requested=false,ready=false,failed=false;NativeReceipt receipt{};};
template<class Control=NativeControl>
class ControlPump {
    Control control_;
    mutable std::mutex mu_;
    std::condition_variable cv_;
    bool stop_=false,desired_=false,opened_=false,failed_=false,suspended_=false;
    std::uint64_t epoch_=0;
    NativeReceipt current_{};
    std::thread thread_;
    void run(){
        bool remoteOpened=false,remoteSuspended=false;std::uint64_t appliedEpoch=0;
        for(;;){
            bool target=false,stopping=false,targetSuspended=false;std::uint64_t generation=0;
            {
                std::unique_lock<std::mutex> lock(mu_);
                if(!desired_&&!remoteOpened&&!stop_)cv_.wait(lock,[&]{return stop_||desired_;});
                target=desired_;stopping=stop_;generation=epoch_;targetSuspended=suspended_;
            }
            if(stopping||!target){
                if(remoteOpened)control_.exchange(NativeOp::close);
                remoteOpened=false;remoteSuspended=false;
                if(stopping)return;
                continue;
            }
            if(remoteOpened&&appliedEpoch!=generation){
                control_.exchange(NativeOp::close);remoteOpened=false;remoteSuspended=false;
            }
            const auto op=!remoteOpened?NativeOp::begin:targetSuspended!=remoteSuspended?(targetSuspended?NativeOp::suspend:NativeOp::resume):NativeOp::state;
            const auto r=control_.exchange(op);
            const bool wasOpened=remoteOpened;remoteOpened=r&&r->opened;appliedEpoch=generation;
            if(remoteOpened&&(op==NativeOp::suspend||op==NativeOp::resume))remoteSuspended=targetSuspended;
            if(!remoteOpened)remoteSuspended=false;
            // Timeout may have applied the command remotely; best-effort
            // close on the worker before publishing fail-closed state.
            if(!r){control_.exchange(NativeOp::close);remoteOpened=false;}
            {
                std::unique_lock<std::mutex> lock(mu_);
                // A delayed acknowledgement cannot reopen a locally closed
                // session. The next loop closes the old remote session.
                if(generation!=epoch_||!desired_||stop_)continue;
                if(!r||!r->opened){
                    desired_=false;opened_=false;failed_=!r;
                    current_={};++epoch_;
                }else{
                    if(wasOpened&&r->revision<current_.revision){
                        desired_=false;opened_=false;failed_=true;current_={};++epoch_;
                    }else{opened_=true;failed_=false;current_=*r;}
                }
                if(!desired_||stop_)continue;
                cv_.wait_for(lock,std::chrono::milliseconds(100),[&]{return stop_||!desired_||epoch_!=generation||suspended_!=remoteSuspended;});
            }
        }
    }
public:
    explicit ControlPump(Control control):control_(std::move(control)),thread_([this]{run();}){}
    ~ControlPump(){
        {std::lock_guard<std::mutex> lock(mu_);stop_=true;desired_=false;opened_=false;++epoch_;cv_.notify_all();}
        thread_.join();
    }
    ControlPump(const ControlPump&)=delete;ControlPump& operator=(const ControlPump&)=delete;
    bool requestOpen(){
        std::lock_guard<std::mutex> lock(mu_);if(stop_||desired_||opened_)return false;
        desired_=true;failed_=false;suspended_=false;current_={};++epoch_;cv_.notify_all();return true;
    }
    void requestSuspend(bool on){
        std::lock_guard<std::mutex> lock(mu_);if(!desired_||suspended_==on)return;
        suspended_=on;cv_.notify_all();
    }
    void requestClose(){
        std::lock_guard<std::mutex> lock(mu_);
        if(desired_||opened_){desired_=false;opened_=false;suspended_=false;++epoch_;current_={};cv_.notify_all();}
    }
    ControlSnapshot snapshot()const{
        std::lock_guard<std::mutex> lock(mu_);
        return {desired_,opened_,failed_,current_};
    }
};
}
