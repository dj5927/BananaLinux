#include "frontend/sdl/present_thread.h"

#include <atomic>
#include <cassert>
#include <chrono>
#include <cstdio>
#include <thread>

using ds::sdl::PresentThread;
using namespace std::chrono_literals;

template<class Predicate>
void until(Predicate p) {
  const auto deadline = std::chrono::steady_clock::now() + 3s;
  while (!p()) {
    assert(std::chrono::steady_clock::now() < deadline);
    std::this_thread::yield();
  }
}

int main() {
  PresentThread& presenter = PresentThread::get();
  assert(presenter.ticket_ready(0));

  // The dual-panel RGA job is a single ticket that owns both staged pictures,
  // even when only the lower panel is stalled. Hold it there until the
  // simulated main loop has processed every input/audio frame.
  std::atomic<bool> lower_entered{false}, lower_release{false};
  std::atomic<int> completed_panels{0};
  auto paired = presenter.post([&] {
    ++completed_panels;
    lower_entered = true;
    while (!lower_release) std::this_thread::yield();
    ++completed_panels;
  });
  until([&] { return lower_entered.load(); });
  assert(completed_panels == 1);
  unsigned input_frames = 0, audio_frames = 0, skipped_pairs = 0;
  for (int i = 0; i < 2000; ++i) {
    ++input_frames;
    assert(!presenter.ticket_ready(paired));
    ++skipped_pairs;
    ++audio_frames;
  }
  assert(input_frames == 2000 && audio_frames == 2000 && skipped_pairs == 2000);
  assert(presenter.stats().waits == 0);

  // The same job remains blocking for the normal 1x path; hold the only
  // staged pair until the worker relinquishes it.
  std::atomic<bool> wait_started{false}, wait_completed{false};
  std::thread ordinary([&] {
    wait_started = true;
    presenter.wait(paired);
    wait_completed = true;
  });
  until([&] { return wait_started.load(); });
  assert(!wait_completed);
  lower_release = true;
  ordinary.join();
  assert(wait_completed && completed_panels == 2);
  until([&] { return presenter.ticket_ready(paired); });
  auto next = presenter.post([&] { completed_panels += 2; });
  presenter.wait(next);
  assert(completed_panels == 4);
  std::puts("PASS: paired RGA busy deferral, 2,000 input/audio turns without waits, 1x waits, recovery");
}
