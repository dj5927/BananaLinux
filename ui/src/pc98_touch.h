#pragma once
#include <algorithm>
#include <cmath>
#include <linux/input.h>
#include <string_view>

namespace banana::pc98 {
// DOS and PC-98 share the geometry and the independent pad/button contact roles.
// Leave other computer panels on their existing primary-touch path.
inline constexpr bool tracksContacts(std::string_view system) {
 return system == "pc98" || system == "dos";
}
enum { Menu=-10, Save=-11, Load=-12, Speed=-13, Left=-14, Right=-15 };
constexpr int padX=10, padY=274, padWidth=414, padHeight=194;
constexpr int travelX=768, travelY=480; // 120% of the standard 640x400 PC-98 mode
struct Key { int x,y,w,h,key; const char* label; const char* ko=nullptr; };
#define K(c,r,n,l) {10+52*(c),48+43*(r),49,40,n,l}
inline constexpr Key keys[] = {
 {10,8,152,36,Menu,"Menu","메뉴"}, {166,8,152,36,Save,"Save","저장"},
 {322,8,152,36,Load,"Load","불러오기"}, {478,8,152,36,Speed,"Speed","배속"},
 K(0,0,KEY_F1,"F1"),K(1,0,KEY_F2,"F2"),K(2,0,KEY_F3,"F3"),K(3,0,KEY_F4,"F4"),
 K(4,0,KEY_F5,"F5"),K(5,0,KEY_F6,"F6"),K(6,0,KEY_F7,"F7"),K(7,0,KEY_F8,"F8"),
 K(8,0,KEY_F9,"F9"),K(9,0,KEY_F10,"F10"),K(10,0,KEY_ESC,"ESC"),K(11,0,KEY_TAB,"TAB"),
 K(0,1,KEY_1,"1"),K(1,1,KEY_2,"2"),K(2,1,KEY_3,"3"),K(3,1,KEY_4,"4"),
 K(4,1,KEY_5,"5"),K(5,1,KEY_6,"6"),K(6,1,KEY_7,"7"),K(7,1,KEY_8,"8"),
 K(8,1,KEY_9,"9"),K(9,1,KEY_0,"0"),K(10,1,KEY_MINUS,"-"),K(11,1,KEY_BACKSPACE,"BS"),
 K(0,2,KEY_Q,"Q"),K(1,2,KEY_W,"W"),K(2,2,KEY_E,"E"),K(3,2,KEY_R,"R"),
 K(4,2,KEY_T,"T"),K(5,2,KEY_Y,"Y"),K(6,2,KEY_U,"U"),K(7,2,KEY_I,"I"),
 K(8,2,KEY_O,"O"),K(9,2,KEY_P,"P"),K(10,2,KEY_INSERT,"INS"),K(11,2,KEY_DELETE,"DEL"),
 K(0,3,KEY_A,"A"),K(1,3,KEY_S,"S"),K(2,3,KEY_D,"D"),K(3,3,KEY_F,"F"),
 K(4,3,KEY_G,"G"),K(5,3,KEY_H,"H"),K(6,3,KEY_J,"J"),K(7,3,KEY_K,"K"),
 K(8,3,KEY_L,"L"),K(9,3,KEY_ENTER,"RET"),K(10,3,KEY_UP,"▲"),
 K(0,4,-1,"SHIFT"),K(1,4,KEY_Z,"Z"),K(2,4,KEY_X,"X"),K(3,4,KEY_C,"C"),
 K(4,4,KEY_V,"V"),K(5,4,KEY_B,"B"),K(6,4,KEY_N,"N"),K(7,4,KEY_M,"M"),K(8,4,KEY_SPACE,"SPC"),
 K(9,4,KEY_LEFT,"◀"),K(10,4,KEY_DOWN,"▼"),K(11,4,KEY_RIGHT,"▶"),
 {436,274,194,95,Left,"L"}, {436,374,194,95,Right,"R"}
};
#undef K
inline constexpr int count=sizeof(keys)/sizeof(*keys);
inline int hit(float x,float y) {
 for(int i=0;i<count;++i) {
  const auto& k=keys[i];
  if(x>=k.x && x<k.x+k.w && y>=k.y && y<k.y+k.h) return i;
 }
 return -1;
}
inline bool inPad(float x,float y) {
 return x>=padX && x<padX+padWidth+1 && y>=padY && y<padY+padHeight+1;
}
inline int axis(float p,int start,int span,int extent) {
 return int(std::lround(std::clamp((p-start)/span,0.0f,1.0f)*(extent-1)));
}
}
