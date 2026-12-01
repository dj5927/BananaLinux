#include <cassert>
#include <cstdint>
#include <vector>
#include "frontend/sdl/banana_frame_metrics.h"

int main() {
  banana::FrameMetrics m;
  std::vector<std::uint32_t> pixels(256*192, 0xFF000000);
  assert(m.rates().emu == 0 && m.rates().game == -1);
  for (unsigned i=0; i<=60; ++i) {
    if (i%2==0) pixels.back() = 0xFF000000 | i; // a one-pixel 30 Hz animation
    m.frame(i*1000/60, pixels.data(), 256, 192, 256);
  }
  assert(m.rates().emu == 60 && m.rates().game == 30);
  for (unsigned i=61; i<=120; ++i) m.frame(i*1000/60, pixels.data(),256,192,256);
  assert(m.rates().emu == 60 && m.rates().game == 0);
  for (unsigned i=121; i<=180; ++i) {
    if (i%3!=0) m.frame(i*1000/60);
    else {
      pixels.front() ^= 1;
      m.frame(i*1000/60,pixels.data(),256,192,256);
    }
  }
  assert(m.rates().emu == 60 && m.rates().game == 20);
  m.clear();
  const std::uint32_t wrap=0xffffffffu-400u;
  std::vector<std::uint32_t> scanout(640*480,0xFF000000);
  for (unsigned i=0; i<=60; ++i) {
    if (i%2==0) scanout[5*640+5] = 0xFF000000 | i; // one point sampled by the fallback grid
    m.frame(wrap+i*1000/60,scanout.data(),640,480,640,0,true);
  }
  assert(m.rates().emu == 60 && m.rates().game == 30);
  // A different layout is re-baselined, not counted as a visual frame.
  for (unsigned i=61; i<=120; ++i) {
    scanout[5*640+5] ^= 0xFF000000u; // X channel is not game content
    m.frame(wrap+i*1000/60,scanout.data(),640,480,640,1,true);
  }
  assert(m.rates().emu == 60 && m.rates().game == 0);
  m.clear();
  m.frame(0);
  m.frame(1000);
  assert(m.rates().emu == 1 && m.rates().game == -1);

  banana::PlayTime p;
  p.frame(1000);
  p.frame(1020);
  p.frame(1040);
  p.pause();
  p.frame(10040);
  p.frame(10050);
  p.frame(20050); // host time jumped; do not add the gap
  p.frame(20065);
  assert(p.milliseconds() == 65);
}
