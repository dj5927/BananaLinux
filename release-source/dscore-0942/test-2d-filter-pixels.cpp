#include "panel_2d.hpp"
#include <algorithm>
#include <cassert>
#include <cstdio>
#include <numeric>
#include <functional>
#include <vector>
int main() {
  using rgds::Filter2D;
  std::vector<uint32_t> src(256*192), nearest(640*480), output(nearest), enhanced(nearest);
  std::vector<uint32_t> rules(src);
  for (unsigned y=0;y<192;++y) for (unsigned x=0;x<256;++x)
    src[y*256+x] = (x/3+y/5)%2 ? 0xfff01759u : 0xff0641f9u;
  for (unsigned y=0;y<480;++y) for (unsigned x=0;x<640;++x)
    nearest[y*640+x] = src[((2*y+1)/5)*256+(2*x+1)/5];
  auto delta=[&](const auto& a,const auto& b) {
    return std::inner_product(a.begin(),a.end(),b.begin(),size_t{},std::plus<>(),std::not_equal_to<>());
  };
  for (auto mode : {Filter2D::Sharp,Filter2D::Smooth,Filter2D::Crisp}) {
    rgds::filter_native(src.data(),output.data(),mode);
    auto n=delta(output,nearest); if (!n) fprintf(stderr,"fixture produced no filter delta\\n"); assert(n>0);
    printf("PASS 2D mode %d produces different pixels (%zu)\n",static_cast<int>(mode),n);
  }
  std::fill(rules.begin(),rules.end(),0x3f102424u);
  for (bool soft : {false,true}) {
    rgds::PanelHD(soft).draw(src.data(),nullptr,rules.data(),output.data());
    auto n=delta(output,nearest); if (!n) fprintf(stderr,"fixture produced no filter delta\\n"); assert(n>0);
    printf("PASS 2D mode %d produces different pixels (%zu)\n",soft?5:4,n);
  }
  std::fill(rules.begin(),rules.end(),0);
  for (size_t i=0;i<enhanced.size();++i) enhanced[i]=0xff000000u+(i%0xffffff);
  rgds::PanelHD(false).draw(src.data(),enhanced.data(),rules.data(),output.data());
  assert(output==enhanced);
  puts("PASS HD rule-free enhanced 3D pixels preserved");
}
