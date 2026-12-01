// SPDX-License-Identifier: GPL-3.0-or-later
#include "banana_integer_panel.h"
#include <cassert>
#include <vector>

int main() {
  std::vector<std::uint32_t> src(640*480), dst(512*384);
  for(unsigned y=0;y<192;++y)
    for (unsigned x=0;x<256;++x)
      for(unsigned j=y*480/192;j<(y+1)*480/192;++j)
        for(unsigned i=x*640/256;i<(x+1)*640/256;++i)
          src[j*640+i]=0xff000000|(y*256+x);
  banana::integer_panel_2x(src.data(),dst.data());
  for(unsigned y=0;y<384;++y)
    for(unsigned x=0;x<512;++x)
      assert(dst[y*512+x]==(0xff000000|(y/2*256+x/2)));
  for (unsigned y=0;y<480;++y)
    for (unsigned x=0;x<640;++x)
      src[y*640+x]=y*640+x;  // a different 3D sample at every position
  banana::integer_panel_2x(src.data(),dst.data());
  for (unsigned y=0;y<192;++y)
    for (unsigned x=0;x<256;++x) {
      assert(dst[(2*y)*512+2*x]==(y*480/192)*640+x*640/256);
      assert(dst[(2*y+1)*512+2*x+1]==((y+1)*480/192-1)*640+(x+1)*640/256-1);
    }
}
