#include "touch_slots.h"
#include "pc98_pointer.h"
#include <cassert>
#include <cstdio>
using namespace banana;
int main(){
 static_assert(pc98::tracksContacts("dos") && pc98::tracksContacts("pc98"));
 static_assert(!pc98::tracksContacts("scummvm") && !pc98::tracksContacts("c64"));

 TouchSlots slots;
 pc98::Pointer pointer;
 int x=0,y=0,n=0;
 bool buttons[2]={}, primary[3]={};
 double now=100;
 auto click=[&](int b,bool on){buttons[b]=on;++n;};
 auto send=[&](int type,int code,int value=0){
  input_event e{};e.type=type;e.code=code;e.value=value;
  slots.feed(e,[&](TouchSlots::Event c){
   if(c.id<3) primary[c.id]=c.primary;
   if(c.phase==TouchSlots::Down) pointer.down(c.id,c.x,c.y,now);
   if(c.phase==TouchSlots::Move) pointer.motion(c.id,c.x,c.y,[&](int dx,int dy){x+=dx;y+=dy;});
   if(c.phase==TouchSlots::Up) pointer.up(c.id,c.x,c.y,now);
   if(c.phase==TouchSlots::Cancel) pointer.clear(click);
   pointer.sync(now,click);
  });
 };
 auto frame=[&]{send(EV_SYN,SYN_REPORT);};
 auto finger=[&](int slot,int id,int a,int b){
  send(EV_ABS,ABS_MT_SLOT,slot);send(EV_ABS,ABS_MT_TRACKING_ID,id);
  send(EV_ABS,ABS_MT_POSITION_X,a);send(EV_ABS,ABS_MT_POSITION_Y,b);
 };
 auto lift=[&](int slot){send(EV_ABS,ABS_MT_SLOT,slot);send(EV_ABS,ABS_MT_TRACKING_ID,-1);};
 finger(2,11,80,300);frame(); assert(primary[2] && !n);
 finger(0,12,500,320);frame(); assert(!primary[0] && buttons[0] && !x && !y);
 send(EV_ABS,ABS_MT_POSITION_X,120);send(EV_ABS,ABS_X,500);frame(); assert(!x && !y);
 send(EV_ABS,ABS_MT_SLOT,2);send(EV_ABS,ABS_MT_POSITION_X,82);frame();assert(x==2 && !y);
 now+=100; lift(0);frame(); assert(!buttons[0] && n==2);
 finger(1,13,510,403);frame();assert(buttons[1] && x==2);
 send(EV_ABS,ABS_MT_SLOT,2);send(EV_ABS,ABS_MT_POSITION_X,83);frame();assert(x==3 && buttons[1]);
 lift(2);frame();assert(buttons[1]);
 finger(2,14,125,315);frame();assert(!primary[2] && buttons[1]);
 send(EV_SYN,SYN_DROPPED);frame();assert(!buttons[0]&&!buttons[1]);
 finger(0,15,88,325);frame();lift(0);frame();assert(buttons[0]);
 now+=61;pointer.sync(now,click);assert(!buttons[0]);
 finger(1,16,490,410);frame();lift(1);frame();assert(buttons[1]);
 now+=46;pointer.sync(now,click);assert(!buttons[1]);
 puts("PASS PC98 evdev per-finger mouse movement, two buttons, fine delta, tap and cancellation");
}
