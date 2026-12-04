#include "pc98_touch.h"
#include <cassert>
#include <iostream>
using namespace banana::pc98;
int main(){
 assert(axis(padX-100,padX,padWidth,travelX)==0);
 assert(axis(padX+padWidth+100,padX,padWidth,travelX)==767);
 assert(axis(padY+padHeight+100,padY,padHeight,travelY)==479);
 for(int i=0;i<count;i++){
  auto k=keys[i];
  assert(hit(k.x+k.w/2,k.y+k.h/2)==i);
  assert(!inPad(k.x+k.w/2,k.y+k.h/2));
 }
 bool insert=false;
 const Key *up=nullptr,*down=nullptr,*left=nullptr,*right=nullptr;
 for (const auto& k : keys) {
  assert(k.key!=KEY_HOME);
  if(k.key==KEY_INSERT) { insert=true; assert(k.x==530 && k.y==134); }
  if(k.key==KEY_UP) up=&k;
  if(k.key==KEY_DOWN) down=&k;
  if(k.key==KEY_LEFT) left=&k;
  if(k.key==KEY_RIGHT) right=&k;
 }
 assert(insert && up && down && left && right);
 assert(up->x==down->x && up->y+43==down->y);
 assert(left->y==down->y && right->y==down->y);
 assert(left->x+52==down->x && down->x+52==right->x);
 for (float s:{1.0f,1.6f}) {
  int dx=0,old=0;
  for(int n=0;n<=100;n++){
   const float x=(padX+padWidth*n/100.0f)*s;
   const int q=axis(x/s,padX,padWidth,travelX);
   dx+=q-old;old=q;
  }
  assert(dx==767);
 }
 std::cout<<"PC98_GEOMETRY_AND_KEY_REGIONS_PASS\n";
}
