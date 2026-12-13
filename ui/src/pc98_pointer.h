#pragma once
#include "pc98_touch.h"
namespace banana::pc98 {
class Pointer {
public:
    bool pressed(int i) const { return buttons[i].id>=0; }
    bool down(int id,float x,float y,double now) {
        if(inPad(x,y)) {
            if(pad<0) { pad=id; px=x; py=y; rx=ry=0; moved=false; clicked=pressed(0)||pressed(1); }
            return true;
        }
        const int k=hit(x,y);
        if(k<0 || (keys[k].key!=Left && keys[k].key!=Right)) return false;
        auto& b=buttons[keys[k].key==Left?0:1];
        if(b.id<0) { b.id=id; b.since=now; b.until=0; if(pad>=0) clicked=true; }
        return true;
    }
    template<class Move>
    void motion(int id,float x,float y,Move move) {
        if(id!=pad) return;
        x=std::clamp(x,float(padX),float(padX+padWidth));
        y=std::clamp(y,float(padY),float(padY+padHeight));
        const float dx=x-px,dy=y-py;
        if(!moved && std::hypot(dx,dy)<1.4f) return;
        moved=true; px=x; py=y;
        // Keep fractional motion. A small move is never rounded away on every frame.
        rx+=dx*1.1f; ry+=dy*1.1f;
        const int ix=int(rx),iy=int(ry);
        if(ix||iy) { move(ix,iy); rx-=ix; ry-=iy; }
    }
    bool up(int id,float x,float y,double now) {
        if(id==pad) {
            pad=-1;
            if(!moved && !clicked && inPad(x,y) && !pressed(0)) buttons[0].until=now+60;
            return true;
        }
        for(auto& b:buttons) if(b.id==id) {b.id=-1; b.until=b.since+45; return true;}
        return false;
    }
    template<class Button>
    void sync(double now,Button out) {
        for(int i=0;i<2;++i) {
            auto& b=buttons[i]; const bool active=b.id>=0 || b.until>now;
            if(active!=b.emitted) {out(i,active); b.emitted=active;}
        }
    }
    template<class Button>
    void clear(Button out) {
        pad=-1;
        for(int i=0;i<2;++i) {if(buttons[i].emitted) out(i,false); buttons[i]={};}
    }
private:
    struct Button { int id=-1; bool emitted=false; double since=0,until=0; };
    Button buttons[2];
    int pad=-1;
    float px=0,py=0,rx=0,ry=0;
    bool clicked=false,moved=false;
};
}
