// SPDX-License-Identifier: GPL-3.0-or-later
#include "core/gpu/rgds_filter2d.hpp"
#include <cassert>
#include <cstdint>

int main() {
  constexpr std::uint32_t black=0xff000000u, white=0xffffffffu;
  std::uint32_t src[256], row[640], sharp[640], crisp[640];
  for (unsigned x=0; x<256; ++x) src[x]=x%2 ? white : black;
  const auto& smooth=rgds::Filter2DPlan::get(rgds::Filter2D::Smooth);
  smooth.row(src,src,src,0,0,row);
  assert(row[0]==black && row[1]!=black && row[1]!=white && row[2]!=black && row[2]!=white);
  assert(row[2]==0xff7f7f7fu);
  rgds::Filter2DPlan::get(rgds::Filter2D::Sharp).row(src,src,src,0,0,sharp);
  rgds::Filter2DPlan::get(rgds::Filter2D::Crisp).row(src,src,src,0,0,crisp);
  assert(sharp[1]==black && sharp[2]!=row[2] && crisp[0]==black);
  for (auto& p : src) p=0xff686868u;
  for (auto mode : {rgds::Filter2D::Smooth,rgds::Filter2D::Sharp,rgds::Filter2D::Crisp}) {
    rgds::Filter2DPlan::get(mode).row(src,src,src,191,479,row);
    for (auto p : row) assert(p==0xff686868u);
  }
}
