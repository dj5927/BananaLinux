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
