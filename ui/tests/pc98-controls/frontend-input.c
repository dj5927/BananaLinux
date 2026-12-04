#define _GNU_SOURCE
#include <assert.h>
#include "input.c"
void bf_log(const char* fmt,...){(void)fmt;}
uint32_t bf_stick_dpad(int x,int y){return 0;}
uint32_t bf_swap_pad(uint32_t v,bool ab,bool xy){return v;}
static void send(int fd,int type,int code,int value){
 struct input_event e={.type=type,.code=code,.value=value};
 assert(write(fd,&e,sizeof e)==sizeof e);
}
int main(void){
 int k[2],m[2];
 assert(pipe2(k,O_NONBLOCK)==0 && pipe2(m,O_NONBLOCK)==0);
 unsigned long kb[KEY_MAX/(8*sizeof(long))+1]={0},mb[KEY_MAX/(8*sizeof(long))+1]={0},a[2]={0};
 kb[KEY_A/(8*sizeof(long))] |= 1ul<<(KEY_A%(8*sizeof(long)));
 mb[BTN_LEFT/(8*sizeof(long))] |= 1ul<<(BTN_LEFT%(8*sizeof(long)));
 assert(setenv("BANANA_SYSTEM","pc98",1)==0);
 add_dev(k[0],BF_ONSCREEN_KEYBOARD,kb,a);
 add_dev(m[0],"Banana touch mouse",mb,a);
 assert(ndevs==2 && devs[0].onscreen && devs[1].guest_mouse);
 send(k[1],EV_KEY,KEY_F1,1); send(m[1],EV_REL,REL_X,767); send(m[1],EV_REL,REL_Y,-479);
 send(m[1],EV_KEY,BTN_LEFT,1); send(m[1],EV_KEY,BTN_RIGHT,1);
 bf_input_read(k[0]); bf_input_read(m[0]); bf_input_poll();
 assert(bf_input_state(0,RETRO_DEVICE_KEYBOARD,0,RETROK_F1));
 assert(bf_input_state(0,RETRO_DEVICE_MOUSE,0,RETRO_DEVICE_ID_MOUSE_X)==767);
 assert(bf_input_state(0,RETRO_DEVICE_MOUSE,0,RETRO_DEVICE_ID_MOUSE_Y)==-479);
 assert(bf_input_state(0,RETRO_DEVICE_MOUSE,0,RETRO_DEVICE_ID_MOUSE_LEFT));
 assert(bf_input_state(0,RETRO_DEVICE_MOUSE,0,RETRO_DEVICE_ID_MOUSE_RIGHT));
 send(k[1],EV_KEY,KEY_F1,0); send(m[1],EV_KEY,BTN_LEFT,0); send(m[1],EV_KEY,BTN_RIGHT,0);
 bf_input_read(k[0]); bf_input_read(m[0]); bf_input_poll();
 assert(!bf_input_state(0,RETRO_DEVICE_KEYBOARD,0,RETROK_F1));
 for(int i=0;i<4;++i) assert(!bf_input_state(0,RETRO_DEVICE_MOUSE,0,i));
 puts("PC98_KEY_AND_RELATIVE_MOUSE_CORE_CALLBACK_PASS");
}
