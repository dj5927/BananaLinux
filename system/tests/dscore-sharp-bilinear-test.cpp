// SPDX-License-Identifier: GPL-3.0-or-later
#include "core/gpu/banana_shader_scale.h"
#include "core/gpu/rgds_filter2d.hpp"
#include <cassert>
#include <cmath>
#include <vector>
namespace bs=banana;
int main() {
  const int sw=256,sh=192;
  std::vector<std::uint32_t> src(sw*sh);
  for(int y=0;y<sh;y++) for(int x=0;x<sw;x++) src[y*sw+x]=((x^y)&1) ? 0xffffffff : 0xff000000;
  auto mix=[](double a,double b,double w){ return a+(b-a)*w; };
  bs::ShaderScaler plan;
  for(auto mode:{bs::ScaleShader::SharpBilinear,bs::ScaleShader::Bilinear,bs::ScaleShader::Nearest})
    for(int dw:{640,1024}) {
      int dh=dw*3/4, pitch=dw+16;
      std::vector<std::uint32_t> dst(dh*pitch,0xdeadbeef);
      plan.draw(src.data(),sw,sh,dst.data(),dw,dh,pitch,mode);
      for(int y=0;y<dh;y++) for(int x=0;x<pitch;x++) {
        if(x>=dw) {assert(dst[y*pitch+x]==0xdeadbeef); continue;}
        int got=int(dst[y*pitch+x]&255);
        if(mode==bs::ScaleShader::Nearest || (mode==bs::ScaleShader::SharpBilinear && dw==1024)) {
          assert(got==int(src[((2*y+1)*sh/(2*dh))*sw+((2*x+1)*sw/(2*dw))]&255)); continue;
        }
        int k=mode==bs::ScaleShader::SharpBilinear ? dw/sw : 1;
        const double u=(x+0.5)*sw*k/dw-0.5, v=(y+0.5)*sh*k/dh-0.5;
        const int i=int(std::floor(u)),j=int(std::floor(v));
        auto s=[&](int x,int y){return double(src[std::clamp(y,0,sh*k-1)/k*sw+std::clamp(x,0,sw*k-1)/k]&255);};
        const double a=mix(s(i,j),s(i+1,j),u-i), b=mix(s(i,j+1),s(i+1,j+1),u-i);
        assert(std::abs(got-mix(a,b,v-j))<3);
      }
    }
  assert(!rgds::is_hd_filter(int(rgds::Filter2D::SharpBilinear)));
  constexpr int dw=640,dh=480;
  std::vector<std::uint32_t> a(dw*dh),b(dw*dh);
  plan.draw(src.data(),sw,sh,a.data(),dw,dh,dw,bs::ScaleShader::SharpBilinear);
  const auto& composed=rgds::Filter2DPlan::get(rgds::Filter2D::SharpBilinear);
  for(int y=0;y<sh;y++) {
    auto row=[&](int n){return src.data()+std::clamp(n,0,sh-1)*sw;};
    composed.rows(row(y-1),row(y),row(y+1),y,y*dh/sh,(y+1)*dh/sh,b.data()+y*dh/sh*dw,dw);
  }
  assert(a==b);

  // The composed raster repeats a one-pixel glyph. Sharp/Bilinear must
  // give the same glyph coverage as filtering the native frame, including
  // horizontal/vertical seams and the alternating 2- and 3-sample cells.
  src.assign(sw*sh,0xff002000);
  for (int y=42;y<=47;++y)
    for (int x=25;x<=30;++x)
      if (x==25 || x==30 || y==44) src[y*sw+x]=0xfff0f0f0;
  std::vector<std::uint32_t> composed_raster(dw*dh);
  for (int y=0;y<dh;++y)
    for (int x=0;x<dw;++x)
      composed_raster[y*dw+x]=src[((2*y+1)*sh/(2*dh))*sw+(2*x+1)*sw/(2*dw)];
  for (auto mode:{bs::ScaleShader::SharpBilinear,bs::ScaleShader::Bilinear,bs::ScaleShader::Nearest})
    for (int panel_w:{640,1024}) {
      const int panel_h=panel_w*3/4;
      a.resize(panel_w*panel_h); b.resize(a.size());
      plan.draw(src.data(),sw,sh,a.data(),panel_w,panel_h,panel_w,mode);
      plan.draw(composed_raster.data(),dw,dh,b.data(),panel_w,panel_h,panel_w,mode,sw,sh);
      assert(a==b); // also detects stale plan when switching display/source grid
    }
  // Inject varying 3D subpixels behind the glyph. No colour key is used:
  // both sides of a one-pixel stroke are filtered at the physical panel,
  // but a sample in the interior of a cell retains its high-res detail.
  for(int y=0;y<dh;++y)
    for(int x=0;x<dw;++x)
      if(composed_raster[y*dw+x]==0xff002000)
        composed_raster[y*dw+x]=0xff002000u | unsigned(x%11);
  b.resize(dw*dh);
  plan.draw(composed_raster.data(),dw,dh,b.data(),dw,dh,dw,bs::ScaleShader::SharpBilinear,sw,sh);
  // Native text column 25 occupies panel columns 62..64, bounded by 61 and 65.
  const int y=113; // master stroke row is solid here, no vertical interpolation
  const auto* from=composed_raster.data()+y*dw;
  const auto* to=b.data()+y*dw;
  assert(from[62]==0xfff0f0f0 && to[63]==from[63]);
  // At x=62 the sample lies exactly on the native boundary; its two
  // sides contribute equally. At the next boundary the blend is asymmetric.
  assert(to[62]==bs::scale_mix(from[61],from[62],128));
  assert(to[64]==bs::scale_mix(from[64],from[65],26));
  assert(to[65]==bs::scale_mix(from[64],from[65],230));
  assert(to[66]==from[66]);
}
