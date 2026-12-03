// Run against src/banana_sa from the Azahar SA corresponding source checkout.
#include "banana-gamepad-map.h"
#include <cassert>
#include <utility>
#include <vector>
int main(){
    using Event=std::pair<int,bool>;
    auto cfg=BananaGamepadMap::defaults;
    BananaGamepadMap::ReadOption(cfg,"pad_a=1");
    BananaGamepadMap::ReadOption(cfg,"pad_b=0");
    BananaGamepadMap::ReadOption(cfg,"pad_up=5");
    BananaGamepadMap::ReadOption(cfg,"pad_down=-1");
    BananaGamepadMap::ReadOption(cfg,"pad_l3=1");
    BananaGamepadMap::ReadOption(cfg,"pad_l3=100");
    BananaGamepadMap::ReadOption(cfg,"pad_r3=0e1");
    BananaGamepadMap::ReadOption(cfg,"key_f=0");
    BananaGamepadMap map;
    map.Set(cfg);
    std::vector<Event> events;
    auto event=[&](int code,bool down){map.Event(code,down,[&](int x,bool v){events.emplace_back(x,v);});};
    event(KEY_F,true);event(BTN_MODE,true);event(KEY_HOME,true);
    event(BTN_EAST,true);event(BTN_EAST,true);
    event(BTN_THUMBL,true);event(BTN_EAST,false);event(BTN_THUMBL,false);
    event(BTN_SOUTH,true);event(BTN_SOUTH,false);
    event(BTN_DPAD_UP,true);event(BTN_DPAD_UP,false);
    event(BTN_DPAD_DOWN,true);event(BTN_DPAD_DOWN,false);
    event(BTN_THUMBR,true);event(BTN_THUMBR,false);
    const std::vector<Event> expect={{BTN_SOUTH,true},{BTN_SOUTH,false},{BTN_EAST,true},
        {BTN_EAST,false},{BTN_DPAD_DOWN,true},{BTN_DPAD_DOWN,false}};
    assert(events==expect);
    events.clear();
    event(BTN_TL2,true);map.Reset();event(BTN_TL2,false);
    assert(events.size()==1 && events[0]==Event(BTN_TL2,true));
}
