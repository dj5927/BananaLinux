#include "../src/ctr_icon.h"
#include <cassert>
#include <iostream>
int main(int argc, char** argv) {
    assert(argc == 2);
    const std::string base = std::string(argv[1]) + "/";
    const unsigned channels[] = {0, 1, 2, 0, 2, 1};
    for (auto name : {"game.3ds", "game.cci", "game.cxi", "game.cia", "game.3dsx", "no-meta.cia"}) {
        const auto rgba = banana::readCtrIcon(base+name);
        assert(rgba.size() == 48*48*4);
        for (unsigned y=0;y<48;++y) for (unsigned x=0;x<48;++x)
            for (unsigned c=0;c<4;++c)
                assert(rgba[(y*48+x)*4+c] == ((c==3 || c==channels[(y+2*x)%6]) ? 255 : 0));
    }
    for (auto name : {"short-partition.3ds", "encrypted.cxi", "bad-icon-offset.cxi", "truncated.3dsx", "bad-content.cia", "junk.3ds", "missing.3ds"})
        assert(banana::readCtrIcon(base+name).empty());
    std::cout << "3DS/CCI/CXI/CIA/3DSX RGB565 icon and malformed input PASS\n";
}
