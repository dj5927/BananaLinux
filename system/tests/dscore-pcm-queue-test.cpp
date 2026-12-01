// SPDX-License-Identifier: GPL-3.0-or-later
#include "frontend/sdl/banana_pcm_queue.h"
#include <array>
#include <cassert>
#include <thread>
#include <vector>

int main() {
  ds::sdl::PcmQueue q;
  using F = std::int16_t;
  using N = std::uint32_t;
  constexpr auto cap=ds::sdl::PcmQueue::capacity;
  const std::array<F,8> words{1,-1,2,-2,3,-3,4,-4};
  std::array<F,8> out{};
  assert(q.pop(out.data(),4)==0);
  std::vector<F> block(cap*2,118);
  assert(q.push(block.data(),cap));
  assert(!q.push(words.data(),4)); // No consumer and no free space: must return, not wait.
  q.clear();
  assert(q.size()==0);
  assert(q.pop(out.data(),4)==0);
  assert(q.push(block.data(),cap-2));
  assert(q.pop(block.data(),cap-2)==cap-2);
  assert(q.push(words.data(),4)); // crosses end of the ring.
  assert(q.pop(out.data(),4)==4 && out==words);
  assert(q.push(words.data(),2)); q.clear();
  assert(q.push(words.data()+4,2)); assert(q.size()==2);
  assert(q.pop(out.data(),4)==2 && out[0]==3 && out[2]==4);

  constexpr N total=2*cap+313;
  std::thread writer([&] {
    for (N i=0;i<total;++i) {
      const F v=static_cast<F>(i%8192);
      const F src[]={v,static_cast<F>(-v)};
      while (!q.push(src,1)) std::this_thread::yield();
    }
  });
  for(N i=0;i<total;++i) {
    F dst[2];
    while(!q.pop(dst,1)) std::this_thread::yield();
    assert(dst[0]==static_cast<F>(i%8192) && dst[1]==-dst[0]);
  }
  writer.join();
  assert(q.size()==0);
}
