// SPDX-License-Identifier: GPL-3.0-or-later
#include "frontend/sdl/banana_fast_audio.h"
#include <cassert>
#include <cmath>
#include <cstdint>

int main() {
  using ds::sdl::FastAudioRate;
  using ds::sdl::audio_lerp;
  constexpr double period = 16.715;
  const auto stamp = [](unsigned frame, double speed) {
    return std::uint32_t(std::lround(frame*period/speed));
  };
  const auto run = [&](double speed, unsigned frames, std::uint32_t start) {
    FastAudioRate la;
    double mean=0;
    for(unsigned i=0;i<frames;++i) {
      const double r=la.frame(2.0, start+stamp(i,speed),period);
      assert(r<=2.0 && r>=1.0);
      if(i>=frames/2)mean+=r;
    }
    return mean/(frames/2);
  };
  assert(std::abs(run(2.0,240,0)-2.0)<0.015);
  assert(std::abs(run(1.35,240,0xfffffff0u)-1.35)<0.018);
  assert(std::abs(run(0.60,240,0)-1.0)<0.001); // A cache/stall may underrun, never time-stretch below 1x.
  assert(std::abs(run(2.0,240,0xfffffff0u)-2.0)<0.015);
  FastAudioRate rate;
  assert(rate.frame(2.0,0,period)==2.0);
  assert(rate.frame(0.0,5,period)==0.0); // 1x or uncapped route reset
  assert(rate.frame(3.0,9,period)==3.0);
  assert(rate.frame(2.0,100,period)==2.0);
  assert(rate.frame(2.0,1500,period)==2.0); // suspend / long stall
  rate.reset();
  assert(rate.frame(2.0,3,period)==2.0);
  for(int x:{-32768,-30000,0,29999,32767})
    for(int y:{-32768,-30000,0,29999,32767})
      for(unsigned f=0;f<65536;++f) {
        const auto expected=(std::int64_t(x)*(65536-f)+std::int64_t(y)*f)>>16;
        assert(audio_lerp(std::int16_t(x),std::int16_t(y),f)==expected);
      }
}
