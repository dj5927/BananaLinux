#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include "kms.c"

static unsigned tests, commits, native_commits;
static int reject_probe, reject_real;
static unsigned seen_top, seen_bottom, seen_top_crop, seen_bottom_crop;
static uint32_t last_top_fb,last_bottom_fb;
bf_core g_core;
int shader_fast;
uint32_t shader_src_fourcc;
void bf_log(const char* f, ...) { (void)f; }
double bf_now_ms(void) { static double t; return ++t; }
int shader_draw(uint32_t a,int b,int c,int d,uint64_t e,uint32_t f,int g,int h,int i,uint64_t j,int k)
{ (void)a;(void)b;(void)c;(void)d;(void)e;(void)f;(void)g;(void)h;(void)i;(void)j;(void)k; return -1; }
int shader_fence(void) { return -1; }
void shader_flush(void) {}

drmModeAtomicReqPtr drmModeAtomicAlloc(void) {
    seen_top=seen_bottom=seen_top_crop=seen_bottom_crop=0; last_top_fb=last_bottom_fb=0;
    return (drmModeAtomicReqPtr)calloc(1,1);
}
void drmModeAtomicFree(drmModeAtomicReqPtr r) { free(r); }
int drmModeAtomicAddProperty(drmModeAtomicReqPtr r,uint32_t obj,uint32_t prop,uint64_t value) {
    (void)r;
    if (obj==K.plane && prop==K.p_fb) { seen_top++;last_top_fb=value; }
    if (obj==D.plane && prop==D.fb) { seen_bottom++;last_bottom_fb=value; }
    if (obj==K.plane && prop==K.p_sh && value==((uint64_t)160<<16)) seen_top_crop++;
    if (obj==D.plane && prop==D.sy && value==((uint64_t)160<<16)) seen_bottom_crop++;
    return 0;
}
int drmModeAtomicCommit(int fd,const drmModeAtomicReqPtr r,uint32_t flags,void* data) {
    (void)fd;(void)r;(void)data;
    if (flags & DRM_MODE_ATOMIC_TEST_ONLY) {
        tests++;
        if (seen_top_crop && seen_bottom_crop && reject_probe) return -EINVAL;
    } else {
        commits++;
        if (seen_top_crop && seen_bottom_crop) {
            assert(seen_top==1 && seen_bottom==1 && last_top_fb==last_bottom_fb);
            if(reject_real) return -EINVAL;
            native_commits++;
        }
    }
    return 0;
}
static uint16_t pixels[224*320], top[3][640*480], lower[3][640*480], raw[3][224*320];
static void init(void) {
    memset(&K,0,sizeof K); memset(&D,0,sizeof D);
    K.fd=4; K.shown=K.pending=K.out_shown=K.out_pending=-1; K.drawing=0;
    K.mode.hdisplay=640;K.mode.vdisplay=480;
    K.src_w=224;K.src_h=320;K.cpu_pitch=448;K.cpu_src=(uint8_t*)pixels;
    K.plane=10;K.crtc=20; K.p_fb=1;K.p_sh=2;
    D.w=640;D.h=480;D.plane=11;D.crtc=21;D.fb=1;D.sy=2;D.on=true;
    D.native_enabled=true;D.raw_shown=D.raw_pending=-1;
    for(int i=0;i<3;i++) {
        K.b[i]=(buf_t){.fb=100+i,.w=640,.h=480,.pitch=1280,.fmt=DRM_FORMAT_RGB565,.map=top[i]};
        D.scan[i]=(buf_t){.fb=200+i,.w=640,.h=480,.pitch=1280,.fmt=DRM_FORMAT_RGB565,.map=lower[i]};
        D.raw[i]=(buf_t){.fb=300+i,.w=224,.h=320,.pitch=448,.fmt=DRM_FORMAT_RGB565,.map=raw[i]};
    }
    for(unsigned i=0;i<224*320;i++) pixels[i]=(uint16_t)(i*17);
    tests=commits=native_commits=0;reject_probe=reject_real=0;
}
static void pair(int topfirst) {
    const int old=K.shown, oldraw=D.raw_shown;
    on_flip(0,1,1,1000,topfirst?K.crtc:D.crtc,NULL);
    assert(K.pending>=0&&K.shown==old&&D.raw_shown==oldraw);
    on_flip(0,1,1,1000,topfirst?K.crtc:D.crtc,NULL); /* duplicate ignored */
    assert(K.pending>=0);
    on_flip(0,1,1,4500,topfirst?D.crtc:K.crtc,NULL);
    assert(K.pending==-1 && D.events==0);
}
int main(void) {
    init(); assert(bf_video_commit(false));assert(tests==1&&native_commits==1&&D.raw_pending==0);
    assert(!memcmp(raw[0],pixels,sizeof pixels));
    pair(1);assert(D.native_active && D.raw_shown==0);
    K.drawing=1;pixels[0]^=1;assert(bf_video_commit(false));
    assert(D.raw_pending==1 && raw[0][0]!=pixels[0]);pair(0);assert(D.raw_shown==1);
    assert(bf_video_commit(true));pair(1);assert(D.raw_shown==1);
    bf_video_canvas_done();assert(last_top_fb==301);
    int w,h;uint32_t* image=bf_video_grab(&w,&h);assert(image&&w==640&&h==480);free(image);
    /* failed test-only falls back immediately, both outputs */
    init();reject_probe=1;assert(bf_video_commit(false));assert(D.native_failed && D.on && tests==2&&native_commits==0);
    pair(1);assert(!D.native_active);
    assert(top[0][17]==pixels[arcade_picture_sample(17,640,224)]);
    /* previously active native path, subsequent rejected real commit, safe CPU fallback */
    init();assert(bf_video_commit(false));pair(0);assert(D.raw_shown==0);
    K.drawing=1;reject_real=1;assert(bf_video_commit(false));
    assert(D.on&&D.native_failed&&D.raw_shown==0);pair(1);assert(!D.native_active&&D.raw_shown==-1);
    /* explicit default CPU path */
    init();D.native_enabled=false;assert(bf_video_commit(false));pair(0);
    assert(!D.native_active&&native_commits==0&&tests==1);
    puts("KMS mock: native probe/commit, disjoint crop, both flip orders, duplicate, menu/grab, probe and real fallback, CPU default pass");
}
