// SPDX-License-Identifier: GPL-3.0-or-later
// Run with SDL_VIDEODRIVER=dummy and BANANA_DSCORE_FONT set to the shipped font.
#include "frontend/sdl/banana_menu.h"
#include <cassert>
#include <filesystem>
namespace ds::sdl::dmaheap {
void sync_begin_rw(int) {}
void sync_end_rw(int) {}
}
int main(int argc,char** argv) {
  assert(argc==2);
  setenv("SDL_VIDEODRIVER","dummy",1);
  setenv("BANANA_DSCORE_MENU","1",1);
  setenv("BANANA_DSCORE_LANGUAGE","ko",1);
  unsetenv("BANANA_DSCORE_TOUCH_DEVICE");
  assert(!SDL_Init(SDL_INIT_VIDEO));
  const auto dir=std::filesystem::path(argv[1]);
  const auto save=(dir/"slot1.state").string(), osd=(dir/"test-osd").string();
  setenv("BANANA_DSCORE_OSD",osd.c_str(),1);
  std::ofstream(save) << "fixture";
  std::ofstream(osd) << "volume 25\n";
  SDL_Delay(160);
  std::array<std::string,10> files{};
  files[0]=save;
  for(const int w:{640,1024}) {
    const int h=w*3/4;
    banana::Menu m;
    m.init("[K] 드래곤 퀘스트 IX 밤하늘의 수호자",files);
    m.play_time(61*60000);
    m.values(0,2,true,100,true,false,60,30);
    m.toggle(0);
    std::vector<uint32_t> pixels(size_t(w)*h);
    auto dump=[&](const char* part,int panel){
      assert(m.draw_pixels(pixels.data(),w,h,w,panel));
      auto* s=SDL_CreateRGBSurfaceWithFormatFrom(pixels.data(),w,h,32,w*4,SDL_PIXELFORMAT_RGB888);
      assert(s);
      const auto file=dir/(std::string(part)+"-"+std::to_string(w)+".bmp");
      assert(SDL_SaveBMP(s,file.c_str())==0);
      SDL_FreeSurface(s);
    };
    auto px=[&](int x,int y){return pixels[size_t(y*h/480)*w+x*w/640]&0xffffff;};
    dump("top",0);
    dump("bottom",1);
    assert(px(246+2*21+2,365)==0xffd440 && px(246+3*21+2,365)==0x414754); // actual host 25, not game 100
    // Start of the real Save icon, and exit button's unselected red rim.
    assert(px(225+75+1,44+14+2)==0xf2f4f8 && px(615,184+20)==0xae535e);
    // No 8-slot migration: touch Save reaches its ten-slot view, then loads/backs as before.
    SDL_Event touch{};touch.type=SDL_FINGERDOWN;touch.tfinger.x=0.49f;touch.tfinger.y=0.18f;
    assert(m.finger(touch,0));dump("save",1);
    for(int i=0;i<9;++i)m.key(banana::Key::Right);
    m.key(banana::Key::Ok);
    auto a=m.take();assert(a.action==banana::Command::Save && a.slot==9);
    m.toggle(0);m.key(banana::Key::Down);m.key(banana::Key::Ok);dump("quick",1);
    m.key(banana::Key::Back);m.key(banana::Key::Back);
    assert(!m.open());
    std::fill(pixels.begin(),pixels.end(),0xff122843u);
    dump("fps",0);
  }
  SDL_Quit();
}
