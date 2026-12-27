// The menu's own memory while a game runs: how much it holds, and, with compressed memory on (Settings > System, the
// zram script), moved there at a game's start so the game gets the room. What the menu needs again comes back by itself.
#pragma once
#include <condition_variable>
#include <mutex>
#include <string>
#include <thread>

namespace menumem
{
	// kB: this program's own memory (nothing it shares with others or could read again from the card)
	struct Held { long ram = 0, compressed = 0; };
	Held held();

	// the compressed memory: what was put in and the room it takes, kB
	struct Zram { bool on = false; long stored = 0, takes = 0; };
	Zram zram();

	// a game's figures: what the menu held as it started, and what of that the game got (kB; 0 with zram off)
	struct Game { long held = 0, freed = 0; };
	bool lastGame(Game& g);		// the last one's since the boot; false: none yet

	// from a game's start to its end
	class Squeeze
	{
	public:
		~Squeeze() { stop(); }
		void start();			// at once: the work is a thread's
		std::string stop();		// ended or cut short: a line for the log ("" none)
	private:
		void run();
		bool waitStop(int ms);
		std::thread th;
		std::mutex m;
		std::condition_variable cv;
		bool stopping = false;
		std::string line;
	};
}
