#pragma once
#include <array>
#include <linux/input.h>

namespace banana {
// Linux MT protocol B: keep coordinates and tracking identity per slot. ABS_X/Y
// and BTN_TOUCH are pointer-emulation state for the whole device, not a contact.
class TouchSlots {
public:
    static constexpr int capacity=32;
    enum Phase { Down, Move, Up, Cancel };
    struct Event { Phase phase; int id,x,y; bool primary; };
    void select(int n) { slot=n>=0 && n<capacity?n:-1; }
    template<class Emit>
    void feed(const input_event& e, Emit emit) {
        if(e.type==EV_SYN && e.code==SYN_DROPPED) { dropped=true; return; }
        if(dropped) {
            if(e.type==EV_SYN && e.code==SYN_REPORT) {
                for(int i=0;i<capacity;++i) {
                    auto& c=contacts[i];
                    if(c.reported>=0) emit(Event{Cancel,i,c.lastX,c.lastY,i==primary && c.reported==first});
                    c.reported=c.tracking=-1; c.moved=false;
                }
                primary=-1; dropped=false;
            }
            return;
        }
        if(e.type==EV_ABS) {
            if(e.code==ABS_MT_SLOT) select(e.value);
            if(slot<0) return;
            auto& c=contacts[slot];
            if(e.code==ABS_MT_TRACKING_ID) {
                c.tracking=e.value;
                // Lock the legacy primary to the first finger until all leave.
                if(e.value>=0 && primary<0) {primary=slot; first=e.value;}
            } else if(e.code==ABS_MT_POSITION_X) { c.x=e.value; c.moved=true; }
            else if(e.code==ABS_MT_POSITION_Y) { c.y=e.value; c.moved=true; }
            return;
        }
        if(e.type!=EV_SYN || e.code!=SYN_REPORT) return;
        bool any=false;
        for(int i=0;i<capacity;++i) {
            auto& c=contacts[i];
            if(c.reported>=0 && c.reported!=c.tracking)
                emit(Event{c.tracking<0?Up:Cancel,i,c.lastX,c.lastY,i==primary && c.reported==first});
            if(c.tracking>=0) {
                any=true;
                if(c.reported!=c.tracking) emit(Event{Down,i,c.x,c.y,i==primary && c.tracking==first});
                else if(c.moved) emit(Event{Move,i,c.x,c.y,i==primary && c.tracking==first});
                c.lastX=c.x; c.lastY=c.y;
            }
            c.reported=c.tracking; c.moved=false;
        }
        if(!any) primary=-1;
    }
    void seed(int i,int x,int y) { if(i>=0 && i<capacity) {contacts[i].x=x; contacts[i].y=y;} }
private:
    struct Contact { int tracking=-1, reported=-1,x=0,y=0,lastX=0,lastY=0; bool moved=false; };
    std::array<Contact,capacity> contacts{};
    int slot=0,primary=-1,first=-1;
    bool dropped=false;
};
}
