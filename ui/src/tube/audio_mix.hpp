// Tube-AIO Banana audio routing primitive (GPL-3.0-only).
// No PCM device is opened here. Caller supplies two already decoded, synchronized
// signed-16-bit streams; missing source = nullptr. One mixer owns the output PCM.
#pragma once
#include <algorithm>
#include <cstddef>
#include <cstdint>

namespace tube {
struct GainPair { int game = 100; int video = 100; };
class AudioMix {
    static constexpr int Unit = 10000;
    int gameCurrent_ = Unit, videoCurrent_ = Unit;
    int gameTarget_ = Unit, videoTarget_ = Unit;
    unsigned remaining_ = 0;
    static int target(int v) { return std::clamp(v,0,100)*100; }
public:
    void set(GainPair gains, unsigned rampFrames = 480) {
        gameTarget_ = target(gains.game); videoTarget_ = target(gains.video);
        remaining_ = rampFrames;
        if (!remaining_) { gameCurrent_=gameTarget_; videoCurrent_=videoTarget_; }
    }
    // Interleaved frames; the same gain is applied to left/right channels.
    void mix(const int16_t* game, const int16_t* video, int16_t* out,
             std::size_t frames, unsigned channels) {
        if (!out || channels == 0) return;
        for (std::size_t f=0; f<frames; ++f) {
            if (remaining_) {
                gameCurrent_ += (gameTarget_-gameCurrent_)/static_cast<int>(remaining_);
                videoCurrent_ += (videoTarget_-videoCurrent_)/static_cast<int>(remaining_);
                if (!--remaining_) { gameCurrent_=gameTarget_; videoCurrent_=videoTarget_; }
            }
            for (unsigned c=0; c<channels; ++c) {
                const auto i=f*channels+c;
                const int32_t a=game ? game[i] : 0, b=video ? video[i] : 0;
                const int32_t scaled=(a*gameCurrent_+b*videoCurrent_)/Unit;
                out[i]=static_cast<int16_t>(std::clamp(scaled,int32_t(-32768),int32_t(32767)));
            }
        }
    }
};
} // namespace tube
