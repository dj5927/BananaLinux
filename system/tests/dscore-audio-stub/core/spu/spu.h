#pragma once
#include <cstdint>
#include <vector>
#include <cstring>
#include <algorithm>
namespace ds {
using u32=std::uint32_t; using u64=std::uint64_t;
using s16=std::int16_t; using s32=std::int32_t;
inline constexpr u64 CYCLES_PER_FRAME=1120380, ARM9_CLOCK_HZ=67027964;
namespace spu {
struct Spu {
  static constexpr u32 SAMPLE_RATE=32728;
  std::vector<s16> pcm;
  std::size_t pos=0;
  double hz=32728.498046875;
  double output_rate_hz() const { return hz; }
  void drain() { pos=pcm.size(); }
  std::size_t take(s16* dst,std::size_t count) {
    const auto n=std::min(count,(pcm.size()-pos)/2);
    if(n) std::memcpy(dst,pcm.data()+pos,n*4);
    pos+=n*2; return n;
  }
};
}
}
