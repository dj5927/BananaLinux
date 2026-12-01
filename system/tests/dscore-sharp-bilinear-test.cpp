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
}
