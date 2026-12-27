#include "menumem.h"
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <sstream>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <vector>

#ifndef MADV_PAGEOUT
#define MADV_PAGEOUT 21
#endif

namespace menumem
{
	// (the tests' stand-ins for /proc, /sys and /run/banana)
	static std::string dir(const char* env, const char* def) { const char* e = getenv(env); return e ? e : def; }
	static std::string recordPath() { return dir("BANANA_RUN", "/run/banana") + "/menu-memory"; }

	Held held()
	{
		Held h;
		std::ifstream f("/proc/self/status");
		std::string l;
		while (std::getline(f, l))
		{
			sscanf(l.c_str(), "RssAnon: %ld", &h.ram);
			sscanf(l.c_str(), "VmSwap: %ld", &h.compressed);
		}
		return h;
	}

	Zram zram()
	{
		Zram z;
		std::ifstream f(dir("BANANA_PROC", "/proc") + "/swaps");
		std::string l;
		while (std::getline(f, l)) if (l.substr(0, l.find_first_of(" \t")).find("/zram") != std::string::npos) z.on = true;
		if (!z.on) return z;
		long long stored = 0, data = 0, takes = 0;
		std::ifstream(dir("BANANA_SYS", "/sys") + "/block/zram0/mm_stat") >> stored >> data >> takes;
		z.stored = (long)(stored / 1024);
		z.takes = (long)(takes / 1024);
		return z;
	}

	bool lastGame(Game& g)
	{
		std::ifstream f(recordPath());
		return (bool)(f >> g.held >> g.freed);
	}

	static void record(const Game& g)
	{
		const std::string p = recordPath();
		{
			std::ofstream f(p + ".new");
			f << g.held << " " << g.freed << "\n";
			if (!f) return;
		}
		rename((p + ".new").c_str(), p.c_str());
	}

	void Squeeze::start()
	{
		stop();
		stopping = false;
		line.clear();
		th = std::thread([this] { run(); });
	}

	std::string Squeeze::stop()
	{
		if (!th.joinable()) return "";
		{
			std::lock_guard<std::mutex> l(m);
			stopping = true;
		}
		cv.notify_all();
		th.join();
		return line;
	}

	bool Squeeze::waitStop(int ms)
	{
		std::unique_lock<std::mutex> l(m);
		return cv.wait_for(l, std::chrono::milliseconds(ms), [this] { return stopping; });
	}

	void Squeeze::run()
	{
		// the game's start has the CPU first
		setpriority(PRIO_PROCESS, (id_t)syscall(SYS_gettid), 10);
		const Held h0 = held();
		Zram z0 = zram();
		record({ h0.ram, 0 });
		char b[200];
		snprintf(b, sizeof b, "menu memory: %ld MB held as the game started", h0.ram / 1024);
		line = b;
		// (the game's process is a copy of the menu until its exec: the kernel leaves pages two processes have alone)
		if (!z0.on || waitStop(1000)) return;

		// the menu's private memory with no file behind it. Read first, then given over in small pieces, so a game that
		// ends at once doesn't wait for all of it. Another thread may give a piece back meanwhile: the kernel says so
		// and nothing is lost, as only where the pages are changes, never what is in them
		struct Range { uintptr_t from, to; };
		std::vector<Range> ranges;
		{
			std::ifstream f("/proc/self/maps");
			std::string l;
			while (std::getline(f, l))
			{
				std::istringstream s(l);
				std::string at, perms, off, dev, inode, name;
				s >> at >> perms >> off >> dev >> inode >> name;
				if (perms.size() < 4 || perms[1] != 'w' || perms[3] != 'p' || inode != "0") continue;
				if (!name.empty() && name != "[heap]" && name.compare(0, 6, "[anon:") != 0) continue;
				unsigned long long a = 0, e = 0;
				if (sscanf(at.c_str(), "%llx-%llx", &a, &e) == 2 && e > a) ranges.push_back({ (uintptr_t)a, (uintptr_t)e });
			}
		}
		const uintptr_t PIECE = 2u << 20;
		for (const Range& r : ranges)
			for (uintptr_t p = r.from; p < r.to; p += std::min(PIECE, r.to - p))
			{
				if (waitStop(0)) return;
				madvise((void*)p, std::min(PIECE, r.to - p), MADV_PAGEOUT);
			}
		const Held h1 = held();
		const Zram z1 = zram();
		// what the menu let go of, less the room it takes compressed (the game's own share in there counts against it)
		const long let = h0.ram - h1.ram;
		const long freed = std::max(0L, let - std::max(0L, z1.takes - z0.takes));
		record({ h0.ram, freed });
		snprintf(b, sizeof b, "menu memory: %ld MB held as the game started, %ld MB compressed, %ld MB more for the game",
			h0.ram / 1024, std::max(0L, let) / 1024, freed / 1024);
		line = b;
	}
}
