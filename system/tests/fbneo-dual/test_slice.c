#include <stdlib.h>
#include <stdio.h>
#include <assert.h>
#include <string.h>
#include "arcade_picture.h"

static void run(unsigned sw,unsigned sh,unsigned dw,unsigned top,unsigned bottom,unsigned bpp) {
    const unsigned total=top+bottom;
    const size_t sp=(size_t)sw*bpp+32, dp=(size_t)dw*bpp+64;
    uint8_t *src=malloc(sp*sh), *a=malloc(dp*top), *b=malloc(dp*bottom), *r=malloc(dp*total);
    assert(src && a && b && r);
    for (size_t i=0;i<sp*sh;i++) src[i]=(uint8_t)(i*37+i/31);
    memset(a,0xCA,dp*top); memset(b,0xCA,dp*bottom); memset(r,0xCA,dp*total);
    arcade_picture_slice(a,dp,dw,top,0,total,src,sp,sw,sh,bpp);
    arcade_picture_slice(b,dp,dw,bottom,top,total,src,sp,sw,sh,bpp);
    for(unsigned y=0;y<total;y++) for(unsigned x=0;x<dw;x++)
        memcpy(r+(size_t)y*dp+x*bpp,src+(size_t)arcade_picture_sample(y,total,sh)*sp+(size_t)arcade_picture_sample(x,dw,sw)*bpp,bpp);
    assert(!memcmp(a,r,dp*top)); assert(!memcmp(b,r+dp*top,dp*bottom));
    free(src);free(a);free(b);free(r);
}
int main(void) {
    const unsigned panels[][2]={{640,480},{1024,768},{128,90},{1,1}};
    for(unsigned i=0;i<4;i++) for(unsigned b=2;b<=4;b+=2) {
        run(224,320,panels[i][0],panels[i][1],panels[i][1],b);
        run(240,321,panels[i][0],panels[i][1],panels[i][1]+1,b);
        run(panels[i][0],32,panels[i][0],panels[i][1],panels[i][1],b);
        run(499,273,panels[i][0],panels[i][1],panels[i][1],b);
    }
    assert(arcade_picture_split(320,480,480)==160);
    assert(arcade_picture_split(320,768,768)==160);
    assert(arcade_picture_split(321,480,480)==0);
    assert(arcade_picture_split(300,200,100)==200);
    assert(arcade_picture_split(300,0,100)==0);
    assert(arcade_picture_split(300,100,0)==0);
    puts("32 exact pixel/stride/slice cases + 6 crop cases pass");
}
