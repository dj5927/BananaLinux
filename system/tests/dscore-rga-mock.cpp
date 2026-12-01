// SPDX-License-Identifier: GPL-3.0-or-later
// Host-only smoke test of DSCore's V4L2 presenter; no RGA/DRM hardware.
#include "frontend/sdl/banana_menu.h"
#include "frontend/sdl/scanout.h"
#include "frontend/sdl/video/presenter.h"
#include <cassert>
#include <cstdarg>
#include <fcntl.h>
#include <linux/videodev2.h>
#include <poll.h>
#include <sys/mman.h>
using namespace ds;
using namespace ds::sdl;

namespace {
int device=-1, src=-1, dst=-1, width=0, height=0, capture_jobs=0;
bool inject_error=false, expect_shader_copy=false;
v4l2_rect rect{},crop{};
unsigned input_stride=0,input_height=0,source_formats=0;
int backing(size_t len) {
  int fd=memfd_create("rga-test",MFD_CLOEXEC);
  assert(fd>=0 && ftruncate(fd,len)==0);
  return fd;
}
struct Sink final: ScanoutOut {
  int w,h,fd,presented=0,cancelled=0;
  bool gpu=false,in_frame=false;
  u32* data;
  Sink(int w,int h):w(w),h(h),fd(backing(bytes())),data(map(fd)) {}
  ~Sink() override { munmap(data,bytes()); ::close(fd); }
  size_t bytes() const { return size_t(w)*h*4; }
  u32* map(int f) const {
    auto* p=mmap(nullptr,bytes(),PROT_READ|PROT_WRITE,MAP_SHARED,f,0);
    assert(p!=MAP_FAILED);
    return static_cast<u32*>(p);
  }
  bool reopen(SDL_Window*,int,int) override { return false; }
  void close() override {}
  int width() const override { return w; }
  int height() const override { return h; }
  int bufs() const override { return 1; }
  int current() const override { return in_frame ? 0 : -1; }
  u32* begin_frame() override { assert(gpu&&!in_frame); in_frame=true; return data; }
  void cancel_frame() override { assert(in_frame); in_frame=false; ++cancelled; }
  void end_frame() override { assert(in_frame); in_frame=false; ++presented; }
  void set_gpu_writes(bool x) override { gpu=x; }
  bool dmabuf_plane(int n,DmabufPlane& out) const override {
    if(n!=0)return false;
    out={fd,0,u32(w*4),u32(w),u32(h),0x34325258};
    return true;
  }
};
}

namespace ds::sdl::dmaheap {
int alloc(size_t n,const std::function<bool(int)>& usable,const char*) {
  int fd=backing(n); assert(usable(fd)); return fd;
}
void sync_begin_rw(int) {}
void sync_end_rw(int) {}
void sync_begin_write(int) {}
void sync_end_write(int) {}
}

extern "C" int __wrap_open(const char* p,int,...){
  if(std::strcmp(p,"/dev/video0")!=0){errno=ENOENT; return -1;}
  device=backing(4096);
  return device;
}
extern "C" int __wrap_ioctl(int fd,unsigned long op,...){
  assert(fd==device);
  va_list ap;va_start(ap,op);void* p=va_arg(ap,void*);va_end(ap);
  switch(op){
    case VIDIOC_QUERYCAP: {
      auto& c=*static_cast<v4l2_capability*>(p);
      std::strcpy(reinterpret_cast<char*>(c.driver),"rockchip-rga");
      c.device_caps=V4L2_CAP_VIDEO_M2M_MPLANE|V4L2_CAP_STREAMING;
      break;
    }
    case VIDIOC_S_FMT:{
      auto& f=*static_cast<v4l2_format*>(p);
      auto& mp=f.fmt.pix_mp;
      assert(mp.pixelformat==V4L2_PIX_FMT_XBGR32);
      mp.plane_fmt[0].bytesperline=mp.width*4;
      mp.plane_fmt[0].sizeimage=mp.width*mp.height*4;
      if(f.type==V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE){width=mp.width;height=mp.height;}
      else {
        input_stride=mp.width;input_height=mp.height;++source_formats;
        assert((input_stride==256&&input_height==192)||(input_stride==640&&input_height==480)||(input_stride==1024&&input_height==768));
      }
      break;
    }
    case VIDIOC_S_SELECTION:{
      const auto& s=*static_cast<v4l2_selection*>(p);
      if(s.target==V4L2_SEL_TGT_COMPOSE)rect=s.r;
      else {
        crop=s.r;
        assert(crop.left==0&&crop.top==0&&crop.width<=input_stride&&crop.height<=input_height);
      }
      break;
    }
    case VIDIOC_QBUF:{
      const auto& b=*static_cast<v4l2_buffer*>(p);
      assert(b.memory==V4L2_MEMORY_DMABUF);
      if(b.type==V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE)dst=b.m.planes[0].m.fd;
      else src=b.m.planes[0].m.fd;
      break;
    }
    case VIDIOC_DQBUF:{
      auto& b=*static_cast<v4l2_buffer*>(p);
      if(inject_error&&b.type==V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE)b.flags=V4L2_BUF_FLAG_ERROR;
      break;
    }
    case VIDIOC_REQBUFS:case VIDIOC_STREAMON:case VIDIOC_STREAMOFF:break;
    default: assert(false);
  }
  return 0;
}
extern "C" int __wrap_poll(pollfd* f,nfds_t n,int timeout){
  assert(n==1&&f[0].fd==device&&f[0].events==POLLIN&&timeout>0);
  assert(src>=0&&dst>=0);
  size_t pixels=size_t(width)*height;
  u32 input=0;
  assert(crop.width>0&&crop.height>0);
  // Sample the last pixel of the crop; padding, width or copy mistakes will
  // read the wrong marker rather than accidentally matching the first pixel.
  assert(pread(src,&input,4,4*(off_t(crop.height-1)*input_stride+crop.width-1))==4);
  auto* out=static_cast<u32*>(mmap(nullptr,pixels*4,PROT_READ|PROT_WRITE,MAP_SHARED,dst,0));
  assert(out!=MAP_FAILED);
  for(int y=rect.top;y<rect.top+int(rect.height);++y)
    std::fill_n(out+size_t(y)*width+rect.left,rect.width,input);
  if (expect_shader_copy) {
    assert(crop.width==rect.width && crop.height==rect.height);
    for (int y=0;y<int(rect.height);++y)
      assert(pread(src,out+size_t(y+rect.top)*width+rect.left,rect.width*4,off_t(y)*input_stride*4)==ssize_t(rect.width*4));
  }
  munmap(out,pixels*4);
  ++capture_jobs;
  f[0].revents=POLLIN;
  return 1;
}

int main(){
  setenv("BANANA_DSCORE_MENU","1",1);
  setenv("SDL_VIDEODRIVER","dummy",1);
  assert(SDL_Init(SDL_INIT_VIDEO)==0);
  banana::overlay.init("RGA smoke",{});
  constexpr u32 blue=0xff3366bb, green=0xff22aa66;
  std::vector<u32> a(256*192,blue),b(256*192,green);
  const u32* fb[]={a.data(),b.data()};
  constexpr u32 gold=0xffdb9801;
  std::vector<u32> detail(640*480,0xff112233);
  detail.back()=gold;
  int n=0;
  for(auto dim:{std::pair{640,480},std::pair{1024,768}}){
    for(int panel=0;panel<2;++panel){
      Sink sink(dim.first,dim.second);
      std::string why;
      auto p=open_rga_presenter(sink,&why);
      assert(p && p->kind()==FramePresenter::Kind::Rga);
      FramePresenter::Params params;
      params.banana_panel=panel;
      params.lw=sink.w;params.lh=sink.h;
      FramePresenter::View v{panel,{8,8,sink.w-16,sink.h-16},true,false};
      auto draw=[&]{return p->present(fb,&v,1,params);};
      assert(draw() && sink.data[0]==0);
      assert(sink.data[8*sink.w+8]==(panel==0?blue:green));
      banana::overlay.toggle(0); // pause UI overwrites letterbox
      assert(draw() && (sink.data[0]&0xffffff)!=0);
      banana::overlay.toggle(0);
      assert(draw() && sink.data[0]==0); // no stale menu/OSD in the margin
      const unsigned fmt=source_formats;
      fb[panel]=detail.data();
      params.source_w[panel]=640;params.source_h[panel]=480;
      assert(draw() && input_stride==640 && source_formats==fmt+1 && crop.width==640);
      assert(sink.data[8*sink.w+8]==gold);
      fb[panel]=panel?a.data():b.data();
      params.source_w[panel]=256;params.source_h[panel]=192;
      assert(draw() && input_stride==640 && source_formats==fmt+1 && crop.width==256);
      assert(sink.data[8*sink.w+8]==(panel?blue:green));
      params.look={1,true};
      assert(draw());
      assert(sink.data[8*sink.w+8]==0xff667386u); // bezel, then LCD interior row
      assert(sink.data[10*sink.w+12]!=sink.data[9*sink.w+12]);
      std::vector<u32> pattern(256*192), expected(size_t(sink.w)*sink.h);
      for (int y=0;y<192;++y) for (int x=0;x<256;++x)
        pattern[y*256+x]=((x^y)&1)?0xffffffff:0xff000000;
      fb[panel]=pattern.data();
      v.rect={0,0,sink.w,sink.h};
      params.look={0,false,banana::ScaleShader::SharpBilinear};
      expect_shader_copy=true;
      assert(draw());
      expect_shader_copy=false;
      banana::ShaderScaler result;
      result.draw(pattern.data(),256,192,expected.data(),sink.w,sink.h,sink.w,params.look.shader);
      assert(std::equal(expected.begin(),expected.end(),sink.data));
      // Feed this same shape as an opaque composited 640x480 frame with
      // altered subpixel detail at cell boundaries; RGA must still copy
      // filtered pixels even when the incoming raster already fits.
      for(int y=0;y<480;++y)
        for(int x=0;x<640;++x)
          detail[y*640+x]=pattern[((2*y+1)*192/960)*256+(2*x+1)*256/1280];
      detail[2*640+1]=0xffaabbcc;
      fb[panel]=detail.data();
      params.source_w[panel]=640;params.source_h[panel]=480;
      expect_shader_copy=true;
      assert(draw());
      expect_shader_copy=false;
      result.draw(detail.data(),640,480,expected.data(),sink.w,sink.h,sink.w,params.look.shader,256,192);
      assert(std::equal(expected.begin(),expected.end(),sink.data));
      detail.back()=gold;
      params.source_w[panel]=256;params.source_h[panel]=192;
      fb[panel]=panel?b.data():a.data();
      params.look={};
      inject_error=true;
      assert(!draw() && sink.cancelled==1 && sink.presented==8);
      inject_error=false;
      p.reset();
      assert(!sink.gpu);
      ++n;
    }
  }
  assert(n==4 && capture_jobs==36);
  banana::overlay.shutdown();
  SDL_Quit();
  std::puts("PASS: two resolutions, both panels, high-resolution and native crops, bezel/LCD, overlay cleanup, failed frame dropped");
}
