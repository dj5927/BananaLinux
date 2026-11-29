// SPDX-License-Identifier: GPL-2.0-or-later
// Export the actual BananaOS RndsRaster boxes. Styles/coordinates are those of
// ui/src/settings.cpp and settings_gamepanel.cpp at firmware commit2282cee.
#include "RndsRaster.h"
#include <fstream>
#include <string>
#include <vector>
using rnds::Color;
int main(int argc,char** argv) {
 if(argc!=3)return 2;
 auto c=[](unsigned x){return Color::hex(x);};
 const Color ink=c(0xf1ede2),edge=c(0xe8e2d3),line=c(0x8a8374),shade(0,0,0,.45f);
 auto inset=[](float x,float y,float spread,Color color){return rnds::Shadow{x,y,spread,color,true};};
 auto outer=[](float x,float y,Color color){return rnds::Shadow{x,y,0,color,false};};
 rnds::Bitmap atlas;atlas.w=640;atlas.h=1024;atlas.px.resize(640*1024*4);
 std::ofstream index(argv[2]);index<<"// Generated with BananaOS RndsRaster; [x,y,w,h,origin_x,origin_y].\npub const SKIN_RECTS: [[u32;6];11] = [\n";
 auto add=[&](std::string kind,int x,int y,int w,int h){
  rnds::BoxStyle s;s.ditherA=Color(1,1,1,.14f);s.ditherB=Color(1,1,1,.07f);
  if(kind=="osd"){s.radius=10;s.border=2;s.borderColor=c(0xf1ede2);s.bg=c(0x211f26);s.dither=true;s.ditherA=Color(1,1,1,.10f);s.ditherB=Color(1,1,1,.05f);}
  else if(kind=="screen"){s.radius=2;s.bg=c(0x17161c);s.dither=true;s.shadows={inset(0,0,4,c(0x0b0a0d)),inset(0,8,0,c(0x2e2b33))};}
  else if(kind=="pick"){s.radius=14;s.border=3;s.borderColor=c(0xffffff);s.bg=c(0xf0b429);s.bands={{0,8,c(0xffcf5c)},{8,-1,c(0xf0b429)}};s.shadows={inset(0,-6,0,c(0xc98f12)),outer(3,3,shade)};}
  else if(kind=="bubble"){s.radius=12;s.border=3;s.borderColor=line;s.bg=c(0x191820);s.bands={{0,10,c(0x38333b)},{10,-1,c(0x191820)}};s.shadows={inset(0,-6,0,c(0x0f0e13)),outer(4,4,c(0x0b0a0d))};}
  else {bool hero=kind=="hero",face=kind=="face";s.radius=hero?18:face?10:14;s.border=3;s.borderColor=edge;s.bg=c(0x17161c);s.bands={{0,8,c(face?0x38333b:0x3a3540)},{8,-1,c(0x17161c)}};s.shadows={inset(0,face?-4:-6,0,c(0x0b0a0d)),outer(hero?4:3,hero?4:3,face?c(0x0b0a0d):shade)};}
  auto p=rnds::paintBox(s,w,h,false);
  if(x+p.bmp.w>atlas.w||y+p.bmp.h>atlas.h)throw "atlas overflow";
  rnds::blit(atlas,p.bmp,x,y);
  index<<" ["<<x<<","<<y<<","<<p.bmp.w<<","<<p.bmp.h<<","<<p.originX<<","<<p.originY<<"],\n";
 };
 add("screen",0,0,640,480);add("bubble",0,480,604,54);
 add("slot",0,540,604,44);add("pick",0,590,604,44);
 add("slot",0,640,604,54);add("pick",0,700,604,54);
 add("hero",0,760,604,96);add("slot",0,870,196,106);add("pick",210,870,196,106);add("face",420,870,104,42);
 add("osd",0,981,310,42);
 index<<"];\n";
 std::ofstream out(argv[1],std::ios::binary);out.write("BMS1",4);
 for(unsigned value:{640u,1024u})for(unsigned i=0;i<4;i++)out.put(char(value>>(i*8)));
 for(size_t i=0;i<atlas.px.size();i+=4){unsigned a=atlas.px[i+3];for(int j=0;j<3;j++)atlas.px[i+j]=uint8_t(unsigned(atlas.px[i+j])*a/255);}
 out.write(reinterpret_cast<char*>(atlas.px.data()),atlas.px.size());
 return out.good()?0:1;
}
