#include "../src/ctr_icon.h"
#include <array>
#include <cassert>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <vector>
using Bytes = std::vector<uint8_t>;
static void put(Bytes& b,size_t p,uint32_t x) {
    for(unsigned i=0;i<4;++i)b.at(p+i)=x>>(i*8);
}
static void label(Bytes& b,size_t p,const std::string& s) {
    for(char x:s)b.at(p++)=x;
}
int main(int argc,char** argv) {
    assert(argc==2);
    const std::string dir=argv[1];
    std::filesystem::create_directories(dir);
    auto test=[&](const std::string& name,const Bytes& packed,const Bytes& want,unsigned features=4,
                  unsigned offset=12,unsigned entryLen=0) {
        Bytes b(0x1000);
        label(b,0x100,"NCSD"); put(b,0x120,1); put(b,0x124,6);
        label(b,0x300,"NCCH"); put(b,0x304,6); b[0x38f]=features;
        put(b,0x3a0,1); put(b,0x3a4,2);
        label(b,0x400,"banner"); put(b,0x40c,entryLen ? entryLen : 12+packed.size());
        label(b,0x600,"CBMD"); put(b,0x608,offset);
        std::copy(packed.begin(),packed.end(),b.begin()+0x60c);
        const auto path=dir+"/"+name+".3ds";
        { std::ofstream f(path,std::ios::binary); f.write(reinterpret_cast<const char*>(b.data()), b.size()); }
        assert(banana::readCtrBanner(path)==want);
    };
    const Bytes lit{0x11,4,0,0, 0,'C','G','F','X'};
    const Bytes cgfx{'C','G','F','X'};
    test("literal",lit,cgfx);
    auto repeat=cgfx;for(int i=0;i<3;++i)repeat.push_back('X');
    test("backref",{0x11,7,0,0, 8,'C','G','F','X',0x20,0},repeat);
    test("extended",{0x11,0,0,0, 4,0,0,0, 0,'C','G','F','X'},cgfx);
    test("encrypted",lit,{},0);
    test("wrong-envelope",lit,{},4,0);
    test("past-extent",lit,{},4,0xffffff);
    test("undersized-entry",lit,{},4,12,18);
    test("oversized-output",{0x11,0x01,0,0x21}, {});
    test("past-history",{0x11,4,0,0,0x80,0x20,0}, {});
    test("past-output",{0x11,5,0,0,8,'C','G','F','X',0x20,0},{});
    std::cout<<"PASS: 10 3DS banner extraction fixtures\n";
}
