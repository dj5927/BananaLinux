/* BananaOS panel-fitting converter. Only called on SHA-verified original art. */
#include <png.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int map(int p,int screen,int d,int n,int start,int end,int full) {
    if(p<d) return start ? p*start/d : -1;
    if(p<d+n) return start+(p-d)*(end-start)/n;
    return end<full ? end+(p-d-n)*(full-end)/(screen-d-n) : -1;
}
int main(int argc,char **argv) {
    if(argc!=5) return 2;
    const int big=!strcmp(argv[3],"1024x768");
    if(!big && strcmp(argv[3],"640x480")) return 2;
    const int gba=!strcmp(argv[4],"gba"), sp=!strcmp(argv[4],"gba-sp");
    const int gbc=!strcmp(argv[4],"gbc"), gb=!strcmp(argv[4],"gb") || !strcmp(argv[4],"gbp");
    if(!gba && !sp && !gbc && !gb) return 2;
    const int w=big?1024:640,h=big?768:480;
    const int iw=gba||sp?(big?960:480):(big?800:480);
    const int ih=gba||sp?(big?640:320):(big?720:432);
    const int x=(w-iw)/2,y=(h-ih)/2;
    const int sx=gba||sp?0:gbc?54:53, ex=gba||sp?640:gbc?586:585, ey=gba?427:sp?426:480;
    png_image in={0},out={0};
    unsigned char *ip=NULL,*op=NULL;
    int rc=1,glass=0,frame=0;
    in.version=PNG_IMAGE_VERSION;
    if(!png_image_begin_read_from_file(&in,argv[1]) || in.width!=640 || in.height!=480) goto done;
    in.format=PNG_FORMAT_RGBA;
    ip=malloc(PNG_IMAGE_SIZE(in));
    if(!ip || !png_image_finish_read(&in,NULL,ip,0,NULL)) goto done;
    out.version=PNG_IMAGE_VERSION; out.width=w; out.height=h; out.format=PNG_FORMAT_RGBA;
    op=malloc(PNG_IMAGE_SIZE(out)); if(!op) goto done;
    for(int j=0;j<h;j++) for(int i=0;i<w;i++) {
        const int a=map(i,w,x,iw,sx,ex,640),b=map(j,h,y,ih,0,ey,480);
        unsigned char *pixel=op+((size_t)j*w+i)*4;
        if(a<0 || b<0) { memset(pixel,0,3);pixel[3]=255; }
        else memcpy(pixel,ip+((size_t)b*640+a)*4,4);
        const int inside=i>=x && i<x+iw && j>=y && j<y+ih;
        if(inside) {
            /* The artwork is 640x480 but its LCD pattern is not an integer-scaled
             * grid. Draw the grid in output coordinates, one cell per game pixel.
             * Keep the single-pixel seams subtle so the panel remains readable. */
            const int scale = iw / ((gba || sp) ? 240 : 160);
            const int right = (i - x) % scale == scale - 1;
            const int bottom = (j - y) % scale == scale - 1;
            memset(pixel, 0, 3);
            pixel[3] = bottom ? ((gba || sp) ? 34 : 46)
                              : right ? ((gba || sp) ? 22 : 32) : 0;
            glass=1;
        }
        else {
            frame|=pixel[3]==255 && (pixel[0]||pixel[1]||pixel[2]);
            for(int k=0;k<3;k++) pixel[k]=pixel[k]*pixel[3]/255;
            pixel[3]=255;
        }
    }
    if(glass && frame && png_image_write_to_file(&out,argv[2],0,op,0,NULL)) rc=0;
done:
    png_image_free(&in); png_image_free(&out);
    free(ip); free(op);
    if(rc) fputs("overlay conversion failed\n",stderr);
    return rc;
}