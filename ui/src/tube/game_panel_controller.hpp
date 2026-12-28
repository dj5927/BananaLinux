// RGDS gamePanel integration controller. GPL-3.0-only.
// Caller supplies real UI facts; this does not access DRM or gamepad directly.
#pragma once
#include "control_pump.hpp"
#include "rgds_lower_adapter.hpp"
#include "audio_mix.hpp"
#include <ctime>
#include <functional>
namespace tube {
// Suspend-aware monotonic pair: CLOCK_BOOTTIME includes system suspend,
// CLOCK_MONOTONIC does not. After wake, revoke video before any new frame.
// This is an additional guard, not a substitute for lid/sleep owner signal.
class SuspendGuard {
    std::int64_t last_=0;bool have_=false;
public:
    bool resumed(){
        timespec m{},b{};if(clock_gettime(CLOCK_MONOTONIC,&m)||clock_gettime(CLOCK_BOOTTIME,&b))return true;
        auto ms=[](timespec x){return std::int64_t(x.tv_sec)*1000+x.tv_nsec/1000000;};
        auto diff=ms(b)-ms(m);bool wake=have_&&diff-last_>100;
        last_=diff;have_=true;return wake;
    }
};
// Trusted audio owner outlives this controller; callbacks are UI-owner only.
struct GameAudioHooks {
    std::function<bool(WorkerProfile&)> begin={};
    std::function<void()> revoke={};
    std::function<void(GainPair)> gains={};
};
template<class Owner=LowerOwner,class Control=NativeControl>
class GamePanelController {
    RgdsLowerAdapter<Owner> display_;
    ControlPump<Control> control_;
    WorkerProfile worker_;
    SuspendGuard suspend_;
    GameAudioHooks audio_;
    bool began_=false,audioPrepared_=false,menuRequested_=false,menuSuspended_=false;
public:
    GamePanelController(WorkerProfile profile,Control control,GameAudioHooks audio={}):control_(std::move(control)),worker_(std::move(profile)),audio_(std::move(audio)){}
    ~GamePanelController(){close();}
    template<class Display>
    bool offer(LowerPolicy facts,const Display& d,int panelScreen)const{
        return !menuRequested_&&!control_.snapshot().requested&&display_.offer(facts,d,panelScreen);
    }
    // Caller invokes this only for the dedicated native launch hit box.
    template<class Display>
    bool tapLaunch(LowerPolicy facts,const Display& d,int panelScreen){
        if(!offer(facts,d,panelScreen))return false;
        return control_.requestOpen();
    }
    void close(){display_.close();control_.requestClose();began_=false;if(audioPrepared_){audioPrepared_=false;if(audio_.revoke)audio_.revoke();}}
    // Trusted UI reports actual game menu state; ownership is still checked
    // on every tick. Never send covered lower touch to the offscreen worker.
    void menuSuspend(bool on){menuRequested_=on;menuSuspended_=on;control_.requestSuspend(on);}
    bool capturing()const{return !menuSuspended_&&(began_||control_.snapshot().requested);}
    bool touch(TouchKind kind,int x,int y,int screen){return display_.handleLowerTouch(kind,x,y,screen);}
    int pollTimeout(int defaultMs)const{return control_.snapshot().requested?std::min(defaultMs,16):display_.pollTimeout(defaultMs);}
    GainPair gains()const{
        auto s=control_.snapshot();return s.ready&&began_?GainPair{s.receipt.game,menuSuspended_?0:s.receipt.video}:GainPair{100,0};
    }
    template<class Damage,class Display,class Backend>
    LowerPresent tick(LowerPolicy facts,Display& d,Backend& be,int panelScreen){
        facts.menuOpen=facts.menuOpen||menuRequested_;
        const auto checked=RgdsLowerAdapter<Owner>::checked(facts,d,panelScreen);
        if(suspend_.resumed()||!checked.owned())close();
        menuSuspended_=checked.menuOpen;
        control_.requestSuspend(menuSuspended_);
        auto s=control_.snapshot();
        if(!s.requested){if(began_)close();return display_.template tick<Damage>(facts,d,be,panelScreen);}
        if(menuSuspended_){
            if(audioPrepared_&&audio_.gains)audio_.gains(gains());
            return display_.template tick<Damage>(facts,d,be,panelScreen);
        }
        if(s.ready&&!began_){
            if(audio_.begin){if(!audio_.begin(worker_)){close();return LowerPresent::restore;}audioPrepared_=true;}
            if(!display_.launch(worker_,facts,d,panelScreen)){close();return LowerPresent::restore;}
            began_=true;
        }
        if(!s.ready)return LowerPresent::waiting;
        if(audioPrepared_&&audio_.gains)audio_.gains(gains());
        auto result=display_.template tick<Damage>(facts,d,be,panelScreen);
        if(result==LowerPresent::restore||result==LowerPresent::normal){close();}
        return result;
    }
};
}
