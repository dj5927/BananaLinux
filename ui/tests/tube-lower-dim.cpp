#include "tube/game_panel_controller.hpp"
#include <fstream>
#include <algorithm>
#include <string>
#include "bottom-idle-extracted.hpp"
#include <atomic>
#include <memory>
#include <cassert>
#include <cstdio>
using namespace tube;
struct Damage{int x0=0,y0=0,x1=0,y1=0;};
struct Backend{uint32_t top=0;unsigned restored=0;const uint32_t* pixels(int i){assert(i==0);return &top;}void invalidate(){++restored;}};
struct Display{int flips=0;bool isOpen()const{return true;}int leasedScreen()const{return 0;}int width()const{return WIDTH;}int height()const{return HEIGHT;}bool flipPending()const{return false;}
 bool present(const uint32_t* const s[2],const Damage d[2]){assert(d[0].x1==0&&d[1].x1==WIDTH&&s[1][0]==0xff4157);++flips;return true;}};
struct Owner{bool permitted=false,on=false,newFrame=false;void updatePolicy(LowerPolicy p){permitted=p.allowed();if(!p.owned())close();}bool visible()const{return on&&permitted;}bool busy()const{return on;}
 bool start(const WorkerProfile&){if(!permitted)return false;on=true;newFrame=true;return true;}void close(){on=false;}
 bool read(uint32_t* p,size_t n){if(!visible()||!newFrame)return false;std::fill(p,p+n,0xff4157);newFrame=false;return true;}bool touch(TouchKind,int,int){return visible();}};
struct State {std::atomic<bool> remote{false},fail{false},hold{false},suspended{false};std::atomic<int> begin{0},closes{0};std::atomic<unsigned> revision{1};};
struct Control{std::shared_ptr<State> s;
 std::optional<NativeReceipt> exchange(NativeOp op){
    if(op==NativeOp::begin){++s->begin;while(s->hold)std::this_thread::sleep_for(std::chrono::milliseconds(1));s->remote=true;}
    if(op==NativeOp::close){++s->closes;s->remote=false;s->suspended=false;}
    if(op==NativeOp::suspend)s->suspended=true;
    if(op==NativeOp::resume)s->suspended=false;
    if(s->fail&&op!=NativeOp::close)return {};
    return NativeReceipt{s->revision++,s->remote.load(),s->remote?25:100,s->remote&&!s->suspended?75:0};
 }};
int main(int argc,char** argv){
 assert(argc==2); BottomIdle bottomIdle; bottomIdle.path=argv[1]; bottomIdle.data=argv[1];bottomIdle.max=100;bottomIdle.level=80;bottomIdle.seconds=2;bottomIdle.percent=25;bottomIdle.owned=true;
 auto level=[&](){return BottomIdle::readInt(bottomIdle.path+"/brightness");};
 std::ofstream(bottomIdle.path+"/brightness")<<80;
 std::ofstream(bottomIdle.path+"/backlight")<<"800 800";
 auto s=std::make_shared<State>();int prepared=0,revoked=0;GainPair observed{100,0};
 GameAudioHooks hooks{[&](WorkerProfile&){++prepared;return true;},[&]{++revoked;observed={100,0};},[&](GainPair g){observed=g;}};
 GamePanelController<Owner,Control> c(WorkerProfile{},Control{s},std::move(hooks));
 Display d;Backend be;LowerPolicy facts{true,true,true,true,true,true,false,false,false};
 auto tick=[&](){return c.tick<Damage>(facts,d,be,1);};
 auto update=[&](double t,bool binding=true){auto* tubePanel=binding?&c:nullptr;
#include "tube-dim-branch.hpp"
};
 update(2001,false);assert(level()==20); // unrelated game

 auto wait=[&](auto check){for(int i=0;i<300;++i){tick();if(check())return true;std::this_thread::sleep_for(std::chrono::milliseconds(5));}return false;};
 assert(c.offer(facts,d,1));assert(c.tapLaunch(facts,d,1));assert(wait([&]{return d.flips==1;}));
 update(3000);assert(level()==80);update(10000);assert(level()==80);update(20000);assert(level()==80);
 assert(c.gains().game==25&&c.gains().video==75&&prepared==1&&observed.game==25&&observed.video==75);assert(c.touch(TouchKind::up,320,240,1));
 s->remote=false;assert(wait([&]{return be.restored==1;}));update(21000);assert(level()==80);update(22001);assert(level()==20);assert(c.gains().game==100&&c.gains().video==0&&revoked==1&&observed.game==100&&observed.video==0);
 assert(c.tapLaunch(facts,d,1));assert(wait([&]{return d.flips==2;}));
 update(23000);assert(level()==80);facts.menuOpen=true;c.menuSuspend(true);tick();update(25001);assert(level()==20);assert(c.gains().game==25&&c.gains().video==0&&be.restored==2&&prepared==2&&revoked==1&&!c.capturing()&&!c.touch(TouchKind::up,320,240,1));
 assert(wait([&]{return s->suspended.load();}));assert(s->remote&&s->begin==2);
 facts.menuOpen=false;c.menuSuspend(false);assert(wait([&]{return d.flips==3&&c.gains().video==75&&!s->suspended;}));
 assert(prepared==2&&revoked==1&&s->begin==2&&c.capturing());update(26000);assert(level()==80);
 // Ownership loss, unlike a menu, still tears everything down.
 facts.singleScreen=false;tick();assert(wait([&]{return !s->remote.load();}));assert(revoked==2);
 facts.singleScreen=true;
 // An in-flight begin receipt may arrive after F/menu close; must not launch.
 s->hold=true;const auto count=s->begin.load();assert(c.tapLaunch(facts,d,1));
 for(int i=0;i<100&&s->begin.load()==count;++i)std::this_thread::sleep_for(std::chrono::milliseconds(2));
 assert(s->begin.load()>count);const auto closed=s->closes.load();c.close();s->hold=false;
 assert(wait([&]{return s->closes.load()>closed&&!s->remote.load();}));assert(d.flips==3&&c.gains().video==0&&prepared==2&&revoked==2);
 bottomIdle.owned=false;bottomIdle.activity(30000);update(100000,false);assert(level()==80);
 std::puts("TUBE_LOWER_DIM_OK active restored and protected, absent/closed/menu dims normally, standalone leaves lower timer unowned");
 std::puts("TUBE_GAME_PANEL_CONTROLLER_OK asynchronous begin, app-close/F-menu restore, stale ACK cannot reopen");
}
