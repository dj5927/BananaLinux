#include "hw.h"
#include "port.h"
volatile u32 g_vblanks;
void irq_handler(void){u32 pending=IF;IF=pending;if(pending&1)++g_vblanks;}
static void vertex(int x,int y,int z){GX(GX_VTX16)=(u32)(u16)x|((u32)(u16)y<<16);GX(GX_VTX16)=(u16)z;}
static char text[128];static int at;
static void put(const char* s){while(*s)text[at++]=*s++;}
static void number(u32 v){char b[12];int n=0;do{b[n++]=(char)('0'+v%10);v/=10;}while(v);while(n)text[at++]=b[--n];}
static void report(u32 frame,u32 keys){
 u32 now=port_cmd(CMD_NOW,0,0,0);at=0;put("{\"frame\":");number(frame);put(",\"keys\":");number(keys);put(",\"wall_ms\":");number(now);put("}");
 port_seek(0);for(int i=0;i<at;i+=4){u32 word=0;for(int j=0;j<4&&i+j<at;++j)word|=(u32)(u8)text[i+j]<<(j*8);port_put(word);}port_cmd(CMD_LOG,(u32)at,0,0);
}
void main(void){
 POWCNT1=0x820F;DISPCNT_A=(1u<<16)|(1u<<8)|(1u<<3);DISPCNT_B=0;VRAMCNT(BANK_D)=0x80;
 DISP3DCNT=0;CLEAR_DEPTH=0x7FFF;GX(GX_VIEWPORT)=0xBFFF0000;
 GX(MTX_MODE)=0;GX(MTX_IDENTITY)=0;GX(MTX_MODE)=2;GX(MTX_IDENTITY)=0;
 for(int n=0;n<8;++n)for(int i=0;i<2048;++i)((volatile s16*)(0x02300000+n*0x1000))[i]=(s16)(((i&63)-32)*700);
 IPCSYNC=1u<<8;
 for(u32 frame=0;;++frame){
  wait_vblank();u32 keys=keys_down();CLEAR_COLOR=(31u<<16)|((keys&KEY_A)?RGB5(31,0,0):RGB5(0,0,8));
  GX(GX_POLY_ATTR)=0xC0u|(31u<<16);GX(GX_TEX_PARAM)=0;GX(GX_COLOR)=RGB5(5+(frame&15),20,10);GX(GX_BEGIN)=QUADS;
  for(int y=0;y<8;++y)for(int x=0;x<12;++x){int a=-3600+x*600,b=-3200+y*800;vertex(a,b,0);vertex(a+500,b,0);vertex(a+500,b+700,0);vertex(a,b+700,0);}
  GX(GX_END)=0;GX(GX_SWAP)=0;
  DISPCAPCNT=0x80000000u|(3u<<20)|(3u<<16)|(1u<<24);
  if(port_present())report(frame,keys);
 }
}
