#include "kyuhachirun.h"
#include "classic_menu.h"
#include "psp_icon.h"
// banana-ui: Banana's frontend. ROCKNIXDS Pixel's engine (ui/rnds, imported unchanged) drawn in software straight
// onto the RG DS's two panels: no EmulationStation, no compositor, no GPU. It sleeps in poll() until a button, a
// finished picture or an animation step needs a frame, and gives the panels, the input devices and the sound device
// away completely while a game runs.
//
//   banana-ui [--assets DIR] [--systems FILE] [--roms DIR] [--data DIR]
//   banana-ui --headless OUTPREFIX --script "home 0; wait 2400; shot home" [--size 640x480] ...   (renders PNGs)
#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_PNG
#define STBI_ONLY_JPEG
#include "../third_party/stb_image.h"
#define STB_IMAGE_WRITE_IMPLEMENTATION
#include "../third_party/stb_image_write.h"

#include "../rnds/RndsUI.h"
#include "input.h"
#include "input_repeat.h"
#include <linux/input.h>
#include "kms.h"
#include "library.h"
#include "away.h"
#include "soft.h"
#include "splash.h"
#include "arrival.h"
#include "lang.h"
#include "settings.h"
#include "swanstation_menu.h"
#include "rpg_volume.h"
#include "rpg_projects.h"
#include "complink.h"
#include "nds/overlay.h"
#include "nds/pages_page.h"
#include "nds/session.h"
#include "gba/host.h"
#include "nds/rom.h"
#include "nds/romfile.h"
#include "nds/guide.h"
#include "recorder.h"
#include "settings_defaults.h"
#include "theme.h"
#include "vkbd.h"
#include "colors.h"
#include "zip.h"
#include "sound.h"
#include "menu.h"
#include "carts.h"
#include "layout.h"
#include "nas.h"
#include "gbarun.h"
#include "menumem.h"
#include "tube/rgds_game_binding.hpp"
#include "tube/rgds_game_launch_owner.hpp"
#include "tube/rgds_launch_policy.hpp"
#include "tube/rgds_menu_observer.hpp"
#include "tube/rgds_runtime_profile.hpp"
#include "tube/alsa_sink.hpp"

#include <algorithm>
#include <atomic>
#include <cerrno>
#include <cstdarg>
#include <cmath>
#include <condition_variable>
#include <csignal>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <fstream>
#include <functional>
#include <future>
#include <list>
#include <sys/stat.h>
#include <malloc.h>
#include <map>
#include <memory>
#include <mutex>
#include <poll.h>
#include <sstream>
#include <sys/eventfd.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#ifndef SYS_pidfd_open
#define SYS_pidfd_open 434	// (the toolchain's headers predate it; the handhelds' kernel has it)
#endif
#include <sys/inotify.h>
#include "sd2_watch.h"
#include <arpa/inet.h>
#include <ifaddrs.h>
#include <netinet/in.h>
#include <set>
#include <sys/socket.h>
#include <linux/netlink.h>
#include <sys/wait.h>
#include <thread>
#include <time.h>
#include <unistd.h>
#include <vector>

using namespace banana;

static double nowMs()
{
	timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return ts.tv_sec * 1000.0 + ts.tv_nsec / 1e6;
}

// bananad's seconds away by now (#338, away.h: the lid shut, asleep, dark on the charger), on the same clock as nowMs
static double awayNow()
{
	std::ifstream f("/run/banana/away");
	std::string t((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
	return banana::awaySeconds(t, nowMs() / 1000);
}

static void logf(const char* fmt, ...) __attribute__((format(printf, 1, 2)));
static void logf(const char* fmt, ...)
{
	va_list ap;
	va_start(ap, fmt);
	fprintf(stderr, "banana-ui: ");
	vfprintf(stderr, fmt, ap);
	fputc('\n', stderr);
	va_end(ap);
}

static rnds::Bitmap stbLoad(const std::string& path)
{
	rnds::Bitmap b;
	int w, h, n;
	unsigned char* p = stbi_load(path.c_str(), &w, &h, &n, 4);
	if (!p) return b;
	b.w = w; b.h = h;
	b.px.assign(p, p + (size_t)w * h * 4);
	stbi_image_free(p);
	return b;
}

// The last pictures decoded, kept a little: one box art makes several pictures, each its own job (Pixel's cartridge
// and cover, Carts' cartridge in the row, lifted and on the top screen), and decoding the PNG was most of each job's
// time. A file is known by its path, size and time (art scraped again is read again); a picture another worker is
// decoding is waited for, not decoded twice
typedef std::shared_ptr<const rnds::Bitmap> DecodedPic;
struct Decoded { std::string key; std::shared_future<DecodedPic> pic; size_t bytes; };
static std::mutex decodedLock;
static std::list<Decoded> decoded;		// the newest first
static size_t decodedBytes = 0;
static const size_t DECODED_BUDGET = 12u << 20;	// a dozen covers or so (a 500x450 one is 0.9 MB)

// (a game is starting: the memory is the game's)
static void forgetDecoded()
{
	std::lock_guard<std::mutex> l(decodedLock);
	decoded.clear();
	decodedBytes = 0;
}

// what the process holds that is only its own (RssAnon), in kB; 0 when it can't be read
static long ownMemory()
{
	std::ifstream st("/proc/self/status");
	std::string ln;
	while (std::getline(st, ln)) if (ln.compare(0, 8, "RssAnon:") == 0) return atol(ln.c_str() + 8);
	return 0;
}

// a game is starting and the menu waits behind it: the pictures it can make again go, and the memory they were in goes
// back to the system. Freed alone, it stayed with the C library for the menu's next pictures (a heap shrinks from its
// end only, and something small is always left near it): the menu held as much with its caches empty as with them full
static void letMemoryGo(Menu& ui, Settings& settings)
{
	forgetDecoded();
	ui.trim();
	settings.trimCache();
#ifdef __GLIBC__
	malloc_trim(0);
#endif
}


static rnds::Bitmap stbDecode(const std::string& path)
{
	struct stat st;
	if (stat(path.c_str(), &st) != 0) return rnds::Bitmap();
	std::string key = path + '\0' + std::to_string((long long)st.st_size) + ':' + std::to_string((long long)st.st_mtime) + '.' +
		std::to_string((long)st.st_mtim.tv_nsec);
	auto same = [&](const Decoded& e) { return e.key == key; };
	std::shared_future<DecodedPic> pic;
	std::promise<DecodedPic> mine;
	bool decode = false;
	{
		std::lock_guard<std::mutex> l(decodedLock);
		auto it = std::find_if(decoded.begin(), decoded.end(), same);
		if (it != decoded.end())
		{
			decoded.splice(decoded.begin(), decoded, it);
			pic = it->pic;
		}
		else
		{
			pic = mine.get_future().share();
			decoded.push_front(Decoded{ key, pic, 0 });
			decode = true;
		}
	}
	if (decode)
	{
		auto b = std::make_shared<const rnds::Bitmap>(stbLoad(path));
		mine.set_value(b);
		std::lock_guard<std::mutex> l(decodedLock);
		auto it = std::find_if(decoded.begin(), decoded.end(), same);
		if (it != decoded.end()) { it->bytes = b->px.size(); decodedBytes += it->bytes; }
		while (decodedBytes > DECODED_BUDGET && decoded.size() > 1) { decodedBytes -= decoded.back().bytes; decoded.pop_back(); }
	}
	return *pic.get();
}

// a picture's size from its header (stbi_info reads the first few KB, no decoding): the game list's cover frame is
// drawn at the picture's fitted size while the picture itself is still being decoded
static bool stbSize(const std::string& path, int& w, int& h)
{
	int n;
	return stbi_info(path.c_str(), &w, &h, &n) != 0;
}

// settings.conf: key = value lines, the image's defaults under the card's own (settings_defaults.cpp)

static std::string shellQuote(const std::string& s)
{
	std::string r = "'";
	for (char c : s) { if (c == '\'') r += "'\\''"; else r += c; }
	return r + "'";
}

static std::string replaceAll(std::string s, const std::string& from, const std::string& to)
{
	for (size_t at = 0; (at = s.find(from, at)) != std::string::npos; at += to.size()) s.replace(at, from.size(), to);
	return s;
}

// ---- the Source with a few host settings on top -------------------------------------------------------------------
struct Host : Library
{
	using Library::Library;
	bool motion = true;
	bool topMotion() override { return motion; }
	std::string batteryShown = "icon";		// "icon", or "text": the percentage too
	std::string batteryMode() override { return batteryShown; }
};

// ---- the workers that decode and fit pictures off the main thread -----------------------------------------------
// A few threads (one fewer than the cores, at most three), so scrolling through a big library keeps up with its
// pictures; niced, so the frames' thread is never the one kept waiting for a core
struct Worker
{
	std::shared_ptr<Menu> ui;	// (shared: a menu doing its own locking is kept alive by the job running without uiLock)
	std::mutex uiLock, wlock;
	std::condition_variable cv;
	bool stop = false;
	uint64_t kicks = 0;		// jobs queued: each thread works until the queue is empty once it sees a new one
	int wakeFd = -1;		// eventfd: a job finished, the main loop has something to upload
	std::vector<std::thread> th;

	void start(std::shared_ptr<Menu> u)
	{
		ui = u;
		wakeFd = eventfd(0, EFD_NONBLOCK | EFD_CLOEXEC);
		ui->setNotifiers([this] { kick(); }, [this] { uint64_t one = 1; if (write(wakeFd, &one, 8) < 0) {} });
		int n = std::max(1, std::min(3, (int)std::thread::hardware_concurrency() - 1));
		for (int i = 0; i < n; i++) th.emplace_back([this] { run(); });
	}
	// a new UI (the theme changed): called with uiLock held
	void attach(std::shared_ptr<Menu> u)
	{
		ui = u;
		ui->setNotifiers([this] { kick(); }, [this] { uint64_t one = 1; if (write(wakeFd, &one, 8) < 0) {} });
	}
	void kick()
	{
		{ std::lock_guard<std::mutex> l(wlock); kicks++; }
		cv.notify_all();
	}
	void run()
	{
		setpriority(PRIO_PROCESS, (id_t)syscall(SYS_gettid), 5);
		uint64_t seen = 0;
		for (;;)
		{
			{
				std::unique_lock<std::mutex> l(wlock);
				cv.wait(l, [&] { return stop || kicks != seen; });
				if (stop) return;
				seen = kicks;
			}
			for (;;)
			{
				{ std::lock_guard<std::mutex> l(wlock); if (stop) return; }
				std::shared_ptr<Menu> u;
				bool more;
				{
					std::unique_lock<std::mutex> l(uiLock);
					u = ui;
					// a menu that guards its own state (both do: their jobs only share the queue) works without the
					// lock the frames need; one that didn't would work with it
					if (u->ownLocking()) l.unlock();
					more = u->workOnce();
				}
				if (!more) break;
			}
		}
	}
	void finish()
	{
		{ std::lock_guard<std::mutex> l(wlock); stop = true; }
		cv.notify_all();
		for (auto& t : th) if (t.joinable()) t.join();
		if (wakeFd >= 0) close(wakeFd);
	}
};

// ---- signals: a self-pipe ---------------------------------------------------------------------------------------
static int sigPipe[2] = { -1, -1 };
static void onSignal(int sig)
{
	char c = (char)sig;
	int e = errno;
	if (write(sigPipe[1], &c, 1) < 0) {}
	errno = e;
}

struct Options
{
	std::string assets = "/usr/share/banana/rnds", splash = "/usr/share/banana/splash", banana = "/usr/share/banana/banana";
	std::string systems = "/etc/banana/systems.conf", roms = "/data/roms", data = "/data/banana";
	std::string top = "DSI-2", touch = "fe5e0000.i2c";
	std::string headless, script;
	std::string theme;		// --theme FILE: that theme's .json instead of the settings' (a theme being made)
	std::string brand;		// --brand TEXT: beside the logo, as the device's version file makes it ("Alpha 0.5.3"; headless)
	int w = 640, h = 480;
};

static std::string envOr(const char* name, const std::string& def)
{
	const char* v = getenv(name);
	return v && *v ? v : def;
}

static bool uiButton(Key k, rnds::UI::Button& b)
{
	switch (k)
	{
	case Key::LEFT: b = rnds::UI::LEFT; return true;
	case Key::RIGHT: b = rnds::UI::RIGHT; return true;
	case Key::UP: b = rnds::UI::UP; return true;
	case Key::DOWN: b = rnds::UI::DOWN; return true;
	case Key::A: b = rnds::UI::A; return true;
	case Key::B: b = rnds::UI::B; return true;
	case Key::X: b = rnds::UI::X; return true;
	case Key::Y: b = rnds::UI::Y; return true;
	case Key::L: b = rnds::UI::L; return true;
	case Key::R: b = rnds::UI::R; return true;
	default: return false;
	}
}

static const char* soundOf(Key k, rnds::UI::View before, rnds::UI::View after)
{
	switch (k)
	{
	case Key::LEFT: case Key::RIGHT: case Key::UP: case Key::DOWN: case Key::L: case Key::R: return "scroll";
	case Key::A: return after == rnds::UI::LAUNCH && before != rnds::UI::LAUNCH ? "ready" : "select";
	case Key::B: return "back";
	case Key::Y: return "fav";
	case Key::X: return "select";
	default: return nullptr;
	}
}

// what a finger did on the menu's bottom screen sounds as the button that does the same (#276: the home row and the game
// lists were silent by touch, while Settings' rows weren't): a game or an app started is A's chime, a list opened A's
// select, back B's, and the cursor on another tile (a tap on it, a swipe, the rail) the d-pad's scroll
static const char* touchSound(rnds::UI::View before, int sysBefore, int gameBefore, rnds::UI::View after, int sys, int game)
{
	if (after != before)
	{
		if (after == rnds::UI::LAUNCH) return "ready";
		return before == rnds::UI::LAUNCH || after == rnds::UI::HOME ? "back" : "select";
	}
	if (after == rnds::UI::HOME) return sys != sysBefore ? "scroll" : nullptr;
	if (after == rnds::UI::LIBRARY) return game != gameBefore ? "scroll" : nullptr;
	return nullptr;
}

// the line a Game Boy Advance game starts with (gbarun.h, #322): GBA DS's on the list gives a game a companion on
// the game panel is for the list's own line; the game page's choice (banana/gba-per-game.conf) wins.
//   conf the menu's settings.conf, data the card's banana/ folder, image the image's systems list
static std::string gbaRunFor(Settings& sv, const std::map<std::string, std::string>& conf, const std::string& data,
	const std::string& image, const std::string& rom, const std::string& listRun)
{
	std::string choice=sv.gbaGameChoice(rom);
    const bool explicitGbads=choice=="gbads";
    if(choice.empty()) {
        const auto fallback=conf.count("core.gba") && !conf.at("core.gba").empty()?"banana":"auto";
        const auto engine=getConfValue(data+"/emulator-defaults.conf","gba.engine",fallback);
        if(engine=="gba_ds" || engine=="gbads") choice="gbads";
        else if(engine=="banana") choice="banana";
    }
    // Explicit single-screen cores must override a Store-generated default GBA DS launcher.
    if(!choice.empty() && choice!="gbads") choice="banana";
	const bool gbads = gbarun::isGbads(listRun);
	if (!gbads && choice != "gbads") return listRun;	// (no GBA DS in it, and not asked for: nothing read, as before)
	std::string dir = gbarun::gbadsDir(listRun);
	if (dir.empty()) dir = gbarun::installed(data);
	auto on = [&](const char* k) { auto it = conf.find(k); return it != conf.end() && it->second == "on"; };
	bool comp = false;
	if (gbads && choice.empty())
		comp = (on("pokemon_companion") && pkmn::Companion::knows(rom)) ||
			(on("game_companion") && (!gcomp::findDef(data + "/companions", rom, nullptr, "gba").empty() ||
				!gcomp::findDef("/usr/share/banana/companions", rom, nullptr, "gba").empty()));
	std::string own;
	{
		std::ifstream f(data + "/systems.conf");
		own = gbarun::markedRun(f);
	}
	if (own.empty())
	{
		std::ifstream f(image);
		own = gbarun::sectionValue(f, "gba", "run");
	}
	const bool needsProbe=!explicitGbads && !comp && choice!="banana" && (gbads || choice=="gbads");
	const auto effective=needsProbe && !gbarun::dual(dir,rom)?"banana":choice;
	std::string r = gbarun::pick(listRun, effective, comp, own, dir);
	if (needsProbe && effective != "banana" && r == listRun &&
	    gbarun::stockListRun(listRun, dir, own)) r = gbarun::gbadsRun(dir);
	if (r != listRun) logf("gba: %s for this game (%s)", r.c_str(), choice.empty() ? "a companion's game" : ("its own choice: " + choice).c_str());
	return r;
}

// a tile whose run is "banana:<page>" is one of the menu's own pages (systems.conf's [files]), not a program: A or X
// on it opens the page at once, with no cartridge going in, and a launch of its entry (by touch, or the Carts and
// layout themes' own start of an app) does the same. The page's name, or "" for a program
static std::string internalPage(const SystemDef& sd) { return sd.run.compare(0, 7, "banana:") == 0 ? sd.run.substr(7) : ""; }

static bool openHomePlatformDefaults(Settings& settings, Library& lib, Menu& ui)
{
    const int at=ui.systemIndex();
    if(ui.view()!=rnds::UI::HOME || lib.parentalOn() || !lib.platformDefaultsAvailable(at)) return false;
    ui.touchCancel();
    const auto& shelf=lib.shelf(at);
    return settings.openPlatformDefaults(shelf.group.empty()?shelf.def.id:std::string{});
}

// opens that page on the settings screen; false for a name no page has
static bool openPage(Settings& st, const std::string& page)
{
	if (page == "files") { st.openFiles(); return true; }
	if (page == "bshare") { st.openBshare(); return true; }
	return false;
}

// a game's (or an app's) play added to playstats.tsv as it ends (runGame, and the headless "gameend <seconds>"). Settings >
// System > Apps in play time off (#348): an app's (the Store, Activity, Banana Player, PortMaster...: playtime.h) is left
// out, so the play time and Activity count games only
static void recordPlay(Host& lib, const std::string& data, int game, long secs, int achA, int achB)
{
	const bool apps = getConfValue(data + "/settings.conf", "playtime_apps", settingDefault("playtime_apps")) != "off";
	lib.recordPlay(game, secs, achA, achB, apps);
}

// where the menu comes back to when a game or an app ends (runGame, and the headless "gameend"): a game to its
// system's list with the cursor on it; an app ("[app]" in the theme's systems.cfg: Activity, the Store, Döda Kvarter)
// to the home row on its tile, where A started it. Its one-entry list, the game card the app's entry is drawn as,
// isn't a place anyone went to (#228: quitting Activity landed there)
template <class H, class U> static void backFromGame(H& lib, U& ui, int game)
{
	if (lib.takeRowMoved()) ui.dataChanged();	// (a game inside a group's tile started by its path: that group's row)
	const int sys = lib.currentShelf();
	if (sys >= 0 && sys < lib.systemCount() && lib.system(sys).app) ui.setHome(sys);
	else ui.setLibrary(sys, game);
}

// a favourite starred or unstarred: once the shelf shows, the Favorites collection and the favourite systems are put
// right, and the cursor stays on the system it was on
template <class U> static bool rearrange(Host& lib, U& ui)
{
	if (!lib.favouritesChanged() || ui.view() != rnds::UI::HOME) return false;
	int at = ui.systemIndex();
	std::string id = at >= 0 && at < lib.systemCount() ? lib.shelf(at).def.id : "";
	lib.arrange();
	int to = 0;
	for (int i = 0; i < lib.systemCount(); i++)
		if (lib.shelf(i).def.id == id) to = i;
	ui.dataChanged();
	ui.setHome(to);
	return true;
}

// A group's tile (Arcade: systems.conf's group =, library.h) never shows a list of its own: opened (A, a tap, a
// layout theme's "open") the row shows its systems instead; X (Resume, its chip) opens that row on the system of the
// tile's last game and resumes it there, so the game ends back in that system's list as it would from its own tile.
// Called after each press and touch; true when it opened one
template <class U> static bool openGroup(Host& lib, U& ui)
{
	int sys = lib.takeGroupResume();
	const bool resume = sys >= 0;
	if (!resume && ui.view() == rnds::UI::LIBRARY && lib.isGroupTile(lib.currentShelf())) sys = lib.currentShelf();
	if (sys < 0) return false;
	const int at = lib.enterGroup(sys, resume);
	if (at < 0) return false;
	ui.dataChanged();
	ui.setHome(at);
	logf("group %s: %d systems, on %s", lib.openGroup().c_str(), lib.systemCount(), lib.shelf(at).def.id.c_str());
	if (resume) ui.press(rnds::UI::X);
	return true;
}

// B on a group's row: the home row again, on the group's tile
template <class U> static bool closeGroup(Host& lib, U& ui)
{
	if (lib.openGroup().empty() || ui.view() != rnds::UI::HOME) return false;
	const std::string g = lib.openGroup();
	const int at = lib.leaveGroup(ui.systemIndex());
	ui.dataChanged();
	ui.setHome(at);
	logf("group %s closed: the home row, tile %d", g.c_str(), at);
	return true;
}

// ---- games copied onto the card while the menu runs (file sharing) ------------------------------------------------
// inotify on the ROM folders; the library is read again once the copying has been quiet for 2 s, and only while the
// menu shows its home screen (a game list under the cursor isn't reshuffled)
struct RomWatch
{
	int fd = -1;
	double due = 0;
	std::map<int, std::string> dirOf;	// each watch's folder
	static constexpr uint32_t EVENTS = IN_CREATE | IN_DELETE | IN_MOVED_FROM | IN_MOVED_TO | IN_CLOSE_WRITE;
	void add(const std::string& d)
	{
		int wd = inotify_add_watch(fd, d.c_str(), EVENTS);
		if (wd >= 0) dirOf[wd] = d;
	}
	void watch(const std::vector<std::string>& dirs)
	{
		if (fd < 0) fd = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
		if (fd < 0) return;
		for (auto& d : dirs) add(d);	// a folder that isn't there yet is caught by its parent's watch, then added here
	}
	void read(double now)
	{
		alignas(inotify_event) char buf[4096];
		bool any = false;
		for (ssize_t n; (n = ::read(fd, buf, sizeof buf)) > 0;)
		{
			// a folder made or moved in (a game folder copied over file sharing): watched at once, so the games
			// copied into it afterwards are seen too (the rescan 2 s after the folder came may find it still empty)
			for (char* p = buf; p < buf + n;)
			{
				auto* e = (inotify_event*)p;
				auto it = dirOf.find(e->wd);
				if (e->mask & IN_IGNORED)
				{
					if (it != dirOf.end()) dirOf.erase(it);
					p += sizeof(inotify_event) + e->len;
					continue;
				}
				if (!(e->mask & (EVENTS | IN_Q_OVERFLOW)))
				{
					p += sizeof(inotify_event) + e->len;
					continue;
				}
				any = true;
				if (it != dirOf.end())
				{
					changed.insert(it->second);
				}
				if ((e->mask & IN_ISDIR) && (e->mask & (IN_CREATE | IN_MOVED_TO)) && e->len && it != dirOf.end() && e->name[0] != '.')
					add(it->second + "/" + e->name);
				// what started a new wait, in the log (the owner saw "Looking for games" after every game and
				// nothing here showed why)
				if (due == 0 && !logged && it != dirOf.end())
				{
					logf("games folder changed: %s/%s (mask 0x%x)", it->second.c_str(), e->len ? e->name : "", e->mask);
					logged = true;
				}
				p += sizeof(inotify_event) + e->len;
			}
		}
		if (any) due = now + 2000;
	}
	bool logged = false;	// this wait's first change logged
	std::set<std::string> changed;	// the folders changed since the last rescan (systems.conf's "changed" commands)
	// systems.conf's "changed" commands: in the background, detached from the menu
	static void run(const std::vector<std::string>& cmds, const char* why)
	{
		for (auto& cmd : cmds)
		{
			logf("%s: %s", why, cmd.c_str());
			if (system(("( " + cmd + " ) </dev/null >/dev/null 2>&1 &").c_str()) != 0) {}
		}
	}
};

// ---- boot timing: seconds since the kernel started, for logs/boot.txt (rcS gathers /run/banana/boot-times) ------
static void bootMark(const char* what)
{
	timespec t;
	clock_gettime(CLOCK_BOOTTIME, &t);
	double s = t.tv_sec + t.tv_nsec / 1e9;
	logf("%s at %.2f s after the kernel started", what, s);
	if (FILE* f = fopen("/run/banana/boot-times", "a")) { fprintf(f, "%-28s %6.2f s\n", what, s); fclose(f); }
}

// ---- the low-battery notice ---------------------------------------------------------------------------------------
// At 20% (the LED turns red), 15%, 10%, 5% (it blinks) and each percent below, on the battery (as Android warns): a
// banner at the top for 5 s, which any button hides. Each step once, until the charger has been on; during a RetroArch
// game on the game panel, during another game when the menu is back. bananad does the
// shutting down (battery_shutdown_percent); this only says it is coming.
struct LowBattery
{
	int shownStep = 101, percent = -1;
	double until = 0;
	std::string title, body;

	bool showing(double now) const { return until > now; }
	// true when the notice came or went
	bool check(const Library::Power& p, int shutdownAt, double now)
	{
		if (p.percent < 0) return false;
		if (p.charging)
		{
			shownStep = 101;
			return hide(now);
		}
		int step = p.percent <= 5 ? std::max(1, p.percent) : p.percent <= 10 ? 10 : p.percent <= 15 ? 15 : p.percent <= 20 ? 20 : 0;
		if (!step || step >= shownStep) return false;
		shownStep = step;
		percent = p.percent;
		until = now + 5000;
		std::string off = std::to_string(shutdownAt) + "%";
		if (step <= 5)
		{
			title = "Battery nearly empty: " + std::to_string(percent) + "%";
			body = "Save your game now. At " + off + " Banana closes it and shuts down.";
		}
		else
		{
			title = "Battery low: " + std::to_string(percent) + "%";
			body = step == 10 ? "Plug in the charger soon. At " + off + " Banana closes the game and shuts down."
				: "Time to find the charger.";
		}
		return true;
	}
	bool hide(double now)
	{
		bool was = showing(now);
		until = 0;
		return was;
	}
};

// Bshare's news (its helper's files, settings_bshare.cpp): a device asking to send, a transfer done or declined;
// shown as the battery's notice is (the banner at the top, 4 s, any press hides it), looked at once a second
struct BshareNotice
{
	std::string title, body;
	int sign = 1;			// Settings::banner's
	uint32_t accent = 0x6ad07a;
	double until = 0, lookedAt = -1e9;
	std::string bsReq, bsRecv = "?", bsSend = "?";	// the request, receive and send, as last read ("?": not yet)
	std::string ptSeen = "?";	// Parental controls' play time notice (bananad's), as last read ("?": not yet)
	bool showing(double now) const { return until > now; }
	bool hide(double now) { bool was = showing(now); until = 0; return was; }
	void show(const std::string& t, const std::string& b, int sg, uint32_t acc, double now)
	{
		title = t; body = b; sign = sg; accent = acc; until = now + 4000;
	}
	// Parental controls' daily play time: what bananad says ("left <minutes>", "up"), and a game asked for once it's up
	void showPlaytime(const std::string& what, int minutes, double now)
	{
		if (what == "left")
			show(minutes == 1 ? "1 minute of play left" : std::to_string(minutes) + " minutes of play left",
				"The game closes when time is up.", 2, 0xffb340, now);
		else show("Play time is up for today", "Play can resume tomorrow.", 2, 0xffb340, now);
		until = now + 6000;
	}
	// true when a new one came
	bool check(double now)
	{
		if (now - lookedAt < 1000) return false;
		lookedAt = now;
		bool came = false;
		// Parental controls: bananad's word on the daily play time (/run/banana/playtime-notice: "left <minutes> <when>",
		// "up <when>"; the time makes each one new)
		{
			std::ifstream f("/run/banana/playtime-notice");
			std::string pt;
			std::getline(f, pt);
			if (pt != ptSeen)
			{
				std::istringstream in(pt);
				std::string what;
				int minutes = 0;
				in >> what >> minutes;
				if (ptSeen != "?" && (what == "left" || what == "up")) { showPlaytime(what, minutes, now); came = true; }
				ptSeen = pt;
			}
		}
		const char* run = getenv("BSHARE_RUN");
		std::string dir = run && *run ? run : "/run/banana";
		auto read = [&](const char* n) { std::ifstream f(dir + "/" + n); std::stringstream s; s << f.rdbuf(); return s.str(); };
		auto cols = [](const std::string& l) { std::vector<std::string> c; std::stringstream s(l); std::string x; while (std::getline(s, x, '\t')) c.push_back(x); return c; };
		std::string req = read("bshare-request");
		if (req != bsReq)
		{
			std::string from, n;
			std::stringstream in(req);
			std::string l;
			while (std::getline(in, l)) { auto c = cols(l); if (c.size() >= 2 && c[0] == "from") from = c[1]; if (c.size() >= 2 && c[0] == "files") n = c[1]; }
			if (!req.empty()) { show(from + " wants to send " + n + (n == "1" ? " file" : " files"), "Open Bshare to accept.", 3, 0x4a9bff, now); came = true; }
			bsReq = req;
		}
		std::string rc = read("bshare-receive");
		if (rc != bsRecv)
		{
			auto c = cols(rc.substr(0, rc.find('\n')));
			if (bsRecv != "?" && c.size() >= 7 && (c[0] == "done" || c[0] == "partly"))
			{
				show("Received " + c[2] + (c[2] == "1" ? " file" : " files") + " from " + c[1],
					c[6] == "received" ? "In banana/received." : c[6] == "games" || c[6] == "both" ? "Games went into their system's folder." : "In " + c[6] + ".", 1, 0x6fdc87, now);
				came = true;
			}
			bsRecv = rc;
		}
		std::string sc = read("bshare-send");
		if (sc != bsSend)
		{
			auto c = cols(sc.substr(0, sc.find('\n')));
			if (bsSend != "?" && c.size() >= 4 && c[0] == "done") { show("Sent " + c[3] + (c[3] == "1" ? " file" : " files") + " to " + c[1], "", 1, 0x6fdc87, now); came = true; }
			if (bsSend != "?" && c.size() >= 2 && c[0] == "declined") { show(c[1] + " said no", "Nothing was sent.", 2, 0xffb340, now); came = true; }
			bsSend = sc;
		}
		return came;
	}
};

// Files' downloads and unpackings (banana-fetch's runner, settings_servers.cpp): a job finished, said whatever the menu
// shows, as Bshare's news is (the banner at the top, 4 s, any press hides it). The runner says so in
// /run/banana/fetch.finished, which the launch watch hears; the finished jobs not seen yet are counted (the first look
// only notes the ones there already: a job finished before the menu started isn't news)
struct FetchNotice
{
	std::string title, body;
	int sign = 1;
	uint32_t accent = 0x6ad07a;
	double until = 0;
	std::set<std::string> seen;
	bool looked = false;
	bool added = false;	// the last check's jobs brought files (downloaded or unpacked): new games, maybe
	bool showing(double now) const { return until > now; }
	bool hide(double now) { bool was = showing(now); until = 0; return was; }
	// true when a job finished since the last look
	bool check(const std::string& data, double now)
	{
		std::vector<std::string> done = fetch::finishedJobs(fetch::Paths::fromEnv(data).jobs());
		bool first = !looked;
		looked = true;
		fetch::Status st;
		int jobs = 0, unpacks = 0;
		std::string name;
		for (auto& f : done)
		{
			if (!seen.insert(f).second || first) continue;
			fetch::Job j;
			if (!fetch::readJob(f, j)) continue;
			fetch::Status s = fetch::summary(j, fetch::readOutcomes(f + ".done"));
			st.downloaded += s.downloaded;
			st.unpacked += s.unpacked;
			st.packed += s.packed;
			st.failed += s.failed;
			name = j.title;
			jobs++;
			if (j.server.empty()) unpacks++;
		}
		added = st.downloaded + st.unpacked > 0;
		if (!jobs) return false;
		std::string what;
		auto part = [&](int n, const char* word) { if (n > 0) what += (what.empty() ? "" : ", ") + std::to_string(n) + " " + word; };
		part(st.downloaded, "downloaded");
		part(st.unpacked, "unpacked");
		part(st.packed, "left packed");
		part(st.failed, "failed");
		std::string kind = unpacks == jobs ? "Unpacked" : "Downloaded";
		title = (jobs > 1 ? std::to_string(jobs) + " jobs done" : name) + (st.failed ? ": not all of it" : "");
		body = (what.empty() ? "Nothing new" : what) + ". In Files.";
		// (an unpacking's title says it already: "Unpack Delta.zip")
		if (!st.failed && jobs == 1) title = unpacks ? "Unpacked" + (name.compare(0, 7, "Unpack ") == 0 ? name.substr(6) : ": " + name) : kind + ": " + name;
		sign = st.failed ? 2 : 1;
		accent = st.failed ? 0xffb340 : 0x6fdc87;
		until = now + 4000;
		return true;
	}
};

// ---- the system's notifications -----------------------------------------------------------------------------------
// What changed that is worth a word, shown as Bshare's news is (the banner at the top, 4 s, any press hides it): Wi-Fi
// connected, Bluetooth headphones connected or gone, the flight recorder on. Looked at once a second; a newer one
// replaces the one showing. Not said: what a sleep does by itself (the Wi-Fi going and coming back within two minutes
// awake, the headphones' hold through a sleep: bananad's /run/banana/bt/hold).
struct EventNotice
{
	std::string title, body;
	int sign = 1;			// Settings::banner's
	uint32_t accent = 0x6ad07a;
	double until = 0, lookedAt = -1e9, wifiDownAt = -1e9;
	int recording = -1, wifi = -1, bt = -1;	// (-1: not looked at yet)
	bool btHeld = false;	// the headphones gone for a sleep: their coming back isn't news
	bool showing(double now) const { return until > now; }
	bool hide(double now) { bool was = showing(now); until = 0; return was; }
	void show(const std::string& t, const std::string& b, int sg, uint32_t acc, double now)
	{
		title = t; body = b; sign = sg; accent = acc; until = now + 4000;
	}
	static std::string address()
	{
		std::string a;
		ifaddrs* ifs = nullptr;
		if (getifaddrs(&ifs) != 0) return a;
		for (ifaddrs* i = ifs; i && a.empty(); i = i->ifa_next)
			if (i->ifa_addr && i->ifa_addr->sa_family == AF_INET && i->ifa_name && !strcmp(i->ifa_name, "wlan0"))
			{
				char b[INET_ADDRSTRLEN] = "";
				inet_ntop(AF_INET, &((sockaddr_in*)i->ifa_addr)->sin_addr, b, sizeof b);
				a = b;
			}
		freeifaddrs(ifs);
		return a;
	}
	// true when a new one came
	bool check(double now)
	{
		if (now - lookedAt < 1000) return false;
		lookedAt = now;
		bool came = false;
		int rec = access("/run/banana/recording", F_OK) == 0;
		if (rec != recording)
		{
			if (rec) { show("Flight recorder on", "Hold Select for 2 seconds to mark a moment.", 3, 0xff5a4f, now); came = true; }
			recording = rec;
		}
		std::string op;
		{ std::ifstream f("/sys/class/net/wlan0/operstate"); std::getline(f, op); }
		int up = op == "up";
		if (up != wifi)
		{
			if (up && wifi >= 0 && now - wifiDownAt > 120000)
			{
				std::string a = address();
				show("Wi-Fi connected", a.empty() ? "" : "Address " + a, 1, 0x5ac8fa, now);
				came = true;
			}
			if (!up) wifiDownAt = now;
			wifi = up;
		}
		int head = access("/run/banana/bt/audio", F_OK) == 0;
		if (head != bt)
		{
			bool held = access("/run/banana/bt/hold", F_OK) == 0;
			if (bt >= 0 && head && !btHeld) { show("Bluetooth headphones connected", "The sound plays through them.", 1, 0x5ac8fa, now); came = true; }
			if (bt >= 0 && !head && !held) { show("Bluetooth headphones disconnected", "The sound is back on the speakers.", 2, 0xffb340, now); came = true; }
			btHeld = !head && held;
			bt = head;
		}
		return came;
	}
};

static int shutdownPercent(const std::string& data)
{
	return atoi(getConfValue(data + "/bananad.conf", "battery_shutdown_percent",
		getConfValue("/etc/banana/bananad.conf", "battery_shutdown_percent", "3")).c_str());
}

// a game in the library by its path, launched as A on it in its own system's shelf would (false: not in the library)
static bool launchPath(Host& lib, const std::string& want)
{
	for (int s = 0; s < lib.shelfCount(); s++)
		for (int i = 0; i < (int)lib.shelf(s).games.size(); i++)
			if (lib.shelf(s).games[i].path == want && !lib.shelf(s).favorites) { const int row=lib.focusGame(s,want);if(row<0)return false;lib.launch(row);return true; }
	return false;
}

// a game's title in the library by its path (its file's name, without the extension, when it isn't there)
static std::string gameTitle(Host& lib, const std::string& path)
{
	for (int s = 0; s < lib.shelfCount(); s++)
		for (auto& g : lib.shelf(s).games)
			if (g.path == path && !g.title.empty()) return g.title;
	std::string n = path.substr(path.find_last_of('/') + 1);
	return n.substr(0, n.find_last_of('.'));
}

// Settings > Sleep & power > Power off after sleeping: bananad saved the game's resume state and shut the handheld
// down, naming the game in banana/resume-boot ("rom=", "emulator=" lines). It starts again once, at this boot: the
// marker goes first (a game that fails at once isn't started at every boot), and once (/run/banana/resume-once) names
// it for its launcher, which loads the resume state then, Quick resume on or off. (once null: the headless test.)
// A game on the second SD card isn't in the library yet at boot (bananad's sd2 mounts it beside the menu's start: QA
// #8, back on the home row): it is kept in later and tried again after each new read of the games, for 30 s or until
// a press (the menu is someone's by then).
struct ResumeLater
{
	std::string rom, emu;
	double until = 0;	// (0: nothing waiting)
	double next = 0;	// the next look for its file
};

static bool resumeLaunch(Host& lib, const std::string& rom, const std::string& emu, const char* once)
{
	if (once) std::ofstream(once) << rom << "\n";
	if (launchPath(lib, rom)) { logf("resume after power-off: %s (%s)", rom.c_str(), emu.c_str()); return true; }
	if (once) unlink(once);
	return false;
}

static void resumeAfterPoweroff(Host& lib, const std::string& data, const char* once, ResumeLater* later = nullptr, double now = 0)
{
	const std::string path = data + "/resume-boot";
	std::string rom, emu, ln;
	{
		std::ifstream f(path);
		if (!f) return;
		while (std::getline(f, ln))
		{
			if (ln.compare(0, 4, "rom=") == 0) rom = ln.substr(4);
			else if (ln.compare(0, 9, "emulator=") == 0) emu = ln.substr(9);
		}
	}
	unlink(path.c_str());
	sync();
	if (rom.empty() || resumeLaunch(lib, rom, emu, once)) return;
	if (later && rom.compare(0, 9, "/run/sd2/") == 0)
	{
		*later = { rom, emu, now + 30000 };
		logf("resume after power-off: %s is on the second SD card, waiting for its games", rom.c_str());
	}
	else logf("resume after power-off: no game at %s", rom.c_str());
}

// ---- headless: the same UI rendered to PNGs, for tests and screenshots ------------------------------------------
// a game deleted on its page (Settings::DELETED): the card read again, back in the same system's list on the game
// after it (the home row when that list is now empty), and what went in the log
template <class U> static void afterDelete(Host& lib, U& ui, const std::vector<std::string>& gone)
{
	std::string id = lib.systemCount() ? lib.shelf(ui.systemIndex()).def.id : "";
	int g = ui.gameIndex();
    const auto folder=lib.folderScope();
	for (auto& f : gone) logf("deleted %s", f.c_str());
	lib.scan();
	ui.dataChanged();
	for (int i = 0; i < lib.systemCount(); i++)
		if (lib.shelf(i).def.id == id)
		{
			lib.setFolder(i,folder);int n=lib.gameCount();
            if(n==0 && !lib.folderScope().empty()){ui.setLibrary(i,0);return;}
			if (n > 0) { ui.setLibrary(i, std::min(std::max(0, g), n - 1)); logf("deleted: %s's list again, %d games", id.c_str(), n); return; }
			ui.setHome(i);
			logf("deleted: %s's last game, the home row", id.c_str());
			return;
		}
	ui.setHome(0);
}

// the games with a cover, of all the games on the shelves (each once: a favourite is in its system too), for the setup's
// Box art slide
static std::pair<int, int> artCount(Host& lib)
{
	std::set<std::string> all, have;
	for (int i = 0; i < lib.shelfCount(); i++)
		for (auto& g : lib.shelf(i).games) { all.insert(g.path); if (!g.box.empty()) have.insert(g.path); }
	return { (int)have.size(), (int)all.size() };
}

// the systems for Settings > Display & sound > Shown systems (id, name), from systems.conf
static std::vector<std::pair<std::string, std::string>> shelfSystems(const Host& lib)
{
	std::vector<std::pair<std::string, std::string>> r;
	for (auto& d : lib.systemDefs()) r.push_back({ d.id, platformLabel(d) });
	return r;
}
// the systems with games on the home row (Scrape artworks > Systems lists them)
static std::set<std::string> gameSystems(Host& lib)
{
	std::set<std::string> r;
	for (int i = 0; i < lib.systemCount(); i++) if (!lib.shelf(i).games.empty()) r.insert(lib.shelf(i).def.id);
	return r;
}

// a change in Shown systems (Settings::SHELVES): the home row read again, on the same system when it is still there
template <class U> static void afterShelves(Host& lib, U& ui)
{
	std::string id = lib.systemCount() ? lib.shelf(ui.systemIndex()).def.id : "";
	lib.scan();
	ui.dataChanged();
	int at = 0;
	for (int i = 0; i < lib.systemCount(); i++) if (lib.shelf(i).def.id == id) at = i;
	ui.setHome(at);
	logf("shown systems: %d on the home row", lib.systemCount());
}

// the recorder: the menu's screen when it changes (home, a system's library, a game being started)
template <class U> static void recordView(U& ui, Host& lib)
{
	static int lastView = -1, lastSys = -1;
	int v = (int)ui.view(), sys = ui.systemIndex();
	if (v == lastView && (v != rnds::UI::LIBRARY || sys == lastSys)) return;
	lastView = v; lastSys = sys;
	std::string name = sys >= 0 && sys < lib.systemCount() ? lib.shelf(sys).def.name : std::string("?");
	if (v == rnds::UI::HOME) recordEvent("menu", "home");
	else if (v == rnds::UI::LIBRARY) recordEvent("menu", "library: %s", name.c_str());
	else if (ui.gameIndex() >= 0) recordEvent("menu", "starting: %s (%s)", lib.gameAt(ui.gameIndex()).title.c_str(), name.c_str());
}

// the headless test's BananaDS (ndsoverlay below): the companion overlay's presenter in a child process, by bovl.h alone
// as BananaDS's compoverlay.cpp does it: it waits for the icon, opens, takes the first picture, drags a finger over the
// page and takes the next one by its changed part, then a tap on the page's own Back to game must ask for the close.
// The pictures: <out>ndsoverlay-{icon,open,drag}.png. 0 when everything held
static int ndsPresenterTest(const std::string& file, const std::string& out, bool pages = false)
{
	auto fail = [](const char* why) { fprintf(stderr, "ndsoverlay presenter: FAIL %s\n", why); return 1; };
	bovl_shm* s = nullptr;
	if (bovl_attach(file.c_str(), &s) != 0) return fail("no file");
	bovl_presenter_ready(s, 1);
	const int W = (int)s->width, H = (int)s->height;
	auto wait = [](const std::function<bool()>& f, int ms) { for (int i = 0; i < ms / 5; i++) { if (f()) return true; usleep(5000); } return f(); };
	auto png = [&](const std::string& name, const uint16_t* px, int w, int h, int stride)
	{
		std::vector<uint8_t> rgb((size_t)w * h * 3);
		for (int y = 0; y < h; y++)
			for (int x = 0; x < w; x++)
			{
				const uint16_t v = px[(size_t)y * stride + x];
				uint8_t* d = &rgb[((size_t)y * w + x) * 3];
				d[0] = (uint8_t)((v >> 11) << 3 | (v >> 13)); d[1] = (uint8_t)(((v >> 5) & 63) << 2 | ((v >> 9) & 3)); d[2] = (uint8_t)((v & 31) << 3 | ((v >> 2) & 7));
			}
		stbi_write_png((out + name).c_str(), w, h, 3, rgb.data(), w * 3);
	};
	// the icon (over mid-grey, as on a game)
	static bovl_icon ic;
	uint32_t iseq = 0;
	if (!wait([&] { return bovl_icon_read(s, &iseq, &ic) == 1 && ic.on; }, 3000)) return fail("no icon");
	if (!ic.w || !ic.h || (!pages && ic.badge != 2) || ic.corner != BOVL_CORNER_TR) return fail("the icon's fields");
	{
		// a tap counts 4 mm past the plate (the picture's inner sides hold the badge's 9 px of the look past it): the panels
		// are 81 mm (640 px) and 87 mm (1024 px) wide
		const double mm = (ic.slop + std::lround(9 * H / 480.0)) / (W / (W >= 1024 ? 87.0 : 81.0));
		if (mm < 3.9) { fprintf(stderr, "ndsoverlay presenter: slop %u px = %.1f mm past the plate\n", ic.slop, mm); return fail("the icon's tap area is too small"); }
	}
	{
		std::vector<uint16_t> g(ic.w * ic.h);
		for (size_t i = 0; i < g.size(); i++)
		{
			const uint32_t p = ic.px[i], a = p >> 24, k = 255 - a;
			const uint32_t r = ((p >> 16) & 255) + 0x80 * k / 255, gg = ((p >> 8) & 255) + 0x80 * k / 255, b = (p & 255) + 0x80 * k / 255;
			g[i] = (uint16_t)((r >> 3) << 11 | (gg >> 2) << 5 | (b >> 3));
		}
		png("ndsoverlay-icon.png", g.data(), (int)ic.w, (int)ic.h, (int)ic.w);
	}
	const bovl_rect icon{ W - (int)ic.margin - (int)ic.w, (int)ic.margin, (int)ic.w, (int)ic.h };
	bovl_set_rects(s, icon, bovl_rect{ 0, 0, W, H });
	// open: the first picture made for this opening
	std::vector<uint16_t> pic((size_t)W * H, 0);
	uint64_t has = 0;
	bovl_set_open(s, 1);
	const uint32_t seq = bovl_open_seq(s);
	bovl_slot h;
	auto take = [&](uint32_t wantSeq) -> bool
	{
		const int k = bovl_claim(s, has, &h);
		if (k < 0) return false;
		const bool ok = h.open_seq == wantSeq;
		if (ok)
		{
			const bovl_rect c = bovl_changed(s, has, h.frame);
			const uint16_t* src = bovl_pixels(s, (uint32_t)k);
			for (int y = c.y; y < c.y + c.h; y++) memcpy(&pic[(size_t)y * W + c.x], &src[(size_t)y * (s->stride / 2) + c.x], (size_t)c.w * 2);
			has = h.frame;
		}
		bovl_release(s);
		return ok;
	};
	if (!wait([&] { return take(seq); }, 3000)) return fail("no picture after opening");
	png("ndsoverlay-open.png", pic.data(), W, H, W);
	size_t lit = 0;
	for (uint16_t v : pic) lit += v != 0;
	if (lit < pic.size() / 2) return fail("the picture is mostly black");
	if (pages)	// (the companion's pages: the picture is the check; Back to game in the icon's place is BananaDS's own)
	{
		bovl_set_open(s, 0);
		usleep(100000);
		bovl_detach(s);
		fprintf(stderr, "ndsoverlay presenter: pages: icon %ux%u badge %u, %d px lit\n", ic.w, ic.h, ic.badge, (int)lit);
		return 0;
	}
	const std::vector<uint16_t> opened = pic;
	// a finger down and dragged: the page draws a dot under it; the next picture comes by its changed part
	const uint32_t ms = 1000;
	bovl_touch_push(s, BOVL_TOUCH_DOWN, W / 6, H * 3 / 4, ms);
	bovl_touch_push(s, BOVL_TOUCH_MOVE, W / 5, H * 3 / 4, ms + 16);
	bovl_touch_push(s, BOVL_TOUCH_MOVE, W / 4, H * 3 / 4, ms + 32);
	const uint64_t before = has;
	if (!wait([&] { take(seq); return has > before && pic[(size_t)(H * 3 / 4) * W + W / 4] != opened[(size_t)(H * 3 / 4) * W + W / 4]; }, 3000))
		return fail("no dot under the finger");
	png("ndsoverlay-drag.png", pic.data(), W, H, W);
	if (memcmp(pic.data(), opened.data(), (size_t)W * 2 * (H / 8))) return fail("the drag changed the page's title too");	// (the counters below it change)
	bovl_touch_push(s, BOVL_TOUCH_UP, W / 4, H * 3 / 4, ms + 48);
	// the page's Back to game, left of the icon (BananaDS takes the icon's own place itself): the painter asks to close
	const int bx = icon.x - (int)(40 * H / 480.0f), by = icon.y + (int)(20 * H / 480.0f);
	bovl_touch_push(s, BOVL_TOUCH_DOWN, bx, by, ms + 100);
	bovl_touch_push(s, BOVL_TOUCH_UP, bx, by, ms + 150);
	uint32_t want = 1;
	if (!wait([&] { return bovl_take_request(s, &want) && want == 0; }, 3000)) return fail("Back to game didn't ask to close");
	bovl_set_open(s, 0);
	usleep(100000);
	bovl_detach(s);
	fprintf(stderr, "ndsoverlay presenter: icon %ux%u, pictures %llu, %d px lit\n", ic.w, ic.h, (unsigned long long)has, (int)lit);
	return 0;
}

static bool drawAzaharMigration(SoftBackend&, const Options&, bool);
// Parental controls' play time left today, over every theme's status bar (where its menu says, timeLeftAt), as the
// menu shows it: nothing with no limit
static void drawTimeLeft(Library& lib, const Menu& ui, Settings& settings)
{
	long left = lib.playLeft();
	if (left < 0) return;
	float x = 320, y = 32, room = 640;
	ui.timeLeftAt(x, y, room);
	settings.timeLeftPill((left + 59) / 60, x, y, room);
}

static int runHeadless(const Options& o, Host& lib, const std::string& variant, const std::string& theme)
{
	SoftBackend be(o.w, o.h);
	std::string layout = themePath(theme);
	std::unique_ptr<Menu> uiPtr(theme == "carts" ? (Menu*)new CartMenu(&lib, &be, o.banana + "/fonts", o.h / 480.0f)
		: isLayoutTheme(layout) ? (Menu*)new LayoutMenu(&lib, &be, layout, o.h / 480.0f, o.assets + "/fonts", o.banana + "/fonts")
		: new RndsMenu(&lib, &be, o.assets, o.h / 480.0f, variant));
	Menu& ui = *uiPtr;
	double now = 100000;
	std::stringstream ss(o.script);
	std::string cmd;
	auto settle = [&] { ui.update(now); ui.finishWork(); ui.update(now); };
	auto save = [&](int s, const std::string& path)
	{
		std::vector<uint8_t> rgb((size_t)o.w * o.h * 3);
		const uint32_t* p = be.pixels(s);
		for (size_t i = 0; i < (size_t)o.w * o.h; i++) { rgb[i * 3] = (p[i] >> 16) & 255; rgb[i * 3 + 1] = (p[i] >> 8) & 255; rgb[i * 3 + 2] = p[i] & 255; }
		return stbi_write_png(path.c_str(), o.w, o.h, 3, rgb.data(), o.w * 3) != 0;
	};
	ui.setHome(0);
	Settings settings(&be, o.assets, o.data, o.h / 480.0f, variant);
	settings.setPocketRomRoots([&lib]{return lib.roots();});
	settings.setFontDir(o.banana + "/fonts");
	settings.setVariant(theme);	// (as the handheld: a theme's look and fonts, Carts' and Glass' Inter)
	settings.thumbArgs = "--assets " + shellQuote(o.assets) + " --splash " + shellQuote(o.splash) + " --banana " + shellQuote(o.banana) +
		" --systems " + shellQuote(o.systems) + " --roms " + shellQuote(o.roms);
	settings.setSystems(shelfSystems(lib), gameSystems(lib));
	settings.setSync(true);
	settings.filesAsync = getenv("BANANA_FILES_ASYNC") != nullptr;	// (Files' job page and Stop: the sleep and filesdone ops)
	settings.setLibraryPaths(o.systems, o.roms);
	settings.log = [](const std::string& m) { logf("%s", m.c_str()); };
	settings.searchCount = [&](const std::string& q) { return lib.countMatches(q); };
	settings.allGames = [&]() { return lib.allGames(); };
	settings.artCount = [&] { return artCount(lib); };
	LowBattery low;
	FetchNotice fetchNotice;
	fetchNotice.check(o.data, now);	// (the jobs finished before: not news)
	int looking = 0;	// "looking 1|2|0": the games-being-read pop-up as the device shows it (a change waiting, the second card)
	std::string levelLabel;
	int levelPercent = 0;
	be.overlay = [&](int screen)
	{
		if (screen == 0 && !settings.isOpen()) drawTimeLeft(lib, ui, settings);
		if (screen == 0 && !levelLabel.empty()) settings.level(levelLabel, levelPercent);
		else if (screen == 0 && low.showing(now)) settings.notice(low.title, low.body, low.percent);
		else if (screen == 0 && fetchNotice.showing(now)) settings.banner(fetchNotice.title, fetchNotice.body, fetchNotice.sign, fetchNotice.accent);
		else if (screen == 0 && looking) settings.popup(looking == 2 ? "Reading the second SD card" : "Looking for games",
			looking == 2 ? "Its games join the list in a moment" : "The game list is updated in a moment");
	};
	int lastLaunch = -1;	// (the headless "gameend": the game the last launch started)
	while (std::getline(ss, cmd, ';'))
	{
		std::stringstream cs(cmd);
		std::string op;
		cs >> op;
		ui.update(now);
		// home <place>: the row on that tile (its place, or its system's id)
		if (op == "home")
		{
			std::string sys; int s = 0; cs >> sys;
			if (!sys.empty() && isdigit((unsigned char)sys[0])) s = atoi(sys.c_str());
			else for (int i = 0; i < lib.systemCount(); i++) if (lib.shelf(i).def.id == sys) s = i;
			ui.setHome(s);
		}
		else if (op == "level") { std::string l; int p = 0; cs >> l >> p; levelLabel = l == "off" ? "" : l; levelPercent = p; }
		else if (op == "homeid")
		{
			// homeid <system id>: the shelf on that system's tile (one whose place depends on the card's games); an app's
			// (files, bshare): the Apps tile's list, on that app, so A starts it
			std::string id; cs >> id;
			int at = -1;
			for (int i = 0; i < lib.systemCount(); i++) if (lib.shelf(i).def.id == id) at = i;
			if (at >= 0) { ui.setHome(at); logf("homeid %s: tile %d", id.c_str(), at); }
			else
			{
				for (int i = 0; i < lib.systemCount() && at < 0; i++)
					if (lib.shelf(i).apps)
						for (size_t k = 0; k < lib.shelf(i).appDefs.size(); k++)
							if (lib.shelf(i).appDefs[k].id == id) { at = i; lib.openLibrary(i); ui.setLibrary(i, (int)k); logf("homeid %s: app %zu on the Apps tile %d", id.c_str(), k, i); break; }
				if (at < 0) { logf("homeid %s: not on the shelf", id.c_str()); return 2; }
			}
		}
        else if(op=="romlist") {
            logf("romlist scope=%s rows=%d",lib.folderScope().c_str(),lib.gameCount());
            for(int i=0;i<lib.gameCount();i++)logf("romrow %d folder=%d title=%s rel=%s box=%s",i,lib.isFolder(i),lib.gameAt(i).title.c_str(),lib.gameAt(i).rel.c_str(),lib.gameAt(i).box.c_str());
        }
        else if(op=="romquery") {
            std::string q;std::getline(cs>>std::ws,q);lib.setSearch(q);ui.dataChanged();
            const int shelf=lib.searchShelf();if(shelf>=0){lib.openLibrary(shelf);ui.setLibrary(shelf,0);}else ui.setHome(0);
        }
		// lib <system> <game>: a system's list (its place on the row, or its id: nds, gba, recently-played, storeapps)
		else if (op == "lib")
		{
			std::string sys; int s = 0, g = 0; cs >> sys >> g;
			if (!sys.empty() && isdigit((unsigned char)sys[0])) s = atoi(sys.c_str());
			else
			{
				// (a system inside a group's tile: that group's row first)
				s = -1;
				for (int i = 0; i < lib.shelfCount(); i++) if (lib.shelf(i).def.id == sys && !lib.shelf(i).favorites) s = i;
				if (s < 0) for (int i = 0; i < lib.shelfCount(); i++) if (lib.shelf(i).def.id == sys) s = i;	// a collection (Favorites)
				if (s >= lib.systemCount()) { s = lib.reveal(s); lib.takeRowMoved(); ui.dataChanged(); }
			}
			if (s < 0 || s >= lib.systemCount()) { logf("lib %s: not on the shelf", sys.c_str()); return 2; }
			lib.openLibrary(s); ui.setLibrary(s, g);
		}
		else if(op=="mddual-test-helper") {std::string path; std::getline(cs>>std::ws,path);lib.mdDualTestExecutable(path);}
        else if(op=="mddual-wait") {
            for(int i=0;i<lib.gameCount();i++) (void)lib.game(i);
            for(int n=0;n<400&&lib.mdDualBusy();n++) usleep(10000);
            if(lib.mdDualBusy()) {logf("MD dual QA timed out");return 2;}
            ui.dataChanged();
            for(int i=0;i<lib.gameCount();i++) { auto g=lib.game(i); logf("MD dual QA row %d badge=%s",i,g.dualBadge.c_str()); }
        }
        else if (op == "games")
		{
			// games <system id>: that system's entries as the card has them ("@sd2/" before the second card's)
			std::string id, all; cs >> id;
			int at = -1;
			for (int i = 0; i < lib.shelfCount(); i++) if (lib.shelf(i).def.id == id && !lib.shelf(i).favorites) at = i;
			if (at >= 0) for (auto& g : lib.shelf(at).games) all += " [" + g.rel + "]";
			logf("games %s:%s", id.c_str(), at < 0 ? " not on the shelf" : all.c_str());
		}
        else if(op=="gba-options-check") {
            const std::string folder=o.headless+"roms/gba/";
            const std::string dual=folder+"Dual.gba", plain=folder+"Plain.gba";
            if(!settings.gbaOptionsCheck(dual,plain)) {logf("FAIL GBA global settings / per-game choices");return 2;}
            const auto conf=readSettings(o.data);
            const std::string regular="/usr/libexec/banana/run-retroarch gpsp %ROM%";
            const std::string store=gbarun::installed(o.data)+"/banana-play.sh %ROM%";
            if(gbaRunFor(settings,conf,o.data,o.systems,dual,store).find("run-retroarch")==std::string::npos) return 2;
            if(gbaRunFor(settings,conf,o.data,o.systems,plain,store).find("/launch.sh")==std::string::npos) return 2;
            if(gbaRunFor(settings,conf,o.data,o.systems,folder+"OtherPlain.gba",store).find("run-retroarch")==std::string::npos) return 2;
            if(gbaRunFor(settings,conf,o.data,o.systems,folder+"OtherDual.gba",regular).find("/launch.sh")==std::string::npos) return 2;
            logf("PASS GBA DS native global prefs, all cores per game, explicit core and unsupported fallbacks");
        }
		// gbarun <rom>: the line a Game Boy Advance game would start with (gbarun.h), the shelf's [gba] line as the list's
		else if (op == "gbarun")
		{
			std::string rom; std::getline(cs >> std::ws, rom);
			int at = -1;
			for (int i = 0; i < lib.systemCount(); i++) if (lib.shelf(i).def.id == "gba") at = i;
			if (at < 0) { logf("gbarun: no gba system"); return 2; }
			logf("gbarun %s: %s", rom.c_str(), gbaRunFor(settings, readSettings(o.data), o.data, o.systems, rom, lib.shelf(at).def.run).c_str());
		}
		// gameend [seconds]: the last launched game (or app) has ended, the menu back as runGame brings it back; with
		// seconds, its play recorded as runGame records it (playstats.tsv)
		else if (op == "gameend")
		{
			if (lastLaunch < 0) { logf("gameend: nothing was launched"); return 2; }
			long secs = 0;
			if (cs >> secs) recordPlay(lib, o.data, lastLaunch, secs, -1, 0);
			backFromGame(lib, ui, lastLaunch);
			ui.update(now);
			logf("gameend: view %d sys %d game %d (%s)", (int)ui.view(), ui.systemIndex(), ui.gameIndex(),
				ui.systemIndex() >= 0 && ui.systemIndex() < lib.systemCount() ? lib.shelf(ui.systemIndex()).def.id.c_str() : "-");
			lastLaunch = -1;
		}
		// ended <game>: the program started from the open shelf has ended (what the handheld's loop does then)
		// gameclose: the game panel's game has ended (what runGame does with the panel then)
		else if (op == "gameclose") { settings.gameClose(); logf("gameclose"); }
		else if (op == "ended") { int g = 0; cs >> g; backFromGame(lib, ui, g); logf("ended: view %d sys %d", (int)ui.view(), ui.systemIndex()); }
		else if (op == "wait") { double ms = 0; cs >> ms; now += ms; }
		// sleep <ms>: as wait, but the time really passes (a helper process working meanwhile: the update download)
		else if (op == "sleep") { double ms = 0; cs >> ms; usleep((useconds_t)(ms * 1000)); now += ms; settings.update(now); }
		else if (op == "levels") logf("levels: %s", settings.levelsLine().c_str());	// the Volume and brightness rows' steps
		else if (op == "upstate") { settings.update(now); logf("upstate: %s", settings.updateState().c_str()); }
		// type <text>: typed on the open keyboard at once (the rest of the command, spaces too; never logged)
		else if (op == "type") { std::string t; std::getline(cs >> std::ws, t); settings.typeText(t); }
		else if (op == "resumeboot") { ResumeLater later; resumeAfterPoweroff(lib, o.data, nullptr, &later, now); }	// as at boot after Power off after sleeping
		// filesdone: real time until Files' job on its thread (BANANA_FILES_ASYNC) is over, 30 s at most; the update
		// after this command tells its outcome
		else if (op == "filesdone") { for (int i = 0; i < 3000 && settings.filesWorking(); i++) usleep(10000); }
		// fetchdone: banana-fetch's runner said a job finished (fetch.finished), as the device's loop hears of it
		else if (op == "fetchdone")
		{
			if (fetchNotice.check(o.data, now))
			{
				logf("notice: %s: %s", fetchNotice.title.c_str(), fetchNotice.body.c_str());
				settings.offerSd2Roms();
				if (fetchNotice.added && settings.artForNewGames()) logf("box art: fetching for the new games");
			}
		}
		// followart: the menu's loop with Settings closed, as the handheld runs it - the box art fetch followed, and
		// the library read again when it is done (the device logs the same line there)
		else if (op == "followart")
		{
			settings.followArt(now);
			if (settings.takeLibraryChanged()) logf("box art: done, the library again");
		}
		else if (op == "battery")
		{
			// battery <percent> [charging]: what /sys would say from now on
			std::string ch;
			cs >> lib.testPower.percent >> ch;
			lib.testPower.charging = ch == "charging";
			if (low.check(lib.power(), shutdownPercent(o.data), now)) logf("battery %d%%: notice %s", lib.testPower.percent, low.showing(now) ? low.title.c_str() : "hidden");
		}
		else if (op == "looking") { cs >> looking; ui.update(now); ui.render(); logf("looking %d", looking); }
		else if (op == "press")
		{
			std::string b; cs >> b;
			static const std::map<std::string, Key> keys = { { "left", Key::LEFT }, { "right", Key::RIGHT }, { "up", Key::UP }, { "down", Key::DOWN },
				{ "a", Key::A }, { "b", Key::B }, { "x", Key::X }, { "y", Key::Y }, { "l", Key::L }, { "r", Key::R }, { "start", Key::START }, { "select", Key::SELECT } };
			rnds::UI::Button btn;
			// L2 and R2: the theme's own when it maps them, else L and R (as the handheld's buttons in handle)
			bool namedUsed = false;
			if ((b == "l2" || b == "r2") && !settings.isOpen() && ui.pressNamed(b, &namedUsed))
			{
				recordView(ui, lib);
				logf("press %s: %s, view %d sys %d game %d", b.c_str(), namedUsed ? "used" : "unused", (int)ui.view(), ui.systemIndex(), ui.gameIndex());
				continue;
			}
			if (b == "l2" || b == "r2") b.resize(1);
			auto it = keys.find(b);
			if (it == keys.end()) { logf("unknown button %s", b.c_str()); return 2; }
			if (low.hide(now)) logf("press %s: notice hidden", b.c_str());
			// (as the handheld's own loop: no search and no settings while a game is being started, and X only on a game
			// that is there - a search with no result has none; a script that did either crashed the test run)
			if (!settings.isOpen() && ui.view() == rnds::UI::LAUNCH && (it->second == Key::SELECT || it->second == Key::START)) { logf("press %s: ignored (launching)", b.c_str()); continue; }
			if (!settings.isOpen() && it->second == Key::SELECT) { settings.openSearch(lib.searchQuery()); logf("press select: search open"); continue; }
            if (!settings.isOpen() && it->second == Key::X && openHomePlatformDefaults(settings,lib,ui)) {
                logf("press x: platform defaults %s",lib.shelf(ui.systemIndex()).def.id.c_str());
                continue;
            }
			if (!settings.isOpen() && it->second == Key::X && lib.parentalOn()) { logf("press x: parental controls, no game page"); continue; }
			if (!settings.isOpen() && it->second == Key::X && ui.view() == rnds::UI::LIBRARY && lib.shelf(lib.currentShelf()).apps) { logf("press x: an app, no game page"); continue; }
			if (!settings.isOpen() && it->second == Key::X && ui.view() == rnds::UI::LIBRARY && ui.gameIndex() >= 0 && ui.gameIndex() < lib.gameCount() && !lib.isFolder(ui.gameIndex()))
			{
				const std::string& path = lib.gameAt(ui.gameIndex()).path;
				std::string key = lib.gameKey(ui.gameIndex());
				auto t = lib.gameTitles(key);
				settings.openGame(lib.gameAt(ui.gameIndex()).title, path.substr(path.rfind('/') + 1), lib.systemOf(ui.gameIndex()).id == "nds", key, t.name, t.sort, path, lib.gameAt(ui.gameIndex()).scraped,
					lib.systemOf(ui.gameIndex()).id,false,"",true);
				logf("press x: game page for %s", path.c_str());
				logf("game page title: %s", lib.gameAt(ui.gameIndex()).title.c_str());
				continue;
			}
			// A on an app in the Apps tile's list: straight in (no game's ready screen): its page, or it starts
			if (!lib.parentalOn() && !settings.isOpen() && it->second == Key::A && ui.view() == rnds::UI::LIBRARY && lib.shelf(lib.currentShelf()).apps && ui.gameIndex() >= 0)
			{
				int g = ui.gameIndex();
				if (openPage(settings, internalPage(lib.systemOf(g)))) logf("press %s: %s open", b.c_str(), lib.systemOf(g).run.c_str());
				else { lib.launch(g); logf("press %s: app %s started", b.c_str(), lib.systemOf(g).id.c_str()); }
				continue;
			}
			if (!lib.parentalOn() && !settings.isOpen() && (it->second == Key::A || it->second == Key::X) && ui.view() == rnds::UI::HOME && ui.systemIndex() >= 0 &&
				ui.systemIndex() < lib.systemCount() && openPage(settings, internalPage(lib.shelf(ui.systemIndex()).def)))
			{
				logf("press %s: %s open", b.c_str(), lib.shelf(ui.systemIndex()).def.run.c_str());
				continue;
			}
			if (settings.isOpen() || it->second == Key::START)
			{
				if (!settings.isOpen())
				{
					if (lib.parentalOn()) settings.openLocked(); else settings.open();
					recordEvent("settings", "open");
					logf("press %s: settings open%s", b.c_str(), lib.parentalOn() ? " (locked: the PIN first)" : "");
					continue;
				}
				int r = (int)settings.press(it->second);
				if (r == Settings::TITLES)
				{
					int sys = ui.systemIndex(), g = ui.gameIndex();
					std::string path = g >= 0 && g < lib.gameCount() ? lib.gameAt(g).path : "";
					lib.setGameTitles(settings.gameKey, settings.gameName, settings.gameSort);
					ui.dataChanged();
					{const int row=lib.focusGame(sys,path);if(row>=0)ui.setLibrary(sys,row);}
					logf("titles %s: \"%s\" / \"%s\"", settings.gameKey.c_str(), settings.gameName.c_str(), settings.gameSort.c_str());
				}
				if (r == Settings::DELETED) afterDelete(lib, ui, settings.deletedFiles);
				if (r == Settings::CHANGED || r == Settings::THEME) rnds::endlessHome = readSettings(o.data)["home_endless"] != "off";
				if (r == Settings::SHELVES) { lib.appsTile = readSettings(o.data)["apps_tile"] != "off"; afterShelves(lib, ui); }
				// (Other systems > Open RetroArch: the entry the menu would start)
				if (r == Settings::LAUNCH) logf("launch: %s", settings.launchPath.c_str());
				if (r == Settings::SEARCH)
				{
					lib.setSearch(settings.searchText);
					ui.dataChanged();
					int sh = lib.searchShelf();
					if (sh >= 0) { lib.openLibrary(sh); ui.setLibrary(sh, 0); }
					else ui.setHome(0);
					logf("search \"%s\": shelf %d, %d games", settings.searchText.c_str(), sh, sh >= 0 ? (int)lib.shelf(sh).games.size() : -1);
				}
				logf("press %s: settings %s", b.c_str(), settings.isOpen() ? ("result " + std::to_string(r)).c_str() : "closed");
				if (settings.takeSetupFinished()) logf("setup finished: the welcome");
				if (!settings.isOpen()) recordEvent("settings", "closed");
				continue;
			}
			if (!uiButton(it->second, btn)) { logf("unknown button %s", b.c_str()); return 2; }
			bool used = btn == rnds::UI::B && closeGroup(lib, ui);
			if (!used) used = ui.press(btn);
			if (openGroup(lib, ui)) used = true;
			recordView(ui, lib);
			logf("press %s: %s, view %d sys %d game %d", b.c_str(), used ? "used" : "unused", (int)ui.view(), ui.systemIndex(), ui.gameIndex());
		}
		else if (op == "setup") { settings.setup(); logf("setup open"); }
		// setupagain: the setup as from Settings > System; setupat <slide>: the boot's, back on a slide (setup-step)
		else if (op == "setupneeded") logf("setupneeded: %d", Settings::setupNeeded(o.data) ? 1 : 0);
		else if (op == "setupstate") { settings.update(now); logf("setupstate: %s", settings.setupState().c_str()); }
		else if (op == "setupagain") { settings.setup(false); logf("setup open (again)"); }
		else if (op == "setupat") { std::string at; cs >> at; settings.setup(true, at); logf("setup open at %s", at.c_str()); }
		else if (op == "card")
		{
			// card <name> <text...>: the Welcome card at the setup's end
			std::string name, t; cs >> name; std::getline(cs >> std::ws, t);
			settings.renderCard(t, settings.ownerName(), 196, 30);
			if (!save(0, o.headless + name + "-top.png") || !save(1, o.headless + name + "-bot.png")) return 1;
			logf("card %s", name.c_str());
		}
		else if (op == "arrival" || op == "arrivalbench")
		{
			// arrival <name> <ms>: the first boot's arrival at that time (from the boot animation's last frame);
			// arrivalbench: every frame of it 16.7 ms apart, the drawing timed (run it on a handheld for its CPU)
			static Arrival ar;
			static bool loaded = false;
			if (!loaded)
			{
				Splash sp;
				if (!sp.load(o.splash, o.banana + "/banana-48.png", variant, o.w, o.h) || !ar.load(o.splash, o.w, o.h)) { logf("no splash assets in %s", o.splash.c_str()); return 1; }
				sp.draw(be.canvas(0), be.canvas(1), Splash::INTRO_END, true);
				ar.setStart(be.pixels(0), be.pixels(1));
				settings.renderCard("Welcome to", "", 174, 26);
				ar.setCaption(be.pixels(0));
				ar.onCue = [](const std::string& c) { logf("arrival cue %s", c.c_str()); };
				loaded = true;
			}
			if (op == "arrival")
			{
				std::string name; double t = 0;
				cs >> name >> t;
				ar.draw(be.canvas(0), be.canvas(1), t);
				if (!save(0, o.headless + name + "-top.png") || !save(1, o.headless + name + "-bot.png")) return 1;
				logf("arrival %s at %.0f ms", name.c_str(), t);
			}
			else
			{
				// per phase: the zoom and rumble, the burst, the flight, the glow, the card
				const double ends[] = { Arrival::RUMBLE_END, Arrival::LOCK, Arrival::FOLLOW_END, Arrival::WHITE, Arrival::END };
				const char* names[] = { "zoom", "burst", "follow", "glow", "card" };
				double sum[5] = {}, worst[5] = {};
				int cnt[5] = {}, over = 0;
				for (double t = 0; t < Arrival::END; t += 1000.0 / 60)
				{
					int ph = 0;
					while (ph < 4 && t >= ends[ph]) ph++;
					if (ar.still(t)) continue;
					double t0 = nowMs();
					ar.draw(be.canvas(0), be.canvas(1), t);
					double d = nowMs() - t0;
					sum[ph] += d; worst[ph] = std::max(worst[ph], d); cnt[ph]++;
					if (d > 12) over++;
				}
				for (int i = 0; i < 5; i++)
					logf("arrivalbench %s: %d frames, %.2f ms average, %.2f worst", names[i], cnt[i], cnt[i] ? sum[i] / cnt[i] : 0, worst[i]);
				logf("arrivalbench: %d frames over 12 ms", over);
			}
		}
		// helpcheck: every Settings row's help (and a game page's) laid out as the top panel would: fits or OVERFLOW
		else if (op == "pspprofilecheck") {
			const char* fixture=std::getenv("BANANA_QA_PSP_ROM");
			if(!fixture || !settings.pspNativeProfileCheck(fixture)) {
				logf("FAIL PSP native profile"); return 1;
			}
			logf("PASS X menu reopens native game values and keeps Old isolated");
		}
		else if (op == "emudefaultscheck") {
			if(!settings.emulatorDefaultsCheck([&](const std::string& l){ logf("%s",l.c_str()); })) { logf("FAIL emulator defaults"); return 1; }
			logf("PASS all emulator defaults");
		}
		else if (op == "bananadssoundcheck") {
			if(!settings.bananaDsSoundCheck([&](const std::string& l){logf("%s",l.c_str());})) return 1;
		}
        else if(op=="n64-core-menu-check")
        {
            if(!settings.n64CoreMenuCheck(o.roms+"/n64/Fixture.z64")) return 2;
            logf("PASS N64 separate global core pages and per-game emulator selection with inherit");
        }
		else if (op == "rasettingscheck") {
			if(!settings.retroarchSettingsCheck([&](const std::string& l){logf("%s",l.c_str());})) return 1;
			logf("PASS native core settings");
		}
		else if (op == "settingssection") { std::string section; std::getline(cs >> std::ws,section); settings.openSection(section); }
		else if (op == "settingskey") {
			std::string key; cs >> key;
			if(!settings.selectHeadlessSetting(key)) {logf("Missing setting %s",key.c_str());return 2;}
		}
		else if (op == "helpcheck") { int n = settings.helpCheck([&](const std::string& l) { logf("%s", l.c_str()); }); logf("helpcheck: %d texts", n); }
		// search <text>: the search keyboard open with that text typed (START then searches)
		else if (op == "search") { std::string t; std::getline(cs, t); size_t b = t.find_first_not_of(' '); settings.openSearch(b == std::string::npos ? "" : t.substr(b)); logf("search open: \"%s\"", t.c_str()); }
		else if (op == "inkon")
		{
			// inkon <rrggbb>: the text on that accent (Text on accent's mode) and its second line, with their contrast
			std::string h; cs >> h;
			uint32_t bg = (uint32_t)strtoul(h.c_str(), nullptr, 16), ink = rnds::inkOn(bg), sub = rnds::subInkOn(bg);
			logf("inkon %06x: ink %06x (%.1f:1), sub %06x (%.1f:1)", bg, ink, rnds::contrastRatio(ink, bg), sub, rnds::contrastRatio(sub, bg));
		}
		else if (op == "romicon")
		{
			// romicon <path>: the DS ROM's own icon (from a .nds or a .zip), and a pixel from its middle
			std::string path;
			std::getline(cs >> std::ws, path);
			rnds::Bitmap b = rnds::romIcon(path);
			if (b.empty()) logf("romicon %s: none", path.c_str());
			else
			{
				const uint8_t* px = &b.px[(16 * b.w + 16) * 4];
				logf("romicon %s: %dx%d, middle #%02x%02x%02x", path.c_str(), b.w, b.h, px[0], px[1], px[2]);
			}
		}
		else if (op == "frame")
		{
			// frame: the screens drawn once, as the device draws them after a press (no picture: many in a row are cheap)
			if (settings.isOpen()) { settings.update(now); settings.update(now); settings.render(); }
			else { settle(); ui.render(); }
		}
		else if (op == "trim")
		{
			const long held = ownMemory();
			letMemoryGo(ui, settings);
			logf("trim: %ld kB, %ld kB after", held, ownMemory());
		}
		else if (op == "mem")
		{
			// mem: what the process holds now (RSS) and the texture caches' shares of it (the menu's, the settings')
			std::ifstream st("/proc/self/status");
			std::string ln, rss;
			while (std::getline(st, ln)) if (ln.compare(0, 6, "VmRSS:") == 0) rss = ln.substr(6);
			Settings::CacheStats ss = settings.cacheStats();
			char sc[96];
			snprintf(sc, sizeof sc, "; settings cache %zu entries, %.1f MB of a %.1f MB budget", ss.entries, ss.bytes / 1048576.0, ss.budget / 1048576.0);
			if (auto* rm = dynamic_cast<RndsMenu*>(&ui))
			{
				rnds::UI::CacheStats cs = rm->engine().cacheStats();
				logf("mem: RSS%s; texture cache %zu entries, %.1f MB of a %.1f MB budget%s", rss.c_str(), cs.entries, cs.bytes / 1048576.0, cs.budget / 1048576.0, sc);
			}
			else logf("mem: RSS%s%s", rss.c_str(), sc);
		}
		else if (op == "shelf-order")
		{
			std::string ids;
			for (int i = 0; i < lib.systemCount(); ++i) ids += " " + lib.shelf(i).def.id;
			logf("shelf-order:%s", ids.c_str());
		}
		else if (op == "touch")
		{
			// touch <screen> <x> <y> [<release x> <release y>], in px of a 640x480 panel
			int scr = 1; float x = 0, y = 0, x2 = 0, y2 = 0;
			cs >> scr >> x >> y;
			if (!(cs >> x2 >> y2)) { x2 = x; y2 = y; }
			float k = o.h / 480.0f;
			if (settings.isOpen() && scr == 1)
			{
				settings.touch(x * k, y * k, true);
				const auto result = settings.touch(x2 * k, y2 * k, false);
				if (result == Settings::SHELVES) afterShelves(lib, ui);
				logf("touch %.0f %.0f: settings result %d", x, y, (int)result);
				if (settings.takeSetupFinished()) logf("setup finished: the welcome");
			}
			else
			{
				auto before = ui.view();
				int sysBefore = ui.systemIndex(), gameBefore = ui.gameIndex();
				ui.touch(scr, x * k, y * k, true);
				logf("touch %.0f %.0f: %s", x, y, ui.touch(scr, x2 * k, y2 * k, false) ? "used" : "unused");
				if (const char* snd = touchSound(before, sysBefore, gameBefore, ui.view(), ui.systemIndex(), ui.gameIndex())) logf("touch sound: %s", snd);
				// a layout theme's X, START or SELECT tapped (the device presses them: handleAgain)
				std::string tk = ui.takeTapKey();
                if(lib.takePlatformDefaults()==ui.systemIndex() && ui.view()==rnds::UI::HOME) tk="x";
                if(tk=="x" && openHomePlatformDefaults(settings,lib,ui))
                    logf("touch x: platform defaults %s",lib.shelf(ui.systemIndex()).def.id.c_str());
				if (!tk.empty()) logf("touch: key %s", tk.c_str());
				if (tk == "select") settings.openSearch(lib.searchQuery());
				else if (tk == "start") settings.open();
			}
		}

        else if(op=="mkxppadcheck")
        {
            auto key=std::string("mkxp/PadFixture/Game.ini");
            auto tap=[&](float x,float y) {
                const float k=o.h/480.0f;
                settings.touch(x*k,y*k,true);
                return settings.touch(x*k,y*k,false);
            };
            settings.openGame("Pad Fixture","Game.ini",false,key,"","","","", "mkxp");
            settings.press(Key::A); // open the first row: Visual key bindings
            settings.render();
            if(!save(1,o.headless+"mkxp-pad.png")) return 2;
            if(tap(552,194)!=Settings::MOVED) return 2;
            settings.render();
            if(!save(1,o.headless+"mkxp-bindings.png")) return 2;
            tap(245,255); // third line, second cell: R, in addition to existing C
            tap(365,255); // third line, third cell: Shift
            tap(470,70); // Long press tab
            tap(125,320); // F5 as an independent hold action
            settings.render();
            if(!save(1,o.headless+"mkxp-hold.png")) return 2;
            settings.press(Key::START);
            auto v=getConfValue(o.data+"/rpg-per-game.conf",rpg::key(key)+".pad_profile","");
            if(v.size()!=293 || v[146]!=':' || v.substr(2+6*4+1,5)!="01840" ||
               v.substr(147+2+6*4+1,5)!="08000") return 2;
            settings.press(Key::A);
            tap(552,194);
            settings.press(Key::Y); // clear in picker, then cancel whole edit
            settings.press(Key::B);
            settings.press(Key::B);
            if(getConfValue(o.data+"/rpg-per-game.conf",rpg::key(key)+".pad_profile","")!=v) return 2;
            logf("PASS MKXP diagram, tap targets, multi-binding, save and discard");
        }
		else if (op == "mkxpkeyboardcheck")
		{
			const char* fd=getenv("BANANA_TEST_MKXP_TEXT_FD");
			if (!fd || std::atoi(fd)<3) return 2;
			settings.gameClose();
			settings.gameSystem("mkxp");
			settings.gameMkxpKeyboard(std::atoi(fd));
			settings.gameOpen("MKXP keyboard QA","MKXP",1,true);
			const float k=o.h/480.0f;
			auto tap=[&](float x,float y){
				settings.gameTouch(x*k,y*k,true);
				return settings.gameTouch(x*k,y*k,false);
			};
			settings.gameRender(); // Capture the title row before opening the keyboard
			if (!save(1, o.headless+"mkxp-menu-row.png")) return 2;
			tap(319,350); // Third tile, between Menu and Restart
			tap(45,258);  // a
			tap(420,416); // Space in the wide bottom row
			tap(129,416); // Korean
			tap(255,258);tap(413,258);tap(97,258); // ㅎㅏㄴ
			tap(215,179);tap(423,337);tap(201,258); // ㄱㅡㄹ
			settings.gameRender(); // Render the new layout with "글" still composing
			if (!save(1, o.headless+"mkxp-keyboard.png")) return 2;
			tap(590,258); // Enter with pending "글"
			tap(580,100); // Backspace in the upper-right
			tap(588,28);  // Close
			tap(441,350); // Restart tile, right of Keyboard
			if (tap(480,390)!=Settings::G_RESET) { logf("MKXP restart misrouted"); return 2; }
			tap(563,350); // Quit tile, last
			if (tap(516,327)!=Settings::G_QUIT) { logf("MKXP quit misrouted"); return 2; }
			logf("PASS MKXP keyboard panel touch sequence and restart/quit order");
		}
		else if (op == "rpgpanel")
		{
			std::string sys, key;
			cs >> sys;
			std::getline(cs >> std::ws, key);
			if (sys != "mkxp" && sys != "easyrpg" && sys!="ports" && sys!="psp" && sys!="dreamcast" && sys!="duckstation" && sys!="saturn") return 2;
			settings.gameClose();
			settings.companion = nullptr; settings.gameComp = nullptr; settings.link = nullptr;
			settings.gameSystem(sys);
			settings.gameRom("/data/roms/"+sys+"/Fixture.ini");
			settings.gameProjectKey(key);
			settings.gameOpen("RPG test", sys, 1, true);
			logf("rpgpanel %s: %s", sys.c_str(), key.c_str());
		}
		else if (op=="swanpanel")
		{
			settings.gameClose();
			settings.companion=nullptr; settings.gameComp=nullptr; settings.link=nullptr;
			settings.gameSystem("psx"); settings.swanNative(true);
			settings.gameOpen("SwanStation QA", "PlayStation", 1, true);
		}
		else if(op=="swanassert")
		{
			int open=0; cs>>open;
			if(settings.swanMenuActive()!=(open!=0)) { logf("FAIL swanassert %d",open); return 2; }
			logf("PASS swanassert %d",open);
		}
		else if(op=="swankey")
		{
			std::string key,edge,expected; cs>>edge>>key>>expected;
			const std::map<std::string,std::pair<Key,int>> keys={
				{"f",{Key::MENU,BTN_MODE}},{"x",{Key::X,BTN_NORTH}},
				{"a",{Key::A,BTN_EAST}},{"b",{Key::B,BTN_SOUTH}},
				{"up",{Key::UP,BTN_DPAD_UP}},{"down",{Key::DOWN,BTN_DPAD_DOWN}},
				{"left",{Key::LEFT,BTN_DPAD_LEFT}},{"right",{Key::RIGHT,BTN_DPAD_RIGHT}}
			};
			auto it=keys.find(key); if(it==keys.end()) return 2;
			InputEvent e{}; e.type=edge=="up"?InputEvent::RELEASE:InputEvent::PRESS;
			e.key=it->second.first; e.code=it->second.second;
			Settings::GameAction a=Settings::G_NONE; settings.swanKeyEvent(e,a);
			const auto want=expected=="quit"?Settings::G_QUIT:expected=="reset"?Settings::G_RESET:
				expected=="save"?Settings::G_SAVE:expected=="load"?Settings::G_LOAD:Settings::G_NONE;
			if(a!=want) { logf("FAIL swankey %s %s action=%d",edge.c_str(),key.c_str(),int(a)); return 2; }
			logf("PASS swankey %s %s %s",edge.c_str(),key.c_str(),expected.c_str());
		}

        else if(op=="yabadabadoo-dashboard-check")
        {
            const float k=o.h/480.0f;
            settings.gameClose(); settings.gameSystem("saturn");
            settings.gameRom("/data/roms/saturn/Fixture.cue");
            settings.gameProjectKey("saturn/Fixture.cue");
            settings.gameOpen("Guardian Heroes QA","Sega Saturn",1,true);
            settings.rpgSetTopMenu(true);
            InputEvent e{};
            auto key=[&](Key key,int code, bool down) {
                e.type=down?InputEvent::PRESS:InputEvent::RELEASE; e.key=key; e.code=code;
                Settings::GameAction a=Settings::G_NONE; settings.rpgKeyEvent(e,a); return a;
            };
            auto tap=[&](Key k,int c) { auto a=key(k,c,true); key(k,c,false); return a; };
            settings.gameRender();
            if(!save(1,o.headless+"yab-below-before.png")) return 2;
            tap(Key::MENU,BTN_MODE);
            if(!settings.rpgMenuActive() || !settings.rpgPauseRequested()) return 2;
            settings.gameRender();
            if(!save(1,o.headless+"yab-below-menu.png") || !save(0,o.headless+"yab-upper-menu.png")) return 2;
            settings.gameTouch(500*k,240*k,true); settings.gameTouch(500*k,240*k,false);
            if(!settings.rpgMenuActive()) return 2;
            tap(Key::DOWN,BTN_DPAD_DOWN); tap(Key::DOWN,BTN_DPAD_DOWN); tap(Key::A,BTN_EAST);
            if(!settings.runningGameSettingsOpen() || !settings.rpgPauseRequested()) return 2;
            settings.update(nowMs()); settings.render();
            // Performance controls live on logical panel 1, then the launcher
            // composites them onto its upper overlay before restoring the dashboard.
            if(!save(1,o.headless+"yab-upper-options.png")) return 2;
            settings.gameRender();
            if(!save(1,o.headless+"yab-below-options.png")) return 2;
            settings.press(Key::B);
            if(settings.runningGameSettingsOpen() || !settings.rpgPauseRequested()) return 2;
            tap(Key::B,BTN_SOUTH);
            if(settings.rpgPauseRequested()) return 2;
            auto chord=[&](Key k,int c,Settings::GameAction expect) {
                key(Key::MENU,BTN_MODE,true);
                auto a=key(k,c,true);
                // Repeated press without release must not trigger a second save or toggle.
                auto repeat=key(k,c,true);
                key(k,c,false); key(Key::MENU,BTN_MODE,false);
                return a==expect && repeat==Settings::G_NONE && !settings.rpgMenuActive();
            };
            if(!chord(Key::R,BTN_TR,Settings::G_SAVE) ||
               !chord(Key::L,BTN_TL,Settings::G_LOAD) ||
               !chord(Key::L,BTN_TL2,Settings::G_FPS) ||
               !chord(Key::R,BTN_TR2,Settings::G_FFWD)) {
                logf("FAIL Yabadabadoo physical shoulder hotkeys");
                return 2;
            }
            for(auto [k,c]: {std::pair{Key::L,BTN_TL2},std::pair{Key::R,BTN_TR2}}) {
                if(key(k,c,true)!=Settings::G_NONE) return 2;
                key(k,c,false);
            }
            logf("PASS Yabadabadoo F, upper options, lower dashboard, and four shoulder shortcuts");
        }
        else if(op=="computer-multitouch-check")
        {
            const float scale=o.h/480.f;
            for(const std::string sys: {"dos","pc98"}) {
                settings.gameClose();
                settings.kyuhachiMenu=false;
                settings.swanNative(false);
                settings.gameSystem(sys);
                VirtualKeyboard vk;
                VirtualMouse vm;
                bool buttons[2]={};
                int dx=0,dy=0,changes=0;
                vk.openBridge([](int,int,int){});
                vm.openBridge([&](int type,int code,int value) {
                    if(type==EV_REL && code==REL_X) dx+=value;
                    if(type==EV_REL && code==REL_Y) dy+=value;
                    if(type==EV_KEY && (code==BTN_LEFT || code==BTN_RIGHT)) {
                        buttons[code==BTN_LEFT?0:1]=value!=0;
                        ++changes;
                    }
                });
                settings.gameKeyboard(&vk);
                settings.gameMouse(&vm);
                settings.gameOpen("Multitouch test",sys,1,true);
                settings.gameComputerPanel(sys=="dos"?"combined":"pc98");
                settings.gameUpdate(100);
                auto event=[&](InputEvent::Type type,int id,float x,float y,bool primary,bool cancel=false) {
                    InputEvent e{};e.type=type;e.x=x*scale;e.y=y*scale;
                    e.touchId=id;e.touchPrimary=primary;e.touchCancelled=cancel;
                    Settings::GameAction a=Settings::G_NONE;
                    return settings.pc98Touch(e,a) && a==Settings::G_NONE;
                };
                if(!event(InputEvent::TOUCH_DOWN,2,80,300,true) ||
                   !event(InputEvent::TOUCH_DOWN,0,500,320,false) || !buttons[0] ||
                   !event(InputEvent::TOUCH_MOVE,0,520,335,false) || dx || dy ||
                   !event(InputEvent::TOUCH_MOVE,2,95,305,true) || dx<=0 || dy<=0 || !buttons[0]) return 2;
                settings.gameUpdate(180);
                if(!event(InputEvent::TOUCH_UP,0,520,335,false) || buttons[0] ||
                   !event(InputEvent::TOUCH_DOWN,1,500,420,false) || !buttons[1] ||
                   !event(InputEvent::TOUCH_MOVE,2,120,305,true) || dx<=20 ||
                   !event(InputEvent::TOUCH_UP,2,120,305,true) || !buttons[1] ||
                   !event(InputEvent::TOUCH_UP,1,0,0,false,true) || buttons[0] || buttons[1] ||
                   changes!=4) return 2;
                if(!event(InputEvent::TOUCH_DOWN,2,90,300,true) ||
                   !event(InputEvent::TOUCH_UP,2,90,300,true) || !buttons[0]) return 2;
                settings.gameUpdate(260);
                if(buttons[0] || changes!=6) return 2;
                settings.gameClose();
                settings.gameKeyboard(nullptr);
                settings.gameMouse(nullptr);
                logf("PASS %s game panel: move + L/R, button contact no motion, release/cancel and tap",sys.c_str());
            }
        }
        else if(op=="platform-defaults-check")
        {
            if(!settings.platformDefaultsCheck([](const std::string& line){logf("%s",line.c_str());})) {
                logf("FAIL platform defaults navigation");
                return 2;
            }
        }
        else if(op=="dscore-ui-check")
        {
            const char* path=getenv("BANANA_DSCORE_TEST_GAME");
            if(!path || !settings.dsCoreMenuCheck(path,[&](const char* name){return save(0,o.headless+name+"-top.png") && save(1,o.headless+name+"-bot.png");})) {
                logf("FAIL DSCore X menu scope/roundtrip");return 2;
            }
            logf("PASS DSCore Banana X menu, compact global+game settings, apply, inherit and reopen");
        }
        else if(op=="pocket-native-ui-check")
        {
            const char* path=getenv("BANANA_POCKET_TEST_GAME");
            if(!path || !settings.pocketNativeMenuCheck(path,[&](const char* name){return save(0,o.headless+name+"-top.png") && save(1,o.headless+name+"-bot.png");})) {
                logf("FAIL Pocket Native X menu scope/roundtrip");return 2;
            }
            logf("PASS Pocket Native X tabs, kit defaults, game override and reopen");
        }
        else if(op=="kyuhachi-native-ui-check")
        {
            settings.gameClose();
            settings.gameSystem("pc98");
            settings.gameRom("/data/roms/pc98/시험 이미지.HDI");
            settings.gameProjectKey("pc98/시험 이미지.HDI");
            settings.kyuhachiMenu=true;
            settings.swanNative(true);
            VirtualKeyboard vk;
            VirtualMouse vm;
            vk.openBridge([](int,int,int){});
            int directPoint=-1;
            vm.openBridge([&](int type,int code,int value){
                if(type==EV_ABS && code==ABS_MISC) directPoint=value;
            });
            settings.gameKeyboard(&vk);
            settings.gameMouse(&vm);
            settings.gameOpen("PC-98 시험", "NEC PC-98",1,true);
            settings.gameComputerPanel("pc98");
            settings.rpgSetTopMenu(false);
            settings.gameRender();
            if(!save(1,o.headless+"kyuhachi-keyboard-before.png")) return 2;
            const float scale=o.h/480.f;
            const auto tapPc98=[&](float x,float y) {
                InputEvent e{InputEvent::TOUCH_DOWN};e.x=x*scale;e.y=y*scale;e.touchId=2;
                Settings::GameAction a=Settings::G_NONE;
                settings.pc98Touch(e,a);
                e.type=InputEvent::TOUCH_UP;settings.pc98Touch(e,a);
                return a;
            };
            if(tapPc98(606,194)!=Settings::G_TOUCHMODE) return 2;
            settings.setKyuhachiDirectTap(true);
            if(tapPc98(217,371)!=Settings::G_NONE || std::abs(directPoint%640-320)>1 || std::abs(directPoint/640-200)>1) return 2;
            settings.setKyuhachiDirectTap(false);
            logf("PASS Kyuhachi touch toggle and direct coordinate mapping");
            settings.kyuhachiMenuToggle();
            if(!settings.runningGameSettingsOpen() || settings.swanMenuActive()) {
                logf("FAIL Kyuhachi F did not open the unified page immediately");return 2;
            }
            const auto settle=[&]() {
                for(int i=0;i<30;i++) {settings.update(nowMs());std::this_thread::sleep_for(std::chrono::milliseconds(10));}
            };
            const auto count=size_t(o.w)*o.h;
            // The top panel belongs to the game, even while menu tabs are on the touch display.
            std::fill_n(be.canvas(0),count,uint32_t(0xff13579b));
            const auto capture=[&](const char* name) {
                settings.render();
                const bool gameFrameUnchanged=std::all_of(be.pixels(0),be.pixels(0)+count,
                    [](uint32_t p){return p==0xff13579b;});
                return gameFrameUnchanged && save(1,o.headless+name);
            };
            const float k=o.h/480.f;
            auto tap=[&](float x,float y) {settings.touch(x*k,y*k,true);settings.touch(x*k,y*k,false);};
            settle();
            if(!capture("kyuhachi-pause.png")) return 2;
            for(int i=0;i<3;i++) settings.press(Key::DOWN);
            settings.press(Key::A);
            if(settings.kyuhachiTakeAction()!=Settings::G_SAVE || !settings.runningGameSettingsOpen()) return 2;
            settings.press(Key::DOWN);settings.press(Key::A);
            if(settings.kyuhachiTakeAction()!=Settings::G_LOAD) return 2;
            tap(128,78); // Screen tab on the lower touchscreen.
            if(!capture("kyuhachi-screen.png")) return 2;
            for(int i=0;i<5;i++) settings.press(Key::R);
            if(!capture("kyuhachi-keys.png")) return 2;
            settings.press(Key::DOWN);settings.press(Key::RIGHT);
            settings.kyuhachiMenuToggle();settle();
            if(settings.runningGameSettingsOpen() || settings.swanMenuActive()) return 2;
            settings.gameRender();
            if(!save(1,o.headless+"kyuhachi-keyboard-after.png")) return 2;
            settings.kyuhachiMenuToggle(); settle();
            if(!capture("kyuhachi-fallback.png")) return 2;
            settings.press(Key::UP);settings.press(Key::A);settings.press(Key::B);
            if(settings.kyuhachiTakeAction()!=Settings::G_NONE || !settings.runningGameSettingsOpen()) return 2;
            settings.press(Key::A);settings.press(Key::A);
            if(settings.kyuhachiTakeAction()!=Settings::G_QUIT || settings.runningGameSettingsOpen()) return 2;
            settings.gameClose();
            settings.kyuhachiMenu=false;
            settings.gameKeyboard(nullptr);
            settings.gameMouse(nullptr);
            logf("PASS Kyuhachi lower touchscreen tabs, upper frame preserved, save/load, per-game edit, F resume, confirmed quit");
        }
        else if(op=="duckstation-dashboard-check")
        {
            const float k=o.h/480.0f;
            settings.gameClose();
            settings.gameSystem("duckstation");
            settings.gameRom("/data/roms/psx/Fixture.chd");
            settings.gameProjectKey("psx/Fixture.chd");
            settings.gameOpen("DuckStation QA","PlayStation",1,true);
            settings.rpgSetTopMenu(true);
            auto finger=[&](float x,float y,bool top) {
                if(top) {settings.saTopTouch(x*k,y*k,true); return settings.saTopTouch(x*k,y*k,false);}
                settings.gameTouch(x*k,y*k,true); return settings.gameTouch(x*k,y*k,false);
            };
            settings.gameRender();
            if(!save(1,o.headless+"duck-before.png")) return 2;
            InputEvent e{}; e.key=Key::MENU; e.code=BTN_MODE;
            Settings::GameAction a=Settings::G_NONE;
            e.type=InputEvent::PRESS; settings.rpgKeyEvent(e,a);
            e.type=InputEvent::RELEASE; settings.rpgKeyEvent(e,a);
            if(a!=Settings::G_NONE || !settings.rpgPauseRequested()) return 2;
            settings.gameRender();
            if(!save(1,o.headless+"duck-menu-below.png") || !save(0,o.headless+"duck-menu.png")) return 2;
            finger(500,240,false); // legacy lower 'next value' control
            settings.gameRender();
            if(!save(0,o.headless+"duck-menu-after-touch.png")) return 2;
            finger(90,185,true); // upper performance settings
            if(!settings.runningGameSettingsOpen() || !settings.rpgPauseRequested()) return 2;
            settings.update(nowMs()); settings.render();
            if(!save(1,o.headless+"duck-performance.png")) return 2;
            settings.gameRender();
            if(!save(1,o.headless+"duck-performance-below.png")) return 2;
            settings.press(Key::B);
            if(settings.runningGameSettingsOpen() || !settings.rpgPauseRequested()) return 2;
            finger(80,291,true); // compact Restart row (upper only)
            settings.gameRender();
            if(!save(1,o.headless+"duck-restart-below.png")) return 2;
            if(finger(440,391,true)!=Settings::G_RESET || settings.rpgPauseRequested()) return 2;
            finger(320,350,false); // dashboard menu
            if(!settings.rpgPauseRequested()) return 2;
            finger(80,325,true); // compact Quit row
            settings.gameRender();
            if(!save(1,o.headless+"duck-quit-below.png")) return 2;
            if(finger(500,330,true)!=Settings::G_QUIT || settings.rpgPauseRequested()) return 2;
            logf("PASS DuckStation top-only menu, performance, restart and quit");
        }
        else if(op=="easycast-vmu-check")
        {
            std::string path; std::getline(cs >> std::ws,path);
            settings.gameClose();
            settings.gameSystem("dreamcast");
            settings.gameOpen("EasyCast QA","Dreamcast",1,true);
            settings.easyVmu(path);
            settings.gameUpdate(100);
            settings.gameRender();
            if(!save(1,o.headless+"vmupanel.png")) return 2;
            InputEvent e{}; e.key=Key::MENU; e.code=BTN_MODE;
            Settings::GameAction a=Settings::G_NONE;
            e.type=InputEvent::PRESS; settings.rpgKeyEvent(e,a);
            e.type=InputEvent::RELEASE; settings.rpgKeyEvent(e,a);
            if(a!=Settings::G_NONE || !settings.rpgMenuActive() || !settings.rpgPauseRequested()) return 2;
            settings.gameRender();
            if(!save(1,o.headless+"bananamenu.png")) return 2;
            e.key=Key::B; e.code=BTN_SOUTH; e.type=InputEvent::PRESS; settings.rpgKeyEvent(e,a);
            if(settings.rpgMenuActive() || settings.rpgPauseRequested()) return 2;
            const float k=o.h/480.0f;
            settings.gameTouch(320*k,350*k,true);
            a=settings.gameTouch(320*k,350*k,false);
            if(a!=Settings::G_NONE || !settings.rpgMenuActive()) return 2;
            e.type=InputEvent::RELEASE; settings.rpgKeyEvent(e,a); // release the earlier B press
            settings.rpgMenuKey(Key::B);
            settings.rpgSetTopMenu(true);
            settings.gameRender();
            if(!save(1,o.headless+"vmu-open-before.png")) return 2;
            e.key=Key::MENU; e.code=BTN_MODE;
            e.type=InputEvent::PRESS; settings.rpgKeyEvent(e,a);
            e.type=InputEvent::RELEASE; settings.rpgKeyEvent(e,a);
            if(!settings.rpgMenuActive() || !settings.rpgPauseRequested()) return 2;
            settings.gameRender();
            if(!save(0,o.headless+"vmu-upper-menu.png") || !save(1,o.headless+"vmu-open-after.png")) return 2;
            // The old lower touch-pad coordinates must do nothing while the split menu is open.
            settings.gameTouch(125*k,250*k,true); settings.gameTouch(125*k,250*k,false);
            settings.gameRender();
            if(!save(0,o.headless+"vmu-upper-after-touch.png")) return 2;
            settings.gameTouch(320*k,350*k,true); settings.gameTouch(320*k,350*k,false);
            if(settings.rpgMenuActive() || settings.rpgPauseRequested()) return 2;
            logf("PASS EasyCast shared Banana menu (F and touch) with VMU");
        }
		else if(op=="portblind") { int on=0; cs>>on; settings.portHotkeyOnly(on!=0); }
		else if(op=="porttick") { double t=0; cs>>t; settings.gameUpdate(t); }
		else if (op == "rpgmenutop")
		{
			int on=0; cs>>on; settings.rpgSetTopMenu(on!=0);
		}
		else if (op == "rpgmenukey")
		{
			std::string key; cs>>key;
			settings.rpgMenuKey(key=="up"?Key::UP:key=="down"?Key::DOWN:key=="left"?Key::LEFT:key=="right"?Key::RIGHT:key=="a"?Key::A:Key::B);
		}
        else if (op == "fork-standalone-style-check") {
            if(!settings.forkCompactMenusCheck([](const std::string& result){logf("%s",result.c_str());})) {
                logf("FAIL fork standalone compact menu production route");
                return 2;
            }
        }
        else if(op=="native-overview-capture") {
            std::string system;cs>>system;
            if(system.empty() || !settings.openPlatformDefaults(system))return 2;
            settings.render();
            if(!save(1,o.headless+system+"-global.png"))return 2;
            settings.close();
            const auto path="/data/roms/"+system+"/fixture.rom";
            const auto key=system+"/fixture.rom";
            settings.openGame("Overview fixture","fixture.rom",system=="nds",key,"","",path,"",system,false,"",true);
            settings.render();
            if(!save(1,o.headless+system+"-x.png"))return 2;
            settings.close();
        }
        else if (op == "mkxp-direct-entry-check" || op == "easyrpg-direct-entry-check")
        {
            const bool mkxp=op=="mkxp-direct-entry-check";
            const std::string system=mkxp?"mkxp":"easyrpg", entry=mkxp?"Game.ini":"RPG_RT.ldb", key=system+"/QA/"+entry;
            const std::string path="/data/roms/"+key, name=mkxp?"MKXP":"EasyRPG", title=name+" QA";
            settings.gameClose();settings.gameSystem(system);settings.gameRom(path);settings.gameProjectKey(key);
            settings.gameOpen(title,name,1,true);settings.rpgSetTopMenu(true);
            Settings::GameAction a=Settings::G_NONE;
            InputEvent ev{};ev.key=Key::MENU;ev.code=BTN_MODE;ev.type=InputEvent::PRESS;settings.rpgKeyEvent(ev,a);
            if(settings.runningGameSettingsOpen())return 2;
            ev.type=InputEvent::RELEASE;settings.rpgKeyEvent(ev,a);
            if(!settings.runningGameSettingsOpen() || !settings.rpgPauseRequested() || settings.rpgTopMenu())return 2;
            settings.render();if(!save(1,o.headless+system+"-direct-f.png"))return 2;
            settings.press(Key::B);if(settings.runningGameSettingsOpen() || settings.rpgPauseRequested())return 2;
            const float k=o.h/480.f;
            settings.gameTouch(200*k,350*k,true);settings.gameTouch(200*k,350*k,false);
            if(!settings.runningGameSettingsOpen() || !settings.rpgPauseRequested())return 2;
            ev.type=InputEvent::PRESS;settings.rpgKeyEvent(ev,a);
            ev.type=InputEvent::RELEASE;settings.rpgKeyEvent(ev,a);
            if(settings.runningGameSettingsOpen() || settings.rpgPauseRequested())return 2;
            settings.openGame(title,entry,false,key,"","",path,"",system,false,"",true);
            settings.render();if(!save(1,o.headless+system+"-direct-x.png"))return 2;
            settings.press(Key::L);settings.press(Key::DOWN);settings.press(Key::DOWN);
            settings.render();
            if(!save(0,o.headless+system+"-management-help.png") ||
               !save(1,o.headless+system+"-management-row.png"))return 2;
            settings.press(Key::B);if(settings.isOpen())return 2;
            settings.gameClose();logf("PASS %s F, menu touch, F/B close and library X direct entry",name.c_str());
        }
        else if (op == "running-game-settings-check")
        {
            const std::string rom="/data/roms/mkxp/SharedGame/Game.exe";
            settings.gameSystem("mkxp");
            settings.gameRom(rom);
            settings.gameProjectKey("mkxp/SharedGame/Game.exe");
            settings.gameOpen("Shared Game","mkxp",1,true);
            settings.rpgMenuToggle();
            // MKXP opens the categorized editor directly, without the performance row.
            if(!settings.runningGameSettingsOpen() || !settings.rpgPauseRequested()) {
                logf("FAIL running Game settings did not open above paused quick menu");
                return 2;
            }
            settings.render();
            settings.press(Key::RIGHT); // First Screen option: RPG screen scale.
            settings.press(Key::B);
            if(settings.runningGameSettingsOpen() || settings.rpgMenuActive() || settings.rpgPauseRequested()) {
                logf("FAIL running Game settings did not resume directly");
                return 2;
            }
            if(settings.rpgPauseRequested()) {
                logf("FAIL running Game settings resume left game paused");
                return 2;
            }
            settings.gameClose();
            logf("PASS running Game settings roundtrip without exiting running session");
        }
		else if (op == "rpgmenuassert")
		{
			int menu=0,pause=0; cs>>menu>>pause;
			if (settings.rpgMenuActive()!=(menu!=0) || settings.rpgPauseRequested()!=(pause!=0)) {
				logf("FAIL rpgmenu menu=%d pause=%d",int(settings.rpgMenuActive()),int(settings.rpgPauseRequested())); return 2;
			}
			logf("PASS rpgmenu menu=%d pause=%d",menu,pause);
		}
		else if (op == "rpgkey")
		{
			std::string edge,key,expected;
			cs>>edge>>key>>expected;
			InputEvent ev{};
			ev.type=edge=="up"?InputEvent::RELEASE:InputEvent::PRESS;
			ev.key=key=="f"?Key::MENU:key=="a"?Key::A:key=="b"?Key::B:key=="x"?Key::X:key=="select"?Key::SELECT:key=="start"?Key::START:
				key=="l"||key=="l1"||key=="l2"?Key::L:key=="r"||key=="r1"?Key::R:key=="r2"?Key::OTHER:key=="up"?Key::UP:key=="down"?Key::DOWN:key=="left"?Key::LEFT:key=="right"?Key::RIGHT:Key::NONE;
			if(key=="r2") ev.code=BTN_TR2;
			if(key=="l1") ev.code=BTN_TL;
			if(key=="l2") ev.code=BTN_TL2;
			if(key=="r1") ev.code=BTN_TR;
			Settings::GameAction action=Settings::G_NONE;
			settings.rpgKeyEvent(ev,action);
			const auto want=expected=="quit"?Settings::G_QUIT:expected=="reset"?Settings::G_RESET:expected=="menu"?Settings::G_MENU:expected=="save"?Settings::G_SAVE:expected=="load"?Settings::G_LOAD:expected=="fast"?Settings::G_FFWD:expected=="fps"?Settings::G_FPS:Settings::G_NONE;
			if (ev.key==Key::NONE || action!=want) { logf("FAIL rpgkey %s %s action=%d",edge.c_str(),key.c_str(),int(action)); return 2; }
			logf("PASS rpgkey %s %s %s",edge.c_str(),key.c_str(),expected.c_str());
		}
		else if (op == "rpgconfirmassert")
		{
			int n=0; cs>>n;
			if (settings.rpgConfirmation()!=n) { logf("FAIL rpgconfirm %d",settings.rpgConfirmation()); return 2; }
			logf("PASS rpgconfirm %d",n);
		}
		else if (op == "computerpanel" || op == "classicpanel")
		{
			std::string id, mode; cs >> id >> mode;
			if (!classicGameMenu(id) && id!="pce") return 2;
			static VirtualKeyboard testKeyboard;
			static VirtualMouse testMouse;
			settings.gameSystem(id);
			settings.gameKeyboard(id == "dos" || id == "scummvm" || id == "pc98" ? &testKeyboard : nullptr);
			settings.gameMouse(id == "dos" || id == "scummvm" || id == "pc98" ? &testMouse : nullptr);
			settings.swanNative(op == "classicpanel" && id == "scummvm");
			settings.gameRom("/data/roms/"+id+"/Fixture."+id);
			settings.gameProjectKey(id+"/Fixture."+id);
			settings.gameOpen(id == "dos" ? "DOS Test" : id == "scummvm" ? "ScummVM Test" : "PC Engine Test", id, 1, true);
			settings.gameComputerPanel(mode);
		}
		else if (op == "computerassert")
		{
			std::string expected; cs >> expected;
			if (expected=="performance" && settings.runningGameSettingsOpen()) {
				logf("PASS per-game performance editor");continue;
			}
			if (settings.gamePanelView() != expected) {
				logf("FAIL computer panel: expected %s, found %s", expected.c_str(), settings.gamePanelView().c_str());
				return 2;
			}
			logf("PASS computer panel %s", expected.c_str());
		}
		else if (op == "touchdown" || op == "touchmove" || op == "touchup")
		{
			// touchdown / touchmove / touchup <screen> <x> <y>: a finger's drag, in px of a 640x480 panel
			int scr = 1; float x = 0, y = 0;
			cs >> scr >> x >> y;
			float k = o.h / 480.0f;
			if (op == "touchdown")
			{
				settle(); ui.render();
				logf("touchdown %.0f %.0f: %s", x, y, ui.touch(scr, x * k, y * k, true) ? "used" : "unused");
			}
			else if (op == "touchmove")
				logf("touchmove %.0f %.0f: %s", x, y, ui.touchMove(scr, x * k, y * k) ? "used" : "unused");
			else
			{
				bool used = ui.touch(scr, x * k, y * k, false);
				logf("touchup %.0f %.0f: %s, view %d sys %d game %d", x, y, used ? "used" : "unused",
					(int)ui.view(), ui.systemIndex(), ui.gameIndex());
			}
		}
		else if (op == "gamepanel")
		{
			// gamepanel <screen> <rom>: the game panel for a RetroArch game on the other screen, with the Pokémon
			// companion and its pages when the ROM is a game it knows (its tables read before going on), as gamePanel
			// runs them for a real game
			int scr = 1; std::string rom;
			cs >> scr;
			std::getline(cs >> std::ws, rom);
			static pkmn::Companion comp;
			static std::unique_ptr<gba::Host> host;
			settings.gbaRelease();
			host.reset();
			bool pk = comp.open(rom);
			for (int i = 0; pk && i < 300 && !comp.tables(); i++) usleep(10000);
			settings.companion = pk ? &comp : nullptr;
			if (pk)
			{
				mkdir((o.headless + "gba-state").c_str(), 0755);
				host = std::make_unique<gba::Host>(comp, o.headless + "gba-state", false);
			}
			static VirtualKeyboard testVkbd;	// (tests: the panel's Keys tile without a /dev/uinput device)
			settings.gameKeyboard(getenv("BANANA_TEST_VKBD") ? &testVkbd : nullptr);
			settings.gamePpsspp(getenv("BANANA_TEST_PSP") != nullptr);	// (tests: a PSP game's panel)
			settings.gameOpen("Pokemon Test", "Game Boy Advance", scr, true);
			settings.gbaAttach(host.get());
			logf("gamepanel %s: companion %s", rom.c_str(), pk ? comp.game()->name : "none");
		}
		else if (op == "pokefeed")
		{
			// pokefeed <file>: the companion's requests, then the file as RetroArch's answers to them; a read the file has
			// no answer for (the save's, which the pages ask for) answered with zeros: nothing there
			std::string path;
			std::getline(cs >> std::ws, path);
			if (!settings.companion) { logf("pokefeed: no companion"); return 2; }
			std::string r = settings.companion->requests(now);
			std::ifstream f(path);
			std::stringstream b;
			b << f.rdbuf();
			std::string d = b.str();
			std::istringstream asked(r);
			for (std::string line; std::getline(asked, line);)
			{
				std::istringstream w(line);
				std::string cmd, addr; int len = 0;
				if (!(w >> cmd >> addr >> len) || cmd != "READ_CORE_MEMORY" || d.find("READ_CORE_MEMORY " + addr + " ") != std::string::npos) continue;
				d += "READ_CORE_MEMORY " + addr;
				for (int i = 0; i < len; i++) d += " 00";
				d += "\n";
			}
			settings.companion->feed(d.data(), d.size());
			settings.gameUpdate(now);
			const pkmn::Snapshot& sn = settings.companion->snapshot();
			logf("pokefeed %s: asked %d, party %zu, battle %d, foes %zu, view %s", path.c_str(), (int)std::count(r.begin(), r.end(), '\n'),
				sn.party.size(), (int)sn.inBattle, sn.foes.size(), settings.gamePanelView().c_str());
		}
		else if (op == "gcpanel")
		{
			// gcpanel <screen> <definitions folder> <rom>: the game panel with the game companion (gamecomp.h) when a
			// definition there matches the ROM
			int scr = 1; std::string dir, rom;
			cs >> scr >> dir;
			std::getline(cs >> std::ws, rom);
			static gcomp::Engine gc;
			bool on = gc.open(rom, dir);
			settings.companion = nullptr;
			settings.gameComp = on ? &gc : nullptr;
			settings.gameOpen("Companion Test", "Game Boy Advance", scr, true);
			logf("gcpanel %s: companion %s", rom.c_str(), on ? gc.game()->title.c_str() : "none");
		}
		else if (op == "achdone")
		{
			// achdone: real time until the Achievements page's list (and its badges asked for so far) is there, 10 s at most;
			// its state logged
			for (int i = 0; i < 1000 && settings.achWorking(); i++) usleep(10000);
			settings.update(now);
			logf("achdone: %s", settings.achState().c_str());
		}
		else if (op == "achopen")
		{
			// achopen <system id> <rom>: that game's Achievements page, as from its game page
			std::string sys, rom;
			cs >> sys;
			std::getline(cs >> std::ws, rom);
			std::string name = rom.substr(rom.rfind('/') + 1);
			settings.openAchievements(name.substr(0, name.rfind('.')), rom, sys);
			logf("achopen %s %s: %s", sys.c_str(), rom.c_str(), settings.achState().c_str());
		}
		else if (op == "gamesys")
		{
			// gamesys <system id> <rom>: the game panel's game (before gamepanel): its system and file, as runGame gives them
			std::string sys, rom;
			cs >> sys;
			std::getline(cs >> std::ws, rom);
			settings.gameSystem(sys);
			settings.gameRom(rom);
			logf("gamesys %s %s", sys.c_str(), rom.c_str());
		}
		else if (op == "gstates")
		{
			// gstates <dir>: the game panel's save states for <dir>/test.gba, states in <dir> (before gamepanel)
			std::string dir;
			std::getline(cs >> std::ws, dir);
			settings.gameRom(dir + "/test.gba", dir);
			logf("gstates %s", dir.c_str());
		}
		else if (op == "ndsoverlay")
		{
			// ndsoverlay [rom]: the DS companion's overlay (nds/overlay.h) end to end, as on the handheld: this process
			// paints in runWhileGame while a child plays BananaDS's part (ndsPresenterTest); the game's end is the child's.
			// Without a ROM the overlay's test page; with one of the nine games the companion's pages with its ROM data
			std::string romPath;
			std::getline(cs >> std::ws, romPath);
			const std::string f = o.headless + "companion-overlay.shm";
			nds::setAssets(o.assets);
			nds::Overlay ov;
			if (!ov.create(o.w, o.h, f)) { logf("ndsoverlay: no file"); return 2; }
			std::unique_ptr<nds::OverlayPage> page;
			if (romPath.empty()) page = nds::makeTestPage(ov);
			else
			{
				std::string err;
				auto r = nds::loadRom(romPath, o.headless + "nds-cache", &err);
				if (!r) { logf("ndsoverlay: %s: %s", romPath.c_str(), err.c_str()); return 2; }
				auto pp = std::make_unique<nds::PagesPage>(ov, o.assets, variant == "light");
				nds::PageData d;
				d.rom = r;
				pp->setData(d);
				page = std::move(pp);
				logf("ndsoverlay: %s", r->game.title.c_str());
			}
			fflush(nullptr);
			pid_t pid = fork();
			if (pid == 0) _exit(ndsPresenterTest(f, o.headless, !romPath.empty()));
			int status = 0;
			nds::runWhileGame(ov, *page, pid, status);
			const bool ok = WIFEXITED(status) && WEXITSTATUS(status) == 0;
			logf("ndsoverlay: the presenter %s; %llu pictures sent (%.0f KB)", ok ? "passed" : "FAILED", (unsigned long long)ov.framesSent,
				ov.bytesSent / 1024.0);
			ov.close();
			if (!ok || access(f.c_str(), F_OK) == 0) return 1;
		}
		else if (op == "rablock")
		{
			// rablock <file>: an emulator's RetroAchievements block (bcomp.h) from "key value" lines - state N, game N,
			// rp text, near id percent measured title..., unlock id title... - through a producer in this process
			std::string path;
			std::getline(cs >> std::ws, path);
			static CompLink link;
			static bcomp_producer prod;
			if (!link.open())
			{
				link.create(o.headless + "companion.shm");
				bcomp_attach(&prod, (o.headless + "companion.shm").c_str());
				bcomp_publish(&prod);
			}
			std::ifstream f(path);
			std::string ln;
			bcomp_ra_begin(&prod);
			bcomp_ra& ra = prod.shm->ra;
			int nn = 0;
			while (std::getline(f, ln))
			{
				std::istringstream ls(ln);
				std::string k;
				ls >> k;
				if (k == "state") ls >> ra.state;
				else if (k == "game") ls >> ra.game_id;
				else if (k == "rp") { std::string v; std::getline(ls >> std::ws, v); snprintf(ra.rp, sizeof ra.rp, "%s", v.c_str()); }
				else if (k == "near" && nn < BCOMP_RA_NEAR)
				{
					bcomp_ra_near& n = ra.near_[nn++];
					std::string m, t;
					ls >> n.id >> n.percent >> m;
					std::getline(ls >> std::ws, t);
					snprintf(n.measured, sizeof n.measured, "%s", m.c_str());
					snprintf(n.title, sizeof n.title, "%s", t.c_str());
				}
				else if (k == "unlock") { uint32_t id = 0; std::string t; ls >> id; std::getline(ls >> std::ws, t); bcomp_ra_push(&prod, BCOMP_EV_UNLOCK, id, "", t.c_str()); }
			}
			bcomp_ra_end(&prod);
			settings.link = &link;
			settings.gameUpdate(now);
			logf("rablock %s: state %u rp '%s' near %d", path.c_str(), ra.state, ra.rp, nn);
		}
		else if (op == "gcaudit")
		{
			// gcaudit <definitions folder>: every definition's pages drawn once (nothing read): what may want a look
			std::string dir;
			std::getline(cs >> std::ws, dir);
			std::istringstream idx(gcomp::makeIndex(dir));
			std::string ln;
			int n = 0, issues = 0;
			while (std::getline(idx, ln))
			{
				if (ln.empty() || ln[0] == '#') continue;
				std::string why;
				auto d = gcomp::loadDef(dir + "/" + ln.substr(0, ln.find('\t')), &why);
				if (!d) { logf("gcaudit %s: %s", ln.c_str(), why.c_str()); issues++; continue; }
				static gcomp::Engine gc;
				gc.openDef(d);
				gc.requests(0);
				settings.companion = nullptr;
				settings.gameComp = &gc;
				settings.gameOpen(d->title, "Game Boy Advance", 1, true);
				issues += settings.gcAudit([&](const std::string& l) { logf("gcaudit %s", l.c_str()); });
				settings.gameClose();
				settings.gameComp = nullptr;
				n++;
			}
			logf("gcaudit: %d definitions, %d to look at", n, issues);
		}
		else if (op == "gcfeed")
		{
			// gcfeed <file>: the game companion's requests (logged), then the file as RetroArch's answers ("-": none)
			std::string path;
			std::getline(cs >> std::ws, path);
			if (!settings.gameComp) { logf("gcfeed: no companion"); return 2; }
			std::string r = settings.gameComp->requests(now + 1e9);	// (always due)
			std::string d;
			if (path != "-") { std::ifstream f(path); std::stringstream b; b << f.rdbuf(); d = b.str(); }
			settings.gameComp->feed(d.data(), d.size());
			settings.gameUpdate(now);
			std::string one = r;
			std::replace(one.begin(), one.end(), '\n', ';');
			logf("gcfeed %s: asked %d (%s) seen %d", path.c_str(), settings.gameComp->reads(), one.c_str(), (int)settings.gameComp->snapshot().seen);
		}
		else if (op == "gbutton")
		{
			// gbutton <f|back|l2|r2|l3|r3>: that button pressed while the game runs (F: the menu; a Companion button
			// switches between the menu and the companion)
			std::string b;
			cs >> b;
			const int code = b == "f" ? BTN_MODE : b == "back" ? BTN_Z : b == "l2" ? BTN_TL2 : b == "r2" ? BTN_TR2 : b == "l3" ? BTN_THUMBL : b == "r3" ? BTN_THUMBR : 0;
			const bool changed = settings.gameButton(code, now);
			logf("gbutton %s: %s view %s", b.c_str(), changed ? "switched" : "nothing", settings.gamePanelView().c_str());
		}

        else if(op=="gquitassert") {
            int expected=0;cs>>expected;
            if(settings.gameQuitPending()!=(expected!=0)) {logf("FAIL quit modal expected %d",expected);return 2;}
            logf("PASS quit modal %d",expected);
        }
        else if(op=="gquitkey") {
            std::string key,kind,expected;cs>>key>>kind>>expected;
            InputEvent ev{};ev.type=kind=="release"?InputEvent::RELEASE:InputEvent::PRESS;
            ev.key=key=="a"?Key::A:key=="b"?Key::B:key=="f"?Key::MENU:Key::START;
            Settings::GameAction a;settings.gameConfirmKey(ev,a);
            if(a!=(expected=="quit"?Settings::G_QUIT:Settings::G_NONE)) {logf("FAIL quit key");return 2;}
            logf("PASS quit key %s %s",key.c_str(),kind.c_str());
        }
		else if (op == "safast")
		{
			std::string phase, runtime; cs>>phase; std::getline(cs>>std::ws,runtime);
			settings.rpgLaunchStatus(phase,runtime);
		}
		else if (op == "gfast")
		{
			int on = -1;
			if (!(cs >> on) || (on != 0 && on != 1)) return 2;
			settings.gameLibretroFastForward(on != 0);
		}
		else if (op == "safastassert")
		{
			int expected=0; cs>>expected;
			if(settings.saQuickFast()!=(expected!=0)) {logf("FAIL SA fast expected=%d",expected);return 2;}
			logf("PASS SA fast %d",expected);
		}
		else if (op == "saslotassert")
		{
			int slot=0; cs>>slot;
			if(settings.saQuickSlot()!=slot) {logf("FAIL SA slot expected=%d actual=%d",slot,settings.saQuickSlot());return 2;}
			logf("PASS SA slot %d",slot);
		}
		else if (op == "gtouch" || op == "satoptouch")
		{
			// gtouch <x> <y>: a tap on the game panel, in px of a 640x480 panel
			float x = 0, y = 0;
			cs >> x >> y;
			float k = o.h / 480.0f;
			const bool top=op=="satoptouch";
			if(top) settings.saTopTouch(x*k,y*k,true);
			else settings.gameTouch(x*k,y*k,true);
			const Settings::GameAction act = top?settings.saTopTouch(x*k,y*k,false):settings.gameTouch(x*k,y*k,false);
			settings.gameUpdate(now);
			logf("gtouch %.0f %.0f: action %d keys %d view %s", x, y, (int)act, settings.gameKeysOpen() ? 1 : 0, settings.gamePanelView().c_str());
			std::string expected;
			if (cs >> expected) {
				const auto want=expected=="quit"?Settings::G_QUIT:expected=="reset"?Settings::G_RESET:expected=="menu"?Settings::G_MENU:expected=="save"?Settings::G_SAVE:expected=="load"?Settings::G_LOAD:expected=="fast"?Settings::G_FFWD:expected=="fps"?Settings::G_FPS:Settings::G_NONE;
				if (act!=want) { logf("FAIL gtouch expected %s",expected.c_str()); return 2; }
				logf("PASS gtouch %s",expected.c_str());
			}
		}
		else if (op == "gbahost")
		{
			// gbahost: waits (up to 10 s) for the GBA companion's ROM data (gamepanel's host)
			if (!settings.companion) { logf("gbahost: no companion"); return 2; }
			for (int i = 0; i < 1000; i++)
			{
				settings.gameUpdate(now);
				if (settings.gbaReady() != 0) break;
				usleep(10000);
			}
			settings.gameUpdate(now);
			logf("gbahost: %s %s view %s", settings.gbaReady() > 0 ? "ready" : settings.gbaReady() < -1 ? "unsupported" : settings.gbaReady() < 0 ? "failed" : "timeout",
				settings.gbaTitle().c_str(), settings.gamePanelView().c_str());
		}
		else if (op == "gshot")
		{
			std::string name; cs >> name;
			settings.gameUpdate(now);
			if(settings.runningGameSettingsOpen()) {settings.update(now);settings.render();}
			else settings.gameRender();
			if (!save(0, o.headless + name + "-top.png") || !save(1, o.headless + name + "-bot.png")) { logf("can't write %s", name.c_str()); return 1; }
			logf("gshot %s", name.c_str());
		}
		else if (op == "rpgvolumecheck")
		{
			const std::string path=o.headless+"volume-event";
			auto event=[&](const char* text) {
				std::ofstream f(path+".new"); f<<text; f.close();
				return rename((path+".new").c_str(),path.c_str())==0;
			};
			if(!event("volume 20\n")) return 2;
			RpgVolume v(path);
			if(v.check(1000)||v.active(1000)) return 2;
			if(!event("brightness 50\n")||v.check(1100)) return 2;
			if(!event("volume 65\n")||!v.check(1200)||v.value()!=65||!v.active(1200)) return 2;
			v.render(settings,o.w,o.h,1200);
			if(std::any_of(v.pixels.begin(),v.pixels.end(),[](uint32_t p){return p!=0;})) return 2;
			v.render(settings,o.w,o.h,1360);
			auto middle=v.pixels;
			if(v.width!=o.w||v.height!=int(std::lround(46.0*o.w/640.0))) return 2;
			if(middle.empty()||middle[0]!=0) return 2;
			int opaque=0; for(auto p:middle) if((p>>24)==255) opaque++;
			if(opaque<1000) return 2;
			// Compare to the existing renderer, over a colored test frame.
			const uint32_t bg=0x00406382;
			SoftBackend reference(o.w,v.height);
			reference.beginScreen(0);
			reference.fill(0,0,o.w,v.height,rnds::Color::hex(bg));
			settings.levelOn(&reference,"Volume",65);
			reference.endScreen();
			std::vector<uint32_t> composed(size_t(o.w)*o.h,bg);
			v.composite(composed.data(),o.w);
			for(size_t i=0;i<middle.size();i++)
				for(int sh:{0,8,16}) if(std::abs(int((composed[i]>>sh)&255)-int((reference.pixels(0)[i]>>sh)&255))>3) {
					logf("FAIL volume composition pixel %zu",i); return 2;
				}
			for(size_t i=middle.size();i<composed.size();i++) if(composed[i]!=bg) return 2;
			settings.gameRender();
			v.composite(be.canvas(0),o.w);
			if(!save(0,o.headless+"volume-65-top.png")) return 2;
			if(v.check(1400)||!event("volume 0\n")||!v.check(1500)||v.value()!=0) return 2;
			v.render(settings,o.w,o.h,1700);
			if(v.pixels==middle) return 2;
			settings.gameRender();
			v.composite(be.canvas(0),o.w);
			if(!save(0,o.headless+"volume-0-top.png")) return 2;
			if(!event("volume 100\n")||!v.check(1800)||v.value()!=100||!v.active(3200)||v.active(3300)) return 2;
			v.render(settings,o.w,o.h,2000);
			settings.gameRender();
			v.composite(be.canvas(0),o.w);
			if(!save(0,o.headless+"volume-100-top.png")) return 2;
			v.render(settings,o.w,o.h,3300);
			if(std::any_of(v.pixels.begin(),v.pixels.end(),[](uint32_t p){return p!=0;})) return 2;
			unlink(path.c_str());
			logf("PASS RPG volume identical level card, alpha composition, stale/brightness rejection, slide, repeat, timeout");
		}
		else if (op == "swipe")
		{
			// swipe <x1> <y1> <x2> <y2>: a finger down at one point and up at the other, on the bottom panel (the settings',
			// else the menu's)
			float x1 = 0, y1 = 0, x2 = 0, y2 = 0;
			cs >> x1 >> y1 >> x2 >> y2;
			float k = o.h / 480.0f;
			if (!settings.isOpen())
			{
				ui.touch(1, x1 * k, y1 * k, true);
				logf("swipe %.0f %.0f -> %.0f %.0f: %s", x1, y1, x2, y2, ui.touch(1, x2 * k, y2 * k, false) ? "used" : "unused");
				continue;
			}
			settings.touch(x1 * k, y1 * k, true);
			logf("swipe %.0f %.0f -> %.0f %.0f: settings result %d", x1, y1, x2, y2, (int)settings.touch(x2 * k, y2 * k, false));
		}
		else if (op == "unlink")
		{
			// unlink <path>: remove a test file after a completed headless shot
			std::string path;
			std::getline(cs >> std::ws, path);
			if (path.empty() || std::remove(path.c_str()) != 0) { logf("unlink %s: %s", path.c_str(), strerror(errno)); return 1; }
			logf("unlink %s", path.c_str());
		}
		else if (op == "shot" || op == "snap")
		{
			// snap: the menu as one frame on the device shows it, its pictures' loads finished once (a shot settles
			// twice: a picture the cache dropped meanwhile is back)
			std::string name; cs >> name;
			double t0 = 0, t1 = 0;
			if (op == "snap") { settle(); t0 = nowMs(); ui.render(); t1 = nowMs(); }
			else if (settings.isOpen())
			{
				settings.update(now);	// what came back since the last command (a press skips the update below)
				settings.update(now);
				settings.render();
				t0 = nowMs(); settings.render(); t1 = nowMs();
			}
			else
			{
				settle(); ui.render(); settle(); ui.render();
				t0 = nowMs();
				ui.render();
				t1 = nowMs();
			}
			if (!save(0, o.headless + name + "-top.png") || !save(1, o.headless + name + "-bot.png")) { logf("can't write %s", name.c_str()); return 1; }
			logf("shot %s (frame %.2f ms, wake %d)", name.c_str(), t1 - t0, ui.nextWake());
		}
		else if (op == "azahar-migration")
		{
			std::string name, language;
			cs >> name >> language;
			if (!drawAzaharMigration(be, o, language == "ko") ||
			    !save(0, o.headless + name + "-top.png") ||
			    !save(1, o.headless + name + "-bot.png")) return 1;
		}
		else if (op == "splash")
		{
			// splash <name> <ms> [ready]: the boot animation at that time
			std::string name; double t = 0; int ready = 0;
			cs >> name >> t >> ready;
			static Splash sp;
			static bool loaded = false;
			if (!loaded && !(loaded = sp.load(o.splash, o.banana + "/banana-48.png", variant, o.w, o.h))) { logf("no splash assets in %s", o.splash.c_str()); return 1; }
			sp.draw(be.canvas(0), be.canvas(1), t, ready != 0);
			if (!save(0, o.headless + name + "-top.png") || !save(1, o.headless + name + "-bot.png")) return 1;
			logf("splash %s at %.0f ms", name.c_str(), t);
		}
		else if (op == "outro")
		{
			// outro <name> <ms>: the shutdown animation at that time
			std::string name; double t = 0;
			cs >> name >> t;
			static Splash sp;
			static bool loaded = false;
			if (!loaded && !(loaded = sp.load(o.splash, o.banana + "/banana-48.png", variant, o.w, o.h))) { logf("no splash assets in %s", o.splash.c_str()); return 1; }
			sp.onCue = [](const std::string& n) { logf("outro cue %s", n.c_str()); };
			sp.drawOutro(be.canvas(0), be.canvas(1), t);
			if (!save(0, o.headless + name + "-top.png") || !save(1, o.headless + name + "-bot.png")) return 1;
			logf("outro %s at %.0f ms", name.c_str(), t);
		}
		else if (op == "bench")
		{
			// bench N [EVERY BUTTON]: N frames 16.7 ms apart, as the panels would show them: the main thread's time per
			// frame (the engine's and the backend's; the drawing alone after it, then the picture worker's, done between
			// the two here), pressing
			// BUTTON every EVERY frames (scrolling)
			int n = 60, every = 0; std::string bn;
			cs >> n >> every >> bn;
			Key bk = bn == "left" ? Key::LEFT : bn == "up" ? Key::UP : bn == "down" ? Key::DOWN : Key::RIGHT;
			double total = 0, worst = 0, draw = 0, drawWorst = 0, work = 0, workWorst = 0;
			be.skipped = 0;
			be.redrawn = 0;
			be.composeMs = 0;
			std::vector<double> dts;
			for (int i = 0; i < n; i++)
			{
				now += 1000.0 / 60;
				rnds::UI::Button btn;
				if (every > 0 && i % every == 0 && uiButton(bk, btn)) ui.press(btn);
				double t0 = nowMs();
				ui.update(now);
				double t1 = nowMs();
				ui.finishWork();
				double t2 = nowMs();
				ui.render();
				double t3 = nowMs(), dt = (t1 - t0) + (t3 - t2);
				total += dt; worst = std::max(worst, dt);
				dts.push_back(dt);
				draw += t3 - t2; drawWorst = std::max(drawWorst, t3 - t2);
				work += t2 - t1; workWorst = std::max(workWorst, t2 - t1);
			}
			// (the main thread's time: the worker's runs beside it on the device)
			std::sort(dts.begin(), dts.end());
			double p95 = dts.empty() ? 0 : dts[std::min(dts.size() - 1, (size_t)(dts.size() * 0.95))];
			int over = 0;
			for (double d : dts) over += d > 16.7;
			logf("bench: %d frames, %.2f ms average, %.2f ms p95, %d over 16.7 ms (composing the screens %.2f ms average)", n, n ? total / n : 0, p95, over, n ? be.composeMs / n : 0);
			logf("bench: %d frames, %.2f ms average, %.2f ms worst (drawing %.2f / %.2f; the worker %.2f / %.2f), %d of %d screens unchanged, %.1f%% of pixels drawn again", n, total / n, worst,
				draw / n, drawWorst, work / n, workWorst, be.skipped, 2 * n, 100.0 * be.redrawn / (2.0 * n * be.width() * be.height()));
		}
		else if (!op.empty()) { logf("unknown command %s", op.c_str()); return 2; }
		if (settings.isOpen()) { settings.update(now); settings.update(now); }
		if (lib.pendingLaunch() >= 0 && lib.pendingLaunch() >= lib.gameCount()) lib.clearLaunch();	// (the shelf changed under it)
		if (lib.pendingLaunch() >= 0)
		{
			int g = lib.pendingLaunch();
			recordEvent("game", "start: %s (%s)", lib.gameAt(g).title.c_str(), lib.systemOf(g).id.c_str());
			lib.clearLaunch();
			// (an internal page's entry first: in a test there is no .app file for it, so no game at g)
			if (!lib.parentalOn() && openPage(settings, internalPage(lib.systemOf(g)))) { ui.setHome(lib.currentShelf()); logf("launch %d: %s open", g, lib.systemOf(g).run.c_str()); }
			else if (parental::playLeft(o.data) == 0) logf("launch refused: today's play time is up");
			else { logf("launch %d: %s (system %s)", g, lib.gameAt(g).path.c_str(), lib.systemOf(g).id.c_str()); lastLaunch = g; }
		}
		ui.update(now);
		if (rearrange(lib, ui)) logf("shelf: %d systems, cursor on %s", lib.systemCount(), lib.shelf(ui.systemIndex()).def.id.c_str());
	}
	return 0;
}

// a process's start time (/proc/<pid>/stat field 22): the pid file's second word, so a reused pid is not the game
static unsigned long long procStart(pid_t pid)
{
	char path[32], buf[1024];
	snprintf(path, sizeof path, "/proc/%d/stat", (int)pid);
	FILE* f = fopen(path, "r");
	if (!f || !fgets(buf, sizeof buf, f)) { if (f) fclose(f); return 0; }
	fclose(f);
	char* q = strrchr(buf, ')');
	if (!q) return 0;
	q += 2;
	for (int i = 0; i < 19 && *q; i++) { while (*q && *q != ' ') q++; while (*q == ' ') q++; }
	return strtoull(q, nullptr, 10);
}

// a command to the non-blocking game-panel pipe: EAGAIN is retried for 200 ms (a loading game isn't reading yet)
static bool pipeWrite(int fd, const char* p, size_t n)
{
	const double until = nowMs() + 200;
	while (n)
	{
		ssize_t w = write(fd, p, n);
		if (w > 0) { p += w; n -= (size_t)w; continue; }
		if (w == 0) return false;
		if (w < 0 && errno == EINTR) continue;
		if (w < 0 && errno == EAGAIN)
		{
			int left = (int)(until - nowMs());
			if (left > 0)
			{
				pollfd pf = { fd, POLLOUT, 0 };
				int r = poll(&pf, 1, left);
				if (r < 0 && errno == EINTR) continue;
				if (r > 0) continue;
			}
		}
		return false;
	}
	return true;
}

// ---- the boot animation and the hand-over to the menu --------------------------------------------------------
// one frame to the panels, then wait for its flip (or a signal)
static int gUnsent = 0;	// frames present() refused because a flip was still pending (never shown)
// The wait for the flips. A signal (bananad's after a wake, a volume key's) interrupts poll() (EINTR): it used to end the
// wait with the flips still pending, and nothing read their event after that: present() refused every later frame
// ("a flip still pending") and the panels kept one picture until the menu's loop took over (the first boot's arrival
// "froze", 2026-10-27). Now the wait goes on after EINTR, and a frame still waits for an earlier flip before it goes.
static void waitFlips(Display& disp, int sig)
{
	const double until = nowMs() + 250;	// (a flip event never comes: not waited on for good)
	while (disp.flipPending() && nowMs() < until)
	{
		pollfd p[2] = { { disp.pollFd(), POLLIN, 0 }, { sig, POLLIN, 0 } };
		int r = poll(p, sig >= 0 ? 2 : 1, 100);
		if (r < 0 && errno == EINTR) continue;
		if (r <= 0 || (sig >= 0 && (p[1].revents & POLLIN))) return;
		if (p[0].revents & POLLIN) disp.handleEvents();
	}
}
static void showFrame(Display& disp, SoftBackend& be, int sig)
{
	if (disp.flipPending()) waitFlips(disp, sig);
	const uint32_t* scr[2] = { be.pixels(0), be.pixels(1) };
	Damage dmg[2] = { be.takeDamage(0), be.takeDamage(1) };
	if (disp.flipPending()) gUnsent++;
	if (!disp.present(scr, dmg)) return;
	waitFlips(disp, sig);
}

// A static notice owns the panels until rcS finishes moving and verifying the saves.
static bool drawAzaharMigration(SoftBackend& be, const Options& o, bool korean)
{
	const std::string cjk = o.assets + "/fonts/fusion-pixel-12px-proportional-zh_hans.ttf";
	auto font = korean ? rnds::Font::load(cjk) : nullptr;
	if (!font)
	{
		korean = false;
		font = rnds::Font::load(o.banana + "/fonts/Inter-SemiBold.ttf");
	}
	if (!font) return false;
	const float W = be.width(), H = be.height(), scale = H / 480.0f;
	const rnds::Color yellow{1.0f, 0.81f, 0.34f, 1.0f}, white{0.96f, 0.97f, 0.99f, 1.0f};
	auto line = [&](const char* text, float y, float px, const rnds::Color& tint) {
		rnds::TextStyle st{font, std::round(px * scale)};
		auto layout = rnds::layoutLine(rnds::utf8to32(text), st);
		auto glyphs = rnds::renderLine(layout, st, 1, font->ascent(st.size));
		be.draw(be.upload(glyphs.bmp, false), std::round((W - layout.width) / 2) - glyphs.padX,
			std::round(H / 2 + y * scale) - glyphs.padY, glyphs.bmp.w, glyphs.bmp.h, tint);
	};
	for (int panel = 0; panel < 2; ++panel)
	{
		be.beginScreen(panel);
		be.fill(0, 0, W, H, {0.055f, 0.075f, 0.11f, 1.0f});
		line(korean ? "업데이트 후 첫 준비" : "FIRST START AFTER UPDATE", -91, 19, yellow);
		line(korean ? "3DS 저장 데이터를 옮기는 중입니다" : "Moving your 3DS save data", -47, 26, white);
		be.fill(W / 2 - 42 * scale, H / 2 + 1 * scale, 84 * scale, 3 * scale, yellow);
		line(korean ? "전원을 끄거나 SD 카드를 빼지 말아 주세요." : "Do not turn off or remove the SD card.", 28, 21, white);
		line(korean ? "완료되면 자동으로 메뉴가 열립니다." : "The menu will open when this is done.", 65, 19, white);
		be.endScreen();
	}
	return true;
}

static int azaharMigrationNotice(const Options& o)
{
	auto settings = readSettings(o.data);
	const bool korean = settings["language"].empty() || settings["language"] == "ko";
	Display disp;
	std::string err;
	if (!disp.open(o.top, err) || !disp.masterAtOpen) return 1;
	SoftBackend be(disp.width(), disp.height());
	if (!drawAzaharMigration(be, o, korean)) return 1;
	showFrame(disp, be, -1);
	if (disp.flipPending()) waitFlips(disp, -1);
	if (disp.flipPending() || disp.failedSets) return 1;
	std::puts("ready");
	std::fflush(stdout);
	// The parent closes this pipe on both success and failure. No idle CPU work.
	char untilDone;
	while (read(STDIN_FILENO, &untilDone, 1) < 0 && errno == EINTR) {}
	return 0;
}

static Splash gSplash;

// plays until the intro is over and the menu is ready (with the animation off: only the wait for the menu)
static void playSplash(Display& disp, SoftBackend& be, const Options& o, const std::string& variant, bool on,
	std::atomic<bool>& ready, Sound& sound, int sig)
{
	if (!on || !gSplash.load(o.splash, o.banana + "/banana-48.png", variant, be.width(), be.height()))
	{
		while (!ready) usleep(2000);
		return;
	}
	gSplash.onCue = [&sound](const std::string& n) { sound.playBase(n); };	// (the intro: the menu's own sounds)
	double t0 = nowMs();
	for (;;)
	{
		double t = nowMs() - t0;
		bool r = ready;
		if (gSplash.finished(t, r)) break;
		gSplash.draw(be.canvas(0), be.canvas(1), t, r);
		showFrame(disp, be, sig);
		int wait = gSplash.nextFrame(nowMs() - t0, ready);
		if (wait > 16) usleep(std::min(wait, 50) * 1000);	// waiting on the library: look again now and then
	}
}

// The iris: on each panel a circle round its centre, the picture inside it and black outside. Its edge goes in steps
// of the splash's own pixels (2 at 480 lines), as pixel art would draw it; timed by the clock, a frame each refresh.
struct Iris
{
	Display& disp;
	SoftBackend& be;
	int W, H, block;
	size_t n;
	float full;
	// the boot's (the user: the boot animation keeps its length, only the boot itself gets faster); after a game the
	// opening is GAME_OPEN, 3x as fast
	static constexpr double CLOSE = 360, HOLD = 70, OPEN = 450, GAME_OPEN = 150;
	Iris(Display& d, SoftBackend& b) : disp(d), be(b), W(b.width()), H(b.height())
	{
		n = (size_t)W * H;
		block = std::max(1, (int)std::lround(2 * H / 480.0f));
		full = std::sqrt((float)(W * W + H * H)) / 2 + block;	// the corners
	}
	void frame(const std::vector<uint32_t>* src, float r)
	{
		for (int sc = 0; sc < 2; sc++)
		{
			uint32_t* d = be.canvas(sc);
			for (int y0 = 0; y0 < H; y0 += block)
			{
				// the row band's half-width inside the circle, in whole blocks
				float dy = (y0 + block * 0.5f) - H * 0.5f;
				float h2 = r * r - dy * dy;
				int half = h2 > 0 ? (int)(std::sqrt(h2) / block) * block : -1;
				int xa = half < 0 ? W : std::max(0, W / 2 - half), xb = half < 0 ? W : std::min(W, W / 2 + half);
				for (int y = y0; y < std::min(H, y0 + block); y++)
				{
					uint32_t* row = d + (size_t)y * W;
					const uint32_t* sr = src[sc].data() + (size_t)y * W;
					if (xa > 0) std::fill(row, row + xa, 0xff000000u);
					if (xb > xa) std::copy(sr + xa, sr + xb, row + xa);
					if (xb < W) std::fill(row + std::max(xa, xb), row + W, 0xff000000u);
				}
			}
		}
		be.invalidate();
		showFrame(disp, be, -1);
	}
	// the circle closing over a still picture to black: slow at first, faster into the point (no lingering at a small
	// circle)
	void close(const std::vector<uint32_t>* pic, double dur)
	{
		const double t0 = nowMs();
		for (;;)
		{
			double p = (nowMs() - t0) / dur;
			if (p >= 1) break;
			frame(pic, full * (float)(1 - p * p));
		}
		frame(pic, 0);
	}
	// black until holdUntil, then the circle opening on a still picture: fast at first, settling; the picture is left on
	// the canvas
	void open(const std::vector<uint32_t>* pic, double holdUntil, double dur)
	{
		for (int sc = 0; sc < 2; sc++) std::fill(be.canvas(sc), be.canvas(sc) + n, 0xff000000u);
		be.invalidate();
		while (nowMs() < holdUntil) showFrame(disp, be, -1);
		const double t2 = nowMs();
		for (;;)
		{
			double p = (nowMs() - t2) / dur;
			if (p >= 1) break;
			float e = (float)p; e = 1 - (1 - e) * (1 - e) * (1 - e);
			frame(pic, full * e);
		}
		for (int sc = 0; sc < 2; sc++) std::copy(pic[sc].begin(), pic[sc].end(), be.canvas(sc));
		be.invalidate();	// the next frame is drawn in full
	}
	// black for a moment, then the circle opening on the menu. The menu as it will be 300 ms on (before the opening
	// ends, so its clock never goes back), opened on as a still picture: a live menu frame (16-20 ms) each refresh made
	// the opening miss refreshes
	void openOn(Menu& ui, double hold, double dur = OPEN)
	{
		const double t1 = nowMs();
		std::vector<uint32_t> menu[2] = { std::vector<uint32_t>(n), std::vector<uint32_t>(n) };
		ui.update(t1 + 300);
		ui.finishWork();
		be.invalidate();
		ui.render();
		for (int sc = 0; sc < 2; sc++) std::copy(be.canvas(sc), be.canvas(sc) + n, menu[sc].begin());
		open(menu, t1 + hold, dur);
	}
};

// the splash hands over to the menu through the iris: closing over the splash's last frame to black, holding, then
// opening on the menu
static void irisToMenu(Display& disp, SoftBackend& be, Menu& ui)
{
	if (!gSplash.played()) return;
	Iris iris(disp, be);
	std::vector<uint32_t> was[2] = { std::vector<uint32_t>(be.pixels(0), be.pixels(0) + iris.n), std::vector<uint32_t>(be.pixels(1), be.pixels(1) + iris.n) };
	// the menu's first frame drawn now, before the circle closes (its first draw takes ~130 ms: the glyphs and boxes
	// made; with the splash's last frame still and on screen that wait doesn't show), the splash's put back
	ui.update(nowMs());
	ui.finishWork();
	be.invalidate();
	ui.render();
	for (int sc = 0; sc < 2; sc++) std::copy(was[sc].begin(), was[sc].end(), be.canvas(sc));
	iris.close(was, Iris::CLOSE);
	iris.openOn(ui, Iris::HOLD);
}

// ---- the first boot: the arrival, the setup faded in, and the Welcome into the menu at its end ----------------
static inline uint32_t mulPx(uint32_t p, uint32_t k)
{
	uint32_t rb = (p & 0x00ff00ffu) * k + 0x00800080u;
	rb = ((rb + ((rb >> 8) & 0x00ff00ffu)) >> 8) & 0x00ff00ffu;
	uint32_t g = (p & 0x0000ff00u) * k + 0x00008000u;
	g = ((g + ((g >> 8) & 0x0000ff00u)) >> 8) & 0x0000ff00u;
	return 0xff000000u | rb | g;
}

// a still picture on both panels faded between levels (0 black .. 4 itself), a level a step, in ms: the stepped fade of
// the arrival's (an old console's palette fade)
static void fadeSteps(Display& disp, SoftBackend& be, const std::vector<uint32_t>* pic, int from, int to, double ms)
{
	const int steps = std::abs(to - from), dir = to > from ? 1 : -1;
	if (!steps) return;
	const size_t n = (size_t)be.width() * be.height();
	const double t0 = nowMs();
	int shown = from;
	for (;;)
	{
		double p = (nowMs() - t0) / ms;
		int lvl = from + dir * std::min(steps, 1 + (int)(p * steps));
		if (lvl != shown)
		{
			shown = lvl;
			uint32_t k = (uint32_t)std::min(255, lvl * 64);
			for (int sc = 0; sc < 2; sc++)
			{
				uint32_t* d = be.canvas(sc);
				const uint32_t* sp = pic[sc].data();
				if (k >= 255) std::copy(sp, sp + n, d);
				else if (k == 0) std::fill(d, d + n, 0xff000000u);
				else for (size_t i = 0; i < n; i++) d[i] = mulPx(sp[i], k);
			}
			showFrame(disp, be, -1);
		}
		else usleep(2000);
		if (p >= 1 && shown == to) break;
	}
}

static void grab(SoftBackend& be, std::vector<uint32_t>* pic)
{
	const size_t n = (size_t)be.width() * be.height();
	for (int sc = 0; sc < 2; sc++) pic[sc].assign(be.pixels(sc), be.pixels(sc) + n);
}

// The first boot's arrival (arrival.h), from the boot animation's last frame to black. A or START skips to the setup;
// a signal (a shutdown, a wake from sleep) ends it too. Its frame times go to the log.
static void playArrival(Display& disp, SoftBackend& be, const Options& o, Input& input, Sound& sound, Settings& sv, int sig,
	const std::function<void()>& frameTick)
{
	Arrival a;
	if (!a.load(o.splash, be.width(), be.height())) { logf("arrival: no pictures in %s", o.splash.c_str()); return; }
	a.setStart(be.pixels(0), be.pixels(1));
	sv.renderCard("Welcome to", "", 174, 26);
	a.setCaption(be.pixels(0));
	a.onCue = [&sound](const std::string& c) { sound.playBase(c == "burst" ? "ready" : "fav"); };
	const double t0 = nowMs();
	const int flips0 = disp.failedFlips, sets0 = disp.failedSets, unsent0 = gUnsent;
	double last = -1, drawSum = 0, drawWorst = 0, gapWorst = 0;
	int frames = 0, moving = 0, missed = 0;
	bool skip = false, interrupted = false;
	std::string held;	// the signals that came meanwhile
	for (;;)
	{
		double t = nowMs() - t0;
		if (t >= Arrival::END) break;
		pollfd fds[40];
		int in[32], ni = input.fds(in, 32), nf = 0;
		fds[nf++] = { sig, POLLIN, 0 };
		for (int i = 0; i < ni; i++) fds[nf++] = { in[i], POLLIN, 0 };
		if (poll(fds, nf, 0) > 0)
		{
			if (fds[0].revents & POLLIN)
			{
				// a shutdown (SIGTERM, SIGINT) ends it; a wake (SIGUSR1: the lid opened, the power button) or a volume key
				// (SIGUSR2) doesn't: the next frame is drawn in full anyway. Each goes back in the pipe for the menu's loop
				char c;
				while (read(sig, &c, 1) == 1)
				{
					held.push_back(c);
					if (c == SIGTERM || c == SIGINT) interrupted = true;
				}
				if (interrupted) break;
				be.invalidate();
			}
			for (int i = 1; i < nf; i++)
				if (fds[i].revents & POLLIN)
					input.read(fds[i].fd, [&](const InputEvent& ev) { if (ev.type == InputEvent::PRESS && (ev.key == Key::A || ev.key == Key::START)) skip = true; });
		}
		if (skip) break;
		if (a.still(t)) { usleep(4000); last = -1; continue; }
		frameTick();	// (the CPU's clock up while it moves, as for the menu's animations)
		double d0 = nowMs();
		a.draw(be.canvas(0), be.canvas(1), t);
		double dd = nowMs() - d0;
		showFrame(disp, be, -1);
		double now = nowMs();
		frames++;
		drawSum += dd; drawWorst = std::max(drawWorst, dd);
		if (t < Arrival::WHITE && last > 0)
		{
			// the moving part: a frame that took more than one and a half refreshes missed one
			double gap = now - last;
			moving++;
			gapWorst = std::max(gapWorst, gap);
			if (gap > 25) missed++;
		}
		last = now;
	}
	if (!held.empty() && write(sigPipe[1], held.data(), held.size()) < 0) {}
	logf("arrival: %s after %.0f ms; %d frames, drawing %.2f ms average, %.2f worst; moving part: %d frames, %d missed a refresh, worst gap %.1f ms; flips refused %d (not shown at all %d), frames not sent (a flip still pending) %d",
		skip ? "skipped" : interrupted ? "interrupted" : "played", nowMs() - t0, frames, frames ? drawSum / frames : 0, drawWorst, moving, missed, gapWorst,
		disp.failedFlips - flips0, disp.failedSets - sets0, gUnsent - unsent0);
	if (skip || interrupted)
	{
		std::vector<uint32_t> pic[2];
		grab(be, pic);
		fadeSteps(disp, be, pic, 4, 0, 240);
	}
}

// the setup's first picture faded in from black (the arrival ends on black; the setup again after a restart starts from
// the boot animation, closed over by the iris first)
static void fadeInSettings(Display& disp, SoftBackend& be, Settings& sv)
{
	be.invalidate();
	sv.update(nowMs());
	sv.render();
	std::vector<uint32_t> pic[2];
	grab(be, pic);
	fadeSteps(disp, be, pic, 0, 4, 400);
	be.invalidate();
}

// the end of the first boot's setup: its last picture fades out, "Welcome" (and the DS's name) fades in and stays a
// moment, then the iris closes over it and opens on the menu, as after the boot animation
static void welcomeToMenu(Display& disp, SoftBackend& be, Menu& ui, Settings& sv, Sound& sound)
{
	std::vector<uint32_t> pic[2], card[2];
	grab(be, pic);
	fadeSteps(disp, be, pic, 4, 0, 320);
	usleep(250000);
	sv.renderCard("Welcome", sv.ownerName(), 196, 30);
	grab(be, card);
	sound.playBase("ready");
	fadeSteps(disp, be, card, 0, 4, 400);
	const double hold = nowMs() + 1400;
	// the menu's first frame drawn meanwhile (as irisToMenu does), the card put back
	ui.update(nowMs());
	ui.finishWork();
	be.invalidate();
	ui.render();
	for (int sc = 0; sc < 2; sc++) std::copy(card[sc].begin(), card[sc].end(), be.canvas(sc));
	while (nowMs() < hold) usleep(5000);
	Iris iris(disp, be);
	iris.close(card, Iris::CLOSE);
	iris.openOn(ui, Iris::HOLD);
}

// The shutdown: the menu (whatever is on the panels) closes through the iris, opens on the boot animation's last
// frame, and the animation plays backwards to black (Splash::drawOutro). ~1.9 s: rcK gives the menu up to 6 s to go.
static void playOutro(Display& disp, SoftBackend& be, const Options& o, const std::string& variant, Sound& sound)
{
	Splash sp;
	if (!sp.load(o.splash, o.banana + "/banana-48.png", variant, be.width(), be.height())) return;
	sp.onCue = [&sound](const std::string& n) { if (n == "eject") sound.playBase("back"); };	// (the outro: the menu's own)
	Iris iris(disp, be);
	std::vector<uint32_t> was[2] = { std::vector<uint32_t>(be.pixels(0), be.pixels(0) + iris.n), std::vector<uint32_t>(be.pixels(1), be.pixels(1) + iris.n) };
	std::vector<uint32_t> first[2] = { std::vector<uint32_t>(iris.n), std::vector<uint32_t>(iris.n) };
	sp.drawOutro(first[0].data(), first[1].data(), 0);
	iris.close(was, 280);
	iris.open(first, nowMs() + Iris::HOLD, 300);
	const double t0 = nowMs();
	for (;;)
	{
		double t = nowMs() - t0;
		sp.drawOutro(be.canvas(0), be.canvas(1), t);
		be.invalidate();
		showFrame(disp, be, -1);
		if (t >= Splash::OUTRO_END) break;
	}
}

// a game ended: the panels come back black (its pictures went with it), and the menu opens through the iris as it
// does after the boot animation
static void irisFromGame(Display& disp, SoftBackend& be, Menu& ui)
{
	Iris iris(disp, be);
	for (int sc = 0; sc < 2; sc++) std::fill(be.canvas(sc), be.canvas(sc) + iris.n, 0xff000000u);
	be.invalidate();
	showFrame(disp, be, -1);
	iris.openOn(ui, 40, Iris::GAME_OPEN);
}

// The CPU's lowest clock raised to the menu's highest (banana-perf ui: schedutil up to 1416 MHz) from a press and while
// frames change the panels, and back 300 ms after the last one. schedutil only ramps up after an animation has started, so its first
// frames were drawn at 408 MHz, three times slower than the refresh allows on the RG DS Plus's 1024x768 panels (a
// scroll showed ~10-15% of its frames late). Starting a game puts it back as well (banana-perf sets the lowest clock).
struct ClockBoost
{
	const char* dir = "/sys/devices/system/cpu/cpufreq/policy0";
	bool on = false;
	double lastFrame = 0;
	std::string low;
	void write(const char* file, const std::string& v) { std::ofstream(std::string(dir) + "/" + file) << v << "\n"; }
	std::string read(const char* file) { std::ifstream f(std::string(dir) + "/" + file); std::string v; f >> v; return v; }
	void frame(double now)
	{
		lastFrame = now;
		if (on) return;
		if (read("scaling_governor") != "schedutil") return;	// a game's profile, or no cpufreq: leave it
		low = read("scaling_min_freq");
		std::string high = read("scaling_max_freq");
		if (low.empty() || high.empty()) return;
		write("scaling_min_freq", high);
		on = true;
	}
	void idle(double now) { if (on && now - lastFrame > 300) release(); }
	void release() { if (on) { write("scaling_min_freq", low); on = false; } }
	int wake(double now) const { return on ? std::max(1, (int)(lastFrame + 301 - now)) : -1; }	// ms until idle() has work
};

// The bottom panel's idle dim, for a RetroArch game running on the top screen (Mode A: its game panel is the bottom
// screen). After bottom_idle_seconds with no touch on the bottom screen (screen 1) and no button, the bottom panel's
// backlight goes down to bottom_dim_percent of its brightness (0: right off) and comes back at the next touch or
// button, in the same event handler, so the panel is lit again before the next frame. The menu and every non-RetroArch
// program keep the bottom screen awake: only runGame() takes ownership, and only when a RetroArch game panel is the
// bottom screen. Only the bottom backlight is written: the game on the top keeps running untouched, and the screen a
// game draws on is never dimmed. The bottom's path comes from bananad (/run/banana/backlight-bottom, from the
// backlight0); while banana-ui manages it, /run/banana/bottom-ui tells bananad's own menu dim (dim_minutes)
// to leave the bottom alone, so the two never fight over it.
struct BottomIdle
{
	std::string path;			// /sys/class/backlight/<bottom>; "" : no bottom panel (QEMU), nothing to do
	std::string data;			// the card's banana/ folder (/data/banana), for the brightness bananad saved
	int max = 0, level = 0;		// its max_brightness and the level to come back to
	double seconds = 0;			// the idle timeout; 0: off
	int percent = 0;			// dimmed to this percent of its brightness; 0: the backlight off
	bool owned = false;			// banana-ui is managing the bottom (the marker is written, the timer armed)
	bool dimmed = false;
	double last = 0;

	static int readInt(const std::string& p)
	{
		std::ifstream f(p);
		int v = 0;
		f >> v;
		return v;
	}
	void write(int v) { std::ofstream f(path + "/brightness"); f << v << "\n"; }
	// the timeout and the dim level from settings.conf, and the bottom's path from bananad (once, at startup)
	void configure(double sec, int pc, const std::string& dataDir)
	{
		data = dataDir;
		seconds = sec;
		percent = pc;
		path.clear(); max = level = 0;
		std::ifstream f("/run/banana/backlight-bottom");
		std::getline(f, path);
		while (!path.empty() && (path.back() == '\n' || path.back() == '\r' || path.back() == ' ')) path.pop_back();
		if (path.rfind("/sys/class/backlight/", 0) != 0) { path.clear(); return; }
		max = readInt(path + "/max_brightness");
		level = readInt(path + "/brightness");
		if (max <= 0) { path.clear(); return; }
	}
	// banana-ui has (or no longer has) the bottom panel to itself: the marker tells bananad, and losing it restores
	void setOwned(bool on, double now)
	{
		if (on && (seconds <= 0 || path.empty())) on = false;
		if (on == owned) return;
		owned = on;
		if (on) { std::ofstream("/run/banana/bottom-ui") << "1\n"; last = now; }
		else { if (dimmed) { write(want()); dimmed = false; } unlink("/run/banana/bottom-ui"); }
	}
	// the level to come back to: the user's brightness as bananad saved it (a brightness key pressed while the bottom
	// was dimmed changed it), else the level read when it dimmed
	int want()
	{
		// banana/backlight is "<top> <bottom>" in thousandths (one number before 0.4.2: both)
		std::ifstream f(data + "/backlight");
		int top = 0, bottom = 0;
		f >> top;
		if (!(f >> bottom)) bottom = top;
		if (bottom >= 50 && bottom <= 1000 && max > 0) return std::max(1, max * bottom / 1000);	// (under 5%: bananad's floor)
		return level;
	}
	// a touch on the panel, an achievement shown on it: the timer restarts, and a dimmed bottom comes back at once
	void activity(double now)
	{
		last = now;
		if (dimmed) { write(want()); dimmed = false; }
	}
	// bananad changed the brightness (F + volume writes every backlight): adopt the level it just set, so the next
	// restore cannot put an older one back
	void adopt(int pct, double now)
	{
		if (max > 0) level = std::max(1, max * std::max(0, std::min(100, pct)) / 100);
		dimmed = false;
		last = now;
	}
	// called from the game panel's loop while a RetroArch game runs (owned); a no-op anywhere else
	void tick(double now)
	{
		if (!owned || dimmed || now - last < seconds * 1000.0) return;
		level = readInt(path + "/brightness");
		// a percent of the brightness it has now, not of the panel's maximum (dimmed to 25% of max, a bottom panel set
		// to 15% got brighter when it "dimmed"); at least 1, so dimmed never reads as off. 0: off
		write(percent <= 0 ? 0 : std::max(1, level * percent / 100));
		dimmed = true;
	}
};

// BANANA_FRAME_STATS=1: a log line for each second the menu presented frames: how many, the gaps between presents in
// refreshes, and the time to draw a frame and to copy it to the panels (for judging the menu's smoothness on a device)
struct FrameStats
{
	bool on = getenv("BANANA_FRAME_STATS") != nullptr;
	double start = 0, last = 0, drawSum = 0, drawMax = 0, copySum = 0, copyMax = 0;
	int frames = 0, draws = 0, gap[4] = {};
	// a press's way to the panels: the kernel's event, the frame it changed drawn (from, to), handed to the panels, and
	// both panels' flips done (the vblank that shows it), one log line a press
	double pressAt = 0, drawFrom = 0, drawTo = 0, presentAt = 0;
	void press(double t)
	{
		if (!on) return;
		if (t <= 0) t = nowMs();
		if (pressAt > 0 && t - pressAt > 1000) pressAt = drawFrom = drawTo = presentAt = 0;	// (one that drew nothing)
		if (pressAt == 0) pressAt = t;
	}
	void draw(double t0, double ms)
	{
		if (!on) return;
		draws++; drawSum += ms; drawMax = std::max(drawMax, ms);
		if (pressAt > 0 && drawFrom == 0) { drawFrom = t0; drawTo = t0 + ms; }
	}
	void flipped(double t)
	{
		if (!on || presentAt == 0) return;
		logf("press: %.1f ms to the panels (read+wait %.1f, draw %.1f, copy+flip wait %.1f)", t - pressAt, drawFrom - pressAt, drawTo - drawFrom, t - drawTo);
		pressAt = drawFrom = drawTo = presentAt = 0;
	}
	void present(double t, double copyMs, bool flipped = true)
	{
		if (!on) return;
		if (drawFrom > 0 && presentAt == 0) { if (flipped) presentAt = t; else pressAt = drawFrom = drawTo = 0; }
		if (last > 0 && t - last < 500) { int g = (int)((t - last) / 16.667 + 0.5); gap[std::min(3, std::max(0, g - 1))]++; }
		if (start == 0) start = t;
		last = t;
		frames++; copySum += copyMs; copyMax = std::max(copyMax, copyMs);
		if (t - start >= 1000)
		{
			logf("frames: %d in %.0f ms, gaps 1:%d 2:%d 3:%d 4+:%d refreshes, draw %.1f/%.1f ms, copy %.1f/%.1f ms (avg/max)",
				frames, t - start, gap[0], gap[1], gap[2], gap[3], draws ? drawSum / draws : 0, drawMax, copySum / frames, copyMax);
			double keep[4] = { pressAt, drawFrom, drawTo, presentAt };
			*this = FrameStats();
			pressAt = keep[0]; drawFrom = keep[1]; drawTo = keep[2]; presentAt = keep[3];
		}
	}
};

int main(int argc, char** argv)
{
	Options o;
	o.assets = envOr("BANANA_ASSETS", o.assets);
	o.systems = envOr("BANANA_SYSTEMS", o.systems);
	o.roms = envOr("BANANA_ROMS", o.roms);
	o.data = envOr("BANANA_DATA", o.data);
	o.top = envOr("BANANA_TOP", o.top);
	o.touch = envOr("BANANA_TOUCH", o.touch);
	// --panels-on: rcS's first step at the boot (in the background): both panels powered up while the boot mounts the
	// card and starts the menu (on the RG DS Plus that power-up is ~1.2 s, on the RG DS ~0.3 s, and the menu waited for
	// it); the menu's own open then finds them lit. Nothing else read or drawn
	if (argc == 2 && !strcmp(argv[1], "--panels-on"))
	{
		Display early;
		early.handOver = true;
		std::string err;
		return early.open(o.top, err) ? 0 : 1;
	}
	if (argc == 2 && !strcmp(argv[1], "--azahar-migration-notice"))
		return azaharMigrationNotice(o);
	for (int i = 1; i < argc; i++)
	{
		std::string a = argv[i];
		auto next = [&]() -> std::string { if (i + 1 >= argc) { logf("%s needs a value", a.c_str()); exit(2); } return argv[++i]; };
		if (a == "--assets") o.assets = next();
		else if (a == "--splash") o.splash = next();
		else if (a == "--banana") o.banana = next();
		else if (a == "--systems") o.systems = next();
		else if (a == "--roms") o.roms = next();
		else if (a == "--data") o.data = next();
		else if (a == "--headless") o.headless = next();
		else if (a == "--script") o.script = next();
		else if (a == "--theme") o.theme = next();
		else if (a == "--brand") o.brand = next();
		else if (a == "--size") { std::string s = next(); if (sscanf(s.c_str(), "%dx%d", &o.w, &o.h) != 2) { logf("bad size"); return 2; } }
		else { logf("unknown option %s", a.c_str()); return 2; }
	}

	rnds::setDecoder(stbDecode);
	rnds::setSizer(stbSize);
	rnds::setZipReader(readZip);	// the icon of a DS ROM kept in a .zip
	// Initialize a missing settings file; existing user files remain byte-for-byte untouched on boot.
	normalizeSettings(o.data);
	auto settings = readSettings(o.data);
	if (!o.theme.empty()) settings["theme"] = "file:" + o.theme;	// --theme: the theme being made (headless render)
	// the menu's language (Settings > System > Language): every text laid out goes through its translations; the lines
	// with none stay English and are listed in /run/banana/lang-missing.txt (for the translator's next round)
	const std::string langDir = o.assets + "/../lang";
	// Fresh Korean-edition devices default to Korean; preserve an explicitly chosen language.
	if (o.headless.empty() && settings["language"].empty())
	{
		settings["language"] = "ko";
		// This is an in-memory default, not a user setting migration.
	}
	if (lang::load(langDir, settings["language"], lang::uiParts()) && lang::active())
	{
		lang::missingLog(envOr("BANANA_LANG_MISSING", "/run/banana/lang-missing.txt"));
		rnds::setTranslator(lang::tr32);
		logf("language: %s (%s), translated by %s", lang::current().name.c_str(), lang::current().code.c_str(), lang::current().by.c_str());
	}
	// the characters Pixelify Sans lacks (CJK) from Fusion Pixel 12px, a pixel font drawn at whole multiples of 12 px;
	// only read for a language that needs it (7 MB). scale: device px per CSS px
	auto cjkFont = [&](float scale)
	{
		if (!lang::active()) return;
		auto f = rnds::Font::load(o.assets + "/fonts/fusion-pixel-12px-proportional-zh_hans.ttf");
		if (f) rnds::setFallbackFont(f, 12, scale);
		else logf("language: no CJK font in %s/fonts", o.assets.c_str());
	};
	// banana/themes on the card, for themes of one's own: the image's README and examples to start from (once)
	if (access((o.data + "/themes").c_str(), F_OK) != 0 && access("/usr/share/banana/themes", F_OK) == 0)
		if (system(("mkdir -p '" + o.data + "/themes' && cp -r /usr/share/banana/themes/. '" + o.data + "/themes/' 2>/dev/null").c_str()) != 0) {}	// (-r: a theme's folder of pictures too)
	// the time zone, for the clock and every game started from here (a POSIX rule, see settings.cpp)
	if (!settings["timezone"].empty()) { setenv("TZ", settings["timezone"].c_str(), 1); tzset(); }
	// the palette (a user theme's colours and accent set on the way) and the accent, before anything is drawn: the
	// splash and the menu in it
	rnds::accentTextMode = rnds::accentTextModeOf(settings["accent_text"]);	// the text on the accent: auto, dark or light
	std::string themeWhy, variant = applyTheme(settings["theme"], settings["accent"], &themeWhy);
	if (!themeWhy.empty()) logf("theme: %s (dark instead)", themeWhy.c_str());
	if (variant == "carts") variant = "dark";
	// beside the logo: the release stage and the version ("0.3.0-dev" -> "Alpha 0.3.0"; /etc/banana/stage names
	// another stage)
	{
		std::string v, stage = "Alpha";
		std::ifstream("/etc/banana/version") >> v;
		std::ifstream sf("/etc/banana/stage"); std::string st; if (std::getline(sf, st) && !st.empty()) stage = st;
		if (!v.empty()) rnds::brandNote = stage + " " + v.substr(0, v.find('-'));
		if (!o.brand.empty()) rnds::brandNote = o.brand;
	}
	Host lib(o.systems, o.roms, o.data, o.assets);
	lib.motion = settings["motion"] != "off";
	lib.dsCartIcons = settings["ds_cart_art"] == "icon";
	lib.twelveHour = settings["clock"] == "12h";
	lib.dateFormat = settings["date_format"];
	lib.appsTile = settings["apps_tile"] != "off";
	rnds::endlessHome = settings["home_endless"] != "off";
	lib.batteryShown = settings["battery"] == "percent" ? "text" : "icon";

	if (!o.headless.empty())
	{
		cjkFont(o.h / 480.0f);
		// (the language names in their own script, as on the device: the setup's Language slide, the Language row)
		if (!lang::active() && lang::available(langDir).size() > 1)
			if (auto f = rnds::Font::load(o.assets + "/fonts/fusion-pixel-12px-proportional-zh_hans.ttf")) rnds::setFallbackFont(f, 12, o.h / 480.0f);
		lib.scan();
		return runHeadless(o, lib, variant, settings["theme"]);
	}

	if (pipe2(sigPipe, O_CLOEXEC | O_NONBLOCK)) return 1;
	struct sigaction sa = {};
	sa.sa_handler = onSignal;
	sigaction(SIGTERM, &sa, nullptr);
	sigaction(SIGINT, &sa, nullptr);
	sigaction(SIGUSR1, &sa, nullptr);	// bananad after a resume: draw everything again
	sigaction(SIGUSR2, &sa, nullptr);	// bananad after a volume or brightness key: the level card (/run/banana/osd)
	signal(SIGPIPE, SIG_IGN);

	Display disp;
	std::string err;
	// the panels' drivers may still be probing when init starts us
	for (int tries = 0; !disp.open(o.top, err); tries++)
	{
		if (tries >= 100) { logf("%s", err.c_str()); return 1; }
		usleep(50000);
	}
	SoftBackend be(disp.width(), disp.height());
	logf("panels %dx%d%s", disp.width(), disp.height(), disp.masterAtOpen ? "" : " (the display's master still held by another program: taken at the first frame)");
	bootMark("banana-ui: panels open");
	// the screen colours (Settings > Look & sound > Screen colours): each screen's own (the one colour table on one)
	auto applyColors = [&](const char* when)
	{
		ScreenColors c = ScreenColors::load(o.data + "/screen-colors.conf");
		std::string e = disp.setColors(c);
		if (!e.empty()) logf("screen colours (%s): %s", when, e.c_str());
		else if (!c.neutral()) logf("screen colours (%s): %s", when, c.corrected(0) && c.corrected(1) ? "both screens corrected (the top through the table)" :
			c.corrected(0) ? "the top screen corrected" : "the bottom screen corrected");
	};
	applyColors("start");
	// the speaker EQ (Settings > Display & sound > Speaker EQ): the profile the speakers' ALSA plugin plays, from
	// settings.conf, before any game starts (/run is empty after a boot)
	if (!speakereq::applySaved(o.data, speakereq::shareDir(o.assets)))
		logf("speaker EQ: %s can't be written", speakereq::livePath().c_str());

	Sound sound(o.assets + "/sounds");
	FrameStats fstat;
	ClockBoost boost;
	sound.enabled = settings["sounds"] != "off"; sound.gain = settings["sounds"] == "quiet" ? 0.4f : 1.0f;
	// (a library's cue is a launch animation's: its sound the last before the game, so the device closes once it has played)
	lib.onCue = [&sound](const std::string& n) { sound.play(n, true); };

	// the library and the menu are made on another thread while the boot animation plays
	std::shared_ptr<Menu> uiPtr;
	// the theme's menu: Carts (Banana's own), else ROCKNIXDS Pixel's engine in the dark or light palette
	auto makeMenu = [&](const std::string& theme, float sc) -> Menu*
	{
		if (theme == "carts") return new CartMenu(&lib, &be, o.banana + "/fonts", sc);
		std::string layout = themePath(theme);
		if (isLayoutTheme(layout)) { applyTheme(theme, settings["accent"]); return new LayoutMenu(&lib, &be, layout, sc, o.assets + "/fonts", o.banana + "/fonts"); }
		return new RndsMenu(&lib, &be, o.assets, sc, applyTheme(theme, settings["accent"]) == "light" ? "light" : "dark");
	};
	// Watch the slot announcement before the loader's first library scan.
	// Events between the scan and boot animation completion must stay queued.
	RomWatch roms;
	Sd2Watch sd2Watch(getenv("BANANA_RUN") ? getenv("BANANA_RUN") : "/run/banana");
	std::atomic<bool> ready{ false };
	std::thread loader([&]
	{
		double t0 = nowMs();
		cjkFont(disp.height() / 480.0f);	// (here, off the boot animation's thread)
		lib.scan();
		logf("library: %d shelves in %.0f ms", lib.systemCount(), nowMs() - t0);
		// the menu always starts at the row's start: Recently played (the first tile; the first system before
		// anything was played)
		int startSys = 0;
		uiPtr.reset(makeMenu(settings["theme"], disp.height() / 480.0f));
		uiPtr->setHome(startSys);
		// the menu's pictures decoded here too, while the animation plays (on the main thread at the hand-over they
		// stopped the screens for ~200 ms)
		uiPtr->update(nowMs());
		uiPtr->finishWork();
		ready = true;
	});
	playSplash(disp, be, o, variant, settings["splash"] != "off", ready, sound, sigPipe[0]);
	loader.join();
	// in English (no language active) the Language row still names each language in its own script (简体中文) and its
	// help credits the translator: the CJK font read once the menu is up, off the boot's path (7 MB, ~80 ms from the
	// card), so those names aren't boxes
	if (!lang::active() && lang::available(langDir).size() > 1)
	{
		const float sc = disp.height() / 480.0f;
		const std::string path = o.assets + "/fonts/fusion-pixel-12px-proportional-zh_hans.ttf";
		// (the first-time setup's first slide is Language: read before it, not beside it)
		if (Settings::setupNeeded(o.data) || access((o.data + "/setup-step").c_str(), F_OK) == 0)
		{
			if (auto f = rnds::Font::load(path)) rnds::setFallbackFont(f, 12, sc);
		}
		else std::thread([path, sc] { if (auto f = rnds::Font::load(path)) rnds::setFallbackFont(f, 12, sc); }).detach();
	}
	Menu* ui = uiPtr.get();
	ui->setLog([](const std::string& m) { logf("%s", m.c_str()); });
	Worker worker;
	worker.start(uiPtr);
	// the first boot after the installation: the setup (Wi-Fi, the time zone, the accounts) before anything else; or a
	// setup a restart cut off (a language picked on its first slide, a power cut, the setup again from Settings)
	// (an update from 0.4.x too: its setup-done is the old setup's, and 0.5.0's runs once, from what the card has)
	bool firstSetup = Settings::setupNeeded(o.data);
	bool stepBoot = true;
	const std::string setupAt = Settings::setupStep(o.data, &stepBoot);
	const bool setupNow = firstSetup || !setupAt.empty();

	Input input;
	input.open(o.touch, disp.width(), disp.height());
	float scale = disp.height() / 480.0f;
	Settings settingsView(&be, o.assets, o.data, scale, variant);
	settingsView.setPocketRomRoots([&lib]{return lib.roots();});
	settingsView.gamepadSample = [&input] { return input.gamepadSnapshot(); };
	settingsView.thumbArgs = "--assets " + shellQuote(o.assets) + " --splash " + shellQuote(o.splash) + " --banana " + shellQuote(o.banana) +
		" --systems " + shellQuote(o.systems) + " --roms " + shellQuote(o.roms);	// (the theme gallery's pictures)
	settingsView.setSystems(shelfSystems(lib), gameSystems(lib));
	settingsView.setColors = [&](const ScreenColors& c) { std::string e = disp.setColors(c); if (!e.empty()) logf("screen colours: %s", e.c_str()); return e; };
	settingsView.setFontDir(o.banana + "/fonts");
	settingsView.setLibraryPaths(o.systems, o.roms);
	settingsView.log = [](const std::string& m) { logf("%s", m.c_str()); };
	settingsView.wakeHost = [&] { uint64_t one = 1; if (write(worker.wakeFd, &one, 8) < 0) {} };	// (a Files job finished)
	unlink("/run/banana/files.pid");	// (a job of a menu that went away mid-way holds no sleep)
	settingsView.searchCount = [&](const std::string& q) { return lib.countMatches(q); };
	settingsView.allGames = [&]() { return lib.allGames(); };
	settingsView.artCount = [&] { return artCount(lib); };
	settingsView.setVariant(settings["theme"]);	// (Carts: Inter)
	if (setupNow)
	{
		// the very first start (no step reached yet): the arrival after the boot animation; else the animation's last
		// frame closed over by the iris. Then the setup fades in from black
		if (firstSetup && setupAt.empty() && gSplash.played()) playArrival(disp, be, o, input, sound, settingsView, sigPipe[0], [&] { boost.frame(nowMs()); });
		else if (gSplash.played())
		{
			Iris iris(disp, be);
			std::vector<uint32_t> was[2];
			grab(be, was);
			iris.close(was, Iris::CLOSE);
		}
		settingsView.setup(firstSetup || stepBoot, setupAt);
		fadeInSettings(disp, be, settingsView);
		logf("first-time setup (%s%s)", firstSetup ? "first boot" : "again", setupAt.empty() ? "" : (", back on " + setupAt).c_str());
	}
	else irisToMenu(disp, be, *ui);
	bootMark("banana-ui: the menu");
	recordEvent("menu", "up");

	// the bottom panel's idle dim (settings.conf's bottom_idle_seconds / bottom_dim_percent): the bottom backlight's
	// path comes from bananad. It runs only for a RetroArch game whose panel is the bottom screen (Mode A): the menu
	// and every other program keep the bottom screen awake, so ownership is never taken here, only by runGame().
	BottomIdle bottomIdle;
	auto bottomReload = [&]()
	{
		auto cv = [&](const char* k, const char* d) { return getConfValue(o.data + "/settings.conf", k, getConfValue("/etc/banana/settings.conf", k, d)); };
		bottomIdle.setOwned(false, nowMs());	// the menu never dims the bottom screen
		// Settings > Other systems > Second screen > Game panel when idle: stays on (no timer), dims (to bottom_dim_percent, 25 unless
		// set), or turns off (the backlight at 0); a mode-less card from before the row: a dim percent of 0 is off
		std::string mode = cv("bottom_idle_mode", "");
		int pc = atoi(cv("bottom_dim_percent", "25").c_str());
		if (mode.empty()) mode = pc > 0 ? "dim" : "off";
		double sec = mode == "on" ? 0 : atof(cv("bottom_idle_seconds", "30").c_str());
		bottomIdle.configure(sec, mode == "off" ? 0 : (pc > 0 ? pc : 25), o.data);
	};
	bottomReload();

	Repeat rep, calibrationRep;
	bool dirty = true, quit = false, drawn = false;	// drawn: a frame on the canvas waiting for the flips
	double dispRetryAt = 0;	// the panels after a game: opened again until they come back
	bool shuttingDown = false;	// SIGTERM: rcK (a shutdown or a restart), so the shutdown animation plays
	double gameEnded = -1e9;
	double quietUntil = 0;	// no frame before this: the last one flipped nothing (see present below)
	int lastMinute = -1;
	pkmn::Companion companion;	// the game panel's Pokémon companion (pokemon.h), for the game running
	std::string gameRomPath;	// the running game's file (the game panel's save states)
	std::string gameSysId;		// its system (the game panel's achievements list)
	CompLink compLink;	// the emulator's memory export (complink.h), when the emulator attaches to it (BananaFront, BananaDS)
	nds::Overlay ndsOverlay;	// the DS companion's picture for BananaDS's bottom screen (nds/overlay.h)
	gcomp::Engine gameComp;		// or its game companion (gamecomp.h), for another GBA game with a definition
	if (settingsView.bshareReceiving()) Settings::bshareServe(true);	// (Bshare's Receive on: seen from the start)
	LowBattery low;
	BshareNotice bsNotice;
	FetchNotice fetchNotice;
	fetchNotice.check(o.data, nowMs());	// (the jobs finished before the menu started: not news)
	EventNotice events;		// Wi-Fi, Bluetooth headphones, the flight recorder
	int gameNoticeScreen = -1;	// a RetroArch game's panel (gamePanel): the notifications there meanwhile
	// the notification showing, if any (the battery's first)
	auto drawNotice = [&](double t)
	{
		if (low.showing(t)) settingsView.notice(low.title, low.body, low.percent);
		else if (bsNotice.showing(t)) settingsView.banner(bsNotice.title, bsNotice.body, bsNotice.sign, bsNotice.accent);
		else if (fetchNotice.showing(t)) settingsView.banner(fetchNotice.title, fetchNotice.body, fetchNotice.sign, fetchNotice.accent);
		else if (events.showing(t)) settingsView.banner(events.title, events.body, events.sign, events.accent);
		else return false;
		return true;
	};
	auto noticeTitle = [&](double t) -> std::string
	{
		return low.showing(t) ? low.title : bsNotice.showing(t) ? bsNotice.title : fetchNotice.showing(t) ? fetchNotice.title
			: events.showing(t) ? events.title : "";
	};
	bool fetchDone = false;				// /run/banana/fetch.finished written: a Files job finished
	// a job of Files' the last menu paused for a game and never let go on (it went away during the game): on again, or
	// it would hold the sleep (bananad) and the queue until a reboot
	nas::pauseRunner(fetch::Paths::fromEnv(o.data), false);
	bool batteryDue = true;
	roms.watch(lib.watchDirs());
	// Also catch a mount completed before the watch could be added.
	if (lib.sd2RootAppeared())
	{
		logf("the second card came in while the library was read");
		sd2Watch.request(nowMs());
	}
	// the systems' "changed" commands once at the start, now that the folders are watched: what was copied while the
	// menu wasn't running, and the second card when it was mounted before this (one mounted after is a change)
	roms.run(lib.changedCommands(), "the menu started");
	// the volume and brightness keys' level card, 1.5 s from the last key (bananad changes the level and says so)
	std::string osdLabel;
	int osdPercent = 0;
	double osdUntil = 0;
	// the games being read again (QA: after an update the game list was empty for a while, then everything came, and
	// nothing said the menu was at work): a pop-up while the second SD card is being mounted (sd2 marks it) and while
	// a change on the card waits for the list to be read again (2 s after the copying went quiet; on the home screen)
	auto looking = [&]() -> int
	{
		if (settingsView.isOpen()) return 0;
		if (ui->view() == rnds::UI::HOME || ui->view() == rnds::UI::LIBRARY)
			if (int sd = sd2Watch.banner()) return sd;
		// only where the list is read again (the home screen): in a game list it waited there until B, after every
		// game quit back to the list (owner, beta.7)
		return roms.due > 0 && ui->view() == rnds::UI::HOME ? 1 : 0;
	};
	be.overlay = [&](int screen)
	{
		if (screen == gameNoticeScreen) { drawNotice(nowMs()); return; }
		if (screen != 0) return;
		double t = nowMs();
		// the flight recorder recording (bananad's /run/banana/recording): a small red dot in the top corner
		if (access("/run/banana/recording", F_OK) == 0)
			be.fill(std::round(disp.width() - 16 * scale), std::round(6 * scale), std::round(6 * scale), std::round(6 * scale), rnds::Color::hex(0xff3b30));
		if (!settingsView.isOpen()) drawTimeLeft(lib, *ui, settingsView);	// (under the notices)
		if (drawNotice(t)) {}
		else if (osdUntil > t) settingsView.level(osdLabel, osdPercent);
		else if (int k = looking())
			settingsView.popup(k == 2 ? "Reading the second SD card" : "Looking for games",
				k == 2 ? "Its games join the list in a moment" : "The game list is updated in a moment");
		else settingsView.drawToast(t);	// (only while Settings is open: the account check's result)
	};

	Settings::Result pendingPspTool = Settings::NONE;
	std::future<int> pspInstall;
	// what a change on the settings screen means for the menu (called with uiLock held)
	auto applySettings = [&](Settings::Result r)
	{
		switch (r)
		{
		case Settings::LAUNCH:
			// Other systems > Open RetroArch: its entry on the Apps shelf, started as a game (the main loop: runGame)
			sound.play("select");
			if (!launchPath(lib, settingsView.launchPath)) logf("launch: %s isn't in the library", settingsView.launchPath.c_str());
			break;
		case Settings::MOVED: sound.play("scroll"); break;
		case Settings::LANGUAGE:
			// every text cached in the menus is in the old language: banana-ui starts again (init runs it anew)
			logf("language changed to %s: starting again", getConfValue(o.data + "/settings.conf", "language", "en").c_str());
			sound.play("select");
			quit = true;
			break;
		case Settings::CHANGED:
		{
			settings = readSettings(o.data);
			lib.motion = settings["motion"] != "off";
			lib.dsCartIcons = settings["ds_cart_art"] == "icon";
			lib.twelveHour = settings["clock"] == "12h";
			lib.dateFormat = settings["date_format"];
			rnds::endlessHome = settings["home_endless"] != "off";
			lib.batteryShown = settings["battery"] == "percent" ? "text" : "icon";
			sound.enabled = settings["sounds"] != "off"; sound.gain = settings["sounds"] == "quiet" ? 0.4f : 1.0f;
			bottomReload();	// the idle dim's timeout or level may have changed
			ui->dataChanged();
			sound.play("select");
			break;
		}
		case Settings::THEME:
		{
			// the menu again in the other palette, on the system it was showing
			settings = readSettings(o.data);
			rnds::accentTextMode = rnds::accentTextModeOf(settings["accent_text"]);
			lib.motion = settings["motion"] != "off";	// (Reset theme options: these too)
			lib.dsCartIcons = settings["ds_cart_art"] == "icon";
			variant = applyTheme(settings["theme"], settings["accent"]);
			if (variant == "carts") variant = "dark";
			int sys = ui->systemIndex();
			uiPtr.reset(makeMenu(settings["theme"], scale));
			ui = uiPtr.get();
			ui->setLog([](const std::string& m) { logf("%s", m.c_str()); });
			worker.attach(uiPtr);
			ui->setHome(sys);
			sound.reload(o.assets + "/sounds");	// the new theme's sounds (a theme's own are only for that theme)
			sound.play("select");
			break;
		}
		case Settings::CLOSED: sound.play("back"); recordEvent("settings", "closed"); break;
		case Settings::TITLES:
		{
			// a game's own name or sort title typed on its page: the library again, the cursor on the same game
			int sys = ui->systemIndex(), g = ui->gameIndex();
			std::string path = g >= 0 && g < lib.gameCount() ? lib.gameAt(g).path : "";
			lib.setGameTitles(settingsView.gameKey, settingsView.gameName, settingsView.gameSort);
			ui->dataChanged();
			{const int row=lib.focusGame(sys,path);if(row>=0)ui->setLibrary(sys,row);}
			logf("titles %s: \"%s\" / \"%s\"", settingsView.gameKey.c_str(), settingsView.gameName.c_str(), settingsView.gameSort.c_str());
			sound.play("select");
			break;
		}
		case Settings::PSP_FIRMWARE:
		case Settings::PSP_XMB:
			pendingPspTool = r;
			sound.play("select");
			break;
		case Settings::ACTED: sound.play("select"); break;	// (Files: a copy, a rename... no setting changed)
		case Settings::SEARCH:
		{
			// the Search collection first on the shelf, opened on its first game (an empty text takes it away)
			lib.setSearch(settingsView.searchText);
			ui->dataChanged();
			int s = lib.searchShelf();
			if (s >= 0) { lib.openLibrary(s); ui->setLibrary(s, 0); }
			else ui->setHome(0);
			logf("search \"%s\": %d games", settingsView.searchText.c_str(), s >= 0 ? (int)lib.shelf(s).games.size() : -1);
			sound.play("select");
			break;
		}
		case Settings::SHELVES: settings = readSettings(o.data); lib.appsTile = settings["apps_tile"] != "off"; afterShelves(lib, *ui); roms.watch(lib.watchDirs()); break;
		case Settings::DELETED:
		{
			afterDelete(lib, *ui, settingsView.deletedFiles);
			roms.watch(lib.watchDirs());
			sound.play("select");
			break;
		}
		case Settings::REBOOT: logf("restarting"); recordEvent("menu", "restart (Settings)"); kill(1, SIGTERM); break;		// busybox init: SIGTERM reboots
		case Settings::POWEROFF: logf("shutting down"); recordEvent("menu", "shut down (Settings)"); kill(1, SIGUSR2); break;	// and SIGUSR2 powers off
		default: break;
		}
		dirty = true;
	};

	ResumeLater resumeLater;	// (Power off after sleeping's game on the second card: resumeAfterPoweroff)
	std::function<void(const InputEvent&)> handleAgain;	// (handle, for a tapped button the menu hands back)
	auto handle = [&](const InputEvent& ev)
	{
		// (the bottom screen's idle dim is a game-panel thing only, so its touch handling is in gamePanel's own sink)
		if (settingsView.gamepadOpen() && (ev.type == InputEvent::PRESS || ev.type == InputEvent::RELEASE))
		{
			std::lock_guard<std::mutex> l(worker.uiLock);
			rep.key = Key::NONE;
			if (ev.stickDirection) return; // preview state is read separately; never disturb physical D-pad repeat
			applySettings(settingsView.gamepadInput(ev));
			calibrationRepeatEdge(calibrationRep, ev, settingsView.gamepadCalibrationOptionsOpen(), nowMs());
			return;
		}
		// the back button: B in the menu and on every page (Settings, Files, Bshare...), in every theme
		if (ev.key == Key::OTHER && ev.code == BTN_Z && (ev.type == InputEvent::PRESS || ev.type == InputEvent::RELEASE) && handleAgain)
		{
			InputEvent b = ev;
			b.key = Key::B;
			handleAgain(b);
			return;
		}
		if (ev.key == Key::OTHER) return;	// (L3, R3: the game panel's Companion buttons; nothing in the menu)
		if (ev.type == InputEvent::PRESS || ev.type == InputEvent::TOUCH_DOWN) { boost.frame(nowMs()); fstat.press(ev.t); }	// what it starts drawn fast
		if (ev.type == InputEvent::PRESS || ev.type == InputEvent::TOUCH_DOWN)
		{
			double t = nowMs();
			bool lowWas = low.hide(t), bsWas = bsNotice.hide(t), fetchWas = fetchNotice.hide(t), eventWas = events.hide(t);	// (all hidden, whichever showed)
			if (lowWas || bsWas || fetchWas || eventWas) dirty = true;
		}
		if ((ev.type == InputEvent::PRESS || ev.type == InputEvent::TOUCH_DOWN) && resumeLater.until > 0)
		{
			logf("resume after power-off: a press, %s not waited for any more", resumeLater.rom.c_str());
			resumeLater.until = 0;
		}
		if (settingsView.isOpen())
		{
			std::lock_guard<std::mutex> l(worker.uiLock);
			if (ev.type == InputEvent::TOUCH_DOWN && ev.screen == 1) settingsView.touch(ev.x, ev.y, true);
			else if (ev.type == InputEvent::TOUCH_UP && ev.screen == 1) applySettings(settingsView.touch(ev.x, ev.y, false));
			else if (ev.type == InputEvent::RELEASE) { if (rep.key == ev.key) rep.key = Key::NONE; }
			else if (ev.type == InputEvent::PRESS)
			{
				applySettings(settingsView.press(ev.key));
				if (ev.key == Key::UP || ev.key == Key::DOWN || ev.key == Key::LEFT || ev.key == Key::RIGHT)
				{
					rep.key = ev.key; rep.since = rep.last = nowMs();
				}
			}
			return;
		}
		if (ev.type == InputEvent::PRESS && ev.key == Key::X)
		{
			// X on a game in the library: its own page (Settings' game page): a DS game's emulator and shader, and any
			// game's name and sort title. (Not with Parental controls on: it deletes and renames)
			std::lock_guard<std::mutex> l(worker.uiLock);
			if (lib.parentalOn()) { rep.key = Key::NONE; return; }
            if(ui->view()==rnds::UI::HOME && lib.platformDefaultsAvailable(ui->systemIndex())) {
                settingsView.setVariant(settings["theme"]);
                openHomePlatformDefaults(settingsView,lib,*ui);
                rep.key=Key::NONE;
                sound.play("select");
                dirty=true;
                return;
            }
			if (ui->view()==rnds::UI::LIBRARY && lib.currentShelf()>=0 && lib.currentShelf() < lib.systemCount() && lib.shelf(lib.currentShelf()).apps) { rep.key = Key::NONE; return; }	// (an app: no game page)
			int g = ui->gameIndex();
			if (ui->view() == rnds::UI::LIBRARY && g >= 0 && g < lib.gameCount() && !lib.isFolder(g))
			{
				const std::string& path = lib.gameAt(g).path;
				std::string key = lib.gameKey(g);
				auto t = lib.gameTitles(key);
				ui->touchCancel();
				settingsView.setVariant(settings["theme"]);
				settingsView.openGame(lib.gameAt(g).title, path.substr(path.rfind('/') + 1), lib.systemOf(g).id == "nds", key, t.name, t.sort, path, lib.gameAt(g).scraped,
					lib.systemOf(g).id,false,"",true);
				rep.key = Key::NONE;
				sound.play("select");
				dirty = true;
				return;
			}
		}
		if (ev.type == InputEvent::PRESS && ev.key == Key::SELECT)
		{
			// SELECT: the keyboard, to search the games
			std::lock_guard<std::mutex> l(worker.uiLock);
			if (ui->view() == rnds::UI::LAUNCH) return;
			ui->touchCancel();
			settingsView.setVariant(settings["theme"]);
			settingsView.openSearch(lib.searchQuery());
			rep.key = Key::NONE;
			sound.play("select");
			dirty = true;
			return;
		}
		if (ev.type == InputEvent::PRESS && ev.key == Key::START)
		{
			std::lock_guard<std::mutex> l(worker.uiLock);
			if (ui->view() == rnds::UI::LAUNCH) return;
			ui->touchCancel();
			settingsView.setVariant(settings["theme"]);
			// (Parental controls on: the PIN's keypad first)
			if (lib.parentalOn()) settingsView.openLocked(); else settingsView.open();
			recordEvent("settings", "open");
			rep.key = Key::NONE;
			sound.play("select");
			dirty = true;
			return;
		}
		if (ev.type == InputEvent::TOUCH_DOWN || ev.type == InputEvent::TOUCH_MOVE || ev.type == InputEvent::TOUCH_UP)
		{
			std::string k;
			{
				std::lock_guard<std::mutex> l(worker.uiLock);
				auto before = ui->view();
				int sysBefore = ui->systemIndex(), gameBefore = ui->gameIndex();
				if (ev.type == InputEvent::TOUCH_MOVE) dirty |= ui->touchMove(ev.screen, ev.x, ev.y);
				else dirty |= ui->touch(ev.screen, ev.x, ev.y, ev.type == InputEvent::TOUCH_DOWN);
				if (ev.type == InputEvent::TOUCH_UP) {
                    k=ui->takeTapKey();
                    if(lib.takePlatformDefaults()==ui->systemIndex() && ui->view()==rnds::UI::HOME) k="x";
                }
				const char* s = touchSound(before, sysBefore, gameBefore, ui->view(), ui->systemIndex(), ui->gameIndex());
				if (openGroup(lib, *ui)) dirty = true;
				// (a tap on one of the menu's own pages' tiles, Files: its page opens with no cartridge going in, as A's select)
				int at = ui->systemIndex();
				if (s && before == rnds::UI::HOME && ui->view() == rnds::UI::LAUNCH && at >= 0 && at < lib.systemCount() && !internalPage(lib.shelf(at).def).empty()) s = "select";
				if (s) sound.play(s);
			}
			// a layout theme's X, START or SELECT button tapped: as if pressed
			Key key = k == "x" ? Key::X : k == "start" ? Key::START : k == "select" ? Key::SELECT : Key::NONE;
			if (key != Key::NONE && handleAgain) { InputEvent p; p.type = InputEvent::PRESS; p.key = key; p.t = ev.t; handleAgain(p); }
			return;
		}
		if (ev.type == InputEvent::RELEASE) { if (rep.key == ev.key) rep.key = Key::NONE; return; }
		if (ev.type == InputEvent::PRESS && ev.key == Key::A)
		{
			// A on an app in the Apps tile's list: straight in, no game's ready screen (the main loop opens its page, or
			// starts it)
			std::lock_guard<std::mutex> l(worker.uiLock);
			int g = ui->gameIndex();
			if (!lib.parentalOn() && ui->view() == rnds::UI::LIBRARY && lib.currentShelf() < lib.systemCount() && lib.shelf(lib.currentShelf()).apps && g >= 0 && g < lib.gameCount())
			{
				ui->touchCancel();
				lib.launch(g);
				rep.key = Key::NONE;
				sound.play("select");
				dirty = true;
				return;
			}
		}
		if (ev.type == InputEvent::PRESS && (ev.key == Key::A || ev.key == Key::X))
		{
			// A or X on an internal page's tile (Files): its page
			std::lock_guard<std::mutex> l(worker.uiLock);
			int s = ui->systemIndex();
			if (!lib.parentalOn() && ui->view() == rnds::UI::HOME && s >= 0 && s < lib.systemCount() && !internalPage(lib.shelf(s).def).empty())
			{
				ui->touchCancel();
				settingsView.setVariant(settings["theme"]);
				if (openPage(settingsView, internalPage(lib.shelf(s).def)))
				{
					rep.key = Key::NONE;
					sound.play("select");
					dirty = true;
					return;
				}
			}
		}
		// L2 and R2: a theme's own when it maps them ("l2", "r2": Plaza turns the page); otherwise L and R
		if (ev.type == InputEvent::PRESS && (ev.code == BTN_TL2 || ev.code == BTN_TR2))
		{
			std::lock_guard<std::mutex> l(worker.uiLock);
			ui->update(nowMs());
			bool used = false;
			if (ui->pressNamed(ev.code == BTN_TL2 ? "l2" : "r2", &used))
			{
				rep.key = Key::NONE;
				if (used) { dirty = true; sound.play("scroll"); }
				return;
			}
		}
		rnds::UI::Button b;
		if (!uiButton(ev.key, b)) return;
		double now = nowMs();
		std::lock_guard<std::mutex> l(worker.uiLock);
		ui->update(now);
		auto before = ui->view();
		if (b == rnds::UI::B && closeGroup(lib, *ui))
		{
			dirty = true;
			sound.play("back");
			return;
		}
		if (ui->press(b))
		{
			dirty = true;
			if (const char* s = soundOf(ev.key, before, ui->view())) sound.play(s);
		}
		if (openGroup(lib, *ui)) dirty = true;
		if (fstat.on) logf("press %d: view %d sys %d game %d", (int)ev.key, (int)ui->view(), ui->systemIndex(), ui->gameIndex());
		if (ev.key == Key::LEFT || ev.key == Key::RIGHT || ev.key == Key::UP || ev.key == Key::DOWN || ev.key == Key::L || ev.key == Key::R)
		{
			rep.key = ev.key; rep.since = rep.last = now;
		}
	};
	handleAgain = handle;


	// the game panel's loop while a RetroArch game runs on the other panel: its achievements and tiles drawn when they
	// change, touch on the panel's screen (when the panel is there and that screen has a touchscreen: the RG DS's top one
	// too, with the game on the bottom) turned into RetroArch's commands through the pipe
	// on its stdin (stdin_cmd_enable), until the game ends
	// (outFd: RetroArch's stdout, for the Pokémon companion's replies; -1 without one)
	// the game panel's on-screen keyboard (a computer's game): a virtual keyboard of its own, made before the game
	// starts so the emulator sees it as a keyboard plugged in, gone when the game ends (vkbd.h)
	VirtualKeyboard vkbd;
	VirtualMouse vmouse;
	bool mouseOn = false;
	bool keysOn = false;
	int mkxpTextWrite = -1;
	auto gamePanel = [&](pid_t pid, int& status, int gameScreen, int cmdFd, int outFd, const std::string& title, const std::string& sysName, const std::string& projectKey, bool paint, const std::string& cover, bool swanNative, bool settingsBridge, bool easyVmu, bool nativeKyuhachi, tube::RgdsGameBinding* tubeBinding = nullptr, tube::FrontendMenuLog* tubeMenuLog = nullptr)
	{
		auto markMkxpQuit = [&]() {
			if (gameSysId != "mkxp") return;
			std::ofstream f("/run/banana/mkxp-quit-"+std::to_string(pid));
			f << "quit\n"; f.close();
			if (!f) logf("MKXP quit marker could not be written");
		};
		const int panelScreen = 1 - gameScreen;
		const bool pspDuoLease=paint && gameSysId=="psp" && disp.easyPspDuoLeased();
		bool pspMenuFallback=false;
		// The game can be switched to the lower panel with its companion disabled.
		// Temporarily light the upper panel only while its Banana menu is visible.
		const char* pspUpperPower="/sys/class/backlight/backlight1/bl_power";
		bool pspRelight=false;
		auto pspSetUpperPower=[&](char value) {
			const int f=::open(pspUpperPower,O_WRONLY|O_CLOEXEC);
			if(f<0) return false;
			const bool ok=::write(f,&value,1)==1;
			::close(f);
			return ok;
		};
		auto pspMenuBacklight=[&](bool visible) {
			if(!pspDuoLease || pspRelight==visible) return;
			char value=0;
			if(!(std::ifstream(pspUpperPower)>>value)) return;
			if(visible && value=='4') pspRelight=pspSetUpperPower('0');
			if(!visible) {
				if(value=='0') pspSetUpperPower('4');
				pspRelight=false;
			}
		};
		const bool nativeRpg=gameSysId=="mkxp" || gameSysId=="easyrpg";
		const bool nativePort=gameSysId=="ports";
		const bool nativeEasy=gameSysId=="psp" || gameSysId=="dreamcast" || gameSysId=="duckstation" || gameSysId=="saturn";
		const bool nativeControl=nativeRpg || nativePort || nativeEasy;
		const bool scummPanel=gameSysId=="scummvm";
		bool scummPaused=false;
		bool scummHotkey=false;
		kyuhachi::FTap kyuhachiF;
		SwanMenuPause swanPause;
		std::string swanReply;
		bool bfSettingsOpen=false, bfSettingsAcceptInput=false;
		bool fastForwardSupported=false;
		double nextFastForwardCheck=0, nextTouchQuery=0;
		auto swanSend=[&](const char* c) {
			return pipeWrite(cmdFd,c,strlen(c));
		};
		auto swanAction=[&](Settings::GameAction a) {
			const char* c=a==Settings::G_SAVE?"SAVE_STATE\n":a==Settings::G_LOAD?"LOAD_STATE\n":
				a==Settings::G_RESET?"RESET\n":a==Settings::G_QUIT?"QUIT\n":
				a==Settings::G_FFWD?"FAST_FORWARD\n":a==Settings::G_FPS?"TOGGLE_FPS\n":
                a==Settings::G_TOUCHMODE && nativeKyuhachi?"BANANA_TOGGLE_TOUCH\n":nullptr;
			if(c && !swanSend(c)) logf("SwanStation: command pipe full or closed");
		};
		const std::string pausePath="/run/banana/rpg-pause-"+std::to_string(pid);
		const std::string vmuPath="/run/banana/easycast-vmu-"+std::to_string(pid);
		const std::string launchStatusPath="/run/banana/mkxp-status-"+std::to_string(pid);
		double nextStatus=0, nextOverlayRefresh=0;
		bool pauseApplied=false, overlayShown=false, volumeShown=false, volumeBottom=false;
		std::unique_ptr<RpgVolume> volume;
		if(nativeControl && paint) volume=std::make_unique<RpgVolume>();
		bool topVolumeFailed=false;
		double nextVolumeFrame=0;
		auto syncRpgPause=[&]() {
            if(nativeKyuhachi) {
                const bool pause=settingsView.swanMenuActive() || settingsView.runningGameSettingsOpen() || settingsView.gameQuitPending();
                if(pause!=pauseApplied && swanSend(pause?"BANANA_PAUSE\n":"BANANA_RESUME\n")) pauseApplied=pause;
                return;
            }
			if (scummPanel && swanNative) {
				const bool pause=settingsView.swanMenuActive() || settingsView.gameQuitPending();
				if(pause!=scummPaused && swanSend(pause?"PAUSE\n":"RESUME\n")) scummPaused=pause;
				return;
			}
			if (!nativeControl) return;
			const bool pause=settingsView.rpgPauseRequested();
			if (pause==pauseApplied) return;
			if (pause) {
				int pfd=::open(pausePath.c_str(),O_WRONLY|O_CREAT|O_CLOEXEC|O_NOFOLLOW,0600);
				if (pfd<0) { logf("RPG pause marker: %s",strerror(errno)); return; }
				::close(pfd);
			} else {
				pspMenuBacklight(false);
				if (unlink(pausePath.c_str()) && errno!=ENOENT) {
					logf("RPG resume marker: %s",strerror(errno)); return;
				}
			}
			pauseApplied=pause;
			logf("RPG panel: %s",pause?"pause requested":"resume requested");
		};
		auto pspMenuToNative=[&]() {
			pspMenuFallback=true;
			settingsView.pspUseNativeMenuFallback();
			syncRpgPause();
			pspMenuBacklight(false);
			if(!swanSend("MENU_TOGGLE\n")) logf("EasyPSP fallback menu: command pipe full or closed");
		};
		auto handleNativeKey = [&](const InputEvent& ev) {
			Settings::GameAction a;
			if (!settingsView.rpgKeyEvent(ev,a)) return false;
			syncRpgPause();
			if (a==Settings::G_QUIT) markMkxpQuit();
			char stateCmd[32];
			snprintf(stateCmd,sizeof stateCmd,"%s %d\n",a==Settings::G_SAVE?"SAVE_STATE":"LOAD_STATE",settingsView.saQuickSlot());
			const char* c=a==Settings::G_QUIT?"QUIT\n":a==Settings::G_RESET?"RESET\n":a==Settings::G_MENU?"MENU_TOGGLE\n":
				nativeEasy && (a==Settings::G_SAVE || a==Settings::G_LOAD)?stateCmd:
				nativeEasy && a==Settings::G_FFWD?"FAST_FORWARD\n":a==Settings::G_FPS?"TOGGLE_FPS\n":nullptr;
			if (c) {
				logf("RPG shortcut: %.*s",(int)strlen(c)-1,c);
				if (!pipeWrite(cmdFd,c,strlen(c))) logf("RPG shortcut: command pipe full or closed");
			}
			return true;
		};
		// the GBA Pokémon companion's pages (gba/panel.h, their data gba/host.h): every game the companion opens
		std::unique_ptr<gba::Host> gbaHost;
		if (outFd >= 0 && companion.active())
		{
			mkdir((o.data + "/cache").c_str(), 0755);
			mkdir((o.data + "/cache/gba-companion").c_str(), 0755);
			gbaHost = std::make_unique<gba::Host>(companion, o.data + "/cache/gba-companion",
				getConfValue(o.data + "/settings.conf", "gba_challenge", "off") == "on");	// (its own row: Second screen)
		}
		{
			std::lock_guard<std::mutex> l(worker.uiLock);
			settingsView.companion = outFd >= 0 && companion.active() ? &companion : nullptr;
			settingsView.gameComp = outFd >= 0 && gameComp.active() ? &gameComp : nullptr;
			settingsView.link = compLink.open() ? &compLink : nullptr;	// (the emulator's RA block, once it attaches)
			settingsView.gameRom(gameRomPath);
			settingsView.gameSystem(gameSysId);
			settingsView.gameProjectKey(projectKey);
			settingsView.kyuhachiMenu=nativeKyuhachi;
            settingsView.setKyuhachiDirectTap(false);
			settingsView.swanNative(swanNative || nativeKyuhachi);
			settingsView.gameKeyboard(keysOn ? &vkbd : nullptr);
			settingsView.gameMkxpKeyboard(gameSysId=="mkxp" ? mkxpTextWrite : -1);
			settingsView.gameMouse(mouseOn ? &vmouse : nullptr);
			settingsView.gameOpen(title, sysName, panelScreen, !pspDuoLease && input.hasTouch(panelScreen));
			if(easyVmu) settingsView.easyVmu(vmuPath);
			if (gameSysId=="pc98" && keysOn && mouseOn) settingsView.gameComputerPanel("pc98");
			if (gameSysId=="dos" || gameSysId=="scummvm") {
                std::string view=getConfValue(o.data+"/rpg-per-game.conf",rpg::key(projectKey)+".computer_panel","");
                if(view.empty() || view=="inherit")
                    view=getConfValue(o.data+"/emulator-defaults.conf",gameSysId+".computer_panel","combined");
                settingsView.gameComputerPanel(view);
            }
			if(nativeKyuhachi) settingsView.rpgSetTopMenu(false);
			if (nativeControl) settingsView.rpgSetTopMenu(nativeEasy && paint && disp.rpgMenuAvailable());
			if (nativePort || nativeEasy) { settingsView.portHotkeyOnly(!paint); if(paint) settingsView.portCover(cover); }
			settingsView.gbaAttach(gbaHost.get());
		}
		// Disabled unless the trusted pre-game supervisor supplied a qualified binding.
		auto* tubePanel = tubeBinding ? tubeBinding->controller : nullptr;
		bool tubeRestoring=false, tubeRestoreSubmitted=false;
		bool frontendMenuOpen=false, raPausedForTube=false;double tubeMenuNext=0;
		const bool tubeParental=tubePanel && parental::on(o.data);
		auto tubeFacts = [&]() {
			tube::LowerPolicy p{};
			if (!tubePanel || !tubeBinding->ready || !tubeBinding->awake) return p;
			p.runtimeQualified = tubeBinding->ready();
			p.gameAlive = true;
			p.topLease = paint && gameScreen == 0 && !pspDuoLease && disp.leasedScreen() == 0;
			p.singleScreen = p.topLease && !nativeKyuhachi && !scummPanel && !easyVmu; // trusted pre-fork route and actual upper lease
			p.lowerTouch = input.hasTouch(panelScreen);
			p.awake = tubeBinding->awake();
			// Passive banners (including charging and low battery) and volume OSD
			// temporarily return the lower panel to BananaUI, just like F/menu.
			// They must not revoke the live Tube worker or its playback position.
			p.menuOpen = frontendMenuOpen || raPausedForTube || settingsView.runningGameSettingsOpen() || settingsView.rpgMenuActive() || settingsView.swanMenuActive()
				|| !noticeTitle(nowMs()).empty() || (volume && volume->active(nowMs()));
			p.modalOpen = settingsView.gameQuitPending() || tubeParental;
			const auto view = settingsView.gamePanelView();
			p.companionOpen = settingsView.gameKeysOpen() || (!view.empty() && view != "game");
			return p;
		};
		gameNoticeScreen = panelScreen;	// (the notifications on the panel meanwhile)
		be.invalidate();
		bool want = true;
		// the game's end wakes the loop at once (a pidfd is readable then): the 100 ms poll alone kept the menu up to that
		// much longer before it saw it
		const int pidFd = (int)syscall(SYS_pidfd_open, pid, 0);
		bool linkSeen = false, pipeWarned = false;
		const int offAt = shutdownPercent(o.data);	// (the low-battery notice's: read once a game, not every 100 ms)
		for (;;)
		{
			pid_t w = waitpid(pid, &status, WNOHANG);
			if (w == pid || (w < 0 && errno != EINTR)) break;
			double t = nowMs();
			if(volume) {
				if(volume->check(t)) { want=true; bottomIdle.activity(t); }
				if((volumeShown||volumeBottom) && !volume->active(t)) want=true;
				if(volume->animating(t) && t>=nextVolumeFrame) { want=true; nextVolumeFrame=t+33; }
			}
			// The active Tube lower view owns the panel; an offscreen/suspended
			// or closed view does not. Refresh the existing bottom timer without
			// touching the user's dim settings, top brightness, or daemon sleep.
			if (tubePanel && tubePanel->capturing()) bottomIdle.activity(t);
			else bottomIdle.tick(t);
			if(tubePanel && t>=tubeMenuNext) {
				tubeMenuNext=t+100;
				// The original exact BF wrapper rotates its stderr log at startup;
				// observe only this game's new inode and authoritative open/closed messages.
				if(tubeMenuLog) frontendMenuOpen=tubeMenuLog->menuOpen();
				// RetroArch's status response follows its normal menu-pause setting.
				// Don't send unsupported GET_STATUS to BananaFront.
				if(!nativeControl && !nativeKyuhachi && !scummPanel && cmdFd>=0 && outFd>=0 &&
				   access("/run/banana/retroarch.log",F_OK)==0 &&
				   (!tubeMenuLog || !tubeMenuLog->bananafront()) && (tubePanel->capturing()||raPausedForTube))
					(void)swanSend("GET_STATUS\n");
			}
			// Read the live libretro frontend flag: physical hotkeys and touch share the same state.
			if (paint && !nativeControl && !scummPanel && cmdFd>=0 && outFd>=0 && t>=nextFastForwardCheck) {
				nextFastForwardCheck=t+(fastForwardSupported ? 150 : 1000);
				// A status query is best-effort; never block the game panel on a full command pipe.
				constexpr char query[]="BANANA_GET_FAST_FORWARD\n";
				(void)::write(cmdFd,query,sizeof query-1);
			}
			if (outFd >= 0)
			{
				// the companion's reads of the game's memory, on RetroArch's stdin beside the tiles' commands
				std::string r = companion.active() ? companion.requests(t) : gameComp.requests(t);
				// through the emulator's memory export when it attached to it (BananaFront), else RetroArch's stdin
				if (!r.empty() && !compLink.send(r) && !pipeWrite(cmdFd, r.data(), r.size()) && !pipeWarned) { logf("companion: the command pipe is full or closed"); pipeWarned = true; }
			}
			if (compLink.attached() != linkSeen)	// (once a game: the log says which way the companion reads)
			{
				linkSeen = !linkSeen;
				if (linkSeen) logf("companion: the emulator attached to its memory export (shared memory)");
			}
			if (compLink.waiting())
			{
				std::string rep = compLink.receive();
				if (!rep.empty())
				{
					if (companion.active()) companion.feed(rep.data(), rep.size());
					else
					{
						std::lock_guard<std::mutex> l(worker.uiLock);
						gameComp.feed(rep.data(), rep.size());
					}
				}
			}
			{
				// the notifications meanwhile: on the panel, lit
				bool was = !noticeTitle(t).empty(), came = false;
				if (low.check(lib.power(), offAt, t) && low.showing(t)) came = true;
				if (bsNotice.check(t)) came = true;
				if (events.check(t)) came = true;
				std::string nt = noticeTitle(t);
				if (came && !nt.empty())
				{
					bottomIdle.activity(t);
					logf("notice in a game: %s", nt.c_str());
					recordEvent("notice", "%s", nt.c_str());
				}
				if (came || was != !nt.empty()) want = true;
			}
			{
				std::lock_guard<std::mutex> l(worker.uiLock);
                const bool editing=settingsView.runningGameSettingsOpen();
                if(bfSettingsOpen && !editing && swanSend("BANANA_GAME_SETTINGS_CLOSE\n")) {
                    bfSettingsOpen=bfSettingsAcceptInput=false;
                    want=true;
                }
if(nativeKyuhachi) swanAction(settingsView.kyuhachiTakeAction());
                syncRpgPause();
				if(!nativeControl && !scummPanel && !nativeKyuhachi) {
					swanPause.request((swanNative && settingsView.swanMenuActive()) || settingsView.gameQuitPending());
                    // BananaFront has no GET_STATUS reply; closing an unacknowledged popup must stop polling.
                    if(!swanNative && !settingsView.gameQuitPending() && !swanPause.known) swanPause=SwanMenuPause{};
					swanPause.tick(t,swanSend);
				}
				if ((gameSysId=="mkxp" || nativeEasy) && t>=nextStatus) {
					nextStatus=t+250;
					std::ifstream f(launchStatusPath);
					std::string phase,runtime;
					if (std::getline(f,phase) && std::getline(f,runtime) &&
						phase.size()<32 && runtime.size()<32 && settingsView.rpgLaunchStatus(phase,runtime)) want=true;
				}
				if ((nativeControl || nativeKyuhachi) && overlayShown && t>=nextOverlayRefresh) {
					want=true; nextOverlayRefresh=t+2000;
				}
				if ((nativeControl || nativeKyuhachi) && overlayShown && !editing && !(nativeKyuhachi?settingsView.swanMenuActive():settingsView.rpgMenuActive()) && !(volume && volume->active(t))) {
					disp.rpgMenuHide(); overlayShown=false;
				}
                if (editing ? (settingsView.update(t) || settingsView.animating())
                            : settingsView.gameUpdate(t)) want = true;
				if (settingsView.gameWake()) bottomIdle.activity(t);	// an achievement on the panel: shown lit
				const bool pspMenuVisible=editing || settingsView.rpgMenuActive();
				const bool canPaint=paint && (!pspDuoLease ||
					(!pspMenuFallback && (pspMenuVisible || (volume && volume->active(t)))));
				bool tubeOwnsPanel = false;
				if (tubePanel)
				{
					auto facts = tubeFacts();
					tubePanel->menuSuspend(facts.menuOpen);
					if (settingsView.gameTubeOffer(tubePanel->offer(facts, disp, panelScreen))) want = true;
					auto state = tubePanel->tick<Damage>(facts, disp, be, panelScreen);
					tubeOwnsPanel = state == tube::LowerPresent::waiting || state == tube::LowerPresent::presented;
					if (state == tube::LowerPresent::restore) { tubeRestoring=true; tubeRestoreSubmitted=false; want=true; }
					if (tubeRestoring && tubeRestoreSubmitted && !disp.flipPending()) { tubeRestoring=false; tubeRestoreSubmitted=false; }
				}
				if (canPaint && !tubeOwnsPanel && want && !disp.flipPending())
				{
                    if (editing) {
                        // The emulator owns gameScreen through its existing DRM lease.
                        // Page 1 is the shared editor's controls; on reverse layout copy
                        // that list into the one physical screen retained by Banana.
                        settingsView.render();
                        bool topEditor=nativeEasy && settingsView.rpgTopMenu();
                        if(topEditor) {
                            // The shared editor draws its controls on logical pane 1.
                            // Present those controls on the game's overlay, then restore the VMU dashboard below.
                            pspMenuBacklight(true);
                            if(disp.rpgMenuPresent(be.pixels(1))) {
                                overlayShown=true;
                                settingsView.gameUpdate(t);
                                settingsView.gameRender();
                            } else if(pspDuoLease) {
                                logf("EasyPSP editor overlay unavailable; requesting native menu");
                                disp.rpgMenuClose(); overlayShown=false;
                                pspMenuToNative();
                                topEditor=false;
                            } else {
                                logf("Top-screen performance editor unavailable; using accessible bottom settings");
                                settingsView.rpgSetTopMenu(false);
                                topEditor=false;
                            }
                        }
                        if(!topEditor) {
                            if(overlayShown) {disp.rpgMenuHide();overlayShown=false;}
                            if(panelScreen==0)
                                std::memcpy(be.canvas(0),be.pixels(1),size_t(disp.width())*disp.height()*sizeof(uint32_t));
                        }
                        const uint32_t* pixels[2]={be.pixels(0),be.pixels(1)};
                        Damage submission[2]={be.takeDamage(0),be.takeDamage(1)};
                        submission[gameScreen]=Damage{};
                        if (disp.present(pixels,submission) && tubeRestoring && disp.frameSubmitted()) tubeRestoreSubmitted=true;
                        // Discard queued activation events until Banana's editor
                        // is visible on its own panel; do not press A here again.
                        bfSettingsAcceptInput=true;
                        want=false;
                    } else {
                        settingsView.gameRender();
                        const bool volumeActive=volume && volume->active(t);
					const bool topMenu=((nativeRpg || nativeEasy) && settingsView.rpgMenuActive() || nativeKyuhachi && settingsView.swanMenuActive()) && settingsView.rpgTopMenu();
					if (topMenu) {
						const uint32_t* frame=be.pixels(gameScreen);
						std::vector<uint32_t> menu;
						if(volumeActive) {
							volume->render(settingsView,disp.width(),disp.height(),t);
							menu.assign(frame,frame+size_t(disp.width())*disp.height());
							volume->composite(menu.data(),disp.width()); frame=menu.data();
						}
						pspMenuBacklight(true);
						if (disp.rpgMenuPresent(frame)) { overlayShown=true; volumeShown=volumeActive; }
						else if(pspDuoLease) {
							logf("EasyPSP menu overlay unavailable; requesting native menu");
							disp.rpgMenuClose(); overlayShown=false; volumeShown=false;
							pspMenuToNative();
						}
						else {
							logf("RPG top menu unavailable; using accessible bottom settings");
							disp.rpgMenuClose(); overlayShown=false; volumeShown=false;
							settingsView.rpgSetTopMenu(false);
							settingsView.gameRender();
						}
					}
					if(nativeControl && (!topMenu || !settingsView.rpgTopMenu())) {
						if(volumeActive && disp.rpgMenuAvailable() && disp.rpgWidgetAlpha() && !topVolumeFailed) {
							volume->render(settingsView,disp.width(),disp.height(),t);
							if(disp.rpgWidgetPresent(volume->pixels.data(),volume->width,volume->height)) {
								volumeShown=true; overlayShown=true;
							} else {
								logf("RPG volume top overlay failed; using bottom panel");
								disp.rpgMenuHide(); overlayShown=false; volumeShown=false; topVolumeFailed=true;
							}
						} else if(overlayShown) {
							disp.rpgMenuHide(); overlayShown=false; volumeShown=false;
						}
						if(volumeActive && !volumeShown) {
							volume->render(settingsView,disp.width(),disp.height(),t);
							volume->composite(be.canvas(panelScreen),disp.width());
							volumeBottom=true;
						}
					}
					if(!volumeActive) volumeShown=false;
					if(!volumeActive || volumeShown) volumeBottom=false;
					const uint32_t* scr[2] = { be.pixels(0), be.pixels(1) };
					Damage dmg[2] = { be.takeDamage(0), be.takeDamage(1) };
					if (disp.present(scr, dmg) && tubeRestoring && disp.frameSubmitted()) tubeRestoreSubmitted=true;
                        want = false;
                    }
				}
			}
			// for testing over SSH (as /run/banana/launch): "x y" in /run/banana/panel-tap, a tap on the game panel at
			// that place of a 640x480 panel (the companion's tabs and pages, with no hands on the handheld)
			if (paint && !pspDuoLease && (!tubePanel || (!tubePanel->capturing() && !tubeRestoring)) && access("/run/banana/panel-tap", F_OK) == 0)
			{
				// ("tab N": the game companion's page N, 0-6, 7 the Game tab)
				float tx = -1, ty = -1;
				std::string w;
				{ std::ifstream f("/run/banana/panel-tap"); f >> w; if (w == "tab") f >> tx; else { tx = (float)atof(w.c_str()); f >> ty; } }
				unlink("/run/banana/panel-tap");
				float k = disp.height() / 480.0f;
				std::lock_guard<std::mutex> l(worker.uiLock);
				if (w == "tab") settingsView.gcShow((int)tx);
                else if (tx >= 0 && ty >= 0 && settingsView.runningGameSettingsOpen())
                {
                    settingsView.touch(tx*k,ty*k,true);
                    settingsView.touch(tx*k,ty*k,false);
                }
				else if (tx >= 0 && ty >= 0)
				{
					settingsView.gameTouch(tx * k, ty * k, true);
					// (the tap's command goes to the emulator as a finger's would: a slot loaded from the States view...)
					Settings::GameAction a = settingsView.gameTouch(tx * k, ty * k, false);
					syncRpgPause();
					if (a == Settings::G_QUIT) markMkxpQuit();
					char slotCmd[32];
					snprintf(slotCmd, sizeof slotCmd, "LOAD_STATE_SLOT %d\n", settingsView.gameSlot());
					if(nativeEasy && (a==Settings::G_SAVE || a==Settings::G_LOAD))
						snprintf(slotCmd,sizeof slotCmd,"%s %d\n",a==Settings::G_SAVE?"SAVE_STATE":"LOAD_STATE",settingsView.saQuickSlot());
					const char* c = a == Settings::G_LOADSLOT ? slotCmd : a == Settings::G_SAVE ? "SAVE_STATE\n" : a == Settings::G_LOAD ? "LOAD_STATE\n" :
						a == Settings::G_MENU ? "MENU_TOGGLE\n" : a == Settings::G_FFWD ? "FAST_FORWARD\n" : a == Settings::G_FPS ? "TOGGLE_FPS\n" : a == Settings::G_RESET ? "RESET\n" : a == Settings::G_QUIT ? "QUIT\n" : nullptr;
					if(nativeEasy && (a==Settings::G_SAVE || a==Settings::G_LOAD)) c=slotCmd;
					if (c) { logf("game panel: %.*s (panel-tap)", (int)strlen(c) - 1, c); if (!pipeWrite(cmdFd, c, strlen(c))) logf("game panel: the command pipe is full or closed: %.*s", (int)strlen(c) - 1, c); }
				}
				want = true;
				logf("panel tap %s %.0f %.0f", w.c_str(), tx, ty);
			}
			if(nativeKyuhachi && nowMs()>=nextTouchQuery) {
                swanSend("BANANA_GET_TOUCH\n");
                nextTouchQuery=nowMs()+1000;
            }
            pollfd fds[40];
			int in[32], ni = input.fds(in, 32), nf = 0;
			int outAt = -1, pidAt = -1;
			fds[nf++] = { paint?disp.pollFd():-1, POLLIN, 0 };
			for (int i = 0; i < ni; i++) fds[nf++] = { in[i], POLLIN, 0 };
			if (outFd >= 0) { outAt = nf; fds[nf++] = { outFd, POLLIN, 0 }; }
			if (pidFd >= 0) { pidAt = nf; fds[nf++] = { pidFd, POLLIN, 0 }; }
			const int panelWait = compLink.waiting() ? 10 : (volume && volume->active(t) ? 33 : 100);
			if (poll(fds, nf, tubePanel ? tubePanel->pollTimeout(panelWait) : panelWait) <= 0) continue;	// (an export's answer is looked for, not signalled)
			if (pidAt >= 0 && (fds[pidAt].revents & POLLIN)) continue;	// it ended: waitpid above
			if (fds[0].revents & POLLIN) disp.handleEvents();
			if (outAt >= 0 && (fds[outAt].revents & POLLIN))
			{
				// (drained every time: RetroArch would wait on a full pipe)
				char buf[16384];
				ssize_t n;
				while ((n = read(outFd, buf, sizeof buf)) > 0)
				{
					if(!nativeControl) {
						swanReply.append(buf,(size_t)n);
						size_t nl;
						while((nl=swanReply.find('\n'))!=std::string::npos) {
							auto line=swanReply.substr(0,nl);
							swanReply.erase(0,nl+1);
                            constexpr const char* bridgeOpen="BANANA_GAME_SETTINGS_OPEN ";
                            if(settingsBridge && line.rfind(bridgeOpen,0)==0) {
                                if (parental::on(o.data)) { swanSend("BANANA_GAME_SETTINGS_CLOSE\n"); continue; }
                                const auto core=line.substr(std::strlen(bridgeOpen));
                                if(!core.empty() && core.size()<=63 &&
                                    core.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789_-")==std::string::npos) {
                                    std::lock_guard<std::mutex> l(worker.uiLock);
                                    if(!bfSettingsOpen && !settingsView.runningGameSettingsOpen()) {
                                        // Take the paused menu's input before touching settings files.
                                        bfSettingsOpen=swanSend("BANANA_GAME_SETTINGS_ACK\n");
                                        bfSettingsAcceptInput=false;
                                        if(bfSettingsOpen &&
                                           settingsView.openRunningGameSettings(title,gameRomPath,projectKey,gameSysId,core,true)) {
                                            want=true;
                                            bottomIdle.activity(nowMs());
                                        }
                                        // A rejected editor is closed on the next loop, using
                                        // the same retriable CLOSE as a normal Back/Save.
                                    }
                                    if(!bfSettingsOpen) swanSend("BANANA_GAME_SETTINGS_CLOSE\n");
                                }
                            }
                            else if(nativeKyuhachi && (line=="BANANA_TOUCH_MODE 0" || line=="BANANA_TOUCH_MODE 1")) {
                                std::lock_guard<std::mutex> l(worker.uiLock);
                                if(settingsView.setKyuhachiDirectTap(line.back()=='1')) want=true;
                            }
                            else if (line=="BANANA_FAST_FORWARD 0" || line=="BANANA_FAST_FORWARD 1") {
                                fastForwardSupported=true;
                                std::lock_guard<std::mutex> l(worker.uiLock);
                                if (settingsView.gameLibretroFastForward(line.back()=='1')) want=true;
                            }
                            else if(line.rfind("GET_STATUS PAUSED ",0)==0) {if(tubePanel) raPausedForTube=true; swanPause.status(true,nowMs(),swanSend);}
							else if(line.rfind("GET_STATUS PLAYING ",0)==0) {if(tubePanel) raPausedForTube=false; swanPause.status(false,nowMs(),swanSend);}
						}
						// Ignore a contentless response (no newline in some RA versions).
						if(swanReply=="GET_STATUS CONTENTLESS" || swanReply.size()>8192) swanReply.clear();
					} if (!swanNative && companion.active()) companion.feed(buf, (size_t)n);
					else if(!swanNative)
					{
						std::lock_guard<std::mutex> l(worker.uiLock);	// (the panel reads its snapshot while drawing)
						gameComp.feed(buf, (size_t)n);
					}
				}
			}
			for (int i = 1; i <= ni; i++)
				if (fds[i].revents & POLLIN)
					input.read(fds[i].fd, [&](const InputEvent& ev)
					{
						// the buttons are the game's; F and a Companion button (the back button's job by default) also
						// switch the panel between its menu and the companion
						if (ev.type == InputEvent::PRESS)
						{
							std::lock_guard<std::mutex> l(worker.uiLock);
                            if(nativeKyuhachi && ev.key==Key::MENU) {kyuhachiF.down();return;}
                            if(settingsView.runningGameSettingsOpen()) {
                                // F remains reserved and cannot become a remappable game input.
                                if(nativeRpg && ev.key==Key::MENU) {
                                    Settings::GameAction a=Settings::G_NONE;
                                    settingsView.rpgKeyEvent(ev,a);
                                    syncRpgPause();
                                } else if(ev.key!=Key::MENU && (!bfSettingsOpen || bfSettingsAcceptInput))
                                    settingsView.press(ev.key);
                                bottomIdle.activity(nowMs());want=true;
                                return;
                            }
                            if(nativeKyuhachi && !settingsView.gameQuitPending()) {
                                if(kyuhachiF.chord()) {
                                    const char* command=ev.code==BTN_TR?"SAVE_STATE\n":ev.code==BTN_TL?"LOAD_STATE\n":
                                        ev.code==BTN_TL2?"TOGGLE_FPS\n":ev.code==BTN_TR2?"FAST_FORWARD\n":
                                        ev.key==Key::START?"QUIT\n":nullptr;
                                    if(command) { swanSend(command); bottomIdle.activity(nowMs()); want=true; return; }
                                }
                            }
							if(swanNative) {
								Settings::GameAction a;
								if(settingsView.swanKeyEvent(ev,a)) {
									syncRpgPause();
									swanAction(a);
									want=true; bottomIdle.activity(nowMs());
								}
							} else if (nativeControl) {
								if (handleNativeKey(ev)) {bottomIdle.activity(nowMs()); want=true;}
							} else {
                                Settings::GameAction a;
                                if(scummPanel && ev.key==Key::MENU) scummHotkey=true;
                                if(scummPanel && scummHotkey && ev.key==Key::START)
                                {
                                    swanAction(Settings::G_QUIT);
                                    scummHotkey=false;
                                    want=true;
                                    bottomIdle.activity(nowMs());
                                }
                                else if(settingsView.gameConfirmKey(ev,a)) {swanAction(a);want=true;bottomIdle.activity(nowMs());}
                                else if(settingsView.gameButton(ev.code,nowMs())) want=true;
                            }
							return;
						}
						if (ev.type == InputEvent::RELEASE) {
                            if(nativeKyuhachi && ev.key==Key::MENU && kyuhachiF.up() && !settingsView.gameQuitPending()) {
                                std::lock_guard<std::mutex> l(worker.uiLock);
                                settingsView.kyuhachiMenuToggle(); syncRpgPause();
                                bottomIdle.activity(nowMs()); want=true;
                            }
							if(scummPanel && ev.key==Key::MENU) scummHotkey=false;
							if(!nativeControl && !swanNative) {std::lock_guard<std::mutex> l(worker.uiLock);Settings::GameAction a;settingsView.gameConfirmKey(ev,a);}
							if(swanNative) {
								std::lock_guard<std::mutex> l(worker.uiLock);
								Settings::GameAction a;
								if (settingsView.swanKeyEvent(ev,a)) {
									syncRpgPause(); swanAction(a);
									bottomIdle.activity(nowMs()); want=true;
								}
							}
							if (nativeControl) {
								std::lock_guard<std::mutex> l(worker.uiLock);
								if (handleNativeKey(ev)) {bottomIdle.activity(nowMs()); want=true;}
							}
							return;
						}
                        if(tubePanel && (tubePanel->capturing() || tubeRestoring) && ev.screen==panelScreen) {
                            if(ev.touchCancelled) { tubeRestoring=true;tubeRestoreSubmitted=false;tubePanel->close(); want=true; return; }
                            if(!ev.touchPrimary) return;
                            if(ev.type==InputEvent::TOUCH_DOWN || ev.type==InputEvent::TOUCH_MOVE || ev.type==InputEvent::TOUCH_UP) {
                                bottomIdle.activity(nowMs());
                                auto kind=ev.type==InputEvent::TOUCH_DOWN?tube::TouchKind::down:ev.type==InputEvent::TOUCH_UP?tube::TouchKind::up:tube::TouchKind::move;
                                tubePanel->touch(kind,static_cast<int>(ev.x),static_cast<int>(ev.y),ev.screen);
                                return; // never feed a covered tile
                            }
                        }
                        if(paint && settingsView.runningGameSettingsOpen()) {
                            if(!ev.touchPrimary || ev.touchCancelled) return;
                            const int editorScreen=nativeEasy && settingsView.rpgTopMenu()?gameScreen:panelScreen;
                            if((!bfSettingsOpen || bfSettingsAcceptInput) && ev.screen==editorScreen &&
                                (ev.type==InputEvent::TOUCH_DOWN || ev.type==InputEvent::TOUCH_UP)) {
                                std::lock_guard<std::mutex> l(worker.uiLock);
                                settingsView.touch(ev.x,ev.y,ev.type==InputEvent::TOUCH_DOWN);
                                bottomIdle.activity(nowMs());want=true;
                            }
                            return;
                        }
						const bool saTop=nativeEasy && ev.screen==gameScreen && settingsView.rpgMenuActive() && settingsView.rpgTopMenu();
						if (!paint || (pspDuoLease ? !saTop : (ev.screen != panelScreen && !saTop))) return;
                        Settings::GameAction pc98Action=Settings::G_NONE;
                        bool pc98Handled=false;
                        if(pc98::tracksContacts(gameSysId) && ev.screen==panelScreen) {
                            std::lock_guard<std::mutex> l(worker.uiLock);
                            pc98Handled=settingsView.pc98Touch(ev,pc98Action);
                            if(pc98Handled) {want=true; bottomIdle.activity(nowMs());}
                        }
                        if(pc98Handled && pc98Action==Settings::G_NONE) return;
                        if(pc98Handled && pc98Action==Settings::G_TOUCHMODE) {swanAction(pc98Action);return;}
						if (ev.type == InputEvent::TOUCH_MOVE)	// (the GBA companion's pages scroll by drag)
						{
							std::lock_guard<std::mutex> l(worker.uiLock);
							settingsView.gameTouchMove(ev.x, ev.y);
							want = true;
							return;
						}
						if (ev.type != InputEvent::TOUCH_DOWN && ev.type != InputEvent::TOUCH_UP) return;
						// a touch on the panel brings a dimmed bottom back (BottomIdle); the game's buttons don't: the
						// panel dims beside a game being played (a QA tester: "goes back with button input, which
						// defeats the point")
						bottomIdle.activity(nowMs());
						Settings::GameAction a;
						{
							std::lock_guard<std::mutex> l(worker.uiLock);
							a = pc98Handled ? pc98Action : saTop ? settingsView.saTopTouch(ev.x,ev.y,ev.type==InputEvent::TOUCH_DOWN) :
								settingsView.gameTouch(ev.x, ev.y, ev.type == InputEvent::TOUCH_DOWN);
							syncRpgPause();
						}
						want = true;
						if (a == Settings::G_TUBE) {
							std::lock_guard<std::mutex> l(worker.uiLock);
							if(tubePanel) tubePanel->tapLaunch(tubeFacts(), disp, panelScreen);
							return; // only the native touch route, never an emulator command
						}
						char slotCmd[32];
						snprintf(slotCmd, sizeof slotCmd, "LOAD_STATE_SLOT %d\n", settingsView.gameSlot());
						if(nativeEasy && (a==Settings::G_SAVE || a==Settings::G_LOAD))
							snprintf(slotCmd,sizeof slotCmd,"%s %d\n",a==Settings::G_SAVE?"SAVE_STATE":"LOAD_STATE",settingsView.saQuickSlot());
						const char* c = a == Settings::G_LOADSLOT ? slotCmd : a == Settings::G_SAVE ? "SAVE_STATE\n" : a == Settings::G_LOAD ? "LOAD_STATE\n" :
							a == Settings::G_MENU ? "MENU_TOGGLE\n" : a == Settings::G_FFWD ? "FAST_FORWARD\n" : a == Settings::G_FPS ? "TOGGLE_FPS\n" :
							a == Settings::G_RESET ? "RESET\n" : a == Settings::G_QUIT ? "QUIT\n" : nullptr;
						if(nativeEasy && (a==Settings::G_SAVE || a==Settings::G_LOAD)) c=slotCmd;
						if (a == Settings::G_QUIT) markMkxpQuit();
						if (c)
						{
							logf("game panel: %.*s", (int)strlen(c) - 1, c);
							if (!pipeWrite(cmdFd, c, strlen(c))) logf("game panel: the command pipe is full or closed: %.*s", (int)strlen(c) - 1, c);
						}
					}, pc98::tracksContacts(gameSysId) && paint ? panelScreen : -1);
		}
        {
            std::lock_guard<std::mutex> l(worker.uiLock);
            if(tubePanel) tubePanel->close();
            settingsView.gameTubeOffer(false);
            settingsView.closeRunningGameSettings();
        }
		if (pidFd >= 0) ::close(pidFd);
		if(nativeKyuhachi && paint) disp.rpgMenuClose();
		if (nativeControl) { if(paint) disp.rpgMenuClose(); unlink(pausePath.c_str()); unlink(launchStatusPath.c_str()); }
		if(easyVmu) { unlink(vmuPath.c_str()); unlink((vmuPath+".tmp").c_str()); }
		gameNoticeScreen = -1;
		if (gbaHost)
		{
			// (before gbaHost goes: the panel's pages let go of it; the Session saves the journey as it stops)
			std::lock_guard<std::mutex> l(worker.uiLock);
			settingsView.gbaRelease();
			logf("gba companion: %llu states handed to the logic", (unsigned long long)gbaHost->fed);
		}
	};

	// Firmware-owned provisioner only; absent until an authenticated runtime is installed.
	std::function<std::optional<tube::RgdsGameLaunchProfile>()> tubeProvisioner = []{ return tube::verifiedTrialProfile(); };
	auto runGameOnce = [&](int game,bool forcePortSingle, const char* pspTool = nullptr)
	{
        auto mdInspectionPaused=lib.pauseMdDual();
		if (parental::on(o.data) && (pspTool || !parental::games(o.data).count(lib.gameKey(game))))
		{
			std::lock_guard<std::mutex> l(worker.uiLock);
			if (!pspTool) {
				ui->setHome(lib.currentShelf());
				unlink("/run/banana/resume-once");
			}
			dirty = true;
			logf("launch refused: outside parental allowlist");
			return false;
		}
		// Parental controls: today's play time used up (bananad counts it): no game until tomorrow
		if (parental::playLeft(o.data) == 0)
		{
			std::lock_guard<std::mutex> l(worker.uiLock);
			bsNotice.showPlaytime("up", 0, nowMs());
			if (!pspTool) {
				ui->setLibrary(lib.currentShelf(), game);	// back from "Starting..."
				unlink("/run/banana/resume-once");
			}
			sound.play("notify");
			dirty = true;
			logf("launch refused: today's play time is up");
			recordEvent("game", "refused: today's play time is up");
			return false;
		}
		// PSP tools use the same display/input handoff as PSP games, without a ROM,
		// play history, or a requirement that a PSP game be indexed.
		SystemDef toolSystem;
		toolSystem.id = "psp";
		toolSystem.name = "PlayStation Portable";
		toolSystem.run = "/usr/libexec/banana/run-easyemu psp %ROM%";
		const SystemDef& sd = pspTool ? toolSystem : lib.systemOf(game);
		const std::string rom = pspTool ? pspTool : lib.gameAt(game).path;
		const std::string gameKey = pspTool ? "psp/" + rom : lib.gameKey(game);
		const std::string gameTitle = pspTool ? (rom == "--xmb" ? "XMB" : "PSP firmware") : lib.gameAt(game).title;
		const std::string gameBox = pspTool ? "" : lib.gameAt(game).box;
		gameRomPath = rom;
		gameSysId = sd.id;
		const auto gameCore=settingsView.gameCoreOverride(sd.id,rom);
        const bool peelGame=sd.id=="n3ds" && (gameCore=="peel" ||
            (gameCore.empty() && getConfValue(o.data+"/settings.conf","n3ds_emulator",settingDefault("n3ds_emulator"))=="peel"));
        const bool nativeKyuhachi=kyuhachi::selected(sd.id,gameCore,
            sd.id=="pc98"?getConfValue(o.data+"/settings.conf","core.pc98",""):"",
            sd.id=="pc98" && kyuhachi::installed());
        if (nativeKyuhachi && !kyuhachi::supported(rom)) {
            std::lock_guard<std::mutex> l(worker.uiLock);
            ui->setLibrary(lib.currentShelf(),game);
            settingsView.popup("Kyuhachi X",lang::current().code=="ko" ?
                "압축을 풀고 지원되는 PC-98 디스크 이미지를 선택하세요." :
                "Choose a supported, uncompressed PC-98 disk image.");
            dirty=true;
            return false;
        }
        const bool nativeMdCompanion = sd.id=="megadrive" &&
            (!gameCore.empty()?gameCore:getConfValue(o.data+"/settings.conf","core.megadrive",
                getConfValue("/etc/banana/settings.conf","core.megadrive","picodrive")))=="mdcompanion_sa" &&
            access("/usr/libexec/banana/run-mdcompanion",X_OK)==0;
        const std::string run = nativeMdCompanion ? "/usr/libexec/banana/run-mdcompanion %ROM%" :
            nativeKyuhachi ? "/usr/libexec/banana/run-kyuhachi %ROM%" :
            peelGame ? "/usr/libexec/banana/peel-3ds direct %ROM%" :
            sd.id == "gba" ? gbaRunFor(settingsView, settings, o.data, "/etc/banana/systems.conf", rom, sd.run) : sd.run;
		std::string cmd = replaceAll(replaceAll(run, "%ROM%", shellQuote(rom)), "%SYSTEM%", shellQuote(sd.id));
		// A run line the menu cannot start: said on screen and in the log, and no game is started. The menu runs the line
		// as it is (sh -c), so a launcher without its executable bit ends at once with status 126 and the menu simply came
		// back, with nothing to say why (0.8.0 Beta: run-easy, so every PSP and Dreamcast game).
		{
			const std::string prog = run.substr(0, run.find(' '));
			std::string why;
			if (!prog.empty() && prog[0] == '/')
			{
				struct stat st;
				if (stat(prog.c_str(), &st) != 0) why = prog + " is missing from this image";
				else if (!S_ISREG(st.st_mode) || access(prog.c_str(), X_OK) != 0) why = prog + " cannot be started (no executable bit)";
			}
			if (!why.empty())
			{
				logf("launch refused: %s (%s)", why.c_str(), cmd.c_str());
				recordEvent("game", "refused: %s", why.c_str());
				{
					std::lock_guard<std::mutex> l(worker.uiLock);
					events.show("The game couldn't start", why, 2, 0xffb340, nowMs());
				}
				sound.play("notify");
				dirty = true;
				return false;
			}
		}
		const double letGo = nowMs();
		logf("starting %s: %s", sd.id.c_str(), cmd.c_str());
		{
			// the recorder: the game, its system, how it's run (the launcher's name: run-retroarch, run-nds...)
			std::string how = run.substr(0, run.find(' '));
			how = how.substr(how.rfind('/') + 1);
			recordEvent("game", "start: %s (%s, %s)", gameTitle.c_str(), sd.id.c_str(), how.c_str());
		}
		{
			if (!pspTool) {
				std::ofstream f(o.data + "/last-system");
				f << lib.homePlace(ui->systemIndex()) << "\n";
			}
		}
		// everything the game wants goes back to the system: the panels, the buttons, the sound device. A RetroArch
		// game with the game panel on (settings.conf retroarch_panel) gets only its own panel, through a DRM lease
		// (Display::lease): the menu keeps the other for the game panel (Settings::gameRender) and reads its touch
		sound.release();
		const double soundMs = nowMs() - letGo;
		boost.release();
		const long held = ownMemory();
		const double trimAt = nowMs();
		{
			std::lock_guard<std::mutex> l(worker.uiLock);
			letMemoryGo(*ui, settingsView);
		}
		logf("game start: the menu's own memory %ld MB, %ld MB after letting go (%.0f ms)", held / 1024, ownMemory() / 1024, nowMs() - trimAt);
		if (sd.id == "3ds_native") unlink("/run/banana/3ds-native.error");
        const bool bananaPeel=peelGame || (sd.id=="storeapps" && std::filesystem::path(rom).filename()=="Peel 3DS (BananaOS).sh");
        if(bananaPeel) unlink("/run/banana/peel-3ds.error");

		const char* FIFO = "/run/banana/retroarch.cmd";
		// run-ps1 and run-pico8's fake-08 fallback end up in run-retroarch just the same, so they get the game panel
		// (settings.conf retroarch_panel) and its touch tiles too; the official PICO-8, when it is on the card, takes
		// the panels itself.
		// BananaFront (run-bananafront) takes the same lease, pipe and tiles: it answers RetroArch's commands
		auto emulatorDefault=[&](const std::string& k,const std::string& fallback) {
			const auto v=getConfValue(o.data+"/emulator-defaults.conf",sd.id+"."+k,"inherit");
			return v.empty()||v=="inherit"?fallback:v;
		};
		bool ra = run.find("run-retroarch") != std::string::npos || run.find("run-ps1") != std::string::npos ||
			run.find("run-bananafront") != std::string::npos ||
			run.find("run-rpg") != std::string::npos ||
			(run.find("run-pico8") != std::string::npos && (emulatorDefault("pico_engine","auto")=="fake08" || access("/data/roms/pico-8/pico8_64", F_OK) != 0));
		const bool nativeRpg = sd.id == "mkxp" || sd.id == "easyrpg";
		const bool nativeScumm = sd.id == "scummvm" && run.find("run-scummvm") != std::string::npos;
		const bool nativePort = sd.id == "ports";
		const auto psCore=getConfValue(o.data+"/settings.conf","core.psx","");
		const auto effectivePSCore=!gameCore.empty()?gameCore:
			psCore.empty()?getConfValue("/etc/banana/settings.conf","core.psx",""):psCore;
		const bool nativeDuck=sd.id=="psx" && effectivePSCore=="duckstation_sa" &&
			access("/usr/lib/banana/duckstation/duckstation-nogui",X_OK)==0;
		const bool nativeEasy = sd.id == "psp" || sd.id == "dreamcast" || sd.id == "saturn" || nativeDuck;
		if(nativeDuck) { gameSysId="duckstation"; ra=false; }
		const bool wantsSwan=sd.id=="psx" &&
			effectivePSCore=="swanstation" &&
			(access("/usr/lib/libretro/swanstation_libretro.so",R_OK)==0 || access("/data/retroarch/cores/swanstation_libretro.so",R_OK)==0);
		// SwanStation's hardware context still comes from RetroArch; Auto/BananaFront
		// use Banana's own controls and menu on the other panel.
		const auto psFrontend=emulatorDefault("ra_frontend", getConfValue(o.data+"/settings.conf","ra_frontend",
			getConfValue("/etc/banana/settings.conf","ra_frontend","auto")));
		const bool wantsSwanPanel=wantsSwan && swanBananaMenu(psFrontend);
		const bool portManager = nativePort && rom.substr(rom.rfind('/')+1)=="PortMaster.sh";
		const bool portPanel = nativePort && !forcePortSingle && !portManager && getConfValue(o.data+"/settings.conf","ports_panel","panel")!="off" &&
			access("/usr/lib/banana/ports/lib/libSDL2-2.0.so.0",R_OK)==0;
		const bool psp20 = sd.id=="psp" && (pspTool || settingsView.psp20ForGame(rom));
		const bool pspDuoPack=psp20 &&
			access("/usr/share/banana/easypsp-2.0/.banana-easypsp-005-menu",R_OK)==0;
		auto easyPanel=pspTool ? "on" : getConfValue(o.data+"/rpg-per-game.conf",
			rpg::key(gameKey)+(psp20?".psp20.":".")+"panel","");
		if(easyPanel.empty() || easyPanel=="inherit")
			easyPanel=psp20 ? getConfValue(o.data+"/emulator-defaults.conf","psp20.panel","auto")
			                : emulatorDefault("panel","auto");
		if(sd.id=="saturn") easyPanel="on";
		const auto dcReady=[&](const char* version) {
            const auto root=o.data+"/easycast-duo/runtime-"+version;
            return access((root+"/.ready").c_str(),R_OK)==0 && access((root+"/flycast").c_str(),X_OK)==0;
        };
        const bool dcBananaVmu=sd.id=="dreamcast" && !forcePortSingle && dcReady("0.3.2-banana-r3");
        const bool nativeDcDuo=sd.id=="dreamcast" && !forcePortSingle &&
            (dcBananaVmu || dcReady("0.3.2-banana-r2") || dcReady("0.3.2-banana-r1"));
		if(nativeDuck) {
			easyPanel=getConfValue(o.data+"/duckstation.conf","panel","on");
			const std::string cmd="/usr/bin/python3 /usr/libexec/banana/sa-settings-duck.py get --system psx --key panel --data "+
				shellQuote(o.data)+" --game "+shellQuote(rom)+" 2>/dev/null";
			if(FILE* f=popen(cmd.c_str(),"r")) {
				char result[16]{};
				if(fgets(result,sizeof result,f)) {
					std::string v(result);
					if(!v.empty() && v.back()=='\n') v.pop_back();
					if(v=="on"||v=="off") easyPanel=v;
				}
				pclose(f);
			}
		}
		// An explicit FBNeo dual-panel setting gives BananaFront both DRM outputs for the session.
		// The same lowercase archive shortname is used by BananaFront's per-game setting.
		std::string fbneoName;
		if (sd.id == "fbneo" && ra) {
			fbneoName=rom.substr(rom.find_last_of('/')+1);
			if (auto dot=fbneoName.find_last_of('.'); dot!=std::string::npos) fbneoName.resize(dot);
			for (char& c : fbneoName) if (c>='A' && c<='Z') c += 'a'-'A';
			if (fbneoName.size()>120 || fbneoName.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789_-")!=std::string::npos)
				fbneoName.clear();
		}
		const auto fbneoFrontend=emulatorDefault("ra_frontend",getConfValue(o.data+"/settings.conf","ra_frontend",getConfValue("/etc/banana/settings.conf","ra_frontend","auto")));
		std::string fbneoLayout;
		if (!fbneoName.empty()) {
			std::ifstream f("/data/bananafront/fbneo-picture/"+fbneoName);
			std::getline(f, fbneoLayout);
		}
		const bool fbneoDual=!fbneoName.empty() && access("/usr/bin/bananafront",X_OK)==0 &&
			(fbneoFrontend=="bananafront" || (fbneoFrontend!="retroarch" &&
			 getConfValue("/data/retroarch/retroarch.cfg","cheevos_hardcore_mode_enable","false")!="true")) &&
			fbneoLayout=="2";
		bool panel = !fbneoDual && ((ra && (nativeRpg || (sd.id == "dos" || sd.id == "pc98") || wantsSwanPanel || emulatorDefault("retroarch_panel",settings["retroarch_panel"]) != "off")) || ((nativeScumm || nativeKyuhachi) && access("/usr/lib/banana/ports/lib/libSDL2-2.0.so.0",R_OK)==0) || portPanel || (nativeEasy && easyPanel!="off" && !forcePortSingle && (!nativeDcDuo || dcBananaVmu))) && disp.isOpen();
		int gameScreen = 0, leaseFd = -1, cmdFd = -1, outFd = -1;
		const char* OUT = "/run/banana/retroarch.out";	// RetroArch's stdout, for the Pokémon companion
		if (panel)
		{
			// the panel RetroArch is set to use (Settings > Other systems > Screen: video_monitor_index 2 the top, 1 the
			// bottom)
			gameScreen = nativeRpg || nativePort || nativeEasy || nativeScumm || sd.id == "dos" || sd.id == "pc98" ? 0 : (emulatorDefault("video_monitor_index",getConfValue("/data/retroarch/retroarch.cfg", "video_monitor_index", "2")) == "1" ? 1 : 0);
			leaseFd = pspDuoPack ? disp.leaseEasyPspDuo() : disp.lease(gameScreen);
			unlink(FIFO);
			unlink("/run/banana/retroarch.log");	// (the last game's: the panel must not read it as this one's)
			if (!nativeRpg && !nativePort && !nativeEasy && !nativeScumm && !nativeKyuhachi && !compLink.create()) logf("companion: no shared memory: %s", strerror(errno));
			if (leaseFd >= 0 && mkfifo(FIFO, 0600) == 0) cmdFd = ::open(FIFO, O_RDWR | O_NONBLOCK | O_CLOEXEC);	// (read too: RetroArch never sees an end)
			if (leaseFd < 0 || cmdFd < 0)
			{
				logf("game panel: no lease (%d) or command pipe (%d): the game takes both panels", leaseFd, cmdFd);
				if (leaseFd >= 0) ::close(leaseFd);
				if (cmdFd >= 0) ::close(cmdFd);
				leaseFd = cmdFd = -1;
				panel = false;
			}
			if (panel && !pspDuoPack && (nativeRpg || nativePort || nativeEasy) && !disp.prepareRpgMenu(leaseFd))
				logf("RPG menu: no suitable leased overlay plane; bottom menu fallback");
		}
		// The hotkey command channel remains available in single-screen mode.
		if((nativePort || nativeEasy) && !panel) {
			unlink(FIFO);
			if(mkfifo(FIFO,0600)==0) cmdFd=::open(FIFO,O_RDWR|O_NONBLOCK|O_CLOEXEC);
			if(cmdFd<0) logf("Port hotkey command pipe unavailable: %s",strerror(errno));
		}
		// the idle dim is armed for a RetroArch game in Mode A with its panel on the bottom (the game on the top): the
		// only case where the bottom screen is Banana's own while a game runs. A game drawing on the bottom, or on
		// both, is never dimmed. Tell bananad, which leaves the bottom to us for the game's length.
		bottomIdle.setOwned(panel && gameScreen == 0 && !disp.easyPspDuoLeased(), nowMs());
		// a computer's game (C64, ZX Spectrum): the panel's Keys tile, for the LOAD"*",8,1 the handheld has no
		// keyboard for. Its virtual keyboard is made before the fork, so the emulator finds it as a keyboard plugged
		// in; and only when the game panel's screen has a touchscreen (the RG DS Plus's top one has none: its games'
		// panel is the bottom one)
		keysOn = false;	// (the last game's: only a computer's game has the Keys tile)
		mouseOn = false;
		const bool pointerPanel = sd.id == "dos" || sd.id == "scummvm" || sd.id == "pc98";
		if (panel && (pointerPanel || sd.id == "msx" || sd.id == "c64" || sd.id == "zxspectrum"))
		{
			if (!input.hasTouch(1 - gameScreen))
				logf("on-screen keyboard: the game panel's screen (%d) has no touchscreen", 1 - gameScreen);
			else
			{
				errno = 0;
                if(nativeKyuhachi) {
                    const auto bridge=[cmdFd](int type,int code,int value) {
                        char line[64];
                        const int n=snprintf(line,sizeof line,"PANEL_INPUT %d %d %d\n",type,code,value);
                        if(n>0 && n<int(sizeof line)) pipeWrite(cmdFd,line,n);
                    };
                    keysOn=vkbd.openBridge(bridge);
                    mouseOn=vmouse.openBridge(bridge);
                    logf("Kyuhachi: keyboard and relative trackpad use the lower-panel command channel");
                } else {
				keysOn = vkbd.open();
				if (pointerPanel && !(mouseOn = vmouse.open()))
					logf("touch mouse: virtual pointer unavailable");
				if (keysOn) logf("on-screen keyboard: the game panel's Keys tile (a virtual keyboard on /dev/uinput)");
				else logf("on-screen keyboard: no virtual keyboard: %s", strerror(errno ? errno : EINVAL));
                }
			}
		}
		// Settings > Other systems > Second screen > Pokémon companion, for a Pokémon game it knows (the ROM header): RetroArch's stdout
		// through a pipe the panel reads (held open both ways here: no end seen when RetroArch quits, and RetroArch
		// never meets a pipe with no reader)
		companion.close();
		gameComp.close();
		// Settings > Other systems > Second screen > Game companion: the same for another GBA game with a definition in
		// /data/banana/companions (the card's own, written or tried out there) or /usr/share/banana/companions
		// (gamecomp.h; the Pokémon games are the Pokémon companion's). A translation is lang/<code>/ under either
		// folder, words put over the English definition (which is still the one matched and read).
		bool pkOn = panel && sd.id == "gba" && settings["pokemon_companion"] == "on" && companion.open(rom);
		// (any system with a definition: the GBA's in the folder itself, another system's in <folder>/<system>/, schema 2)
		bool gcOn = !wantsSwan && !nativeScumm && !nativeKyuhachi && !nativeRpg && !nativePort && !nativeEasy && !pkOn && panel && settings["game_companion"] == "on" &&
			((access("/data/banana/companions", F_OK) == 0 && gameComp.open(rom, "/data/banana/companions", sd.id)) ||
				gameComp.open(rom, "/usr/share/banana/companions", sd.id));	// (the card's own first)
        // BananaFront signals its paused Quick Settings from the same stdout
        // pipe as the companion. No lease/panel means no bridge capability.
        const bool settingsBridge=panel && ra && !nativeRpg && !nativeScumm && !nativeEasy && !wantsSwan;
		if (pkOn || gcOn || (wantsSwanPanel && panel) || (nativeKyuhachi && panel) || settingsBridge)
		{
			unlink(OUT);
			if (mkfifo(OUT, 0600) == 0) outFd = ::open(OUT, O_RDWR | O_NONBLOCK | O_CLOEXEC);
			if (outFd < 0) { logf("companion: no pipe for RetroArch's replies"); companion.close(); gameComp.close(); }
			else if (pkOn) logf("pokemon companion: %s", companion.game()->name);
			else if(gcOn) logf("game companion: %s (%s%s%s)", gameComp.game()->title.c_str(), gameComp.game()->file.c_str(),
				gameComp.game()->translation.empty() ? "" : ", words from ", gameComp.game()->translation.c_str());
		}
		const bool swanNative=panel && (nativeScumm || (wantsSwanPanel && outFd>=0));
		if(wantsSwan) logf("SwanStation: OpenGL via RetroArch, %s menu",swanNative?"Banana":"RetroArch RGUI");
		// the DS Pokémon companion (alpha; settings.conf nds_companion): no panel of its own beside a DS game, so its
		// pages go to BananaDS through the companion overlay (nds/overlay.h), which BananaDS shows on the bottom screen
		// when its icon is tapped. test: the overlay's test page for any DS game (the overlay's own checks and cost
		// runs); on: the companion's pages for the nine games, wired with them (nds/pages). SuperDrastic never
		// attaches: then nothing shows and the loop below just waits for the game, as before
		// (read at each start: a test flips it in the file between two games, and the Settings row writes the file)
		std::unique_ptr<nds::OverlayPage> ndsPage;
		nds::PagesPage* ndsPages = nullptr;
		std::future<nds::PageData> ndsLoad;	// (the ROM's data read in the background while the game starts)
		auto ndsStop = std::make_shared<std::atomic<bool>>(false);	// (the game ended: ndsLoad stops waiting for an unpacked zip)
		auto ndsHints = std::make_shared<nds::RamHints>();			// (ndsLoad's too: what the ROM tells the RAM reader)
		uint8_t ndsHdr[0x200] = {};
		const std::string ndsMode = !panel && sd.id == "nds" && disp.isOpen() ? getConfValue(o.data + "/settings.conf", "nds_companion", "off") : "off";
		if (ndsMode == "test" || ndsMode == "on")
		{
			nds::Game g;
			if (ndsMode == "on")
			{
				// (a zipped game: the header of the DS game inside it - the library lists .zip for the DS)
				if (!nds::romHeader(rom, ndsHdr)) memset(ndsHdr, 0, sizeof ndsHdr);
				g = nds::detectGame(ndsHdr, sizeof ndsHdr);
			}
			nds::setAssets(o.assets);
			const bool known = g.id != nds::GameId::NONE || (ndsMode == "on" && nds::maybeRomHack(ndsHdr, sizeof ndsHdr));	// (the reader decides)
			if ((ndsMode == "test" || known) && ndsOverlay.create(disp.width(), disp.height()))
			{
				if (ndsMode == "test") ndsPage = nds::makeTestPage(ndsOverlay);
				else
				{
					auto pp = std::make_unique<nds::PagesPage>(ndsOverlay, o.assets, variant == "light");
					nds::PageData reading;
					reading.reading = true;
					pp->setData(reading);
					ndsPages = pp.get();
					ndsPage = std::move(pp);
					// the ROM's names, sprites, places and trainers (decoded once, then from the card's cache) and our
					// guide for the game; the game's memory (the party, battles) comes through CompLink (nds/ram)
					const std::string cache = o.data + "/cache/nds-companion";
					ndsLoad = std::async(std::launch::async, [rom, cache, hdr = std::vector<uint8_t>(ndsHdr, ndsHdr + sizeof ndsHdr), stop = ndsStop, hints = ndsHints]
					{
						nds::PageData d;
						std::string err;
						nds::RomLoadInfo info;
						// a zipped game: the ROM reader reads the copy run-bananads unpacks it to, once that is whole (up to 2
						// minutes: a big zip on a slow card; given up when the game ends - run-bananads failed, a full card)
						std::string path = rom;
						if (nds::romZipped(rom) && (path = nds::waitUnzipped(rom, "/data/bananads/unzipped", hdr.data(), *stop, 120000)).empty())
						{
							logf("nds companion: the unpacked game didn't appear in /data/bananads/unzipped");
							return d;
						}
						nds::useModernTypeChart(false);	// (the DS games: their own chart; a GBA hack may have left Generation VI's on)
						auto r = nds::loadRom(path, cache, &err, &info);
						d.rom = r;
						if (r)
						{
							nds::useModernTypeChart(r->game.modern);	// (an hg-engine hack: Fairy and Generation VI's chart)
							auto gd = std::make_shared<nds::GuideData>();
							const nds::GuideResolver res = nds::guideResolver(*r);
							std::string why;
							// (the pages and the session need a guide object, an empty one when the game's file is missing or
							// bad: without it the session never started and the pages said "Waiting for your save")
							if (!nds::loadGuide(r->game, *gd, &why, &res)) { logf("nds companion: no guide: %s", why.c_str()); *gd = nds::GuideData(); }
							d.guide = gd;
							logf("nds companion: %s read in %.0f ms%s", r->game.title.c_str(), info.ms, info.fromCache ? " (from the cache)" : "");
							// (the battle overlay's bytes: "a battle is on" in any revision, nds/ram.h)
							*hints = nds::ramHints(*r);
							logf("nds companion: %s rev %d, battle code at %08x", r->game.code.c_str(), r->game.revision, hints->battleSig.addr);
						}
						else logf("nds companion: the game's data didn't read: %s", err.c_str());
						return d;
					});
				}
			}
			if (!ndsPage) { if (ndsMode == "test" || known) logf("nds companion: no overlay file: %s", strerror(errno)); ndsOverlay.close(); }
			else
			{
				logf("nds companion: %s (%dx%d)", ndsMode == "test" ? "the overlay's test page" : g.title.c_str(), disp.width(), disp.height());
				if (!compLink.create()) logf("companion: no shared memory: %s", strerror(errno));
			}
		}
		if (!panel)
		{
			if(!nativePort && !nativeEasy) input.close();
			disp.close();
		}
		drawn = false;	// the menu is drawn afresh when the panels come back
		rep.key = Key::NONE;
		if (system(("banana-perf " + shellQuote(nativeDuck?"performance":sd.perf.empty() ? "balanced" : sd.perf)).c_str()) != 0) {}
		// a job of Files' (a download, an unpacking) stops while the game runs (the network, the card and the CPU are the
		// game's), and goes on after it: banana-fetch's runner and its 7zz, stopped as a group
		const fetch::Paths fetchPaths = fetch::Paths::fromEnv(o.data);
		nas::pauseRunner(fetchPaths, true);
		const char* PROGRESS = "/run/banana/ra-progress";	// "<unlocked> <total>", from the emulator (docs/EMULATORS.md)
		unlink(PROGRESS);
		double start = nowMs();
		// (#338: the time away from it, the lid shut or asleep, comes off the game's time at its end: bananad's count)
		const double away0 = awayNow();
		int mkxpText[2] = {-1,-1};
		if (sd.id=="mkxp" && panel && input.hasTouch(1-gameScreen) &&
		    socketpair(AF_UNIX, SOCK_DGRAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0, mkxpText)==0)
			mkxpTextWrite=mkxpText[0];
		// What the launcher says (its stdout and its stderr) goes to a file of this game's own, and from there into the
		// menu's log when the game ends, as it always did: a game that ended at once can then say why on screen.
		const std::string gameLog = o.data + "/logs/game.log";
		int gameLogFd = ::open(gameLog.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
		if (gameLogFd < 0)
		{
			mkdir((o.data + "/logs").c_str(), 0755);
			gameLogFd = ::open(gameLog.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
		}
		if (gameLogFd < 0) logf("game log: %s: the launcher's words stay in the menu's log only", strerror(errno));
		std::unique_ptr<tube::RgdsGameLaunchOwner<tube::AlsaSink>> tubeOwner;
		// All trusted RA/BF routes may offer the lower panel, not a system-name list.
		// Single-panel native routes must separately be compatible with scoped AArch64 ALSA PCM.
		const bool tubeRa = ra && tube::trustedRetroarchWrapper(run) && !nativeRpg && !nativePort && !nativeEasy;
		// DuckStation/EasyPSP/Flycast change the live GPU from Panfrost to mali_kbase.
		// Keep the verified Mesa render-only worker unavailable until shared GPU qualification.
		const bool tubeSaturn = sd.id=="saturn" && (!gameCore.empty()?gameCore:getConfValue(o.data+"/settings.conf","saturn_engine","pirry"))!="yabadabadoo"; // ARM32 Yaba uses its own ALSA config
		const bool tubeEligible = tube::eligibleGameLaunch({panel && gameScreen==0 && leaseFd>=0 && !disp.easyPspDuoLeased(),
			input.hasTouch(1), parental::on(o.data), pspDuoPack || fbneoDual || nativeDcDuo || !!ndsPage,
			nativeScumm || nativeKyuhachi, tubeRa || tubeSaturn});
		if (tubeProvisioner && tubeEligible) {
			try { if(auto profile=tubeProvisioner()) { tubeOwner=std::make_unique<tube::RgdsGameLaunchOwner<tube::AlsaSink>>(std::move(*profile)); if(!tubeOwner->beforeFork()) tubeOwner.reset(); } }
			catch(...) { tubeOwner.reset(); }
		}
		std::unique_ptr<tube::FrontendMenuLog> tubeMenuLog;
		if(tubeOwner && tubeRa) tubeMenuLog=std::make_unique<tube::FrontendMenuLog>("/data/banana/logs/bananafront.log");
		pid_t pid = fork();
		if (pid<0 && tubeOwner) tubeOwner->forkFailed();
		if (pid != 0 && mkxpText[1]>=0) ::close(mkxpText[1]);
		if (pid<0 && mkxpTextWrite>=0) { ::close(mkxpTextWrite); mkxpTextWrite=-1; }
		// The parent lets go of its copy of the lease right away, whether the fork worked or not: the child has its own
		// through the fd table it inherited, and a fork that failed (pid < 0) would otherwise leak the lease fd, which
		// nothing else closes on that path.
		if (pid != 0 && leaseFd >= 0) { ::close(leaseFd); leaseFd = -1; }
		if (pid != 0 && gameLogFd >= 0) { ::close(gameLogFd); gameLogFd = -1; }	// (the child has its own)
		if (pid < 0)
		{
			logf("fork failed: %s", strerror(errno));
			{
				std::lock_guard<std::mutex> l(worker.uiLock);
				events.show("The game couldn't start", std::string("The menu could not start it: ") + strerror(errno), 2, 0xffb340, nowMs());
			}
		}
		if (pid > 0) logf("game start: the menu let go in %.0f ms (the sound device %.0f ms)", start - letGo, soundMs);
		if (pid == 0)
		{
			setsid();
			if (tubeOwner && tubeOwner->childAfterFork(4000)==tube::GameLaunch::abort) _exit(125);
			signal(SIGPIPE, SIG_DFL);
			sigset_t none;
			sigemptyset(&none);
			sigprocmask(SIG_SETMASK, &none, nullptr);
			setenv("BANANA_ROM", rom.c_str(), 1);
			if(!gameCore.empty()) setenv("BANANA_GAME_CORE",gameCore.c_str(),1);
			else unsetenv("BANANA_GAME_CORE");
			setenv("BANANA_SYSTEM", sd.id.c_str(), 1);
			if (fbneoDual) setenv("BANANA_FBNEO_DUAL", "1", 1);
			else unsetenv("BANANA_FBNEO_DUAL");
			setenv("BANANA_GAME_KEY", gameKey.c_str(), 1);
            if(nativeKyuhachi && panel) setenv("BANANA_KYUHACHI_BANANA_MENU","1",1);
			if(nativeDcDuo)
				setenv("BANANA_EASYCAST_DUO_PANEL",easyPanel=="off"?"off":easyPanel=="on"?"on":"auto",1);
			else unsetenv("BANANA_EASYCAST_DUO_PANEL");
            if(dcBananaVmu && panel) {
                const auto vmu="/run/banana/easycast-vmu-"+std::to_string(getpid());
                unlink(vmu.c_str());
                setenv("BANANA_EASYCAST_VMU",vmu.c_str(),1);
            } else unsetenv("BANANA_EASYCAST_VMU");
			const auto disc=sd.id=="psp"?banana::readPspDiscId(rom):"";
			if(!disc.empty()) setenv("BANANA_PSP_DISC_ID",disc.c_str(),1);
			else unsetenv("BANANA_PSP_DISC_ID");
			if(swanNative && wantsSwan) setenv("BANANA_SWAN_MENU","1",1);
			else unsetenv("BANANA_SWAN_MENU");
			if ((nativeRpg && panel) || nativePort || nativeEasy) {
				const std::string pausePath="/run/banana/rpg-pause-"+std::to_string(getpid());
				unlink(pausePath.c_str());
				setenv("BANANA_SA_PAUSE_FILE",pausePath.c_str(),1);
			}
			setenv("BANANA_RA_PROGRESS", PROGRESS, 1);
			if (sd.id == "mkxp") {
				unsetenv("BANANA_MKXP_TEXT_FD");
				if (mkxpText[0]>=0) ::close(mkxpText[0]);
				if (mkxpText[1]>=0 && fcntl(mkxpText[1], F_SETFD, 0)==0)
					setenv("BANANA_MKXP_TEXT_FD",std::to_string(mkxpText[1]).c_str(),1);
				const std::string phasePath="/run/banana/mkxp-status-"+std::to_string(getpid());
				unlink(phasePath.c_str());
				setenv("BANANA_MKXP_STATUS_FILE",phasePath.c_str(),1);
				const std::string marker="/run/banana/mkxp-quit-"+std::to_string(getpid());
				unlink(marker.c_str());
				setenv("BANANA_MKXP_QUIT_FILE",marker.c_str(),1);
			}
			if (nativeEasy) {
				const std::string phasePath="/run/banana/mkxp-status-"+std::to_string(getpid());
				unlink(phasePath.c_str());
				setenv("BANANA_EASY_STATUS_FILE",phasePath.c_str(),1);
				if(sd.id=="saturn" && cmdFd>=0) setenv("BANANA_YAB_PARENT_MENU","1",1);
			}
			if (panel && disp.easyPspDuoLeased()) setenv("BANANA_EASYPSP_DUAL_LEASE","1",1);
			else unsetenv("BANANA_EASYPSP_DUAL_LEASE");
			if (panel)
			{
				setenv("BANANA_DRM_LEASE_FD", std::to_string(leaseFd).c_str(), 1);
				setenv("BANANA_RA_CMD", FIFO, 1);
				if (compLink.open()) setenv(BCOMP_ENV, BCOMP_DEFAULT_PATH, 1);
				if (outFd >= 0) setenv("BANANA_RA_OUT", OUT, 1);
                if(settingsBridge && outFd>=0) setenv("BANANA_GAME_SETTINGS_BRIDGE","1",1);
                else unsetenv("BANANA_GAME_SETTINGS_BRIDGE");
			}
			else if((nativePort || nativeEasy) && cmdFd>=0) setenv("BANANA_RA_CMD",FIFO,1);
			if (ndsPage)
			{
				setenv(BOVL_ENV, ndsOverlay.file().c_str(), 1);
				if (compLink.open()) setenv(BCOMP_ENV, BCOMP_DEFAULT_PATH, 1);
			}
			if (sd.id == "3ds_native") {
                setenv("BANANA_NATIVE_TITLE", lib.gameAt(game).title.c_str(), 1);
                setenv("BANANA_POCKET_UI_LANGUAGE", lang::current().code == "ko" ? "ko" : "en", 1);
            }
			// the launcher's own words to this game's log (the menu's log gets them when the game ends)
			if (gameLogFd >= 0)
			{
				dup2(gameLogFd, 1);
				dup2(gameLogFd, 2);
				if (gameLogFd > 2) ::close(gameLogFd);
			}
			execl("/bin/sh", "sh", "-c", cmd.c_str(), (char*)nullptr);
			_exit(127);
		}
		// The audio/control workers are created only in the parent, after fork.
		if (pid>0 && tubeOwner) { auto mode=tubeOwner->parentAfterFork(); if(mode!=tube::GameLaunch::scoped) tubeOwner.reset(); }
		int status = 0;
		// the menu's memory: how much it holds, and compressed for the game when that is on (Settings > System)
		menumem::Squeeze squeeze;
		if (pid > 0)
		{
			squeeze.start();
			{
				// bananad: the game to pause before a sleep, and no idle dim or sleep while it runs. Written to a
				// new file and renamed, and closed here: the stream used to stay open (unflushed) until the game
				// ended, so the file was empty the whole session and bananad dimmed and slept mid-game (#242)
				std::ofstream f("/run/banana/game.pid.new");
				f << pid;
				if (unsigned long long st = procStart(pid)) f << " " << st;	// (a reused pid is not this game)
				f << "\n";
				f.close();
				if (!f || rename("/run/banana/game.pid.new", "/run/banana/game.pid") != 0)
					logf("game.pid not written: %s", strerror(errno));
			}
			if (panel || nativePort || nativeEasy)
			{
				gamePanel(pid, status, gameScreen, cmdFd, outFd, gameTitle, sd.name, gameKey, panel, gameBox, swanNative, settingsBridge && outFd>=0, dcBananaVmu && panel, nativeKyuhachi, tubeOwner ? tubeOwner->binding() : nullptr, tubeMenuLog.get());
			}
			else if (ndsPage)
			{
				// the ROM's data and the guide once read (ndsLoad), then the game's memory: the Session polls it over
				// CompLink (BananaDS's export), works out the advice again when the game changed, and keeps the journey
				// log and the notices seen on the card per game + trainer (nds/session)
				// (the Session runs on a thread of its own, nds::SessionThread: the paint loop only takes what changed; CompLink
				// is the Session's alone while the game runs)
				nds::PageData ndsBase;
				std::unique_ptr<nds::SessionThread> ndsSession;
				nds::runWhileGame(ndsOverlay, *ndsPage, pid, status, [&](double)
				{
					if (!ndsPages) return;
					if (ndsLoad.valid() && ndsLoad.wait_for(std::chrono::seconds(0)) == std::future_status::ready)
					{
						ndsBase = ndsLoad.get();
						ndsPages->setData(ndsBase);
						if (ndsBase.rom && ndsBase.guide)
						{
							auto ss = std::make_unique<nds::Session>(ndsBase.rom, ndsBase.guide, o.data + "/cache/nds-companion");
							ss->send = [&](const std::string& l) { return compLink.send(l); };
							ss->receive = [&] { return compLink.receive(); };
							ss->setChallenge(getConfValue(o.data + "/settings.conf", "nds_challenge", "off") == "on");
							ss->setHints(*ndsHints);
							ndsSession = std::make_unique<nds::SessionThread>(std::move(ss));
						}
					}
					if (!ndsSession) return;
					ndsSession->markSeen(ndsPages->takeSeen());
					ndsSession->setSeason(ndsPages->raw().seasonPick());	// (Gen V: the season picked on Here)
					nds::SessionThread::Snapshot sn;
					if (ndsSession->take(sn))
					{
						nds::PageData d = ndsBase;
						d.live = sn.live;
						d.advice = sn.advice;
						d.journey = sn.journey;
						d.seenNotices = sn.seen;
						ndsPages->setData(d);
					}
				});
				ndsSession.reset();	// (stopped before CompLink closes)
				logf("nds companion: %llu pictures sent (%.0f KB)", (unsigned long long)ndsOverlay.framesSent, ndsOverlay.bytesSent / 1024.0);
			}
			else while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
			if (tubeOwner) tubeOwner->finish(); // lower/controller before audio, after game reap
			unlink("/run/banana/game.pid");
			const std::string mem = squeeze.stop();
			if (!mem.empty()) logf("%s", mem.c_str());
			if (sd.id == "mkxp") unlink(("/run/banana/mkxp-quit-"+std::to_string(pid)).c_str());
			if (mkxpTextWrite>=0) { ::close(mkxpTextWrite); mkxpTextWrite=-1; }
			if (nativeEasy) unlink(("/run/banana/mkxp-status-"+std::to_string(pid)).c_str());
		}
		nas::pauseRunner(fetchPaths, false);
		if (ndsPage)
		{
			*ndsStop = true;
			if (ndsLoad.valid()) ndsLoad.wait();	// (a game quit while its data was still being read)
			ndsPage.reset();
			ndsOverlay.close();
			compLink.close();
		}
		const double ended = nowMs();
		if (panel || nativePort || nativeEasy)
		{
			{
				std::lock_guard<std::mutex> l(worker.uiLock);
				int a, b;
				if (settingsView.gameProgress(a, b)) std::ofstream(PROGRESS) << a << " " << b << "\n";	// RetroArch's, as the panel had it
				settingsView.gameKeyboard(nullptr);
				settingsView.gameMouse(nullptr);
				settingsView.gameClose();
				settingsView.companion = nullptr;
				settingsView.gameComp = nullptr;
				settingsView.link = nullptr;
			}
			vkbd.close();
			vmouse.close();	// (the game's keyboard gone from /dev/input as the game is)
			if(cmdFd>=0) ::close(cmdFd);
			unlink(FIFO);
			if (outFd >= 0) { ::close(outFd); unlink(OUT); }
			compLink.close();
			companion.close();
			gameComp.close();
			input.close();
			disp.close();
		}
		const double away1 = awayNow();
		long secs = playSeconds(start, nowMs(), away0, away1);
		logf("game ended after %ld s (status %d), not counting %.0f s away (the lid shut, asleep)", secs, status, away1 > away0 ? away1 - away0 : 0.0);
		// what the launcher said: into the menu's log, as it always was, and the file stays until the next game replaces it
		std::string said;
		if (gameLogFd >= 0) { ::close(gameLogFd); gameLogFd = -1; }
		{
			std::ifstream f(gameLog);
			std::string ln;
			while (std::getline(f, ln) && said.size() < 16384) said += ln + "\n";
		}
		if (!said.empty())
		{
			fprintf(stderr, "banana-ui: what %s's launcher said:\n%s", sd.id.c_str(), said.c_str());
			fflush(stderr);
		}
		// A game that ended at once without playing: say so on screen, with the launcher's own words. The menu came back
		// with nothing at all before (a launcher that could not start, a missing one, an emulator that refused).
		if (pid > 0 && secs < 3 && (WIFSIGNALED(status) || (WIFEXITED(status) && WEXITSTATUS(status) != 0)))
		{
			std::string why = "It ended at once (status " + std::to_string(WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status)) + ").";
			std::string firstLine, diagLine, errLine;
			auto isLauncherInfo = [](const std::string& s) {
				static const char* const prefixes[] = {
					"run-retroarch: core ", "run-retroarch: buttons: ", "run-retroarch: screen border ",
					"run-retroarch: picture size ", "run-retroarch: resuming ", "run-retroarch: state slot ",
					"run-retroarch: the ", "ra-coreopts: "
				};
				for (const char* p : prefixes)
					if (s.rfind(p, 0) == 0) return true;
				return false;
			};
			for (size_t at = 0; at < said.size(); )
			{
				const size_t nl = said.find('\n', at);
				std::string ln = said.substr(at, nl == std::string::npos ? std::string::npos : nl - at);
				at = nl == std::string::npos ? said.size() : nl + 1;
				const size_t b = ln.find_first_not_of(" \t\r");
				if (b == std::string::npos) continue;
				std::string t = ln.substr(b, ln.find_last_not_of(" \t\r") - b + 1);
				if (firstLine.empty()) firstLine = t;
				if (t.rfind("run-retroarch: error: ", 0) == 0 && t.size() > 22)
				{
					errLine = t.substr(22);
					break;
				}
				if (diagLine.empty() && !isLauncherInfo(t)) diagLine = t;
			}
			if (!errLine.empty()) why = errLine;
			else if (!diagLine.empty()) why = diagLine;
			else if (!firstLine.empty()) why = firstLine;
			if (why.size() > 120) why = why.substr(0, 117) + "...";
			logf("the game didn't start: %s", why.c_str());
			recordEvent("game", "didn't start: %s", why.c_str());
			{
				std::lock_guard<std::mutex> l(worker.uiLock);
				events.show("The game didn't start", why, 2, 0xffb340, nowMs());
			}
		}
		recordEvent("game", "ended after %ld s (status %d)", secs, status);
		int openTries = 0;
		for (; !disp.open(o.top, err) && openTries < 100; openTries++) usleep(50000);
		if (disp.isOpen()) disp.blank();	// the game's last frame on either panel gone before the menu draws (issue: GBA's bottom UI lingering)
		else { logf("panels: %s: trying again", err.c_str()); dispRetryAt = nowMs() + 500; }
		const double opened = nowMs();
		// the display controller's interrupt storm (from the game's panel, or the lease given back): counted over the
		// iris instead of a 200 ms wait before it (every game's way back waited for it); the full check only if it storms
		const char* forceStorm = getenv("BANANA_STORM_MIN");	// (tests: the full check as before)
		if (forceStorm) disp.stormCheck();
		long long stormIrqs = Display::vopIrqCount();
		double stormFrom = nowMs();
		// (a game's own modeset may have dropped it; the Screen colours page, still up after a game started through the
		// launch file, draws the values itself: no table under it then)
		if (settingsView.colorsOpen()) disp.setColors(ScreenColors());
		else applyColors("after the game");
		be.invalidate();
		input.open(o.touch, disp.width(), disp.height());
		bottomIdle.setOwned(false, nowMs());	// the game session is over: the menu keeps the bottom screen awake
		std::lock_guard<std::mutex> l(worker.uiLock);
		if (!pspTool) {
			int achA = -1, achB = 0;
			std::ifstream(PROGRESS) >> achA >> achB;
			recordPlay(lib, o.data, game, secs, achA, achB);	// (a start that failed straight away isn't a play)
		}
		ui->dataChanged();
		if (!pspTool) backFromGame(lib, *ui, game);
		if (disp.isOpen()) irisFromGame(disp, be, *ui);
		if (!forceStorm && stormIrqs >= 0 && disp.isOpen())
		{
			long long c = Display::vopIrqCount();
			double ms = nowMs() - stormFrom;
			if (c >= 0 && ms > 50 && (c - stormIrqs) * 1000 / ms > 20000) disp.stormCheck();	// (calm: ~120 a second)
		}
        if (nativeKyuhachi && pid>0 && (!WIFEXITED(status) || WEXITSTATUS(status)!=0))
            settingsView.popup("Kyuhachi X",lang::current().code=="ko" ?
                "실행에 실패했어요. /data/banana/logs/kyuhachi.log를 확인하세요." :
                "Launch failed. See /data/banana/logs/kyuhachi.log.");
		if (nativeScumm && pid > 0 && (!WIFEXITED(status) || WEXITSTATUS(status) != 0))
			settingsView.popup("ScummVM", "Launch failed. See /data/banana/logs/scummvm.log.");
		if (sd.id == "3ds_native") {
            std::ifstream failure("/run/banana/3ds-native.error");
            std::string message;
            if (std::getline(failure, message) && !message.empty())
                settingsView.popup(lang::current().code == "ko" ? "Pocket Native 실행 실패" : "Pocket Native launch failed", message.substr(0, 1000));
            else if (pid > 0 && (!WIFEXITED(status) || WEXITSTATUS(status) != 0))
                settingsView.popup(lang::current().code == "ko" ? "Pocket Native 실행 실패" : "Pocket Native launch failed",
                    lang::current().code == "ko" ? "saves의 게임별 log.txt를 확인하세요." : "Check the game log.txt under saves.");
        }
        if(bananaPeel && pid>0 && (!WIFEXITED(status) || WEXITSTATUS(status)!=0)) {
            std::ifstream failure("/run/banana/peel-3ds.error");
            std::string message;
            std::getline(failure,message);
            settingsView.popup("Peel 3DS",message.empty()?"실행에 실패했어요. peel/banana-integration.log를 확인하세요.":message);
        }
		gameEnded = nowMs();
		// Settings > Network > Home server > Auto sync: the saves to the server now the game has let go of them
		// (banana-sync reads the setting too, and does nothing unpaired or while another sync runs)
		if (!pspTool && (settings["homesync_auto"] == "quit" || settings["homesync_auto"] == "both"))
		{
			const char* tool = getenv("BANANA_SYNC") ? getenv("BANANA_SYNC") : "/usr/bin/banana-sync";
			if (access(tool, X_OK) == 0)
			{
				pid_t p = fork();
				if (p == 0)
				{
					if (fork() == 0)
					{
						setsid();
						int nul = open("/dev/null", O_RDWR);
						if (nul >= 0) { dup2(nul, 0); dup2(nul, 1); dup2(nul, 2); }
						execl(tool, tool, "sync", "--auto", "quit", (char*)nullptr);
						_exit(127);
					}
					_exit(0);
				}
				if (p > 0) waitpid(p, nullptr, 0);
				logf("game end: home server sync started");
			}
		}
		// the menu's clocks only now: the panels opened again and the iris ran at the game's (~1.4 GHz at most on schedutil
		// otherwise, from the game's end)
		if (system("banana-perf ui") != 0) {}
		logf("game end: the menu back in %.0f ms (its iris over; the panels open in %.0f ms, %d retries)", gameEnded - ended,
			opened - ended, openTries);
		dirty = true;
		batteryDue = true;	// a step passed during the game shows now
		// Retry once only for a short failed start, never for a successful
		// natural exit or deliberate quit (the supervisor returns zero).
		// EasyEMU can fail before starting a renderer (network/config/ROM).
		// Never retry these failures with both screens released.
		return nativePort && panel && pid>0 && secs<8 && WIFEXITED(status) && WEXITSTATUS(status)!=0;
	};
	auto runGame=[&](int game) {
		if (lib.systemOf(game).id == "psp" && lib.gameAt(game).path == "banana:psp-xmb") {
			runGameOnce(-1, false, "--xmb");
			return;
		}
		if(runGameOnce(game,false)) {
			logf("Port dual-screen start failed; retrying once with original single-screen display");
			runGameOnce(game,true);
		}
	};

	if (system("banana-perf ui") != 0) {}
	// the launch hook (below) wakes the menu when it is written: an idle menu sleeps in poll() until a press otherwise,
	// and a launch written then started its game only at the next press, in the middle of whatever came next
	// the kernel's uevents for the charger (as bananad listens to them): the bolt on the battery icon as the cable goes in
	// or out, not at the next minute's redraw
	int uevent = socket(AF_NETLINK, SOCK_DGRAM | SOCK_NONBLOCK | SOCK_CLOEXEC, NETLINK_KOBJECT_UEVENT);
	{
		sockaddr_nl a = {};
		a.nl_family = AF_NETLINK;
		a.nl_groups = 1;
		if (uevent >= 0 && bind(uevent, (sockaddr*)&a, sizeof a) < 0) { close(uevent); uevent = -1; }
	}
	bool charging = lib.power().charging;
	int launchWatch = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
	if (launchWatch >= 0 && inotify_add_watch(launchWatch, "/run/banana", IN_CLOSE_WRITE | IN_MOVED_TO) < 0)
	{
		logf("launch file: can't watch /run/banana: %s", strerror(errno));
		close(launchWatch);
		launchWatch = -1;
	}
	// the mount table: poll() gives POLLPRI when a file system comes or goes (the second SD card in or out), so Files'
	// list of cards follows it while it is open (no read needed: the poll itself takes the event)
	int mountsFd = open("/proc/self/mounts", O_RDONLY | O_CLOEXEC);
	resumeAfterPoweroff(lib, o.data, "/run/banana/resume-once", &resumeLater, nowMs());	// (its game starts at the loop's first turn)
	std::string launchLater;	// a launch file's game not in the library yet (the rescan after a copy), tried again until launchLaterUntil
	double launchLaterUntil = 0;
	bool wasTyping = false;
	// Confirm a boot only after the first menu page flip has actually finished.
	bool menuFrameQueued = false, bootMenuConfirmed = false;
	while (!quit)
	{
		recordView(*ui, lib);	// (the recorder: the menu's screen when it changed)
		// the keyboard up or gone: bananad's recorder reads /run/banana/keyboard (no touch positions while typing)
		if (settingsView.typing() != wasTyping)
		{
			wasTyping = !wasTyping;
			if (wasTyping) { if (FILE* f = fopen("/run/banana/keyboard", "w")) fclose(f); }
			else unlink("/run/banana/keyboard");
		}
		if (settingsView.takeSetupFinished() && disp.isOpen())
		{
			// the first boot's setup is over: the Welcome, and the iris onto the menu; presses made meanwhile dropped
			logf("first-time setup done: the welcome");
			{
				std::lock_guard<std::mutex> l(worker.uiLock);
				welcomeToMenu(disp, be, *ui, settingsView, sound);
			}
			int in[32], ni = input.fds(in, 32);
			for (int i = 0; i < ni; i++) input.read(in[i], [](const InputEvent&) {});
			rep.key = Key::NONE;
			dirty = true;
			drawn = false;
		}
		double now = nowMs();
		if (!disp.isOpen() && now >= dispRetryAt)
		{
			if (disp.open(o.top, err)) { disp.blank(); applyColors("the display came back"); be.invalidate(); dirty = true; drawn = false; dispRetryAt = 0; }
			else dispRetryAt = now + 500;
		}
		{
			std::lock_guard<std::mutex> l(worker.uiLock);
			ui->update(now);
		}
		{
			std::lock_guard<std::mutex> l(worker.uiLock);
			if (rearrange(lib, *ui)) dirty = true;
            if(lib.mdDualChanged()) { ui->dataChanged(); dirty=true; }
		}
		if (input.rescanDue()) input.open(o.touch, disp.width(), disp.height());	// a pad came or went
		{
			// the display controller's interrupt storm, looked at every 10 s without waiting: over 20000 a second on
			// average since the last look, the full check (it measures again and switches the panels off and on)
			static double stormAt = 0;
			static long long stormIrqs = -1;
			if (now >= stormAt)
			{
				long long c = Display::vopIrqCount();
				if (stormIrqs >= 0 && c >= 0 && stormAt > 0 && (c - stormIrqs) / 10 > 20000) disp.stormCheck();
				stormIrqs = Display::vopIrqCount();
				stormAt = now + 10000;
			}
		}
		if (settingsView.isOpen())
		{
			std::lock_guard<std::mutex> l(worker.uiLock);
			if (settingsView.update(now)) dirty = true;	// a Wi-Fi scan came back, a network joined
			if (settingsView.takeLibraryChanged()) roms.due = now;	// box art fetched: the library again, at home
		}
		else
		{
			// box art fetched by itself for new games (artForNewGames): the library again when it's done
			std::lock_guard<std::mutex> l(worker.uiLock);
			settingsView.followArt(now);
			if (settingsView.takeLibraryChanged())
			{
				roms.due = now;
				logf("box art: done, the library again");
			}
		}
		// for testing over SSH: a game's path written to /run/banana/launch starts it, as A on it in the library would
		if (access("/run/banana/launch", F_OK) == 0)
		{
			std::string want;
			{
				std::ifstream f("/run/banana/launch");
				std::getline(f, want);
			}
			unlink("/run/banana/launch");
			if (!launchPath(lib, want))
			{
				// a game just copied into a games folder isn't in the library until its rescan: kept and tried again
				// for 20 s (scripted stress runs copy the ROM in right before writing the launch file)
				if (access(want.c_str(), F_OK) == 0) { launchLater = want; launchLaterUntil = now + 20000.0; logf("launch file: %s not in the library yet: waiting for its rescan", want.c_str()); }
				else logf("launch file: no game at %s", want.c_str());
			}
		}
		else if (!launchLater.empty())
		{
			if (launchPath(lib, launchLater)) { logf("launch file: %s started after the rescan", launchLater.c_str()); launchLater.clear(); }
			else if (now > launchLaterUntil) { logf("launch file: no game at %s (20 s)", launchLater.c_str()); launchLater.clear(); }
		}
		if (pspInstall.valid() && pspInstall.wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
			const int result = pspInstall.get();
			const char *title = "PSP firmware installation failed";
			const char *detail = "See /data/banana/logs/easyemu/psp-firmware.log.";
			switch (result) {
			case 0: title = "PSP firmware installed"; detail = "PSP 6.61 is ready. Choose Boot into XMB in the PSP game list."; break;
			case 20: detail = "Put the official 6.61 EBOOT.PBP in bios/psp and try again."; break;
			case 21: detail = "This file is not a PSP 6.61 updater. Check EBOOT.PBP."; break;
			case 23: detail = "Close the running emulator and try again."; break;
			case 24: title = "PSP firmware kept"; detail = "The installed firmware is newer. It was not replaced."; break;
			case 25: title = "PSP firmware already installed"; detail = "PSP 6.61 is ready. Choose Boot into XMB in the PSP game list."; break;
			case 26: detail = "EasyPSP 2.0.1 is not installed."; break;
			}
			logf("PSP firmware installation result: %d", result);
			std::lock_guard<std::mutex> l(worker.uiLock);
			if (result == 0 || result == 24 || result == 25) {
				lib.scan();
				ui->dataChanged();
			}
			settingsView.pspFirmwareNotice(title, detail, result == 0 || result == 25 ? 2 : 0);
			dirty = true;
		}
		if (pendingPspTool != Settings::NONE) {
			const bool xmb = pendingPspTool == Settings::PSP_XMB;
			pendingPspTool = Settings::NONE;
			if (pspInstall.valid()) {
				std::lock_guard<std::mutex> l(worker.uiLock);
				settingsView.pspFirmwareNotice("Installing PSP firmware", "Please wait for installation to finish.");
			} else if (access("/usr/share/banana/easypsp-2.0/psp/PPSSPPSDL", X_OK) != 0) {
				std::lock_guard<std::mutex> l(worker.uiLock);
				settingsView.pspFirmwareNotice("EasyPSP 2.0.1", "EasyPSP 2.0.1 is not installed.");
			} else if (xmb) {
				const std::string vsh = o.data + "/easyemu/userdata/psp-2.0-trial/config/ppsspp/PSP/NAND/flash0/vsh/module/vshmain.prx";
				if (access(vsh.c_str(), R_OK) == 0) {
					runGameOnce(-1, false, "--xmb");
				} else {
					std::lock_guard<std::mutex> l(worker.uiLock);
					settingsView.pspFirmwareNotice("PSP firmware not installed", "Put the official 6.61 EBOOT.PBP in bios/psp and choose Install PSP firmware.");
				}
			} else {
				std::lock_guard<std::mutex> l(worker.uiLock);
				settingsView.pspFirmwareNotice("Installing PSP firmware", "Please wait for installation to finish.");
				pspInstall = std::async(std::launch::async, [wake = worker.wakeFd] {
					const int status = std::system("/usr/libexec/banana/run-easyemu psp --firmware");
					uint64_t one = 1;
					if (write(wake, &one, sizeof(one)) < 0) {}
					return status >= 0 && WIFEXITED(status) ? WEXITSTATUS(status) : 22;
				});
			}
			dirty = true;
			continue;
		}
		int g = lib.pendingLaunch();
		if (g >= 0)
		{
			lib.clearLaunch();
			std::string page = internalPage(lib.systemOf(g));
			if (!page.empty())
			{
				// an internal page's entry launched (a touch, the Carts and layout themes): its page, the shelf behind it
				// on the tile
				std::lock_guard<std::mutex> l(worker.uiLock);
				ui->setHome(lib.currentShelf());
				settingsView.setVariant(settings["theme"]);
				if (!parental::on(o.data) && openPage(settingsView, page)) { rep.key = Key::NONE; dirty = true; }
				else logf("launch: no page %s", page.c_str());
				continue;
			}
			runGame(g);
			continue;
		}
		if (rep.due(now))
		{
			rnds::UI::Button b;
			std::lock_guard<std::mutex> l(worker.uiLock);
			if (settingsView.isOpen()) applySettings(settingsView.press(rep.key));
			else if (uiButton(rep.key, b) && ui->press(b)) { dirty = true; sound.play("scroll"); }
		}
		if (!settingsView.gamepadCalibrationOptionsOpen()) calibrationRep.key = Key::NONE;
		if (calibrationRep.due(now)) {
			std::lock_guard<std::mutex> l(worker.uiLock);
			applySettings(settingsView.press(calibrationRep.key));
		}
		// the clock on the top screen
		time_t wall = time(nullptr);
		int minute = (int)(wall / 60);
		if (minute != lastMinute) { lastMinute = minute; dirty = true; batteryDue = true; }
		const bool sdRescan = sd2Watch.deadline() > 0 && now >= sd2Watch.deadline();
		const bool fileRescan = roms.due > 0 && now >= roms.due;
		if ((sdRescan || fileRescan) && !settingsView.isOpen())
		{
			std::lock_guard<std::mutex> l(worker.uiLock);
			const bool home = ui->view() == rnds::UI::HOME;
			// A removed card can leave the list's selected game invalid. Return to the
			// same system tile if it survives; never reshuffle a list for file copies.
			if ((home && (sdRescan || fileRescan)) || (sdRescan && ui->view() == rnds::UI::LIBRARY))
			{
				if (sdRescan)
				{
					sd2Watch.scanned();
					roms.changed.insert("/run/banana/sd2");
				}
				roms.due = 0;
				roms.logged = false;
				const int selected = home ? ui->systemIndex() : lib.currentShelf();
				std::string id = selected >= 0 && selected < lib.systemCount() ? lib.shelf(selected).def.id : "";
				lib.scan();
				int at = 0;
				for (int i = 0; i < lib.systemCount(); i++) if (lib.shelf(i).def.id == id) at = i;
				ui->dataChanged();
				ui->setHome(at);
				roms.watch(lib.watchDirs());
				settingsView.setSystems(shelfSystems(lib), gameSystems(lib));	// (Scrape artworks > Systems: new ones with games)
				logf("the games on the card changed: %d systems", lib.systemCount());
				// a system's "changed" command (systems.conf), for a change in its folder
				roms.run(lib.changedRuns(roms.changed), "a system's folder changed");
				roms.changed.clear();
				dirty = true;
			}
		}
		// Power off after sleeping's game on the second card: looked for every half second (the card can be mounted
		// before this menu watches for it), and once its file is there, the games read again and it is started
		if (resumeLater.until > 0 && now >= resumeLater.until)
		{
			logf("resume after power-off: %s didn't come in 30 s", resumeLater.rom.c_str());
			resumeLater.until = 0;
		}
		else if (resumeLater.until > 0 && now >= resumeLater.next && !settingsView.isOpen())
		{
			resumeLater.next = now + 500;
			struct stat st;
			std::lock_guard<std::mutex> l(worker.uiLock);
			if (stat(resumeLater.rom.c_str(), &st) == 0 && ui->view() == rnds::UI::HOME)
			{
				int at = ui->systemIndex();
				lib.scan();
				ui->dataChanged();
				ui->setHome(std::min(at, std::max(0, lib.systemCount() - 1)));
				roms.watch(lib.watchDirs());
				dirty = true;
				if (resumeLaunch(lib, resumeLater.rom, resumeLater.emu, "/run/banana/resume-once")) resumeLater.until = 0;
			}
		}
		if (batteryDue)
		{
			batteryDue = false;
			if (low.check(lib.power(), shutdownPercent(o.data), now))
			{
				dirty = true;
				if (low.showing(now)) { recordEvent("notice", "%s", low.title.c_str()); sound.play("notify"); }
			}
		}
		if (bsNotice.check(now)) { logf("notice: %s", bsNotice.title.c_str()); dirty = true; sound.play("notify"); }
		if (events.check(now)) { logf("notice: %s", events.title.c_str()); recordEvent("notice", "%s", events.title.c_str()); dirty = true; sound.play("notify"); }
		if (fetchDone)
		{
			fetchDone = false;
			std::lock_guard<std::mutex> l(worker.uiLock);
			if (fetchNotice.check(o.data, now))
			{
				logf("notice: %s", fetchNotice.title.c_str());
				settingsView.offerSd2Roms();
				if (fetchNotice.added) settingsView.artForNewGames();
				dirty = true; sound.play("notify");
			}
		}

		if (menuFrameQueued && !bootMenuConfirmed && disp.isOpen() && !disp.flipPending())
		{
			if (FILE* f = fopen("/run/banana/boot-ok", "w")) { fclose(f); bootMenuConfirmed = true; }
		}
		bool want;
		{
			std::lock_guard<std::mutex> l(worker.uiLock);
			want = dirty || (settingsView.isOpen() ? settingsView.animating() : (ui->animating() || ui->nextWake() == 0));
		}
		// the next frame is drawn while the last one's flips are still pending (present copies it out, so the canvas is
		// free again at once), and handed over when both panels have flipped: drawing (~10 ms on the RG DS) and the wait
		// for the two panels' unaligned vblanks overlap instead of adding up to two refreshes a frame
		if (want && disp.isOpen() && !drawn && nowMs() >= quietUntil)
		{
			double t0 = nowMs();
			{
				std::lock_guard<std::mutex> l(worker.uiLock);
				if (settingsView.isOpen()) settingsView.render();
				else ui->render();
			}
			fstat.draw(t0, nowMs() - t0);
			drawn = true;
			dirty = false;
		}
		if (drawn && disp.isOpen() && !disp.flipPending())
		{
			const uint32_t* scr[2] = { be.pixels(0), be.pixels(1) };
			Damage dmg[2] = { be.takeDamage(0), be.takeDamage(1) };
			double t0 = nowMs();
			bool flipped = disp.present(scr, dmg);
			menuFrameQueued = menuFrameQueued || disp.frameSubmitted();
			fstat.present(t0, nowMs() - t0, flipped);
			drawn = false;
			// a frame that changed nothing on the panels flips nothing, so no flip event paces the next one: it waits a
			// refresh instead (an animation that draws the same pixels, a picture still loading, ran this loop at
			// 400-900 frames a second on one core)
			if (!flipped) quietUntil = t0 + 1000.0 / 60;
			else boost.frame(t0);	// moving: the clock stays up (frames that change nothing don't keep it)
			continue;	// see whether the next frame is due before sleeping
		}

		int timeout;
		{
			std::lock_guard<std::mutex> l(worker.uiLock);
			timeout = want || drawn ? -1 : (settingsView.isOpen() ? settingsView.nextWake(now) : ui->nextWake());	// a frame is wanted: the flip event wakes us
		}
		if (want && !drawn && !disp.flipPending())	// ...unless no flip is pending: then the end of the quiet refresh
			timeout = std::max(1, (int)(quietUntil - nowMs() + 0.999));
		boost.idle(nowMs());
		if (!want && !drawn)
		{
			int b = boost.wake(nowMs());
			if (b >= 0 && (timeout < 0 || b < timeout)) timeout = b;
		}
		if(lib.mdDualBusy() && (timeout<0 || timeout>125)) timeout=125;
        int toMinute = (int)((60 - wall % 60) * 1000);
		if (timeout < 0 || timeout > toMinute) timeout = want || drawn ? timeout : toMinute;
		for (int r : {rep.wait(now), calibrationRep.wait(now)})
			if (r >= 0 && (timeout < 0 || r < timeout)) timeout = r;
		double rescanAt = 0;
		{
			std::lock_guard<std::mutex> l(worker.uiLock);
			if (!settingsView.isOpen())
			{
				const auto view = ui->view();
				if (view == rnds::UI::HOME) rescanAt = roms.due;
				const double mediaAt = sd2Watch.deadline();
				if ((view == rnds::UI::HOME || view == rnds::UI::LIBRARY) &&
					mediaAt > 0 && (rescanAt == 0 || mediaAt < rescanAt)) rescanAt = mediaAt;
			}
		}
		if (rescanAt > 0)
		{
			int left = std::max(0, (int)(rescanAt - now)) + 1;
			if (timeout < 0 || left < timeout) timeout = left;
		}
		if (resumeLater.until > 0 && (timeout < 0 || timeout > 500)) timeout = 500;
		if (low.showing(now))
		{
			int left = (int)(low.until - now) + 1;
			if (timeout < 0 || left < timeout) timeout = left;
		}
		if (bsNotice.showing(now))
		{
			int left = (int)(bsNotice.until - now) + 1;
			if (timeout < 0 || left < timeout) timeout = left;
		}
		if (fetchNotice.showing(now))
		{
			int left = (int)(fetchNotice.until - now) + 1;
			if (timeout < 0 || left < timeout) timeout = left;
		}
		if (events.showing(now))
		{
			int left = (int)(events.until - now) + 1;
			if (timeout < 0 || left < timeout) timeout = left;
		}
		{
			int left = (int)(bsNotice.lookedAt + 5000 - now) + 1;	// (a look at least every 5 s: the menu idle isn't woken more)
			if (left > 0 && (timeout < 0 || left < timeout)) timeout = left;
		}
		if (osdUntil > now)
		{
			int left = (int)(osdUntil - now) + 1;
			if (timeout < 0 || left < timeout) timeout = left;
		}

		pollfd fds[40];
		int in[32], ni = input.fds(in, 32), nf = 0;
		fds[nf++] = { sigPipe[0], POLLIN, 0 };
		fds[nf++] = { worker.wakeFd, POLLIN, 0 };
		if (roms.fd >= 0) fds[nf++] = { roms.fd, POLLIN, 0 };
		if (sd2Watch.fd >= 0) fds[nf++] = { sd2Watch.fd, POLLIN, 0 };
		if (launchWatch >= 0) fds[nf++] = { launchWatch, POLLIN, 0 };
		if (uevent >= 0) fds[nf++] = { uevent, POLLIN, 0 };
		if (disp.isOpen()) fds[nf++] = { disp.pollFd(), POLLIN, 0 };
		for (int i = 0; i < ni; i++) fds[nf++] = { in[i], POLLIN, 0 };
		if (mountsFd >= 0) fds[nf++] = { mountsFd, POLLPRI, 0 };
		int n = poll(fds, nf, timeout);
		if (n == 0 && !want) dirty = true;	// the engine's next step is due
		if (n <= 0) continue;
		for (int i = 0; i < nf; i++)
		{
			auto& p = fds[i];
			if (p.fd == mountsFd)
			{
				if (!(p.revents & (POLLPRI | POLLERR))) continue;
				std::lock_guard<std::mutex> l(worker.uiLock);
				if (settingsView.isOpen() && settingsView.cardsChanged()) dirty = true;
				continue;
			}
			if (!(p.revents & POLLIN)) continue;
			if (p.fd == sigPipe[0])
			{
				char c;
				while (read(sigPipe[0], &c, 1) == 1)
				{
					if (c == SIGTERM || c == SIGINT) quit = true;
					if (c == SIGTERM) shuttingDown = true;
					// after a wake: the kernel has the panels showing our buffers again; a redraw brings the clock and
					// the battery up to date (no modeset: that would run the panels' power-on sequence once more)
					if (c == SIGUSR1) { bottomIdle.activity(nowMs()); std::lock_guard<std::mutex> l(worker.uiLock); be.invalidate(); ui->dataChanged(); dirty = true; batteryDue = true; }
					if (c == SIGUSR2)
					{
						// "volume 85" / "brightness 40", written just now (an old one is from a key pressed in a game)
						struct stat st;
						std::ifstream f("/run/banana/osd");
						std::string what; int pct = -1;
						if (stat("/run/banana/osd", &st) == 0 && time(nullptr) - st.st_mtime <= 2 && (f >> what >> pct) && pct >= 0)
						{
							osdLabel = what == "brightness" ? "Brightness" : "Volume";
							osdPercent = pct;
							osdUntil = nowMs() + 1500;
							if (what == "brightness") bottomIdle.adopt(pct, nowMs());	// bananad already wrote it
							dirty = true;
						}
					}
				}
			}
			else if (p.fd == sd2Watch.fd)
			{
				std::lock_guard<std::mutex> l(worker.uiLock);
				if (sd2Watch.read(nowMs())) dirty = true;
			}
			else if (p.fd == roms.fd)
			{
				roms.read(nowMs());
				dirty = true;	// (the pop-up saying so)
			}
			else if (p.fd == launchWatch)
			{
				// (the loop's next pass looks for the launch file); banana-fetch's runner's word that a job finished: said over
				// the top panel, whatever the menu shows (its progress is in a folder of its own, not watched)
				alignas(inotify_event) char buf[1024];
				for (ssize_t n; (n = read(launchWatch, buf, sizeof buf)) > 0;)
					for (char* q = buf; q < buf + n;)
					{
						auto* e = (inotify_event*)q;
						if (e->len && strcmp(e->name, "fetch.finished") == 0) fetchDone = true;
						q += sizeof(inotify_event) + e->len;
					}
			}
			else if (p.fd == uevent)
			{
				char buf[4096];
				ssize_t got;
				bool power = false;
				while ((got = recv(uevent, buf, sizeof buf - 1, 0)) > 0)
				{
					buf[got] = 0;
					for (char* s = buf; s < buf + got; s += strlen(s) + 1) if (!strcmp(s, "SUBSYSTEM=power_supply")) power = true;
				}
				if (power)
				{
					lib.powerChanged();
					bool c = lib.power().charging;
					if (c != charging) { charging = c; dirty = true; batteryDue = true; logf("charger %s", c ? "in" : "out"); }
				}
			}
			else if (p.fd == worker.wakeFd)
			{
				uint64_t v;
				if (read(worker.wakeFd, &v, 8) < 0) {}
				dirty = true;
			}
			else if (disp.isOpen() && p.fd == disp.pollFd())
			{
				disp.handleEvents();
				if (!disp.flipPending()) fstat.flipped(nowMs());
			}
			else
				input.read(p.fd, handle);
		}
	}
	{
		std::ofstream f(o.data + "/last-system");
		f << lib.homePlace(ui->systemIndex()) << "\n";
	}
	recordEvent("menu", "quit");
	bottomIdle.setOwned(false, nowMs());	// the backlight and the marker back as they were
	{
		std::lock_guard<std::mutex> l(worker.uiLock);
		settingsView.closeServers();	// (banana-fetch's session first: its answers wake the loop through the worker's eventfd)
	}
	worker.finish();
	// not straight after a game: a shutdown from it (the power button held) gives rcK's 6 s to its saves instead
	if (shuttingDown && disp.isOpen() && settings["splash"] != "off" && nowMs() - gameEnded > 2000)
	{
		logf("shutdown animation");
		playOutro(disp, be, o, variant, sound);
	}
	return 0;
}
