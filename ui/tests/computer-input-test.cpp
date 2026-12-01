// Build: c++ -std=c++17 -pthread tests/computer-input-test.cpp src/vkbd.cpp
//        -Wl,--wrap=open,--wrap=ioctl,--wrap=write,--wrap=close -o /tmp/computer-input-test
// Capture the same Linux input_event frames sent to the live virtual devices.
#include "../src/vkbd.h"
#include <cassert>
#include <chrono>
#include <cstring>
#include <linux/input.h>
#include <linux/uinput.h>
#include <mutex>
#include <thread>
#include <vector>
static std::mutex eventsLock;
static std::vector<input_event> events;
static unsigned made, destroyed;
extern "C" int __wrap_open(const char* path, int, ...)
{
    assert(std::strcmp(path, "/dev/uinput") == 0);
    return 23;
}
extern "C" int __wrap_close(int fd) { assert(fd == 23); return 0; }
extern "C" int __wrap_ioctl(int fd, unsigned long op, ...)
{
    assert(fd == 23);
    if (op == UI_DEV_CREATE) ++made;
    if (op == UI_DEV_DESTROY) ++destroyed;
    return 0;
}
extern "C" ssize_t __wrap_write(int fd, const void* p, size_t n)
{
    assert(fd == 23 && n == sizeof(input_event));
    std::lock_guard<std::mutex> lock(eventsLock);
    events.push_back(*static_cast<const input_event*>(p));
    return n;
}
static void check(size_t i, int typ, int code, int value)
{
    assert(i < events.size() && events[i].type == typ && events[i].code == code && events[i].value == value);
}
int main()
{
    banana::VirtualMouse mouse;
    assert(mouse.open());
    mouse.move(5, -9);
    mouse.button(0, true);
    mouse.button(0, false);
    mouse.button(1, true);
    mouse.button(1, false);
    mouse.close();
    assert(events.size() == 11);
    check(0, EV_REL, REL_X, 5); check(1, EV_REL, REL_Y, -9); check(2, EV_SYN, SYN_REPORT, 0);
    check(3, EV_KEY, BTN_LEFT, 1); check(5, EV_KEY, BTN_LEFT, 0);
    check(7, EV_KEY, BTN_RIGHT, 1); check(9, EV_KEY, BTN_RIGHT, 0);
    events.clear();
    banana::VirtualKeyboard keys;
    assert(keys.open());
    keys.tap(KEY_A, true);
    for (int attempt = 0; attempt < 200; ++attempt) {
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
        std::lock_guard<std::mutex> lock(eventsLock);
        if (events.size() >= 8) break;
    }
    keys.close();
    assert(events.size() == 8 && made == 2 && destroyed == 2);
    check(0, EV_KEY, KEY_LEFTSHIFT, 1); check(2, EV_KEY, KEY_A, 1);
    check(4, EV_KEY, KEY_A, 0); check(6, EV_KEY, KEY_LEFTSHIFT, 0);
}
