#include <algorithm>
#include <array>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <vector>
#include <atomic>
#include <thread>
#include <SDL2/SDL.h>
#include <SDL2/SDL_syswm.h>
#include "display_drm.h"
#include "display_drm.cpp"

namespace ds::sdl {
static void test_no_event_then_reap() {
  DrmOut top, bottom;
  int fds[2]; assert(pipe2(fds, O_NONBLOCK|O_CLOEXEC) == 0);
  u32 pixels[6]{};
  int j=0;
  for (DrmOut* d : {&top,&bottom}) {
    d->fd_=fds[0];
    for (int i=0; i<3; ++i) {
      d->bufs_[i].busy=true;
      d->bufs_[i].px=&pixels[j++];
    }
    d->on_screen_=0;
    d->pending_=1;
    g_outs.push_back(d);
  }
  const auto start=std::chrono::steady_clock::now();
  assert(top.try_begin_frame(true)==nullptr);
  assert(bottom.try_begin_frame(true)==nullptr);
  assert(std::chrono::steady_clock::now()-start < std::chrono::milliseconds(100));
  {
    std::unique_lock<std::mutex> lock(g_m);
    std::thread other([&]{ assert(top.try_begin_frame(true)==nullptr); });
    other.join();
  }
  // Even with a spare buffer, don't leave an FF frame queued behind a flip.
  top.bufs_[2].busy=false;
  assert(top.try_begin_frame(true)==nullptr);
  assert(top.try_begin_frame(false)==&pixels[2]); // ordinary path can use spare
  top.cur_=-1;
  top.bufs_[2].busy=true;
  // Top's read sees Bottom's completion and only Bottom's old buffer is freed.
  drmu::event_vblank event{};
  event.base.type=drmu::EVENT_FLIP_COMPLETE;
  event.base.length=sizeof(event);
  event.user_data=reinterpret_cast<uintptr_t>(&bottom);
  event.tv_sec=1;
  assert(write(fds[1],&event,sizeof(event))==sizeof(event));
  assert(top.try_begin_frame(true)==nullptr);
  assert(bottom.pending_==-1 && bottom.on_screen_==1 && top.pending_==1);
  assert(bottom.try_begin_frame(true)==&pixels[3]);
  assert(bottom.current()==0);
  assert(bottom.try_begin_frame(true)==nullptr); // don't replace an acquired buffer
  g_outs.clear();
  top.fd_=bottom.fd_=-1;
  ::close(fds[0]); ::close(fds[1]);
}
}
int main() { ds::sdl::test_no_event_then_reap(); puts("PASS fast KMS: no wait on empty event pipe, shared event reaped by its owner"); }

