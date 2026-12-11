#include "../src/psp_icon.h"
#include <cassert>
#include <fstream>
#include <iostream>
#include <iterator>

int main(int argc, char** argv) {
	assert(argc == 2);
	std::string p = argv[1];
	std::ifstream f(p + "/icon.png", std::ios::binary);
	std::vector<uint8_t> expected((std::istreambuf_iterator<char>(f)), {});
	assert(!expected.empty());
	for (auto name : {"01-게임.iso", "02-compressed.cso", "03-package.pbp", "04-plain.cso"}) {
		assert(banana::readPspIcon(p + "/" + name) == expected);
		assert(banana::readPspDiscId(p + "/" + name) == "ULUS12345");
	}
	for (auto name : {"05-truncated.iso", "06-missing.iso", "07-overlap.pbp", "08-bad-index.cso", "09-bad.png.pbp", "10-oversize.pbp", "missing.iso", "."}) {
		assert(banana::readPspIcon(p + "/" + name).empty());
	}
	assert(banana::readPspDiscId(p + "/11-unsafe-id.pbp").empty());
	assert(banana::readPspDiscId(p + "/06-missing.iso").empty());
	std::cout << "PSP ICON0 ISO / CSO / PBP and malformed input PASS\n";
}
