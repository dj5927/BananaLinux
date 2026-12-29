#include "../src/mddual.h"
#include <cassert>
#include <fstream>
#include <iostream>
#include <filesystem>
using namespace banana;
namespace fs=std::filesystem;
static void put(const fs::path& p,char c) {std::ofstream f(p,std::ios::trunc|std::ios::binary);f.put(c);f.close();}
static void ready(MdDualCache& c) {
    auto end=std::chrono::steady_clock::now()+std::chrono::seconds(3);
    while(c.busy() && std::chrono::steady_clock::now()<end) std::this_thread::sleep_for(std::chrono::milliseconds(10));
    assert(!c.busy());
}
int main(int argc,char**argv) {
    assert(argc==3);
    fs::path dir=argv[1];MdDualCache c;c.testExecutable(argv[2]);
    auto a=dir/"dual fixture.md",b=dir/"name dual only.md",slow=dir/"slow.md";
    put(a,'1');put(b,'0');put(slow,'s');
    assert(!c.dual(a.string()));assert(!c.dual(b.string()));ready(c);
    assert(c.dual(a.string())&&!c.dual(b.string()));assert(c.takeChanged());assert(!c.takeChanged());
    put(a,'0');c.reset();assert(!c.dual(a.string()));ready(c);assert(!c.dual(a.string()));
    assert(!c.dual(slow.string()));
    std::this_thread::sleep_for(std::chrono::milliseconds(100));
    {MdDualCache::Paused p(c);assert(!c.busy());assert(!c.dual(a.string()));}
    assert(c.takeChanged());
    put(a,'1');assert(!c.dual(a.string()));ready(c);assert(c.dual(a.string()));
    c.reset();assert(!c.dual(a.string()));ready(c);assert(c.dual(a.string()));
    std::cout<<"asynchronous cache, invalidation, literal paths, cancellation PASS\n";
}
