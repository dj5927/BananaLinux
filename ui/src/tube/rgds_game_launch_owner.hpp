#pragma once
// Parent-owned scoped game lifecycle, independent of the web/app process.
// GPL-3.0-only. Provisioning is supplied by the trusted firmware manager.
#include "game_launch_gate.hpp"
#include "preview_host.hpp"
#include "rgds_game_binding.hpp"
#include "scoped_audio_config.hpp"
#include <cstdlib>
#include <memory>
namespace tube {
struct RgdsGameLaunchProfile {
    AudioEndpoint game, video;
    std::string gameDir, route;
    std::uint64_t gameGeneration=0, firstVideoGeneration=0;
    WorkerProfile worker;
    std::function<bool()> runtimeReady, awake;
};

template<class Sink,class Host=PreviewHost>
class RgdsGameLaunchOwner {
    const RgdsGameLaunchProfile profile_;
    const std::string childConfig_;
    GameLaunchGate gate_;
    GameAudioSession<Sink> audio_;
    Host host_;
    std::unique_ptr<GamePanelController<>> controller_;
    RgdsGameBinding binding_{};
    bool ready(){
        return controller_&&audio_.ready()&&host_.ready()&&profile_.runtimeReady&&profile_.runtimeReady();
    }
public:
    explicit RgdsGameLaunchOwner(RgdsGameLaunchProfile p)
        :profile_(std::move(p)),childConfig_(profile_.gameDir+"/tube-game.conf"){}
    ~RgdsGameLaunchOwner(){finish();}
    // Before fork, only validate trusted preconditions and open the gate.
    // Neither the audio worker nor control pump exists at this point.
    bool beforeFork(){
        if(!profile_.runtimeReady||!profile_.awake||!profile_.runtimeReady()||!profile_.awake())return false;
        if(profile_.gameDir.empty()||profile_.gameDir.back()=='/'||profile_.route.empty()||
           !profile_.gameGeneration||!profile_.firstVideoGeneration)return false;
        return gate_.open();
    }
    void forkFailed(){finish();}
    // After fork, in the parent only. Any failure first releases resources.
    GameLaunch parentAfterFork(){
        gate_.parentAfterFork();
        return gate_.prepare([&]{
            if(!profile_.runtimeReady()||!profile_.awake())return false;
            if(!host_.start({profile_.worker.home,profile_.worker.runtime,profile_.worker.uid,profile_.worker.gid}))return false;
            if(!audio_.start(profile_.game,profile_.video,profile_.gameDir,profile_.route,
                             profile_.gameGeneration,profile_.firstVideoGeneration)||
               !audio_.ready()||audio_.gameConfig()!=childConfig_)return false;
            GameAudioHooks hooks;
            hooks.begin=[this](WorkerProfile& p){return ready()&&audio_.beginVideo(p);};
            hooks.revoke=[this]{audio_.endVideo();};
            hooks.gains=[this](GainPair g){if(ready())audio_.gains(g);};
            controller_=std::make_unique<GamePanelController<>>(profile_.worker,
                NativeControl(host_.controlPath(),profile_.worker.uid,host_.pid()),std::move(hooks));
            binding_={controller_.get(),[this]{return ready();},profile_.awake};
            return ready();
        },[&]{releaseOwned();return audio_.gameConfig().empty();});
    }
    // The child selects only the pre-fork fixed path. No parent environment
    // changes, no global ALSA overrides, no child creation of audio workers.
    GameLaunch childAfterFork(int timeoutMs){
        gate_.childAfterFork();
        auto mode=gate_.await(timeoutMs);
        if(mode==GameLaunch::scoped&&setenv("ALSA_CONFIG_PATH",childConfig_.c_str(),1)!=0)
            return GameLaunch::abort;
        return mode;
    }
    RgdsGameBinding* binding(){return ready()?&binding_:nullptr;}
    void releaseOwned(){
        binding_={};
        // Destroy the controller (including its control thread) first so
        // no future lower callback can touch the audio owner.
        controller_.reset();
        audio_.stop(); host_.stop();
    }
    void finish(){gate_.cancel();releaseOwned();}
};
}
