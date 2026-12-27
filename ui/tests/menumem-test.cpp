// menumem: the figures from made-up /proc and /sys files, and a real squeeze of this process: nothing in its memory
// changes, one cut short ends at once, and without zram nothing is touched
#include "menumem.h"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sys/stat.h>
#include <vector>

static int failed = 0;
#define CHECK(x) do { if (!(x)) { printf("FAIL menumem-test: %s (line %d)\n", #x, __LINE__); failed++; } } while (0)

int main(int argc, char** argv)
{
	const std::string t = argc > 1 ? argv[1] : ".";
	for (const char* d : { "", "/proc", "/sys", "/sys/block", "/sys/block/zram0", "/run" }) mkdir((t + d).c_str(), 0755);
	setenv("BANANA_PROC", (t + "/proc").c_str(), 1);
	setenv("BANANA_SYS", (t + "/sys").c_str(), 1);
	setenv("BANANA_RUN", (t + "/run").c_str(), 1);
	remove((t + "/run/menu-memory").c_str());

	auto swaps = [&](const char* l) { std::ofstream(t + "/proc/swaps") << "Filename\tType\tSize\tUsed\tPriority\n" << l; };
	menumem::Game g;
	CHECK(!menumem::lastGame(g));
	swaps("");
	CHECK(!menumem::zram().on);
	swaps("/data/swapfile file 1000 0 -2\n");
	CHECK(!menumem::zram().on);		// (swap, but not compressed memory)

	std::vector<unsigned> mem(12u << 20);	// 48 MB
	for (size_t i = 0; i < mem.size(); i++) mem[i] = (unsigned)i * 2654435761u;
	menumem::Squeeze s;
	s.start();
	std::string l = s.stop();
	CHECK(l.find("held") != std::string::npos && l.find("compressed") == std::string::npos);
	CHECK(menumem::lastGame(g) && g.held >= 48 * 1024 && g.freed == 0);

	swaps("/dev/zram0 partition 502000 0 -2\n");
	std::ofstream(t + "/sys/block/zram0/mm_stat") << "104857600 41943040 44040192 0 44040192 0 0 0 0\n";
	menumem::Zram z = menumem::zram();
	CHECK(z.on && z.stored == 102400 && z.takes == 43008);

	// a game over at once: no waiting for the squeeze
	auto t0 = std::chrono::steady_clock::now();
	s.start();
	s.stop();
	CHECK(std::chrono::steady_clock::now() - t0 < std::chrono::milliseconds(700));

	s.start();
	std::this_thread::sleep_for(std::chrono::milliseconds(2500));
	l = s.stop();
	CHECK(l.find("more for the game") != std::string::npos);
	CHECK(menumem::lastGame(g) && g.held >= 48 * 1024 && g.freed >= 0);
	size_t bad = 0;
	for (size_t i = 0; i < mem.size(); i++) bad += mem[i] != (unsigned)i * 2654435761u;
	CHECK(bad == 0);
	if (!failed) printf("menumem-test: ok (%s)\n", l.c_str());
	return failed != 0;
}
