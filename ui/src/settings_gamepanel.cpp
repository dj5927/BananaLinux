// banana-ui: the game panel - the other screen while a RetroArch game plays: the game, its achievements
// (RetroAchievements: RetroArch's log, the server), the tiles (save, load, menu, fast, quit, the keyboard), the save
// states, the on-screen keyboard; with a companion, its pages instead (the GBA Pokémon companion: gba/panel.h; any
// other GBA game with a definition: the game companion, gamecomp.h). Moved out of settings.cpp as it was.
#include "settings.h"
#include "swanstation_menu.h"
#include "rpg_projects.h"
#include "settings_draw.h"
#include "settings_curl.h"
#include <linux/input.h>
#include "recorder.h"
#include "lang.h"
#include "vkbd.h"
#include <sys/socket.h>
#include "pc98_touch.h"
#include "json.h"
#include "gba/host.h"
#include "nds/pages.h"
#include "nds/overlay.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <dirent.h>
#include <fstream>
#include <sstream>
#include <sys/stat.h>
#include <sys/wait.h>
#include <thread>
#include <unistd.h>

using rnds::Color;

namespace banana
{
	// ---- the game panel -----------------------------------------------------------------------------------------
	// RetroArch logs (--verbose, run-retroarch's game panel mode) what its RetroAchievements client does: the hash it
	// made, the game it identified ("Identified game: 264 "EarthBound" (hash)") and each unlock ("Awarding achievement
	// 1234: Title"). The game's list, the account's unlocks and the badges come from the server on a thread, with
	// the account RetroArch keeps in its retroarch.cfg (cheevos_username, cheevos_token).
	namespace
	{
		struct RaAch { uint32_t id = 0; std::string title, desc, badge; unsigned points = 0; };
		// the objects of an array in the server's JSON ("Achievements":[{...},{...}]), as text
		std::vector<std::string> jsonObjects(const std::string& j, const std::string& key)
		{
			std::vector<std::string> out;
			size_t at = j.find("\"" + key + "\"");
			if (at == std::string::npos) return out;
			at = j.find('[', at);
			if (at == std::string::npos) return out;
			int depth = 0;
			bool str = false;
			size_t start = 0;
			for (size_t i = at + 1; i < j.size(); i++)
			{
				char c = j[i];
				if (str) { if (c == '\\') i++; else if (c == '"') str = false; continue; }
				if (c == '"') str = true;
				else if (c == '{') { if (depth++ == 0) start = i; }
				else if (c == '}') { if (--depth == 0) out.push_back(j.substr(start, i - start + 1)); }
				else if (c == ']' && depth == 0) break;
			}
			return out;
		}
		std::string cfgValue(const std::string& path, const std::string& key)
		{
			std::string v = getConfValue(path, key, "");
			return v;
		}
		// a POST to the server's dorequest.php; "" when it can't be reached
		std::string raPost(const std::string& fields)
		{
			Curl cu;
			if (!cu.load()) return "";
			void* h = cu.init();
			if (!h) return "";
			enum { WRITEDATA = 10001, URL = 10002, POSTFIELDS = 10015, USERAGENT = 10018, WRITEFUNCTION = 20011, TIMEOUT = 13, NOSIGNAL = 99 };
			std::string body;
			cu.setopt(h, URL, "https://retroachievements.org/dorequest.php");
			cu.setopt(h, POSTFIELDS, fields.c_str());
			cu.setopt(h, USERAGENT, "BananaOS/0.2 rcheevos");
			cu.setopt(h, NOSIGNAL, 1L);
			cu.setopt(h, TIMEOUT, 20L);
			cu.setopt(h, WRITEFUNCTION, onBody);
			cu.setopt(h, WRITEDATA, &body);
			bool ok = cu.perform(h) == 0;
			cu.cleanup(h);
			return ok ? body : "";
		}
		const char* const IC_SAVE[12] = { "##########..", "#..#####.##.", "#..#####..##", "#..#####...#", "#..........#", "#..........#",
			"#.########.#", "#.#......#.#", "#.#......#.#", "#.#......#.#", "#.########.#", "############" };
		const char* const IC_LOAD[12] = { "............", ".####.......", "#....#......", "#.....######", "#..........#", "#....##....#",
			"#....##....#", "#..######..#", "#...####...#", "#....##....#", "#..........#", "############" };
		const char* const IC_LIST[12] = { "............", "##.#########", "##.#########", "............", "............", "##.#########",
			"##.#########", "............", "............", "##.#########", "##.#########", "............" };
		const char* const IC_FFWD[12] = { "............", "#.....#.....", "##....##....", "###...###...", "####..####..", "#####.#####.",
			"#####.#####.", "####..####..", "###...###...", "##....##....", "#.....#.....", "............" };
		const char* const IC_EXIT[12] = { "######......", "#....#......", "#....#...#..", "#....#...##.", "#....#######", "#....#######",
			"#....#...##.", "#....#...#..", "#....#......", "#....#......", "######......", "............" };
		const char* const IC_KEY[12] = { "............", "...######...", "..#......#..", ".##########.", ".#........#.",
			".#.#....#.#.", ".#........#.", ".##########.", "............", "............", "............", "............" };
		struct GTile { const char* label; const char* keys; const char* const* icon; };
		// Shared action order and silhouettes from the DSCore Banana menu.
		constexpr int SA_GRID_ACTIONS[]={0,2,3,1,4,5};
		const GTile GTILES[6] = { { "Save", "F + R", IC_SAVE }, { "Load", "F + L", IC_LOAD }, { "Menu", "F + X", IC_LIST },
			{ "Fast", "F + R2", IC_FFWD }, { "Quit", "F + START", IC_EXIT }, { "Keys", "Tap", IC_KEY } };

		// ---- the panel's keyboard (gameKeysFrame, gameTouch): a computer's keys with a finger -------------------
		// 640x480 design coordinates (X() scales them): 10 columns, 4 rows, then a bar of pages and the keys a game
		// uses; the whole panel, while the game runs on the other screen
		const float VK_X = 12, VK_Y = 64, VK_CW = 61.6f, VK_CH = 56, VK_RGAP = 6, VK_BAR_Y = 328, VK_BAR_H = 44;
		struct VKey { const char* label; int code; bool shift; };	// code -1: the shift toggle; no label: an empty cell
		const VKey VK_ABC[40] = {
			{ "1", KEY_1 }, { "2", KEY_2 }, { "3", KEY_3 }, { "4", KEY_4 }, { "5", KEY_5 },
			{ "6", KEY_6 }, { "7", KEY_7 }, { "8", KEY_8 }, { "9", KEY_9 }, { "0", KEY_0 },
			{ "Q", KEY_Q }, { "W", KEY_W }, { "E", KEY_E }, { "R", KEY_R }, { "T", KEY_T },
			{ "Y", KEY_Y }, { "U", KEY_U }, { "I", KEY_I }, { "O", KEY_O }, { "P", KEY_P },
			{ "A", KEY_A }, { "S", KEY_S }, { "D", KEY_D }, { "F", KEY_F }, { "G", KEY_G },
			{ "H", KEY_H }, { "J", KEY_J }, { "K", KEY_K }, { "L", KEY_L }, { ";", KEY_SEMICOLON },
			{ "Z", KEY_Z }, { "X", KEY_X }, { "C", KEY_C }, { "V", KEY_V }, { "B", KEY_B },
			{ "N", KEY_N }, { "M", KEY_M }, { ",", KEY_COMMA }, { ".", KEY_DOT }, { "/", KEY_SLASH },
		};
		const VKey VK_SYM[40] = {
			{ "!", KEY_1, true }, { "\"", KEY_APOSTROPHE, true }, { "#", KEY_3, true }, { "$", KEY_4, true }, { "%", KEY_5, true },
			{ "&", KEY_7, true }, { "'", KEY_APOSTROPHE }, { "(", KEY_9, true }, { ")", KEY_0, true }, { "*", KEY_8, true },
			{ "+", KEY_EQUAL, true }, { ",", KEY_COMMA }, { "-", KEY_MINUS }, { ".", KEY_DOT }, { "/", KEY_SLASH },
			{ ":", KEY_SEMICOLON, true }, { ";", KEY_SEMICOLON }, { "<", KEY_COMMA, true }, { "=", KEY_EQUAL }, { ">", KEY_DOT, true },
			{ "?", KEY_SLASH, true }, { "@", KEY_2, true }, { "[", KEY_LEFTBRACE }, { "\\", KEY_BACKSLASH }, { "]", KEY_RIGHTBRACE },
			{ "^", KEY_6, true }, { "_", KEY_MINUS, true }, { "`", KEY_GRAVE }, { "{", KEY_LEFTBRACE, true }, { "}", KEY_RIGHTBRACE, true },
			{ "|", KEY_BACKSLASH, true }, { "~", KEY_GRAVE, true },
			{ nullptr }, { nullptr }, { nullptr }, { nullptr }, { nullptr }, { nullptr }, { nullptr }, { nullptr },
		};
		const VKey VK_KEYS[40] = {
			{ "F1", KEY_F1 }, { "F2", KEY_F2 }, { "F3", KEY_F3 }, { "F4", KEY_F4 }, { "F5", KEY_F5 },
			{ "F6", KEY_F6 }, { "F7", KEY_F7 }, { "F8", KEY_F8 }, { "F9", KEY_F9 }, { "F10", KEY_F10 },
			{ "F11", KEY_F11 }, { "F12", KEY_F12 }, { "RUN", KEY_ESC }, { "CLR", KEY_HOME }, { "RET", KEY_ENTER },
			{ "SPACE", KEY_SPACE }, { "DEL", KEY_BACKSPACE }, { "ESC", KEY_ESC }, { "TAB", KEY_TAB }, { "CAPS", KEY_CAPSLOCK },
			{ "LEFT", KEY_LEFT }, { "RIGHT", KEY_RIGHT }, { "UP", KEY_UP }, { "DOWN", KEY_DOWN }, { "HOME", KEY_HOME },
			{ "END", KEY_END }, { "INS", KEY_INSERT }, { "CTRL", KEY_LEFTCTRL }, { "SHIFT", -1 }, { nullptr },
			{ nullptr }, { nullptr }, { nullptr }, { nullptr }, { nullptr }, { nullptr }, { nullptr }, { nullptr }, { nullptr }, { nullptr },
		};
		const VKey* const VK_PAGES[3] = { VK_ABC, VK_SYM, VK_KEYS };
		constexpr char32_t MKXP_KO[] = U"1234567890ㅂㅈㄷㄱㅅㅛㅕㅑㅐㅔㅁㄴㅇㄹㅎㅗㅓㅏㅣ;ㅋㅌㅊㅍㅠㅜㅡ,./";
		constexpr char32_t MKXP_KO_SHIFT[] = U"1234567890ㅃㅉㄸㄲㅆㅛㅕㅑㅒㅖㅁㄴㅇㄹㅎㅗㅓㅏㅣ;ㅋㅌㅊㅍㅠㅜㅡ,./";
		static_assert(sizeof(MKXP_KO)/sizeof(char32_t)==41 && sizeof(MKXP_KO_SHIFT)/sizeof(char32_t)==41);
		enum MkxpAction { MkxpBackspace=40, MkxpEnter, MkxpSpace, MkxpShift, MkxpEnglish, MkxpKorean, MkxpSymbols, MkxpClose };
		struct MkxpKey {
			int id;
			float x,y,w,h;
			bool hit(float px,float py) const { return px>=x && px<x+w && py>=y && py<y+h; }
		};
		constexpr MkxpKey mkxpKey(int id) {
			if (id<40) {
				constexpr float start[]={12,36,24,88};
				return {id,start[id/10]+52*(id%10),66.0f+79*(id/10),47,68};
			}
			switch(id) {
				case MkxpBackspace: return {id,532,66,96,68};
				case MkxpEnter: return {id,546,224,82,68};
				case MkxpSpace: return {id,252,382,376,68};
				case MkxpShift: return {id,12,303,71,68};
				case MkxpEnglish: return {id,12,382,75,68};
				case MkxpKorean: return {id,92,382,75,68};
				case MkxpSymbols: return {id,172,382,75,68};
				default: return {id,548,8,80,41};
			}
		}
		constexpr bool mkxpKeyGeometryValid() {
			for (int i=0;i<=MkxpClose;i++) {
				auto a=mkxpKey(i);
				if (a.x<0 || a.y<0 || a.x+a.w>640 || a.y+a.h>480) return false;
				for (int j=0;j<i;j++) {
					auto b=mkxpKey(j);
					if (a.x<b.x+b.w && b.x<a.x+a.w && a.y<b.y+b.h && b.y<a.y+a.h) return false;
				}
			}
			return true;
		}
		static_assert(mkxpKeyGeometryValid(), "MKXP touch keys must fit without overlap");
		const char* const VK_PAGE_NAMES[3] = { "abc", "sym", "keys" };
	}

	struct Settings::RaWatch
	{
		std::mutex mu;
		// 0 waiting for RetroArch's client, 1 looking the game up, 2 ready, 3 no achievements for this game, 4 no
		// account, 5 no connection
		int state = 0;
		std::string game, hash;
		uint32_t gameId = 0;
		std::vector<RaAch> all;
		std::map<uint32_t, long long> unlocked;		// id -> when (unix time)
		std::map<uint32_t, long long> hardAt;		// the hardcore ones among them -> when (the list's Hardcore)
		int sessionHard = -1;		// the emulator's session is hardcore (1) or not (0); -1 not known (RetroArch's log)
		std::string rom, cacheDir;	// the game's file and the Achievements page's cache (achievements.h): what the panel
									// learns is kept for the library's list (the id, the unlock times the server's
									// read-only list hasn't)
		std::map<std::string, bool> badgeReady;		// badge name -> its file is in badgeDir
		std::string badgeDir;	// the badges' files: the menu's cache (/data/banana/cache/ra-badges), the page's too
		int gen = 0;
		int awards = 0;		// achievements unlocked while the game runs (each one wakes a dimmed bottom panel)
		std::string user, token;
		std::string rp;		// the game's rich presence ("Lv 23, Viridian Forest"), from the emulator's RA block
		struct Near { uint32_t id; unsigned percent; std::string measured, title; };
		std::vector<Near> nearest;	// the locked achievements closest to done (measured progress)
		uint32_t evSeen = 0;		// the block's events read so far
		bool fromBlock = false;		// the emulator's block is the source (not RetroArch's log)
		time_t cfgSeen = 0;	// retroarch.cfg's mtime when the token was last looked for in it
		long long pos = 0;
		std::string part;
		double since = 0;
		// the badge's file, fetched on a thread when it isn't cached yet
		void wantBadge(const std::shared_ptr<RaWatch>& self, const std::string& name)
		{
			if (name.empty() || badgeReady.count(name)) return;
			std::string path = badgeDir + "/" + name + ".png";
			if (access(path.c_str(), R_OK) == 0) { badgeReady[name] = true; return; }
			badgeReady[name] = false;
			std::thread([self, name, dir = badgeDir]
			{
				bool ok = ach::fetchBadge(name, dir);	// (the Achievements page's way: the tests' stand-in too)
				std::lock_guard<std::mutex> l(self->mu);
				if (ok) { self->badgeReady[name] = true; self->gen++; }
			}).detach();
		}
		static void fetch(std::shared_ptr<RaWatch> w)
		{
			std::string user, token, hash;
			uint32_t id;
			{
				std::lock_guard<std::mutex> l(w->mu);
				user = w->user; token = w->token; hash = w->hash; id = w->gameId;
			}
			Curl cu;
			std::string g = std::to_string(id);
			std::string patch = raPost("r=patch&u=" + user + "&t=" + token + "&g=" + g);
			fprintf(stderr, "game panel: game %s: the server sent %zu bytes (%s)\n", g.c_str(), patch.size(),
				patch.empty() ? "no reply" : jsonField(patch, "Success") == "true" ? "ok" : jsonField(patch, "Error").c_str());
			if (patch.empty() || jsonField(patch, "Success") != "true")
			{
				std::lock_guard<std::mutex> l(w->mu);
				w->state = patch.empty() ? 5 : 3;
				w->gen++;
				return;
			}
			std::vector<RaAch> all;
			for (auto& o : jsonObjects(patch, "Achievements"))
			{
				if (jsonField(o, "Flags") != "3") continue;	// core achievements only (5: unofficial)
				RaAch a;
				a.id = (uint32_t)strtoul(jsonField(o, "ID").c_str(), nullptr, 10);
				if (a.id == 101000001) continue;	// the server's "Warning: Unknown Emulator", not one of the game's
				a.title = jsonField(o, "Title");
				a.desc = jsonField(o, "Description");
				a.badge = jsonField(o, "BadgeName");
				a.points = (unsigned)atoi(jsonField(o, "Points").c_str());
				all.push_back(a);
			}
			// (softcore: the panel only reads; RetroArch keeps its own session, and a hardcore one from a client the
			// server doesn't know gets its warning)
			std::string sess = raPost("r=startsession&u=" + user + "&t=" + token + "&g=" + g + "&h=0" + (hash.empty() ? "" : "&m=" + hash));
			std::map<uint32_t, long long> un, hard;
			for (const char* k : { "Unlocks", "HardcoreUnlocks" })
				for (auto& o : jsonObjects(sess, k))
				{
					const uint32_t aid = (uint32_t)strtoul(jsonField(o, "ID").c_str(), nullptr, 10);
					const long long when = atoll(jsonField(o, "When").c_str());
					un[aid] = when;
					if (!strcmp(k, "HardcoreUnlocks")) hard[aid] = when;
				}
			{
				std::lock_guard<std::mutex> l(w->mu);
				w->all = all;
				for (auto& u : un) if (!w->unlocked.count(u.first)) w->unlocked[u.first] = u.second;
				for (auto& u : hard) if (!w->hardAt.count(u.first)) w->hardAt[u.first] = u.second;
				w->state = all.empty() ? 3 : 2;
				w->gen++;
			}
			save(w);
		}
		// what the panel knows, as the Achievements page's cache: the game's list with the unlock times, and the ROM's id
		// (on the fetch's thread, or one of its own at the game's end; the times the cache had for the rest kept)
		ach::List asList()
		{
			ach::List l;
			l.gameId = gameId;
			l.title = game;
			l.fetched = (long long)time(nullptr);
			for (auto& a : all)
			{
				ach::Item it;
				it.id = a.id; it.title = a.title; it.desc = a.desc; it.badge = a.badge; it.points = a.points;
				auto h = hardAt.find(a.id);
				auto u = unlocked.find(a.id);
				if (h != hardAt.end()) it.hard = h->second > ach::UNKNOWN ? h->second : ach::UNKNOWN;
				if (u != unlocked.end()) it.soft = u->second > ach::UNKNOWN ? u->second : ach::UNKNOWN;
				l.items.push_back(it);
			}
			return l;
		}
		static void save(const std::shared_ptr<RaWatch>& w)
		{
			ach::List l;
			std::string dir, rom, hash;
			{
				std::lock_guard<std::mutex> g(w->mu);
				if (w->state != 2 || !w->gameId || w->all.empty() || w->cacheDir.empty()) return;
				l = w->asList();
				dir = w->cacheDir; rom = w->rom; hash = w->hash;
			}
			ach::List old;
			if (ach::readList(dir, l.gameId, old)) { ach::keepTimes(l, old); if (l.title.empty()) l.title = old.title; }
			ach::writeList(dir, l);
			if (!rom.empty()) ach::writeId(dir, ach::romKey(rom), hash, l.gameId);
		}
		// the emulator's RetroAchievements block (bcomp.h, COMPANION-SPEC section 4): its client (rcheevos) identified the
		// game and unlocks; the list and the badges still come from the server, as for RetroArch's log
		void block(const std::shared_ptr<RaWatch>& self, const bcomp_ra& ra)
		{
			std::lock_guard<std::mutex> l(mu);
			fromBlock = true;
			int st = ra.state == BCOMP_RA_LOGIN || ra.state == BCOMP_RA_LOADING ? 0 : ra.state == BCOMP_RA_NO_SET || ra.state == BCOMP_RA_UNKNOWN_GAME ? 3 :
				ra.state == BCOMP_RA_LOGIN_FAILED ? 4 : -1;
			if (st >= 0 && st != state && gameId == 0) { state = st; gen++; }
			sessionHard = ra.hardcore ? 1 : 0;
			if (ra.game_id && ra.game_id != gameId && (ra.state == BCOMP_RA_ACTIVE || ra.state == BCOMP_RA_OFFLINE))
			{
				gameId = ra.game_id;
				state = 1; gen++;
				fprintf(stderr, "game panel: the emulator identified game %u\n", gameId);
				std::thread(fetch, self).detach();
			}
			std::string r(ra.rp, strnlen(ra.rp, sizeof ra.rp));
			if (r != rp) { rp = r; gen++; }
			std::vector<Near> nn;
			for (auto& n : ra.near_)
				if (n.id) nn.push_back({ n.id, n.percent, std::string(n.measured, strnlen(n.measured, sizeof n.measured)), std::string(n.title, strnlen(n.title, sizeof n.title)) });
			bool same = nn.size() == nearest.size();
			for (size_t i = 0; same && i < nn.size(); i++) same = nn[i].id == nearest[i].id && nn[i].measured == nearest[i].measured;
			if (!same) { nearest = nn; gen++; }
			uint32_t from = ra.ev_head > BCOMP_RA_EVENTS && evSeen < ra.ev_head - BCOMP_RA_EVENTS ? ra.ev_head - BCOMP_RA_EVENTS : evSeen;
			for (uint32_t i = from; i < ra.ev_head; i++)
			{
				const bcomp_ra_event& e = ra.ev[i % BCOMP_RA_EVENTS];
				if (e.type == BCOMP_EV_UNLOCK)
				{
					unlocked[e.id] = (long long)time(nullptr);
					if (sessionHard == 1) hardAt[e.id] = unlocked[e.id];
					gen++; awards++;
				}
			}
			evSeen = ra.ev_head;
		}
		// RetroArch's log since the last look
		void poll(const std::shared_ptr<RaWatch>& self, double nowMs)
		{
			FILE* f = fopen("/run/banana/retroarch.log", "r");
			if (!f) return;
			// a new log (shorter than what was read): from its start
			if (fseek(f, 0, SEEK_END) == 0 && ftell(f) < (long)pos) { pos = 0; part.clear(); }
			if (fseek(f, (long)pos, SEEK_SET) != 0) { fclose(f); return; }
			char buf[8192];
			size_t n;
			while ((n = fread(buf, 1, sizeof buf, f)) > 0) { part.append(buf, n); pos += (long long)n; }
			fclose(f);
			size_t nl;
			while ((nl = part.find('\n')) != std::string::npos)
			{
				std::string ln = part.substr(0, nl);
				part.erase(0, nl + 1);
				if (ln.find("[RCHEEVOS]") == std::string::npos) continue;
				std::lock_guard<std::mutex> l(mu);
				size_t at;
				if ((at = ln.find("Generated hash ")) != std::string::npos) hash = ln.substr(at + 15, 32);
				else if ((at = ln.find("Identified game: ")) != std::string::npos)
				{
					gameId = (uint32_t)strtoul(ln.c_str() + at + 17, nullptr, 10);
					size_t q0 = ln.find('"', at), q1 = ln.rfind('"');
					if (q0 != std::string::npos && q1 > q0) game = ln.substr(q0 + 1, q1 - q0 - 1);
					if (!gameId) { state = 3; gen++; continue; }
					fprintf(stderr, "game panel: RetroArch identified game %u (%s)\n", gameId, game.c_str());
					state = 1; gen++;
					std::thread(fetch, self).detach();
				}
				else if (ln.find("Unknown game") != std::string::npos || ln.find("not recognized") != std::string::npos) { state = 3; gen++; }
				else if (ln.find("Login failed") != std::string::npos && state < 2) { state = ln.find("No response") != std::string::npos ? 5 : 4; gen++; }
				else if ((at = ln.find("Awarding achievement ")) != std::string::npos)
				{
					uint32_t id = (uint32_t)strtoul(ln.c_str() + at + 21, nullptr, 10);
					if (id == 101000001) continue;	// (the server's warning)
					unlocked[id] = (long long)time(nullptr);
					gen++; awards++;
				}
			}
			std::lock_guard<std::mutex> l(mu);
			if (state == 0 && since > 0 && nowMs - since > 30000) { state = 5; gen++; fprintf(stderr, "game panel: no game from RetroArch's log in 30 s\n"); }	// RetroArch's client never got the game
		}
	};

	void Settings::gameOpen(const std::string& title, const std::string& system, int screen, bool touch)
	{
		gQuitConfirm=gQuitF=false; gQuitDown=-1; gQuitHeld.clear();
		gTitle = title; gSystem = system; gScreen = screen; gTouch = touch;
        gEasyVmu.clear(); gEasyVmuFrame.fill(0); gEasyVmuPoll=0;
        gSaYab=false;
		// Settings > Other systems > Second screen > Game panel theme > Dark (#75): the panel in the dark palette under a
		// light theme, for this game; gameClose puts the theme back before the menu is drawn again
		if (light && getConfValue(data + "/settings.conf", "retroarch_panel_theme", "theme") == "dark") { setVariant("dark"); gPanelDark = true; }
		gFlash = gDown = -1; gSeen = -1; awardsSeen = 0; wake = false;
		gLibretroFast = false;
		gCombinedOpen = gCombinedSymbols = false; gCombinedDown = -1;
		gPc98Pointer={}; gPc98KeyFinger=-1;
		gMouseOpen = gMouseDrag = gMouseMoved = gKeysFromMouse = false; gMouseButton = -1; gMouseTapUntil = 0;
		gKeysOpen = false; gKeyPage = 0; gKeyShift = 0; gKeyTyped.clear(); gMkxpHangul.commit();
		gStandaloneMenuTap.reset();
		gSwanMenu=gSwanOptions=gSwanF=false;
		gSwanRow=0; gSwanDown=-1; gSwanConfirm=0;
		gSwanHeld.clear(); gSwanMenuButtons.clear(); gSwanValues.clear();
		if(gSwanNative) {
			for(const auto& b:std::vector<std::pair<const char*,int>>{{"l2",BTN_TL2},{"r2",BTN_TR2},{"l3",BTN_THUMBL},{"r3",BTN_THUMBR}})
				if(getConfValue(data+"/settings.conf",std::string("ra_btn_")+b.first+"."+gSysId,"game")=="menu") gSwanMenuButtons.insert(b.second);
		}
		if (rpg::isSystem(gSysId) || gSysId=="ports" || gSysId=="psp" || gSysId=="dreamcast" || (gSysId=="duckstation" || gSysId=="saturn")) {
			raw.reset(); gRpgPage = gRpgConfirm = 0; gRpgDirty = false;
			gRpgMenu = gRpgPaused = gRpgTopMenu = false; gRpgRow = 0;
			gRpgFHeld = false; gRpgHeld.clear();
			gRpgPhase=gSysId=="mkxp"?"preflight":(gSysId=="psp" || gSysId=="dreamcast" || (gSysId=="duckstation" || gSysId=="saturn"))?"starting":"running"; gRpgRuntime.clear();
			gPortBlind=false; gPortStart=-1; gPortSeconds=0; gPortBattery=-1; gPortBatteryTick=-1; gPortCover.reset();
			if(gSysId!="ports") loadRpgChoices(gSysId,gProjectKey,gRomPath);
			if(saQuickPanel()) saQuickOpen();
			return;
		}
		gcView = gcLast = gcomp::P_STATUS; gcScreen = 0; gcScreens = 1; gcList = gcRow = -1; gcBattle = false; gcHits.clear();
		if (gameComp) gameComp->want(gcView);
		// the buttons that switch between the menu and the companion: a job of Companion (Settings > Other systems >
		// Buttons > Game Boy Advance, the one system with the row; run-retroarch takes L2/R2/L3/R3 with it off the game,
		// Back is no RetroPad button). Back's by default (the template's)
		gCompKeys.clear();
		if (system == "Game Boy Advance")
		{
			static const struct { const char* b; int code; } BTNS[] = { { "back", BTN_Z }, { "l2", BTN_TL2 }, { "r2", BTN_TR2 }, { "l3", BTN_THUMBL }, { "r3", BTN_THUMBR } };
			std::map<std::string, std::string> conf;
			{
				std::ifstream f(data + "/settings.conf");
				std::string ln;
				while (std::getline(f, ln))
				{
					const size_t eq = ln.find('=');
					if (ln.compare(0, 7, "ra_btn_") || eq == std::string::npos) continue;
					auto trim = [](std::string t) { while (!t.empty() && isspace((unsigned char)t.back())) t.pop_back(); size_t a = 0; while (a < t.size() && isspace((unsigned char)t[a])) a++; return t.substr(a); };
					conf[trim(ln.substr(0, eq))] = trim(ln.substr(eq + 1));	// (the last line counts, as getConfValue)
				}
			}
			for (auto& b : BTNS)
			{
				auto it = conf.find(std::string("ra_btn_") + b.b + ".gba");
				const std::string v = it != conf.end() ? it->second : strcmp(b.b, "back") ? "" : "companion";
				if (v == "companion") gCompKeys.push_back(b.code);
			}
		}
		gIconTex = nullptr;
		gIconBadge = -1;
		gAchOpen = false; gAchPage = 0; gAchBtnW = 0; gAchCache = ach::List();
		raw = std::make_shared<RaWatch>();
		raw->since = now;
		raw->rom = gRomPath;
		raw->cacheDir = achCacheDir();
		raw->badgeDir = achBadgeDir();
		std::string cfg = "/data/retroarch/retroarch.cfg";
		raw->user = cfgValue(cfg, "cheevos_username");
		raw->token = cfgValue(cfg, "cheevos_token");
		// since 0.4.2 ra-secrets moves RetroArch's token out of retroarch.cfg (file sharing shows it) into
		// accounts.conf, for the same account: read from there, or every request got "Invalid user/token combination"
		// and the panel showed no achievements
		if (raw->token.empty() && !raw->user.empty() && account("ra_user") == raw->user) raw->token = account("ra_retroarch_token");
		if (cfgValue(cfg, "cheevos_enable") != "true" || raw->user.empty()) raw->state = 4;
	}

	void Settings::gameRom(const std::string& rom, const std::string& stateDir)
	{
		// RetroArch's (and BananaFront's) state names: the content's file name without its extension
		std::string b = rom.substr(rom.find_last_of('/') + 1);
		size_t dot = b.find_last_of('.');
		if (dot != std::string::npos && dot > 0) b.erase(dot);
		gStateRoot = stateDir;
		gStateName = b;
		gRomPath = rom;
		gStateBase = stateDir + "/" + b;
	}

	void Settings::gameStatesScan()
	{
		gStatesScan = now;
		// the folder: BananaFront names it in /run/banana/game-id (state_dir); RetroArch keeps a folder a core
		// (/data/states/mGBA, gpSP...): the one holding this game's newest state; else the folder itself
		if (!gStateName.empty())
		{
			std::string dir;
			std::ifstream gid("/run/banana/game-id");
			std::string ln, sdir, base;
			while (std::getline(gid, ln))
			{
				if (ln.compare(0, 10, "state_dir=") == 0) sdir = ln.substr(10);
				else if (ln.compare(0, 9, "rom_base=") == 0) base = ln.substr(9);
			}
			if (!sdir.empty() && base == gStateName) dir = sdir;
			if (dir.empty())
			{
				long long best = -1;
				std::vector<std::string> dirs = { gStateRoot };
				if (DIR* d = opendir(gStateRoot.c_str()))
				{
					while (dirent* e = readdir(d))
						if (e->d_name[0] != '.') dirs.push_back(gStateRoot + "/" + e->d_name);
					closedir(d);
				}
				for (auto& c : dirs)
					for (int i = 0; i < 10; i++)
					{
						struct stat st;
						std::string f = c + "/" + gStateName + ".state" + (i ? std::to_string(i) : "");
						if (stat(f.c_str(), &st) == 0 && S_ISREG(st.st_mode) && (long long)st.st_mtime > best) { best = st.st_mtime; dir = c; }
					}
			}
			if (dir.empty()) dir = gStateRoot;
			if (gStateBase != dir + "/" + gStateName)
			{
				gStateBase = dir + "/" + gStateName;
				for (auto& f : gStateFiles) f = StateFile();
			}
		}
		for (int i = 0; i < 10; i++)
		{
			std::string f = gStateBase + ".state" + (i ? std::to_string(i) : "");
			struct stat st;
			long long m = stat(f.c_str(), &st) == 0 ? (long long)st.st_mtime : 0;
			if (m == gStateFiles[i].mtime) continue;
			gStateFiles[i].mtime = m;
			gStateFiles[i].tex.reset();
			if (!m) continue;
			rnds::Bitmap b = rnds::decodeFile(f + ".png");
			if (!b.empty()) gStateFiles[i].tex = be->upload(b, true);
		}
	}

	// the States view in the achievements box: ten slots, a picture and the time each was saved
	void Settings::gameStatesFrame(const SPal& p)
	{
		if (gStateBase.empty()) return;
		if (now - gStatesScan > 2000) gameStatesScan();
		box("slot", false, 18, 80, 604, 206);
		text("Save states", true, 15, 40, 96, p.muted, true, 1.2f);
		std::string hint = gSlotSel >= 0 ? "Tap it again to load" : "Tap a slot twice to load it";
		float hw = text(hint, false, 14, 0, 0, p.muted, false, 0, true);
		text(hint, false, 14, 600 - hw, 97, gSlotSel >= 0 ? p.accent : p.muted);
		for (int i = 0; i < 10; i++)
		{
			float x = 30 + (i % 5) * 117, y = 120 + (i / 5) * 82;
			bool sel = i == gSlotSel;
			box(sel ? "pick" : "bubble", sel, x, y, 109, 76);
			const StateFile& f = gStateFiles[i];
			Color fg = sel ? p.onPick : p.ink;
			std::string n = i ? std::to_string(i) : "0";
			if (!f.mtime)
			{
				text(n, true, 15, x + 8, y + 6, p.muted);
				text("Empty", false, 14, x + 30, y + 30, p.muted);
				continue;
			}
			if (f.tex) be->draw(f.tex, X(x + 31), X(y + 5), X(72), X(48), Color(1, 1, 1, 1));
			text(n, true, 15, x + 8, y + 6, fg);
			char w[24];
			time_t tt = (time_t)f.mtime, nt = time(nullptr);
			struct tm a, b;
			localtime_r(&tt, &a); localtime_r(&nt, &b);
			strftime(w, sizeof w, a.tm_yday == b.tm_yday && a.tm_year == b.tm_year ? "%H:%M" : "%d %b", &a);
			float ww = text(w, false, 13, 0, 0, fg, false, 0, true);
			text(w, false, 13, x + 55 - ww / 2, y + 56, sel ? p.onPickAccent : p.muted);
		}
	}

	// ---- the panel's achievements list: the game's whole list, a page of four rows at a time (each with two lines of its
	// description: there is no other panel for it here), the pager, Back. From the watch once the server answered (the
	// unlocks of this run with it), else the card's cache (the last list the menu or this panel saw), "as of"
	void Settings::gameAchOpen()
	{
		gAchOpen = true;
		gAchPage = 0;
		gAchCache = ach::List();
		uint32_t id = 0;
		if (raw) { std::lock_guard<std::mutex> l(raw->mu); id = raw->gameId; }
		std::string h;
		if (!id) ach::readId(achCacheDir(), ach::romKey(gRomPath), h, id);
		if (id) ach::readList(achCacheDir(), id, gAchCache);	// (a few KB, once, as the list opens)
		fprintf(stderr, "game panel: achievements list (game %u, %zu cached)\n", id, gAchCache.items.size());
	}

	ach::List Settings::gameAchList(int& state, bool& cached)
	{
		cached = false;
		state = ach::Loader::LOADING;
		if (raw)
		{
			std::lock_guard<std::mutex> l(raw->mu);
			if (raw->state == 2 && !raw->all.empty())
			{
				state = ach::Loader::READY;
				ach::List list = raw->asList();
				if (!gAchCache.items.empty()) ach::keepTimes(list, gAchCache);
				return list;
			}
			state = raw->state == 3 ? ach::Loader::NO_GAME : raw->state == 4 ? ach::Loader::NO_ACCOUNT : raw->state == 5 ? ach::Loader::NO_CONNECTION : ach::Loader::LOADING;
		}
		if (!gAchCache.items.empty()) { state = ach::Loader::READY; cached = true; return gAchCache; }
		if (state == ach::Loader::NO_GAME && !gSysId.empty() && !ach::consoleFor(gSysId)) state = ach::Loader::NO_SYSTEM;
		return ach::List();
	}

	void Settings::gameAchFrame(const SPal& p)
	{
		int st;
		bool cached;
		const ach::List l = gameAchList(st, cached);
		const int n = (int)l.items.size();
		AsNamed named(*this);	// (the lines below translated as they were made, or the server's)
		box("bubble", false, 18, 14, 604, 54);
		const float hw = text(lang::tr("Achievements"), true, 22, 38, 28, p.ink);
		if (st == ach::Loader::READY && n)
		{
			const std::string c = fit(achCounts(l), true, 15, 560 - hw - 20);
			const float cw = text(c, true, 15, 0, 0, p.accent, false, 0, true);
			text(c, true, 15, 602 - cw, 33, p.accent);
			const int pages = std::max(1, (n + GACH_ROWS - 1) / GACH_ROWS);
			gAchPage = std::min(pages - 1, std::max(0, gAchPage));
			for (int i = 0; i < GACH_ROWS; i++)
			{
				const int at = gAchPage * GACH_ROWS + i;
				if (at >= n) break;
				const ach::Item& it = l.items[at];
				const std::string name = it.unlocked() ? it.badge : it.badge + "_lock";
				rnds::TexPtr tex;
				if (!name.empty() && access((achBadgeDir() + "/" + name + ".png").c_str(), R_OK) == 0) tex = achBadge(achBadgeDir() + "/" + name + ".png", gBadges);
				else if (raw) { std::lock_guard<std::mutex> g(raw->mu); raw->wantBadge(raw, name); }
				achRow(p, it, GACH_Y + i * GACH_PITCH, GACH_H, 2, false, tex);
			}
			pager(p, gAchPage, pages, cached ? achAsOf(l) : "");
		}
		else
		{
			box("slot", false, 18, 80, 604, 206);
			wrapped(achStateText((ach::Loader::State)st), 18, 40, 102, 560, 5, p.muted);
		}
		box("slot", false, 18, 424, 604, 44);
		const std::string back = lang::tr("Back to the game");
		const float bw = text(back, true, 19, 0, 0, p.ink, false, 0, true);
		text(back, true, 19, 320 - bw / 2, 435, p.ink);
	}

	void Settings::gameClose()
	{
		clearPc98Touch();
		gSwanNative=gSwanMenu=gSwanOptions=false;
		gLibretroFast = false;
		gPortCover.reset();
        gEasyVmu.clear(); gEasyVmuFrame.fill(0);
		// the unlocks of this game's run kept for the library's list (on a thread: the card's write isn't the menu's wait)
		if (raw) { auto w = raw; std::thread([w] { RaWatch::save(w); }).detach(); }
		raw.reset();
		gAchOpen = false; gAchCache = ach::List(); gRomPath.clear(); gSysId.clear(); gProjectKey.clear();
		gStates = false; gSlotSel = gSlotPick = -1;
		for (auto& f : gStateFiles) f = StateFile();
		gStateBase.clear();
		gStateRoot.clear();
		gStateName.clear();
		gBadges.clear();
		gbaRelease();
		if (gPanelDark) { gPanelDark = false; setVariant(getConfValue(data + "/settings.conf", "theme", "dark")); }
	}

	void Settings::portCover(const std::string& path)
	{
		gPortCover.reset();
		if(path.empty()) return;
		struct stat st{};
		if(stat(path.c_str(),&st)!=0 || !S_ISREG(st.st_mode) || st.st_size>16*1024*1024) return;
		rnds::Bitmap b=rnds::decodeFile(path);
		if(!b.empty()) gPortCover=be->upload(b,true);
	}

	void Settings::gbaAttach(gba::Host* host)
	{
		gba::Panel::Look look;
		look.be = be;
		look.screen = gScreen;
		look.w = (int)std::lround(640 * s);
		look.h = (int)std::lround(480 * s);
		look.assets = assets;
		look.light = light;
		gbaPanel.open(host, companion, look);
	}

	void Settings::gbaRelease() { gbaPanel.close(); }

	std::string Settings::gamePanelView() const
	{
		if (swanMenuActive() && gSysId=="scummvm")
			return !gSwanOptions ? "banana-menu" : gSysId=="scummvm" ? "quick" : gSwanTab?"quick:audio":"quick:display";
		if (gKeysOpen && vmouse) return "keyboard";
		if (gCombinedOpen) return gSysId=="pc98" ? "pc98-controls" : gCombinedSymbols ? "combined-symbols" : "combined-controls";
		if (gMouseOpen) return "mouse";
		if (vmouse && !gAchOpen) return "controls";
		if (gAchOpen) return "achievements";
		if (gbaPanel.active() || !gameComp || !gameComp->active()) return gbaPanel.view();
		return gcView == GC_GAME ? "game" : std::string("gc:") + gcomp::pageIdName(gcView);
	}

	// ---- the companion's switch (either companion): the icon on the menu's header in the top-right corner, the pages'
	// Menu in the same place (the DS companion's way: nds/overlay.h); the back button (a job of Companion); F the menu

	bool Settings::compOn() const { return gbaPanel.active() || (gameComp && gameComp->active()); }

	bool Settings::compCorner(float lx, float ly) const { return lx >= 512 && ly < 72; }

	void Settings::compMenu()
	{
		if (gbaPanel.active()) { gbaPanel.showMenu(); return; }
		if (!gameComp || !gameComp->active() || gcView == GC_GAME) return;
		gcLast = gcView;
		const gcomp::Def* d = gameComp->game();
		gcFightAtMenu = d && d->pages[gcomp::P_BATTLE].when.set && gameComp->pageOn(gcomp::P_BATTLE);
		gcView = GC_GAME; gcScreen = 0; gcList = gcRow = -1;
		gameComp->want(-1);
	}

	void Settings::compToggle()
	{
		gDown = gFlash = -1;
		gStates = false;
		if (gbaPanel.active()) { gbaPanel.toggle(now); return; }
		if (!gameComp || !gameComp->active()) return;
		if (gcView != GC_GAME) { compMenu(); return; }
		// (back on the page the menu left - Status for a Battle page whose fight is over -, Battle when a fight started
		// meanwhile)
		gcView = gcLast;
		const gcomp::Def* d = gameComp->game();
		const bool fight = d && d->pages[gcomp::P_BATTLE].when.set && gameComp->pageOn(gcomp::P_BATTLE);
		if (gcView == gcomp::P_BATTLE && d && d->pages[gcomp::P_BATTLE].when.set && !fight) gcView = gcomp::P_STATUS;
		if (fight && !gcFightAtMenu) gcView = gcomp::P_BATTLE;
		gcScreen = 0; gcList = gcRow = -1;
		gameComp->want(gcView);
	}

	bool Settings::gameButton(int code, double nowMs)
	{
		if (!compOn() || gKeysOpen) return false;
		now = nowMs;	// (a press can come long after the last update: the pages' notices and animations from now)
		const bool onComp = gbaPanel.active() ? gbaPanel.pagesShown() : gcView != GC_GAME;
		if (code == BTN_MODE) { if (!onComp) return false; compMenu(); return true; }	// (F: the menu, where its combos are)
		if (std::find(gCompKeys.begin(), gCompKeys.end(), code) == gCompKeys.end()) return false;
		compToggle();
		return true;
	}

	void Settings::compIcon()
	{
		// the DS companion's icon (iconPicture), its badge the GBA pages' new notices; drawn again when the count changes
		const int badge = gbaPanel.active() ? gbaPanel.badge() : 0;
		if (!gIconTex || badge != gIconBadge)
		{
			nds::setAssets(assets);
			rnds::Bitmap b = nds::iconPicture(s, badge, BOVL_CORNER_TR);
			gIconTex = b.empty() ? nullptr : be->upload(b, true);
			gIconBadge = badge;
		}
		if (gIconTex) be->draw(gIconTex, std::round(X(638)) - gIconTex->w, std::round(X(2)), (float)gIconTex->w, (float)gIconTex->h, Color(1, 1, 1, 1));
	}

	void Settings::gameTouchMove(float x, float y)
	{
		if (gCombinedOpen) {
			if (!vmouse || !gMouseDrag || gQuitConfirm) return;
			const int cx = pc98::axis(x / s, pc98::padX, pc98::padWidth, pc98::travelX);
			const int cy = pc98::axis(y / s, pc98::padY, pc98::padHeight, pc98::travelY);
			const int dx = cx - int(gMouseX), dy = cy - int(gMouseY);
			if (!gMouseMoved && std::abs(dx) + std::abs(dy) < 8) return;
			if (dx || dy) { vmouse->move(dx, dy); gMouseX = cx; gMouseY = cy; gMouseMoved = true; }
			return;
		}
		if (!gMouseOpen) { gbaPanel.touchMove((int)x, (int)y, now); return; }
		if (!vmouse || !gMouseDrag || gKeysOpen) return;
		x /= s; y /= s;
		if (!gMouseMoved && std::abs(x - gMouseX) + std::abs(y - gMouseY) < 5) return;
		int dx = int(x - gMouseX), dy = int(y - gMouseY);
		if (dx || dy) {
			vmouse->move(dx, dy);
			gMouseX += dx; gMouseY += dy; gMouseMoved = true;
		}
	}

    bool Settings::easyVmuUpdate(double t)
    {
        if(gEasyVmu.empty() || t<gEasyVmuPoll) return false;
        gEasyVmuPoll=t+50;
        std::array<unsigned char,1537> next{};
        std::ifstream frame(gEasyVmu,std::ios::binary);
        if(!frame.read(reinterpret_cast<char*>(next.data()),next.size()) ||
           frame.peek()!=std::ifstream::traits_type::eof() ||
           std::any_of(next.begin(),next.end(),[](unsigned char c){return c>1;})) return false;
        if(gEasyVmuFrame==next) return false;
        gEasyVmuFrame=next;
        return true;
    }

    void Settings::easyVmuDraw()
    {
        const auto paper=Color::hex(0xb6c194), ink=Color::hex(0x263327);
        const auto palNow=pal(light);
        constexpr float lcdX=(640-144)/2.f;
        const auto label=lang::tr("VMU A1");
        const auto labelWidth=text(label,true,13,0,0,palNow.muted,false,0,true);
        text(label,true,13,320-labelWidth/2,103,palNow.muted);
        be->fill(X(lcdX),X(121),X(144),X(96),paper);
        if(gEasyVmuFrame[0]) {
            for(int y=0;y<32;y++)
                for(int x=0;x<48;) {
                    const int start=x;
                    const bool bit=gEasyVmuFrame[1+y*48+x]!=0;
                    while(x<48 && (gEasyVmuFrame[1+y*48+x]!=0)==bit) ++x;
                    if(bit) be->fill(X(lcdX+start*3),X(121+y*3),X((x-start)*3),X(3),ink);
                }
        } else {
            const std::string msg=lang::tr("VMU standby");
            float w=text(msg,false,14,0,0,ink,false,0,true);
            text(msg,false,14,320-w/2,160,ink);
        }
    }

	bool Settings::gameUpdate(double t)
	{
		now = t;
		if(gSysId=="pc98" && vmouse) {
            if(gQuitConfirm || !gCombinedOpen || runningGameSettingsOpen()) clearPc98Touch();
            else gPc98Pointer.sync(now,[&](int b,bool down){vmouse->button(b,down);});
        }
		if (gMouseTapUntil > 0 && now >= gMouseTapUntil) {
			if (vmouse && gMouseButton != 0) vmouse->button(0, false);
			gMouseTapUntil = 0;
		}
		if(gSysId=="ports" || gSysId=="psp" || gSysId=="dreamcast" || (gSysId=="duckstation" || gSysId=="saturn")) {
			if(gPortStart<0) gPortStart=t;
			int seconds=int((t-gPortStart)/1000);
			const bool vmuChanged=easyVmuUpdate(t);
			if(seconds==gPortSeconds && gPortBatteryTick>=0) return vmuChanged;
			if(gPortBatteryTick<0 || seconds-gPortBatteryTick>=10) {
				gPortBatteryTick=seconds;
				if(DIR* d=opendir("/sys/class/power_supply")) {
					while(dirent* e=readdir(d)) {
						std::string path=std::string("/sys/class/power_supply/")+e->d_name;
						std::string type; std::ifstream(path+"/type")>>type;
						if(type=="Battery") { int b=-1; std::ifstream(path+"/capacity")>>b; gPortBattery=b>=0&&b<=100?b:-1; break; }
					}
					closedir(d);
				}
			}
			bool changed=vmuChanged || seconds!=gPortSeconds; gPortSeconds=seconds;
			return changed;
		}
		if (rpg::isSystem(gSysId)) return false;
		bool changed = false;
		if (raw)
		{
			if (raw->since == 0) raw->since = t;
			bcomp_ra ra;
			if (link && link->attached() && link->ra(ra)) raw->block(raw, ra);
			else if (!raw->fromBlock) raw->poll(raw, t);
			std::lock_guard<std::mutex> l(raw->mu);
			// a token RetroArch wrote while the game started (a first login): looked for when the file changes, not on
			// every pass (the whole retroarch.cfg ten times a second, beside the game, for as long as it had none)
			struct stat st;
			if (raw->token.empty() && raw->state != 4 && stat("/data/retroarch/retroarch.cfg", &st) == 0 && st.st_mtime != raw->cfgSeen)
			{
				raw->cfgSeen = st.st_mtime;
				raw->token = cfgValue("/data/retroarch/retroarch.cfg", "cheevos_token");
			}
			if (raw->gen != gSeen) changed = true;
			if (raw->awards != awardsSeen) { awardsSeen = raw->awards; wake = true; }
		}
		if (gbaPanel.update(t)) changed = true;	// (the GBA companion's pages: the host's newest, a battle's start and end)
		if (companion && companion->takeChanged()) changed = true;	// (the tiles' Battle tab)
		if (gameComp && gameComp->takeChanged())
		{
			changed = true;
			// a fight starting shows the Battle page, its end Status (unless another tab was picked meanwhile); a page
			// with no "when" for Battle is just a page
			const gcomp::Def* d = gameComp->game();
			if (d && d->pages[gcomp::P_BATTLE].when.set)
			{
				bool b = gameComp->pageOn(gcomp::P_BATTLE);
				if (b && !gcBattle && gcView != GC_GAME) { gcView = gcomp::P_BATTLE; gcScreen = 0; gcList = gcRow = -1; }
				if (!b && gcBattle && gcView == gcomp::P_BATTLE) { gcView = gcomp::P_STATUS; gcScreen = 0; gcList = gcRow = -1; }
				gcBattle = b;
				gameComp->want(gcView == GC_GAME ? -1 : gcView, gcList);
			}
		}
		if (gFlash >= 0 && t >= gFlashUntil && gDown < 0) { gFlash = -1; changed = true; }
		return changed;
	}

	bool Settings::gameProgress(int& unlocked, int& total)
	{
		if (!raw) return false;
		std::lock_guard<std::mutex> l(raw->mu);
		if (raw->state != 2 || raw->all.empty()) return false;
		total = (int)raw->all.size();
		unlocked = 0;
		for (auto& a : raw->all) if (raw->unlocked.count(a.id)) unlocked++;
		return true;
	}

	Settings::GameAction Settings::gameTouch(float x, float y, bool down)
	{
		float lx = x / s, ly = y / s;
        if (gRpgMenu && saKeepDashboard()) {
            // The dashboard stays visible, but only its Menu tile can dismiss the top menu.
            const bool menuTile=!gQuitConfirm && !gRpgConfirm && lx>=262 && lx<376 && ly>=300 && ly<420;
            if(down) gSaDown=menuTile?42:-1;
            else { const bool close=menuTile && gSaDown==42; gSaDown=-1; if(close) saMenuToggle(); }
            return G_NONE;
        }
		if(gQuitConfirm) return gameQuitTouch(lx,ly,down);
		if(swanMenuActive()) return swanMenuTouch(lx,ly,down);
		if (gCombinedOpen) return combinedPanelTouch(lx, ly, down);
		if (rpg::isSystem(gSysId) || gSysId=="ports" || gSysId=="psp" || gSysId=="dreamcast" || (gSysId=="duckstation" || gSysId=="saturn")) return rpgPanelTouch(lx,ly,down);
		if (gMouseOpen && !gKeysOpen && vmouse)
		{
			if (down) {
				gMouseDrag = lx >= 16 && lx < 624 && ly >= 66 && ly < 380;
				gMouseMoved = false;
				gMouseX = lx; gMouseY = ly;
				if (!gMouseDrag && ly >= 398 && ly < 458 && ((lx >= 16 && lx < 160) || (lx >= 172 && lx < 316))) {
					gMouseButton = lx < 160 ? 0 : 1;
					vmouse->button(gMouseButton, true);
				}
			} else {
				if (gMouseButton >= 0) vmouse->button(gMouseButton, false);
				else if (gMouseDrag && !gMouseMoved) { vmouse->button(0, true); gMouseTapUntil = now + 60; }
				else if (!gMouseDrag && ly >= 398 && ly < 458) {
					if (lx >= 328 && lx < 472 && vkbd) {
						gKeysOpen = true; gKeysFromMouse = true; gKeyPage = 0; gKeyTyped.clear();
					} else if (lx >= 484 && lx < 628) gMouseOpen = false;
				}
				gMouseDrag = false; gMouseButton = -1;
			}
			return G_NONE;
		}
		int hit = -1;
		// the on-screen keyboard (the Keys tile): a key types on the press, the bar's pages and Done on the release
		if (gKeysOpen)
		{
			if (down)
			{
				if (ly >= VK_BAR_Y && ly < VK_BAR_Y + VK_BAR_H)
				{
					const int i = (int)((lx - 12) / 77);
					if (lx >= 12 && i >= 0 && i < 8 && lx < 12 + i * 77 + 73)
						switch (i)
						{
						case 0: case 1: case 2: gKeyPage = i; break;
						case 3: gKeyShift ^= 1; break;
						case 4: gameKeyTap(KEY_SPACE, false, nullptr); break;
						case 5: gameKeyTap(KEY_ENTER, false, nullptr); break;
						case 6: gameKeyTap(KEY_BACKSPACE, false, nullptr); break;
						case 7: gKeysOpen = false; gMouseOpen = gKeysFromMouse; gKeysFromMouse = false; break;
						}
					return G_NONE;
				}
				if (ly >= VK_Y && ly < VK_Y + 4 * (VK_CH + VK_RGAP))
				{
					const int c = (int)((lx - VK_X) / VK_CW), r = (int)((ly - VK_Y) / (VK_CH + VK_RGAP));
					const float ry = ly - VK_Y - r * (VK_CH + VK_RGAP);
					if (c >= 0 && c < 10 && r >= 0 && r < 4 && ry < VK_CH)
					{
						const VKey& k = VK_PAGES[gKeyPage < 0 || gKeyPage > 2 ? 0 : gKeyPage][r * 10 + c];
						if (k.label) gameKeyTap(k.code, k.shift, k.label);
					}
				}
			}
			return G_NONE;
		}
		if (gbaPanel.pagesShown())
		{
			// the GBA companion's pages: theirs, all of the panel; their Back to game shows the tiles
			gbaPanel.touch(down, (int)x, (int)y, now);
			return G_NONE;
		}
		bool gamePage = !(gameComp && gameComp->active() && gcView != GC_GAME);
		// the corner: the icon on the menu, Menu on the game companion's pages - the switch (on the release)
		if (compOn() && compCorner(lx, ly) && !(gamePage && gStates) && !gAchOpen)
		{
			if (!down) compToggle();
			gDown = gFlash = -1;
			return G_NONE;
		}
		// the achievements list (the List button): its pager and Back; the whole panel while it is up
		if (gAchOpen)
		{
			if (!down)
			{
				if (ly >= 420) gAchOpen = false;
				else if (ly >= PAGER.y - 4 && ly < PAGER.y + PAGER.h + 6)
				{
					int st; bool cached;
					const int n = (int)gameAchList(st, cached).items.size(), pages = std::max(1, (n + GACH_ROWS - 1) / GACH_ROWS);
					gAchPage = std::min(pages - 1, std::max(0, gAchPage + pagerStep(lx, ly, PAGER)));
				}
			}
			gDown = gFlash = -1;
			return G_NONE;
		}
		if (gamePage && !gStates && gAchBtnW > 0 && lx >= gAchBtnX - 6 && lx < gAchBtnX + gAchBtnW + 6 && ly >= 80 && ly < 124)
		{
			if (!down) gameAchOpen();
			gDown = gFlash = -1;
			return G_NONE;
		}
		// the achievements box: a tap opens the save states there; a slot tapped twice loads it, a tap above closes it
		if (gSysId != "scummvm" && gamePage && !gStateBase.empty() && !down && lx >= 18 && lx < 622)
		{
			if (!gStates && ly >= 80 && ly < 286) { gStates = true; gSlotSel = -1; gameStatesScan(); return G_NONE; }
			if (gStates && ly < 80) { gStates = false; return G_NONE; }
			if (gStates && ly >= 120 && ly < 284)
			{
				int c = (int)((lx - 30) / 117), r = (int)((ly - 120) / 82);
				if (c < 0 || c > 4 || r < 0 || r > 1) return G_NONE;
				int i = r * 5 + c;
				if (!gStateFiles[i].mtime) { gSlotSel = -1; return G_NONE; }
				if (i != gSlotSel) { gSlotSel = i; return G_NONE; }
				gSlotPick = i; gSlotSel = -1; gStates = false;
				return G_LOADSLOT;
			}
		}
		int ids[7];
		const int ntiles = gameTileIds(ids);
		const float tstep = ntiles == 7 ? 87 : (ntiles == 6 ? 102 : 122);
		const float tw = ntiles == 7 ? 80 : (ntiles == 6 ? 96 : 114), left = 18;
		for (int n = 0; n < ntiles; ++n)
		{
			const int i = ids[n];
			float tx = left + n * tstep;
			if (lx >= tx && lx < tx + tw && ly >= 300 && ly < 420) hit = i;
		}
		// the game companion's pages: the tab bar, a page's screens (the pager), a list's row opened or closed (the menu
		// has the tiles alone, below)
		if (gameComp && gameComp->active() && gcView != GC_GAME)
		{
			if (ly >= 424)
			{
				if (!down)
					for (int i = 0; i < gcomp::NUM_PAGES; i++)
						if (gcTabW[i] > 0 && lx >= gcTabX[i] && lx < gcTabX[i] + gcTabW[i] && i != gcView) { gcView = i; gcScreen = 0; gcList = gcRow = -1; }
				gameComp->want(gcView, gcList);
				gDown = gFlash = -1;
				return G_NONE;
			}
			{
				if (!down)
				{
					if (gcRow >= 0) { gcList = gcRow = -1; }	// (a row's view: a tap goes back to the list)
					else if (gcScreens > 1 && ly >= 372 && ly < 418)	// (the pager: its buttons, its page count)
						gcScreen = std::min(gcScreens - 1, std::max(0, gcScreen + pagerStep(lx, ly, PAGER)));
					else
						for (auto& h : gcHits)
							if (ly >= h.y0 && ly < h.y1) { gcList = h.list; gcRow = h.row; break; }
					gameComp->want(gcView, gcList);
				}
				return G_NONE;
			}
		}
		if (down) { gDown = gFlash = hit; gFlashUntil = now + 10000; return G_NONE; }
		int was = gDown;
		gDown = -1;
		gFlashUntil = now + 220;
		if (hit < 0 || hit != was) { gFlash = -1; return G_NONE; }
		static const GameAction acts[6] = { G_SAVE, G_LOAD, G_MENU, G_FFWD, G_QUIT, G_NONE };
		if (hit == 5 && combinedTile()) { gCombinedOpen = true; return G_NONE; }
		if (hit == 6) { gMouseOpen = true; return G_NONE; }
		if (hit == 5)	// the panel's keyboard
		{
			if (vkbd) { gKeysOpen = true; gKeysFromMouse = false; gKeyPage = 0; gKeyTyped.clear(); }
			fprintf(stderr, "game panel: keyboard open (%s)\n", vkbd && vkbd->ready() ? "the virtual keyboard is there" : "no virtual keyboard");
			return G_NONE;
		}
		if(gSwanNative && hit==2) { swanMenuToggle(); return G_NONE; }
		if(acts[hit]==G_QUIT) {gameRequestQuit();return G_NONE;}
		return acts[hit];
	}

	void Settings::gameKeyTap(int code, bool shift, const char* label)
	{
		if (code == -1) { gKeyShift ^= 1; return; }	// the shift toggle (sticky: shift then the letters)
		if (getenv("BANANA_LOG_KEYS")) fprintf(stderr, "game panel: key %d%s\n", code, shift ? " (shift)" : "");
		if (vkbd && vkbd->ready()) vkbd->tap(code, shift || (gKeyShift != 0 && gKeyPage == 0));
		// what the key typed, in the line at the panel's top (the game's own screen shows it as it arrives)
		if (code == KEY_BACKSPACE) { if (!gKeyTyped.empty()) gKeyTyped.pop_back(); }
		else if (code == KEY_ENTER) gKeyTyped.clear();
		else if (label && label[0] && !label[1] && label[0] > ' ' && label[0] < 127)
		{
			gKeyTyped += label;
			if (gKeyTyped.size() > 46) gKeyTyped.erase(0, gKeyTyped.size() - 46);
		}
	}

	int Settings::gameTileIds(int* ids) const
	{
		int count = 0;
		for (int i = 0; i < 7; ++i) {
			if (i == 3 && gSysId == "scummvm") continue;
			if (i == 5 && !(vkbd && gTouch)) continue;
			if (i == 6 && (!(vmouse && gTouch) || combinedTile())) continue;
			ids[count++] = i;
		}
		return count;
	}

	namespace {
		constexpr int PanelSymbolToggle = -16;
		constexpr int PanelSymbolButton = pc98::count;

		pc98::Key combinedKey(int i, bool scumm, bool pc98Mode, bool symbols)
		{
			if (i == PanelSymbolButton)
				return {582,177,49,40,PanelSymbolToggle,symbols?"ABC":"SYM"};
			auto k = pc98::keys[i];
			if (scumm && i < 3) { k.x=10+i*207; k.w=204; }
			if (scumm && k.key==pc98::Speed) { k.w=0; return k; }
			if (!pc98Mode && symbols && i >= 4 && i < 44) {
				const VKey& v = VK_SYM[i-4];
				if (v.label) { k.key=v.code; k.label=v.label; }
				else {
					const int j=i-4-31;
					static const char* labels[]={"PGUP","PGDN","CTRL","HOME","END","CAPS","F11","F12","="};
					static const int codes[]={KEY_PAGEUP,KEY_PAGEDOWN,KEY_LEFTCTRL,KEY_HOME,KEY_END,KEY_CAPSLOCK,KEY_F11,KEY_F12,KEY_EQUAL};
					if (j<0 || j>=9) { k.w=0; return k; }
					k.key=codes[j]; k.label=labels[j];
				}
			}
			return k;
		}
		bool combinedKeyShift(int i, bool symbols) {
			return symbols && i>=4 && i<44 && VK_SYM[i-4].label && VK_SYM[i-4].shift;
		}
	}

	void Settings::combinedPanelFrame(const SPal& p)
	{
		const bool ko = lang::current().code == "ko";
		const bool pc98Mode=gSysId=="pc98", scumm=gSysId=="scummvm";
		const int n=pc98::count+(!pc98Mode);
		for (int i = 0; i < n; ++i) {
			const auto k = combinedKey(i,scumm,pc98Mode,gCombinedSymbols);
			if (!k.w) continue;
			const bool on = (k.key == -1 && gKeyShift) || gCombinedDown == i ||
				(k.key == pc98::Left && (gMouseButton == 0 || gPc98Pointer.pressed(0))) || (k.key == pc98::Right && (gMouseButton == 1 || gPc98Pointer.pressed(1))) ||
				(k.key == pc98::Speed && gLibretroFast);
			const char* label = ko && k.ko ? k.ko : k.label;
			box(on ? "pick" : "slot", on, k.x, k.y, k.w, k.h);
			const Color fg = on ? p.onPick : p.ink;
			float pt = k.h > 60 ? 28 : 18;
			float w = text(label, true, pt, 0, 0, fg, false, 0, true);
			while (w > k.w-4 && pt>10) w=text(label,true,--pt,0,0,fg,false,0,true);
			const float h = M ? M->ascent(pt) + M->descent(pt) : pt;
			text(label, true, pt, k.x + (k.w - w) / 2, k.y + (k.h - h) / 2, fg);
		}
		box("slot", false, pc98::padX, pc98::padY, pc98::padWidth+1, pc98::padHeight+1);
		const auto label = ko ? "트랙패드" : "Trackpad";
		const float w = text(label, true, 26, 0, 0, p.muted, false, 0, true);
		text(label, true, 26, pc98::padX + (pc98::padWidth - w) / 2, pc98::padY + pc98::padHeight / 2 - 18, p.muted);
	}

    void Settings::clearPc98Touch()
    {
        gPc98Pointer.clear([&](int b,bool down){if(vmouse) vmouse->button(b,down);});
        gPc98KeyFinger=-1;
    }

    bool Settings::pc98Touch(const InputEvent& ev,GameAction& action)
    {
        action=G_NONE;
        if(gSysId!="pc98") return false;
        if(ev.touchCancelled) {clearPc98Touch(); gCombinedDown=-1; return true;}
        if(!gCombinedOpen || !vmouse || gQuitConfirm) return !ev.touchPrimary;
        const int id=ev.touchId<0?TouchSlots::capacity:ev.touchId;
        const float x=ev.x/s,y=ev.y/s;
        auto button=[&](int b,bool down){vmouse->button(b,down);};
        if(ev.type==InputEvent::TOUCH_DOWN && gPc98Pointer.down(id,x,y,now)) {
            gPc98Pointer.sync(now,button);
            return true;
        }
        if(ev.type==InputEvent::TOUCH_MOVE) {
            gPc98Pointer.motion(id,x,y,[&](int dx,int dy){vmouse->move(dx,dy);});
            return true;
        }
        if(ev.type==InputEvent::TOUCH_UP && gPc98Pointer.up(id,x,y,now)) {
            gPc98Pointer.sync(now,button);
            return true;
        }
        if(!ev.touchPrimary) return true;
        if(ev.type==InputEvent::TOUCH_DOWN) {
            gPc98KeyFinger=id;
            action=combinedPanelTouch(x,y,true);
        } else if(id==gPc98KeyFinger && ev.type==InputEvent::TOUCH_UP) {
            gPc98KeyFinger=-1;
            action=combinedPanelTouch(x,y,false);
            if(!gCombinedOpen) clearPc98Touch();
        }
        return true;
    }

	Settings::GameAction Settings::combinedPanelTouch(float x, float y, bool down)
	{
		const bool pc98Mode=gSysId=="pc98", scumm=gSysId=="scummvm";
		int hit = -1;
		for(int i=0;i<pc98::count+(!pc98Mode);++i) {
			const auto k=combinedKey(i,scumm,pc98Mode,gCombinedSymbols);
			if(x>=k.x && x<k.x+k.w && y>=k.y && y<k.y+k.h) {hit=i; break;}
		}
		if (down) {
			gCombinedDown = hit;
			gMouseDrag = pc98::inPad(x, y);
			gMouseMoved = false;
			if (gMouseDrag) {
				gMouseX = pc98::axis(x, pc98::padX, pc98::padWidth, pc98::travelX);
				gMouseY = pc98::axis(y, pc98::padY, pc98::padHeight, pc98::travelY);
			} else if (hit >= 0) {
				const auto k = combinedKey(hit,scumm,pc98Mode,gCombinedSymbols);
				if (k.key == pc98::Left || k.key == pc98::Right) {
					if (gMouseTapUntil > 0) { vmouse->button(0, false); gMouseTapUntil = 0; }
					gMouseButton = k.key == pc98::Left ? 0 : 1;
					vmouse->button(gMouseButton, true);
				} else if (k.key > 0 || k.key == -1) {
					if (k.key == -1) gKeyShift ^= 1;
					else {
						if (vkbd->ready()) vkbd->tap(k.key, (gKeyShift || combinedKeyShift(hit,gCombinedSymbols)) && k.key != KEY_LEFTSHIFT);
						gKeyShift = 0;
					}
				}
			}
			return G_NONE;
		}
		if (gMouseButton >= 0) { vmouse->button(gMouseButton, false); gMouseButton = -1; }
		if (gMouseDrag && !gMouseMoved && pc98::inPad(x, y)) {
			vmouse->button(0, true); gMouseTapUntil = now + 60;
		}
		gMouseDrag = false;
		const int was = gCombinedDown;
		gCombinedDown = -1;
		if (hit < 0 || hit != was) return G_NONE;
		switch (combinedKey(hit,scumm,pc98Mode,gCombinedSymbols).key) {
			case PanelSymbolToggle: gCombinedSymbols=!gCombinedSymbols; gKeyShift=0; break;
			case pc98::Menu:
				if (scumm && gSwanNative) swanMenuToggle();
				else gCombinedOpen = false;
				break;
			case pc98::Save: return G_SAVE;
			case pc98::Load: return G_LOAD;
			case pc98::Speed: return G_FFWD;
		}
		return G_NONE;
	}

	void Settings::gameMouseFrame(const SPal& p)
	{
		const bool ko = lang::current().code == "ko";
		text(ko ? "터치 마우스" : "Touch mouse", true, 24, 16, 12, p.ink);
		box("slot", false, 16, 66, 608, 314);
		text(ko ? "드래그: 이동 / 톡: 클릭" : "Drag to move / Tap to click", false, 20, 194, 204, p.muted);
		const char* labels[] = { ko ? "왼쪽 클릭" : "Left click", ko ? "오른쪽 클릭" : "Right click",
			ko ? "키보드" : "Keyboard", ko ? "뒤로" : "Back" };
		for (int j = 0; j < 4; ++j) {
			if (j == 2 && !vkbd) continue;
			const int x = 16 + j * 156;
			const bool pressed = gMouseButton == j;
			box(pressed ? "pick" : "slot", pressed, x, 398, 144, 60);
			const auto fg = pressed ? p.onPick : p.ink;
			const float size = 18, mid = 428;
			const auto label = fit(labels[j], true, size, 128);
			const float width = text(label, true, size, 0, 0, fg, false, 0, true);
			const float height = M ? M->ascent(size) + M->descent(size) : size;
			text(label, true, size, x + (144 - width) / 2, mid - height / 2, fg);
		}
	}

	bool Settings::mkxpKeyboardSend(char action, const std::string& text)
	{
		if (!mkxpKeyboardAvailable() || text.size()>12) return false;
		const std::string packet=std::string(1,action)+text;
		return send(gMkxpKeyboardFd,packet.data(),packet.size(),MSG_DONTWAIT|MSG_NOSIGNAL)==(ssize_t)packet.size();
	}

	void Settings::mkxpKeyboardTap(float x,float y)
	{
		auto finish=[&](char op, const std::string& suffix={}) {
			if ((op!='T' || !gKeyTyped.empty() || !suffix.empty()) && !mkxpKeyboardSend(op,gKeyTyped+suffix)) return false;
			gKeyTyped.clear(); gMkxpHangul.commit();
			return true;
		};
		int i=0;
		while (i<=MkxpClose && !mkxpKey(i).hit(x,y)) ++i;
		if (i>MkxpClose) return;
		if (i>=40) {
			if (i>=MkxpEnglish && i<=MkxpSymbols) {
				if (finish('T')) {gKeyPage=i-MkxpEnglish;gKeyShift=0;}
			} else if (i==MkxpShift) gKeyShift^=1;
			else if (i==MkxpSpace) finish('T'," ");
			else if (i==MkxpEnter) finish('R');
			else if (i==MkxpBackspace) {
				if (gMkxpHangul.active()) gMkxpHangul.erase(gKeyTyped);
				else finish('B');
			} else if (finish('T')) gKeysOpen=false;
			return;
		}
		if (gKeyPage==1) {
			auto next=gMkxpHangul;
			auto pending=gKeyTyped;
			if (!next.input(pending,(gKeyShift?MKXP_KO_SHIFT:MKXP_KO)[i],12)) return;
			const auto last=next.active()?HangulComposer::utf8(next.glyph()):std::string();
			const auto committed=pending.substr(0,pending.size()-last.size());
			if (!committed.empty() && !mkxpKeyboardSend('T',committed)) return;
			gMkxpHangul=next;gKeyTyped=last;
		} else {
			const auto& key=(gKeyPage==2?VK_SYM:VK_ABC)[i];
			if (!key.label) return;
			char c=key.label[0];
			if (gKeyPage==0 && !gKeyShift && c>='A' && c<='Z') c+=('a'-'A');
			finish('T',std::string(1,c));
		}
	}

	void Settings::mkxpKeyboardFrame(const SPal& p)
	{
		const bool ko=lang::current().code=="ko";
		text("Keyboard",true,24,16,12,p.ink);
		auto hint=gKeyTyped.empty()? (ko?"게임에서 이름 칸을 연 다음 입력하세요":"Open the name field in the game, then type.") : gKeyTyped;
		text(fit(hint,false,18,360),false,18,166,17,gKeyTyped.empty()?p.muted:p.accent);
		for (int i=0;i<=MkxpClose;i++) {
			auto k=mkxpKey(i);
			const bool on=(i==MkxpShift && gKeyShift) || (i>=MkxpEnglish && i<=MkxpSymbols && i-MkxpEnglish==gKeyPage);
			std::string label;
			if (i<40) {
				const auto& key=(gKeyPage==2?VK_SYM:VK_ABC)[i];
				if (!key.label) continue;
				if (gKeyPage==1) label=HangulComposer::utf8((gKeyShift?MKXP_KO_SHIFT:MKXP_KO)[i]);
				else {
					label=key.label;
					if (gKeyPage==0 && !gKeyShift && label[0]>='A' && label[0]<='Z') label[0]+='a'-'A';
				}
			} else if (i>=MkxpShift) {
				const char* labels[]={"SHIFT","EN","한","!?#",ko?"닫기":"Close"};
				label=labels[i-MkxpShift];
			}
			const bool enter=i==MkxpEnter;
			box(on || enter ? "pick" : "slot",on || enter,k.x,k.y,k.w,k.h);
			const Color fg=on || enter ? p.onPick : p.ink;
			if (i>=MkxpBackspace && i<=MkxpSpace) {
				// Draw these symbols as shapes so they also render with bitmap fonts.
				const float cx=k.x+k.w/2,cy=k.y+k.h/2;
				auto px=[&](float x,float y,float w,float h) {be->fill(X(cx+x),X(cy+y),X(w),X(h),fg);};
				if (i==MkxpSpace) {
					px(-25,6,50,3);px(-25,-5,3,12);px(22,-5,3,12);
				} else {
					const bool bent=i==MkxpEnter;
					const int yy=bent?4:0;
					px(-14,yy-1,28,3);
					for (int j=0;j<8;j++) { px(-16+j,yy-j,3,3);px(-16+j,yy+j,3,3); }
					if (bent) px(11,-11,3,17);
				}
			} else {
				const float size=i>=MkxpShift?18:24;
				const float w=text(label,true,size,0,0,fg,false,0,true);
				const float h=M?M->ascent(size)+M->descent(size):size;
				text(label,true,size,k.x+(k.w-w)/2,k.y+(k.h-h)/2,fg);
			}
		}
	}

	void Settings::gameKeysFrame(const SPal& p)
	{
		if (mkxpKeyboardAvailable()) { mkxpKeyboardFrame(p); return; }
		const VKey* pg = VK_PAGES[gKeyPage < 0 || gKeyPage > 2 ? 0 : gKeyPage];
		text("Keyboard", true, 24, 16, 6, p.ink);
		const std::string typed = gKeyTyped.empty() ? "Tap a key: the game hears it on the other screen" : gKeyTyped;
		text(fit(typed, false, 18, 440), false, 18, 170, 12, gKeyTyped.empty() ? p.muted : p.accent);
		for (int r = 0; r < 4; r++)
			for (int c = 0; c < 10; c++)
			{
				const VKey& k = pg[r * 10 + c];
				if (!k.label) continue;
				const float x = VK_X + c * VK_CW, y = VK_Y + r * (VK_CH + VK_RGAP), w = VK_CW - 4;
				std::string label=k.label;
				const bool shiftOn = k.code == -1 && gKeyShift;
				box(shiftOn ? "pick" : "slot", shiftOn, x, y, w, VK_CH);
				const Color& fg = shiftOn ? p.onPick : p.ink;
				float size = 20;
				float width = text(label, true, size, 0, 0, fg, false, 0, true);
				while (width > w - 10 && size > 11)
					width = text(label, true, --size, 0, 0, fg, false, 0, true);
				const float height = M ? M->ascent(size) + M->descent(size) : size;
				text(label, true, size, x + (w - width) / 2, y + (VK_CH - height) / 2, fg);
			}
		// the bar: the pages, shift, and the keys typed the most
		const char* bar[8] = { VK_PAGE_NAMES[0], VK_PAGE_NAMES[1], VK_PAGE_NAMES[2], "SHIFT", "SPACE", "RET", "DEL", "DONE" };
		for (int i = 0; i < 8; i++)
		{
			const float x = 12 + i * 77, w = 73;
			const bool on = (i < 3 && gKeyPage == i) || (i == 3 && gKeyShift);
			box(on ? "pick" : "slot", on, x, VK_BAR_Y, w, VK_BAR_H);
			const Color& fg = on ? p.onPick : p.ink;
			const float tw = text(bar[i], true, 18, 0, 0, fg, false, 0, true);
			const float height = M ? M->ascent(18) + M->descent(18) : 18;
			text(bar[i], true, 18, x + (w - tw) / 2, VK_BAR_Y + (VK_BAR_H - height) / 2, fg);
		}
		text("The game keeps running on the other screen. Done brings the tiles back.", false, 15, 12, 384, p.muted);
	}

	void Settings::gameRequestQuit()
	{
		clearPc98Touch();
		gQuitConfirm=true; gQuitDown=gDown=gFlash=-1;
	}
	bool Settings::gameConfirmKey(const InputEvent& ev,GameAction& action)
	{
		action=G_NONE;
		const int held=ev.code?ev.code:-(int(ev.key)+1);
		if(ev.type==InputEvent::RELEASE) {
			gQuitHeld.erase(held);
			if(ev.key==Key::MENU) gQuitF=false;
			return false;
		}
		if(ev.type!=InputEvent::PRESS) return false;
		const bool fresh=gQuitHeld.insert(held).second;
		if(ev.key==Key::MENU) gQuitF=true;
		if(!gQuitConfirm) return false;
		if(!fresh) return true;
		if(gQuitF) {
			if(ev.key==Key::START) {gQuitConfirm=false;gRpgMenu=gRpgPaused=false;gRpgConfirm=0;gSwanMenu=false;gSwanConfirm=0;action=G_QUIT;}
			return true;
		}
		if(ev.key==Key::B) gQuitConfirm=false;
		else if(ev.key==Key::A) {gQuitConfirm=false;gRpgMenu=gRpgPaused=false;gRpgConfirm=0;gSwanMenu=false;gSwanConfirm=0;action=G_QUIT;}
		return true;
	}
	Settings::GameAction Settings::gameQuitTouch(float x,float y,bool down)
	{
		int hit=-1;
		if(y>=303 && y<355) {
			if(x>=224 && x<440) hit=0;
			if(x>=452 && x<574) hit=1;
		}
		if(down) {gQuitDown=hit;return G_NONE;}
		int was=gQuitDown;gQuitDown=-1;
		if(hit<0 || hit!=was) return G_NONE;
		gQuitConfirm=false;
		if(hit==1) {gRpgMenu=gRpgPaused=false;gRpgConfirm=0;gSwanMenu=false;gSwanConfirm=0;return G_QUIT;}
		return G_NONE;
	}
	void Settings::gamePanelBegin(int screen)
	{
		gDrawScreen=screen;be->beginScreen(screen);
	}
	void Settings::gamePanelEnd()
	{
        const bool upperQuit=gRpgMenu && saKeepDashboard();
        if(gQuitConfirm && gDrawScreen==(upperQuit?1-gScreen:gScreen)) gameQuitOverlay();
		be->endScreen();
	}
	void Settings::gameQuitOverlay()
	{
		SPal p=pal(light);
		be->fill(0,0,X(640),X(480),Color(0,0,0,.58f));
		box("bubble",false,42,140,556,234);
		text("Leave to menu?",true,25,64,163,p.ink);
		wrapped("Progress since the last save will be lost.",18,64,216,506,2,p.ink);
		box("slot",false,224,303,216,52);
		auto round=[&](float x,float y,float w,float h,Color color) {
			be->fill(X(x+8),X(y),X(w-16),X(h),color);
			for(int i=0;i<8;i++) {
				float inset=8-std::sqrt(64.0f-(7.5f-i)*(7.5f-i));
				be->fill(X(x+inset),X(y+i),X(w-2*inset),X(1),color);
				be->fill(X(x+inset),X(y+h-1-i),X(w-2*inset),X(1),color);
			}
			be->fill(X(x),X(y+8),X(w),X(h-16),color);
		};
		round(452,303,122,52,Color::hex(0xff9aaa));
		round(455,306,116,46,Color::hex(0xba354d));
		box("slot",false,235,314,25,30);
		text("B",true,18,241,319,p.ink);
		text("Keep playing",true,21,270,317,p.ink);
		text("A",true,18,466,319,Color(1,1,1,1));
		text("Quit",true,22,495,317,Color(1,1,1,1));
	}

	void Settings::gameRender()
	{
		frame++;	// (a frame of the cache's, as render()'s: evict() after it)
		gameFrame();
		evict();
	}

	// SwanStation keeps RetroArch's rendering and state handling, while
	// Banana owns its visible menu and performance settings.
	const std::vector<SwanOption>& Settings::swanMenuOptions() const
	{
		static const std::vector<SwanOption> scumm{
			{"aspect","inherit","Aspect ratio correction","Correct the aspect ratio of the original game.",{"inherit","on","off"},{"ScummVM default","On","Off"}},
			{"filtering","inherit","Texture filtering","Smooth the image when it is enlarged.",{"inherit","on","off"},{"ScummVM default","On","Off"}},
			{"subtitles","inherit","Subtitles","Show subtitles in games that support them.",{"inherit","on","off"},{"ScummVM default","On","Off"}},
			{"computer_panel","combined","Bottom screen at startup","Start with the Banana menu or combined keyboard and trackpad.",{"menu","combined"},{"Game panel","Keyboard + trackpad"}},
		};
		if (gSysId=="scummvm") return scumm;
		return swanOptions();
	}

	std::string Settings::swanMenuFile() const
	{
		return data + (gSysId=="scummvm" ? "/emulator-defaults.conf" : "/swanstation.conf");
	}

	std::string Settings::swanMenuOptionKey(const SwanOption& opt) const
	{
		return gSysId=="scummvm" ? gSysId+"."+opt.key : opt.key;
	}

	void Settings::swanMenuRead()
	{
		gSwanValues.clear();
		for(const auto& opt:swanMenuOptions()) {
			auto v=getConfValue(swanMenuFile(),swanMenuOptionKey(opt),opt.def);
			if(opt.key=="computer_panel" && (v=="mouse" || v=="keyboard")) v="combined";
			auto it=std::find(opt.values.begin(),opt.values.end(),v);
			if(it==opt.values.end()) it=std::find(opt.values.begin(),opt.values.end(),opt.def);
			gSwanValues.push_back(it==opt.values.end()?0:int(it-opt.values.begin()));
		}
	}

	void Settings::swanMenuToggle()
	{
		gSwanMenu=!gSwanMenu; gSwanOptions=false; gSwanConfirm=0;
		gSwanRow=0; gSwanDown=gDown=gFlash=-1;
		gSwanValues.clear();
		if(gSwanMenu) swanMenuRead();
	}
	bool Settings::swanKeyEvent(const InputEvent& ev, GameAction& action)
	{
		const bool scumm = gSwanNative && gSysId == "scummvm";
		const bool f = ev.key == Key::MENU;
		if (scumm && ev.type == InputEvent::PRESS) gStandaloneMenuTap.press(f, !gSwanHeld.empty());
		const bool tap = scumm && ev.type == InputEvent::RELEASE && gStandaloneMenuTap.release(f);
		if(gameConfirmKey(ev,action)) return true;
		action=G_NONE;
		if(!gSwanNative) return false;
		if(ev.type==InputEvent::RELEASE) {
			gSwanHeld.erase(ev.code);
			if(f) gSwanF=false;
			if (tap && !gQuitConfirm && !gSwanConfirm) {
				swanMenuToggle();
				return true;
			}
			return false;
		}
		if(ev.type!=InputEvent::PRESS || !gSwanHeld.insert(ev.code).second) return false;
		if(ev.key==Key::MENU) { gSwanF=true; return false; }
		if((gSwanF && ev.key==Key::X) || (!gSwanF && gSwanMenuButtons.count(ev.code))) {
			swanMenuToggle(); return true;
		}
		if(!gSwanMenu || gSwanF) return false;
		action=swanMenuKey(ev.key);
		return true;
	}
	Settings::GameAction Settings::swanMenuKey(Key key)
	{
		if(!gSwanMenu) return G_NONE;
		if(gSwanConfirm) {
			if(key==Key::B) gSwanConfirm=0;
			else if(key==Key::A) {
				const auto action=gSwanConfirm==1?G_RESET:G_QUIT;
				swanMenuToggle(); return action;
			}
			return G_NONE;
		}
		if(key==Key::B) {
			if(gSwanOptions) { gSwanOptions=false; gSwanRow=1; }
			else swanMenuToggle();
			return G_NONE;
		}
		const auto& opts=swanMenuOptions();
		const bool fullSettings=!gRomPath.empty();
		const int count=gSwanOptions?int(opts.size())+fullSettings:6;
		if(count==0) { gSwanOptions=false; gSwanRow=1; return G_NONE; }
		if(!gSwanOptions && gSysId=="scummvm") {
			int ix=int(std::find(std::begin(SA_GRID_ACTIONS),std::end(SA_GRID_ACTIONS),gSwanRow)-std::begin(SA_GRID_ACTIONS));
			const int delta=key==Key::LEFT?-1:key==Key::RIGHT?1:key==Key::UP?-3:key==Key::DOWN?3:0;
			if(delta) { gSwanRow=SA_GRID_ACTIONS[(ix+delta+6)%6]; return G_NONE; }
		}
		if(key==Key::UP || key==Key::DOWN)
			gSwanRow=(gSwanRow+count+(key==Key::UP?-1:1))%count;
		if(key==Key::L || key==Key::R)
			gSwanRow=std::clamp(gSwanRow+(key==Key::L?-5:5),0,count-1);
		if(gSwanOptions && (key==Key::LEFT || key==Key::RIGHT || key==Key::A)) {
            if(gSwanRow==int(opts.size())) {
                if(key==Key::A) openRunningGameSettings(gTitle,gRomPath,gProjectKey,gSysId,gSysId=="psx"?"swanstation":"",true);
                return G_NONE;
            }
			const auto& c=opts[gSwanRow];
			int& v=gSwanValues[gSwanRow];
			v=(v+int(c.values.size())+(key==Key::LEFT?-1:1))%int(c.values.size());
			setConfValue(swanMenuFile(),swanMenuOptionKey(c),c.values[v]);
		} else if(!gSwanOptions && key==Key::A) {
			switch(gSwanRow) {
			case 0: swanMenuToggle(); break;
			case 1: if(!opts.empty()) { gSwanOptions=true; gSwanRow=0; } break;
			case 2: swanMenuToggle(); return G_SAVE;
			case 3: swanMenuToggle(); return G_LOAD;
			case 4: gSwanConfirm=1; break;
			case 5: gameRequestQuit(); break;
			}
		}
		return G_NONE;
	}
	Settings::GameAction Settings::swanMenuTouch(float x,float y,bool down)
	{
		int hit=-1;
		const int rowY=68;
		if(y>=425 && y<480 && x>=18 && x<622) hit=-2;
		else if(gSwanConfirm) {
			if(y>=365 && y<425 && x>=18 && x<622) hit=x<320?-2:-3;
		} else if(!gSwanOptions && gSysId=="scummvm") {
			for(int i=0;i<6;i++) {
				const float tx=24+i%3*201, ty=67+i/3*140;
				if(x>=tx && x<tx+190 && y>=ty && y<ty+128) hit=SA_GRID_ACTIONS[i];
			}
		} else if(x>=18 && x<622 && y>=rowY) {
			int pitch=gSwanOptions?58:55;
			int index=int((y-rowY)/pitch);
			int n=gSwanOptions?5:6;
			if(index<n && y<rowY+index*pitch+pitch-5)
				hit=gSwanOptions?(gSwanRow/5)*5+index:index;
			if(gSwanOptions && hit>=int(swanMenuOptions().size())+!gRomPath.empty()) hit=-1;
		}
		if(down) { gSwanDown=hit; return G_NONE; }
		int was=gSwanDown; gSwanDown=-1;
		if(hit==-1 || hit!=was) return G_NONE;
		if(hit==-2) return swanMenuKey(Key::B);
		if(hit==-3) return swanMenuKey(Key::A);
		gSwanRow=hit;
		if(gSwanOptions) {
            if(gSwanRow==int(swanMenuOptions().size())) return swanMenuKey(Key::A);
			if(x>=325) return swanMenuKey(x<470?Key::LEFT:Key::RIGHT);
			return G_NONE;
		}
		return swanMenuKey(Key::A);
	}
	void Settings::swanMenuFrame()
	{
		SPal p=pal(light);
		gamePanelBegin(gScreen);
		box("screen",false,0,0,640,480);
		box("bubble",false,18,10,604,48);
		const bool classic=gSysId=="scummvm";
		text(gSwanOptions?(classic?"Quick settings":"Performance settings"):(classic?"Game menu":"SwanStation menu"),true,24,30,23,p.ink);
		if(classic) text(fit(gTitle,false,17,294),false,17,306,27,p.muted);
		if(gSwanConfirm) {
			wrapped(gSwanConfirm==1?"Restart this game? Unsaved progress will be lost.":"Quit this game? Unsaved progress will be lost.",23,30,110,580,4,p.ink);
			for(int i=0;i<2;i++) {
				float x=18+i*310;
				box("slot",false,x,365,294,54);
				text(i?"Confirm":"Cancel",true,21,x+78,381,p.ink);
			}
		} else if(gSwanOptions) {
			const auto& opts=swanMenuOptions();
			for(int j=0;j<5;j++) {
				int i=(gSwanRow/5)*5+j;
                const bool entry=i==int(opts.size())&&!gRomPath.empty();
                if(i>=int(opts.size()) && !entry) break;
				float y=68+j*58; bool on=i==gSwanRow;
				auto fg=on?p.onPick:p.ink;
                if(entry) {
                    box(on?"pick":"slot",on,18,y,604,53);
                    text("Game settings",true,18,30,y+16,fg);
                    arrow(true,592,y+19,fg);
                    continue;
                }
				const auto& c=opts[i];
				box(on?"pick":"slot",on,18,y,604,53);
				text(fit(lang::tr(c.label),true,18,276),true,18,30,y+16,fg);
				auto v=fit(lang::tr(c.names[gSwanValues[i]]),true,17,245);
				float vw=text(v,true,17,0,0,fg,false,0,true);
				arrow(false,320,y+19,fg);
				text(v,true,17,460-vw/2,y+17,fg);
				arrow(true,592,y+19,fg);
			}
			if(gSwanRow<int(opts.size())) wrapped(lang::tr(opts[gSwanRow].help),15,24,364,592,2,p.muted);
			wrapped("Changes apply the next time a game starts.",15,135,430,475,1,p.muted);
			if(!classic) text(std::to_string(gSwanRow/5+1)+"/"+std::to_string((opts.size()+4+!gRomPath.empty())/5),true,15,550,26,p.muted);
		} else if(gSysId=="scummvm") {
			const char* const labels[]={"Resume","Save","Load","Quick settings","Restart","Quit"};
			for(int i=0;i<6;i++) {
				const float x=24+i%3*201, y=67+i/3*140;
				const bool on=gSwanRow==SA_GRID_ACTIONS[i];
				const auto fg=on?p.onPick:(i==5?Color::hex(0xff8a96):p.ink);
				box(on?"pick":"slot",on,x,y,190,128);
				auto rect=[&](int a,int b,int w,int h){be->fill(X(x+73+a),X(y+12+b),X(w),X(h),fg);};
				if(i==0) for(int j=0;j<12;++j) rect(j*3,2+j*2,3,std::max(2,45-4*j));
				if(i==1) {rect(2,2,38,4);rect(2,2,4,40);rect(36,2,4,40);rect(2,38,38,4);rect(10,4,20,11);rect(10,22,23,4);rect(10,22,4,17);rect(29,22,4,17);}
				if(i==2) {rect(1,10,42,4);rect(1,10,4,30);rect(39,10,4,30);rect(1,36,42,4);rect(9,3,14,4);rect(9,3,4,8);rect(19,16,6,16);rect(14,21,16,6);}
				if(i==3) for(int j=0;j<3;++j) {rect(0,5+j*14,44,4);rect(9+(j%2)*20,1+j*14,6,12);}
				if(i==4) text("↻",true,38,x+76,y+12,fg);
				if(i==5) {rect(0,0,25,4);rect(0,0,4,45);rect(21,0,4,45);rect(0,41,25,4);rect(15,19,29,6);rect(37,13,6,18);rect(43,17,5,10);}
				auto label=fit(lang::tr(labels[i]),true,24,174);
				const float w=text(label,true,24,0,0,fg,false,0,true);
				text(label,true,24,x+(190-w)/2,y+71,fg);
			}
		} else {
			const char* labels[]={"Resume","Performance settings","Save state","Load state","Restart","Quit"};
			for(int i=0;i<6;i++) {
				float y=68+i*55; bool on=i==gSwanRow;
				box(on?"pick":"slot",on,18,y,604,50);
				auto fg=on?p.onPick:p.ink;
				text(labels[i],true,23,36,y+12,fg);
			}
			text("Game is paused while the menu is open.",false,15,142,439,p.muted);
		}
		face("B","Back",18,faceWidth("B","Back"));
		gamePanelEnd();
	}

	void Settings::saQuickOpen()
	{
		gSaSlot=1; gSaRow=0; gSaDown=-1; gSaFast=gSaOptions=false;
		gSaHeld.clear(); gSaChoices.clear(); gSaValues.clear();
        const auto core=gSysId=="saturn"?gameCoreOverride(gSysId,gRomPath):"";
        const char* rootEnv=std::getenv("BANANA_YABADABADOO_ROOT");
        const std::string root=rootEnv && *rootEnv?rootEnv:"/usr/lib/banana/yabadabadoo";
        const bool yabReady=access((root+"/bananafront").c_str(),X_OK)==0 &&
            access((root+"/lib/ld-linux-armhf.so.3").c_str(),X_OK)==0 &&
            access((root+"/yabadabadoo_libretro.so").c_str(),R_OK)==0;
        gSaYab=gSysId=="saturn" && yabReady && (core=="yabadabadoo" ||
            (core.empty() && getConfValue(data+"/settings.conf","saturn_engine","pirry")=="yabadabadoo"));
        auto saved=getConfValue(data+"/sa-quick.conf",gSaYab?"yabadabadoo.slot":gSysId+".slot","1");
        if(saved.size()==1 && saved[0]>='1' && saved[0]<='5') gSaSlot=saved[0]-'0';
        if(gSaYab) {
            const char* h=std::getenv("BANANA_SA_YABADABADOO_SETTINGS_HELPER");
            auto quote=[](const std::string& in) {
                std::string out="'"; for(char c:in) out+=c=='\''?"'\\''":std::string(1,c); return out+"'";
            };
            auto command="python3 "+quote(h&&*h?h:"/usr/libexec/banana/sa-settings-yabadabadoo.py")+
                " view --data "+quote(data)+" --game "+quote(gRomPath)+
                " --profile-key "+quote(gProjectKey)+" --language "+quote(lang::current().code)+" 2>/dev/null";
            std::string response;
            if(FILE* f=popen(command.c_str(),"r")) {
                char line[2048];
                while(fgets(line,sizeof line,f) && response.size()<65536) response+=line;
                if(pclose(f)!=0) response.clear();
            }
            auto doc=parseJson(response);
            if(doc && doc->flag("ok")) if(const auto* rows=doc->get("options")) for(const auto& item:rows->arr) {
                if(!item || !item->isObj()) continue;
                const auto* vals=item->get("values"); if(!vals) continue;
                const auto base=item->str("base"), current=item->str("current");
                SaChoice c{item->str("key"),item->str("label"),item->str("help"),{"As in Settings"},{""},true};
                int chosen=0;
                for(const auto& pair:vals->arr) if(pair && pair->arr.size()==2) {
                    const auto val=pair->arr[0]->s, label=pair->arr[1]->s;
                    if(val==base) c.names[0]=lang::tr("As in Settings")+" ("+label+")";
                    if(item->flag("own") && val==current) chosen=int(c.values.size());
                    c.values.push_back(val);c.names.push_back(label);
                }
                if(c.values.size()>1) { gSaChoices.push_back(std::move(c)); gSaValues.push_back(chosen); }
            }
            return;
        }
		if(gSysId!="duckstation") {
			for(const auto& c:pgRpgChoices) {
				gSaChoices.push_back({c.key,c.label,c.help,c.names,c.values,true});
				gSaValues.push_back(pgRpg[c.row]);
			}
		} else {
			const char* fixture=std::getenv("BANANA_DUCK_OPTIONS");
			std::ifstream f(fixture?fixture:"/usr/share/banana/duckstation-options.tsv");
			const std::set<std::string> wanted={"panel","GPU.Renderer","GPU.ResolutionScale","CPU.FastmemMode",
				"GPU.PGXPEnable","GPU.Multisamples","GPU.TextureFilter","Display.VSync",
				"Display.AspectRatio","Display.ShowFPS","Display.ShowSpeed","Audio.OutputVolume","Audio.OutputMuted"};
			std::string line;
			while(std::getline(f,line)) {
				if(!line.empty() && line.back()=='\r') line.pop_back();
				auto a=swanSplit(line,'\t');
				if(a.size()!=6 || !wanted.count(a[0])) continue;
				auto v=swanSplit(a[4],'|'), n=swanSplit(a[5],'|');
				if(v.empty() || v.size()!=n.size()) continue;
				auto current=getConfValue(data+"/duckstation.conf",a[0],a[1]);
				auto it=std::find(v.begin(),v.end(),current);
				if(it==v.end()) it=std::find(v.begin(),v.end(),a[1]);
				gSaValues.push_back(it==v.end()?0:int(it-v.begin()));
				gSaChoices.push_back({a[0],a[2],a[3],n,v,false});
			}
		}
	}
	void Settings::saSlotStep(int step)
	{
		gSaSlot=(gSaSlot-1+5+step)%5+1;
		setConfValue(data+"/sa-quick.conf",gSaYab?"yabadabadoo.slot":gSysId+".slot",std::to_string(gSaSlot));
	}
	void Settings::saMenuToggle()
	{
		gRpgMenu=!gRpgMenu; gRpgConfirm=0; gSaOptions=false;
		gSaRow=0; gDown=gFlash=gSaDown=-1;
	}
	Settings::GameAction Settings::saTile(int i)
	{
		if(i==2) { saMenuToggle(); return G_NONE; }
		if(i==4) {gameRequestQuit();return G_NONE;}
		gRpgPaused=false;
		if(i==0) return G_SAVE;
		if(i==1) return G_LOAD;
		if(i==3) return gSysId=="saturn" && !gSaYab?G_FPS:G_FFWD;
		return G_NONE;
	}
	bool Settings::saKeyEvent(const InputEvent& ev,GameAction& action)
	{
		action=G_NONE;
		// OTHER includes shoulder buttons and stick clicks; use the evdev code
		// for R2, and keep release tracking independent of the UI key label.
		const int held=ev.code?ev.code:-(int(ev.key)+1);
		if(ev.type==InputEvent::RELEASE) {
			gSaHeld.erase(held);
			if(ev.key==Key::MENU) gRpgFHeld=false;
			return false;
		}
		if(ev.type!=InputEvent::PRESS || !gSaHeld.insert(held).second) return false;
		if(ev.key==Key::MENU) { gRpgFHeld=true; return false; }
		if(gRpgFHeld) {
			if(ev.key==Key::START) {
				gRpgConfirm=0; gRpgMenu=gRpgPaused=false; action=G_QUIT; return true;
			}
			if(ev.key==Key::X) {
				if(gPortBlind) { gRpgPaused=false; action=G_MENU; }
				else saMenuToggle();
				return true;
			}
			if(ev.key==Key::A) {
				if(gRpgMenu || gRpgConfirm) {gRpgMenu=false;gRpgConfirm=0;gRpgPaused=false;}
				else gRpgPaused=!gRpgPaused;
				return true;
			}
			if(ev.key==Key::SELECT) {
				if(gPortBlind) {gRpgPaused=false; action=G_RESET;}
				else gRpgConfirm=1;
				return true;
			}
			if(!gRpgMenu && !gRpgConfirm) {
				if(ev.key==Key::LEFT || ev.key==Key::RIGHT) {saSlotStep(ev.key==Key::LEFT?-1:1);return true;}
				if(gSysId=="saturn") {
					if(ev.code==BTN_TL2) {action=saTile(1);return true;}
					if(ev.code==BTN_TR2) {action=saTile(0);return true;}
					if(ev.code==BTN_TL) {action=saTile(3);return true;}
					return false;
				}
				if(ev.code==BTN_TR2) {action=saTile(3);return true;}
				if(ev.key==Key::R) {action=saTile(0);return true;}
				if(ev.key==Key::L) {action=saTile(1);return true;}
			}
			return false;
		}
		if(gRpgConfirm) {
			if(ev.key==Key::B) gRpgConfirm=0;
			else if(ev.key==Key::A) {
				action=gRpgConfirm==1?G_RESET:G_QUIT;
				gRpgConfirm=0;gRpgMenu=gRpgPaused=false;gSaFast=false;
			}
			return true;
		}
		if(gRpgMenu) {action=saMenuKey(ev.key);return true;}
		return false;
	}
	static bool saGameSettingsLink(const std::string& system, const std::string& rom)
	{
		// PSP and DuckStation expose their own controls; keep the library editor, not a duplicate link here.
		return system!="psp" && system!="duckstation" && !rom.empty();
	}
	Settings::GameAction Settings::saMenuKey(Key key)
	{
		if(key==Key::B) {
			if(gSaOptions) {gSaOptions=false;gSaRow=2;}
			else gRpgMenu=false;
			return G_NONE;
		}
		const int count=gSaOptions?int(gSaChoices.size())+saGameSettingsLink(gSysId,gRomPath):7;
		if(count==0) {gSaOptions=false;gSaRow=2;return G_NONE;}
		if(key==Key::UP || key==Key::DOWN) gSaRow=(gSaRow+count+(key==Key::UP?-1:1))%count;
		if(gSaOptions) {
			if(key==Key::L || key==Key::R) gSaRow=std::clamp(gSaRow+(key==Key::L?-5:5),0,count-1);
			if(key==Key::LEFT || key==Key::RIGHT || key==Key::A) {
                if(gSaRow==int(gSaChoices.size())) {
                    if(key==Key::A && saGameSettingsLink(gSysId,gRomPath)) openRunningGameSettings(gTitle,gRomPath,gProjectKey,gSysId,"",true);
                    return G_NONE;
                }
				const auto& c=gSaChoices[gSaRow];int& v=gSaValues[gSaRow];
				const int size=int(c.values.size()), step=key==Key::LEFT?-1:1;
				int next=(v+size+step)%size;
				if(c.names[next]=="Native custom setting") next=(next+size+step)%size;
				if(c.perGame) {
					if(setRpgGameOption(gSaYab?"yabadabadoo":gSysId,gProjectKey,c.key,c.values[next],true)) v=next;
				} else {
					v=next;
					setConfValue(data+"/duckstation.conf",c.key,c.values[v]);
				}
				gRpgDirty=true;
			}
		} else if(gSaRow==1 && (key==Key::LEFT || key==Key::RIGHT || key==Key::A)) {
			saSlotStep(key==Key::LEFT?-1:1);
		} else if(key==Key::A) {
			switch(gSaRow) {
			case 0:gRpgMenu=gRpgPaused=false;break;
			case 2:if(!gSaChoices.empty() || saGameSettingsLink(gSysId,gRomPath)){gSaOptions=true;gSaRow=0;}break;
			case 3:if(gSaYab) return G_FPS; gRpgMenu=gRpgPaused=false;return G_MENU;
			case 4:gRpgMenu=false;gRpgPaused=true;break;
			case 5:gRpgConfirm=1;break;
			case 6:gameRequestQuit();break;
			}
		}
		return G_NONE;
	}
	Settings::GameAction Settings::saTopTouch(float x,float y,bool down)
	{
        if(!saQuickPanel() || !gRpgMenu || !gRpgTopMenu) return G_NONE;
        const bool keepDashboard=saKeepDashboard();
        if(gQuitConfirm) return keepDashboard?gameQuitTouch(x/s,y/s,down):G_NONE;
        if(gRpgConfirm && !keepDashboard) return G_NONE;
        return saTouch(x/s,y/s,down,true);
	}
	Settings::GameAction Settings::saTouch(float x,float y,bool down,bool top)
	{
		int hit=-1;
		if(gRpgConfirm) {
			if(x>=20 && x<620 && y>=365 && y<425) hit=x<320?-2:-3;
		} else if(gRpgMenu && gRpgTopMenu && !top) {
			// Lower touchscreen navigation while the menu occupies the upper screen.
			if(x>=18 && x<622 && y>=192 && y<416) {
				int col=int((x-18)/204), row=int((y-192)/114);
				if(col<3 && row<2 && x<18+col*204+196 && y<192+row*114+106)
					hit=30+row*3+col;
			}
		} else if(gRpgMenu) {
			if(y>=425 && x>=18 && x<622) hit=-2;
			else if(x>=18 && x<622 && y>=78) {
				const int pitch=gSaOptions?58:48;
				int i=int((y-78)/pitch);
				if(i<(gSaOptions?5:7) && y<78+i*pitch+pitch-4) {
					hit=gSaOptions?(gSaRow/5)*5+i:i;
					if(gSaOptions && hit>=int(gSaChoices.size())+saGameSettingsLink(gSysId,gRomPath)) hit=-1;
					if(!gSaOptions && hit==1 && x>=320 && x<620) {
						int slot=int((x-320)/60);
						if(slot<5 && x<320+slot*60+54) hit=20+slot;
						else hit=-1;
					}
				}
			}
		} else {
			if(x>=18 && x<622 && y>=300 && y<420) {
				int i=int((x-18)/122);
				if(i<5 && x<18+i*122+114) hit=i;
			} else if(y>=237 && y<289 && x>=194 && x<622) {
				int i=int((x-194)/86);
				if(i<5 && x<194+i*86+80) hit=10+i;
			}
		}
		if(down) {gSaDown=hit;gFlash=!gRpgMenu&&!gRpgConfirm&&hit>=0?hit:-1;return G_NONE;}
		int was=gSaDown;gSaDown=gFlash=-1;
		if(hit==-1 || hit!=was) return G_NONE;
		if(gRpgConfirm) {
			if(hit==-2) gRpgConfirm=0;
			else if(hit==-3) {
				auto a=gRpgConfirm==1?G_RESET:G_QUIT;
				gRpgConfirm=0;gRpgMenu=gRpgPaused=false;gSaFast=false;return a;
			}
			return G_NONE;
		}
		if(gRpgMenu) {
			if(hit>=20 && hit<25) {
				gSaRow=1;gSaSlot=hit-19;
				setConfValue(data+"/sa-quick.conf",gSysId+".slot",std::to_string(gSaSlot));
				return G_NONE;
			}
			if(hit>=30 && hit<36) {
				const Key keys[]={Key::LEFT,Key::UP,Key::RIGHT,Key::B,Key::DOWN,Key::A};
				return saMenuKey(keys[hit-30]);
			}
			if(hit==-2) return saMenuKey(Key::B);
			gSaRow=hit;
            if(gSaOptions && saGameSettingsLink(gSysId,gRomPath) && hit==int(gSaChoices.size())) return saMenuKey(Key::A);
			if(gSaOptions || hit==1) {
				if(x>=320) return saMenuKey(x<470?Key::LEFT:Key::RIGHT);
				return G_NONE;
			}
			return saMenuKey(Key::A);
		}
		if(hit>=10 && hit<15) {
			gSaSlot=hit-9;
			setConfValue(data+"/sa-quick.conf",gSysId+".slot",std::to_string(gSaSlot));
			return G_NONE;
		}
		return saTile(hit);
	}
	void Settings::saMenuFrame(int screen)
	{
		SPal p=pal(light);
		gamePanelBegin(screen);
		box("screen",false,0,0,640,480);
		box("bubble",false,18,14,604,54);
		text(gSaOptions?(gSaYab?(lang::current().code=="ko"?"코어 옵션":"Core options"):"Performance settings"):"Menu",true,25,36,27,p.ink);
        if(gRpgConfirm && saKeepDashboard()) {
            wrapped("Restart this game? Unsaved progress will be lost.",24,32,110,576,5,p.ink);
            box("slot",false,20,365,292,60); text("Cancel",true,21,98,383,p.ink);
            box("pick",true,328,365,292,60); text("Confirm",true,21,407,383,p.onPick);
            gamePanelEnd();
            return;
        }
		if(gSaOptions) {
			for(int j=0;j<5;j++) {
				int i=(gSaRow/5)*5+j;
                if(i==int(gSaChoices.size()) && saGameSettingsLink(gSysId,gRomPath)) {
                    const float y=78+j*58;const bool on=i==gSaRow;
                    auto fg=on?p.onPick:p.ink;
                    box(on?"pick":"slot",on,18,y,604,54);
                    text("Game settings",true,19,32,y+17,fg);arrow(true,592,y+20,fg);
                    break;
                }
				if(i>=int(gSaChoices.size())) break;
				const auto& c=gSaChoices[i];float y=78+j*58;
				bool on=i==gSaRow;auto fg=on?p.onPick:p.ink;
				box(on?"pick":"slot",on,18,y,604,54);
				text(fit(lang::tr(c.label),true,19,278),true,19,32,y+17,fg);
				auto v=fit(lang::tr(c.names[gSaValues[i]]),true,17,244);
				float vw=text(v,true,17,0,0,fg,false,0,true);
				arrow(false,320,y+20,fg);text(v,true,17,460-vw/2,y+17,fg);arrow(true,592,y+20,fg);
			}
			if(gSaRow<int(gSaChoices.size())) wrapped(lang::tr(gSaChoices[gSaRow].help),15,24,371,592,2,p.muted);
			wrapped(gSysId=="duckstation"?"Global settings apply next launch.":"Settings apply next launch.",15,140,430,475,1,p.muted);
		} else {
			const char* labels[]={"Resume","State slot","Performance settings","Open emulator menu","Pause","Restart","Quit"};
			for(int i=0;i<7;i++) {
				float y=78+i*48;bool on=i==gSaRow;auto fg=on?p.onPick:p.ink;
				box(on?"pick":"slot",on,18,y,604,44);
				text(gSaYab && i==3?"FPS":gSaYab && i==2?(lang::current().code=="ko"?"코어 옵션":"Core options"):labels[i],true,20,36,y+11,fg);
				if(i==1) {
					for(int j=0;j<5;j++) {
						float x=320+j*60;
						bool chosen=gSaSlot==j+1;
						box(chosen?"pick":"slot",chosen,x,y+3,54,38);
						auto n=std::to_string(j+1);
						Color ink=chosen?p.onPick:p.ink;
						float w=text(n,true,23,0,0,ink,false,0,true);
						text(n,true,23,x+27-w/2,y+8,ink);
					}
				}
			}
		}
		face("B","Back",18,faceWidth("B","Back"));
		gamePanelEnd();
	}

	void Settings::saMenuNavFrame()
	{
		SPal p=pal(light);
		gamePanelBegin(gScreen);
		box("screen",false,0,0,640,480);
		box("bubble",false,18,14,604,54);
		text("Menu",true,25,36,27,p.ink);
		box("hero",false,18,82,604,96);
		const char* labels[]={"Resume","State slot","Performance settings","Open emulator menu","Pause","Restart","Quit"};
		const bool saEdit=gSaOptions && gSaRow<int(gSaChoices.size());
		std::string selected=gSaOptions?lang::tr(saEdit?gSaChoices[gSaRow].label:(saGameSettingsLink(gSysId,gRomPath)?"Game settings":"Performance settings")):lang::tr(labels[gSaRow]);
		text(fit(selected,true,24,564),true,24,36,96,p.ink);
		std::string value;
		if(saEdit) value=lang::tr(gSaChoices[gSaRow].names[gSaValues[gSaRow]]);
		else if(gSaRow==1) value=std::to_string(gSaSlot)+" / 5";
		else value=lang::tr("Upper screen menu");
		text(fit(value,true,23,564),true,23,36,137,p.accent);
		const char* nav[]={"<","^",">","B","v","A"};
		const char* hint[]={"Previous value","Up","Next value","Back","Down","Confirm"};
		for(int i=0;i<6;i++) {
			const float x=18+(i%3)*204,y=192+(i/3)*114;
			const bool on=gSaDown==30+i;
			box(on?"pick":"slot",on,x,y,196,106);
			Color fg=on?p.onPick:p.ink;
			float w=0;
			if(i==0 || i==1 || i==2 || i==4) {
				// Draw arrows as pixels instead of the font's small caret.
				int k=std::max(1,int(std::lround(3*s)));
				float cx=std::round(X(x+98)),cy=std::round(X(y+32));
				for(int r=0;r<7;r++) {
					int t=(i==0 || i==1)?r:6-r;
					if(i==0 || i==2) be->fill(cx+(r-3)*k,cy-t*k,float(k),float((2*t+1)*k),fg);
					else be->fill(cx-t*k,cy+(r-3)*k,float((2*t+1)*k),float(k),fg);
				}
			} else {
				w=text(nav[i],true,31,0,0,fg,false,0,true);
				text(nav[i],true,31,x+98-w/2,y+14,fg);
			}
			auto label=fit(lang::tr(hint[i]),true,17,180);
			w=text(label,true,17,0,0,fg,false,0,true);
			text(label,true,17,x+98-w/2,y+65,fg);
		}
		wrapped("Use the D-pad or touch to navigate.",16,22,438,596,2,p.muted);
		gamePanelEnd();
	}

	// Independent SA panel. No RetroAchievements or Libretro state slots.
	bool Settings::rpgKeyEvent(const InputEvent& ev, GameAction& action)
	{
		const bool easy = saQuickPanel();
		const bool isRpg = rpg::isSystem(gSysId);
		const bool f = ev.key == Key::MENU;
		if ((easy || isRpg) && ev.type == InputEvent::PRESS)
			gStandaloneMenuTap.press(f, easy ? !gSaHeld.empty() : !gRpgHeld.empty());
		const bool tap = (easy || isRpg) && ev.type == InputEvent::RELEASE && gStandaloneMenuTap.release(f);
		if(gameConfirmKey(ev,action)) return true;
		action=G_NONE;
		if (!isRpg && gSysId!="ports" && !easy) return false;
		if (easy) {
			const bool handled = saKeyEvent(ev,action);
			if (!tap || gQuitConfirm || gRpgConfirm) return handled;
			if (gPortBlind) {
				// The emulator owns the display: ask its real menu, not an invisible Banana overlay.
				gRpgPaused=false; action=G_MENU;
			} else saMenuToggle();
			return true;
		}
		if (ev.type==InputEvent::RELEASE) {
			gRpgHeld.erase(ev.key);
			if (f) gRpgFHeld=false;
			if (tap && !gQuitConfirm && !gRpgConfirm) {
				rpgMenuToggle();
				return true;
			}
			return false;
		}
		if (ev.type!=InputEvent::PRESS) return false;
		if (!gRpgHeld.insert(ev.key).second) return false;
		if (ev.key==Key::MENU) { gRpgFHeld=true; return false; }
		if (gRpgFHeld) {
			switch (ev.key) {
			case Key::A:
				gRpgConfirm=0;
				if (gRpgMenu) { gRpgMenu=false; gRpgPaused=false; }
				else gRpgPaused=!gRpgPaused;
				return true;
			case Key::X:
				if(easy) { gRpgPaused=false; gRpgConfirm=0; action=G_MENU; return true; }
				if(gSysId!="ports") { rpgMenuToggle(); return true; } return false;
			case Key::SELECT:
				if((gSysId=="ports" || easy) && gPortBlind) { gRpgConfirm=0; gRpgPaused=false; action=G_RESET; }
				else gRpgConfirm=1;
				return true;
			case Key::START:
				gRpgConfirm=0; gRpgMenu=false; gRpgPaused=false;
				gDown=gFlash=-1; action=G_QUIT; return true;
			default: return false;
			}
		}
		if (gRpgConfirm) {
			if (ev.key==Key::B) { gRpgConfirm=0; return true; }
			if (ev.key==Key::A) {
				action=gRpgConfirm==1?G_RESET:G_QUIT;
				gRpgConfirm=0; gRpgMenu=false; gRpgPaused=false;
				if (action==G_RESET) gRpgDirty=false;
				return true;
			}
			return false;
		}
		if (gRpgMenu) { rpgMenuKey(ev.key); return true; }
		return false;
	}
	void Settings::rpgMenuKey(Key key)
	{
		if (!gRpgMenu) return;
		if (gRpgConfirm) { if (key==Key::B) gRpgConfirm=0; return; }
		if (key == Key::B) { gRpgMenu=false; return; }
		const int count=int(pgRpgChoices.size())+!gRomPath.empty();
		if (!count) return;
		if (key == Key::UP) gRpgRow=(gRpgRow+count-1)%count;
		if (key == Key::DOWN) gRpgRow=(gRpgRow+1)%count;
		if (key == Key::LEFT || key == Key::RIGHT || key == Key::A) {
            if(gRpgRow==int(pgRpgChoices.size())) {
                if(key==Key::A) openRunningGameSettings(gTitle,gRomPath,gProjectKey,gSysId,"",true);
                return;
            }
			const auto& c=pgRpgChoices[gRpgRow];
			const int n=int(c.values.size());
			if (n>0) {
				int& v=pgRpg[c.row]; v=(v+(key==Key::LEFT?-1:1)+n)%n;
				setPerGame("rpg-per-game.conf",rpg::key(gProjectKey)+"."+c.key,c.values[v]);
				gRpgDirty=true;
			}
		}
		gRpgPage=gRpgRow/(gRpgTopMenu?5:4);
	}
	namespace {
		// Actions keep their original IDs; only the five-tile MKXP row is reordered.
		constexpr int rpgPanelSlotCount(bool port,bool keyboard) { return port?3:keyboard?5:4; }
		constexpr int rpgPanelSlotAction(int slot,bool port,bool keyboard)
		{
			constexpr int mkxpOrder[]={0,1,4,2,3}; // Pause, Menu, Keyboard, Restart, Quit
			return port ? (slot>0?slot+1:slot) : keyboard ? mkxpOrder[slot] : slot;
		}
		constexpr int rpgPanelSlotStep(bool port,bool keyboard) { return port?204:keyboard?122:153; }
		constexpr int rpgPanelSlotWidth(bool port,bool keyboard) { return port?196:keyboard?114:145; }
	}
	Settings::GameAction Settings::rpgPanelTouch(float x,float y,bool down)
	{
		if(saQuickPanel()) return saTouch(x,y,down);
		if (gKeysOpen && mkxpKeyboardAvailable() && !gRpgConfirm && !gRpgMenu) {
			if (down) mkxpKeyboardTap(x,y);
			return G_NONE;
		}
		const bool keyboard=mkxpKeyboardAvailable();
		int hit=-1;
		if (x>=18 && x<622 && y>=300 && y<420) {
			const bool port=gSysId=="ports";
			const int step=rpgPanelSlotStep(port,keyboard), width=rpgPanelSlotWidth(port,keyboard);
			int i=int((x-18)/step);
			if (i>=0 && i<rpgPanelSlotCount(port,keyboard) && x<18+i*step+width) hit=rpgPanelSlotAction(i,port,keyboard);
		}
		if (gRpgConfirm) {
			if (down) return G_NONE;
			const int action = gRpgConfirm;
			gRpgConfirm = 0;
			if (y >= 365 && y < 425 && x >= 328 && x < 622) { gRpgMenu=false; gRpgPaused=false; if (action == 1) gRpgDirty = false; return action == 1 ? G_RESET : G_QUIT; }
			return G_NONE;
		}
		if (gRpgMenu && !gRpgTopMenu) {
			if (down) return G_NONE;
			if (y>=420) { gRpgMenu=false; return G_NONE; }
			if (y>=78 && y<318) {
				int i=(gRpgRow/4)*4+int((y-78)/60);
                if (i==int(pgRpgChoices.size())&&!gRomPath.empty()) {
                    gRpgRow=i;rpgMenuKey(Key::A);
                } else if (i>=0 && i<int(pgRpgChoices.size())) {
					gRpgRow=i;
					if (x>=325) rpgMenuKey(x<470?Key::LEFT:Key::RIGHT);
				}
			}
			return G_NONE;
		}
		if (down) { gDown=gFlash=hit; return G_NONE; }
		int was=gDown; gDown=gFlash=-1;
		if (hit<0 || hit!=was) return G_NONE;
		if (hit==0) { if (gRpgMenu) { gRpgMenu=false; gRpgPaused=false; } else gRpgPaused=!gRpgPaused; }
		else if (hit==1) {
			if(gSysId=="psp" || gSysId=="dreamcast" || (gSysId=="duckstation" || gSysId=="saturn")) { gRpgPaused=false; return G_MENU; }
			rpgMenuToggle();
		}
		else if(hit==2) gRpgConfirm=1;
		else if (hit==4 && keyboard) {
			gRpgMenu=gRpgPaused=false;gKeysOpen=true;gKeyPage=gKeyShift=0;
			gKeyTyped.clear();gMkxpHangul.commit();
		} else gameRequestQuit();
		return G_NONE;
	}
	void Settings::rpgMenuFrame(int screen)
	{
		SPal p=pal(light);
		gamePanelBegin(screen);
		box("screen",false,0,0,640,480);
		box("bubble",false,18,14,604,54);
		text("Menu",true,25,36,27,p.ink);
		text(fit(gTitle,false,18,380),false,18,215,30,p.muted);
		const int perPage=gRpgTopMenu?5:4;
		const int currentPage=gRpgRow/perPage;
		for (int j=0;j<perPage;j++) {
			int i=currentPage*perPage+j;
            if(i==int(pgRpgChoices.size())&&!gRomPath.empty()) {
                const float y=78+j*60;const bool on=i==gRpgRow;
                auto fg=on?p.onPick:p.ink;
                box(on?"pick":"slot",on,18,y,604,54);
                text("Game settings",true,19,32,y+17,fg);arrow(true,592,y+20,fg);
                break;
            }
			if (i>=int(pgRpgChoices.size())) break;
			const auto& c=pgRpgChoices[i];
			float y=78+j*60; bool on=i==gRpgRow;
			box(on?"pick":"slot",on,18,y,604,54);
			Color fg=on?p.onPick:p.ink;
			text(fit(lang::tr(c.label),true,19,278),true,19,32,y+17,fg);
			const auto v=fit(lang::tr(c.names[pgRpg[c.row]]),true,18,246);
			float vw=text(v,true,18,0,0,fg,false,0,true);
			arrow(false,320,y+20,fg);
			text(v,true,18,460-vw/2,y+17,fg);
			arrow(true,592,y+20,fg);
		}
		int pages=std::max(1,int(pgRpgChoices.size()+!gRomPath.empty()+perPage-1)/perPage);
		if (!gRpgTopMenu && gRpgRow>=0 && gRpgRow<int(pgRpgChoices.size()))
			wrapped(lang::tr(pgRpgChoices[gRpgRow].help),15,24,326,592,4,p.muted);
		else text(std::to_string(currentPage+1)+" / "+std::to_string(pages),true,18,290,386,p.muted);
		wrapped("Settings apply next launch.",16,145,431,465,1,p.muted);
		face("B","Back",18,faceWidth("B","Back"));
		gamePanelEnd();
	}
	void Settings::rpgPanelFrame()
	{
        const bool keepDashboard=gRpgMenu && saKeepDashboard();
		if(saQuickPanel() && gRpgMenu && !gRpgConfirm && !keepDashboard) {
			if(gRpgTopMenu) {saMenuNavFrame();saMenuFrame(1-gScreen);}
			else saMenuFrame(gScreen);
			return;
		}
		if (gRpgMenu && !gRpgTopMenu && !gRpgConfirm) { rpgMenuFrame(gScreen); return; }
		SPal p=pal(light);
		if (gKeysOpen && mkxpKeyboardAvailable() && !gRpgConfirm && !gRpgMenu) {
			gamePanelBegin(gScreen);
			box("screen",false,0,0,640,480);
			gameKeysFrame(p);gamePanelEnd();return;
		}
		gamePanelBegin(gScreen);
		box("screen",false,0,0,640,480);
		text(fit(gTitle,true,25,600),true,25,20,12,p.ink);
		const bool port=gSysId=="ports";
		const bool easy=gSysId=="psp" || gSysId=="dreamcast" || gSysId=="duckstation" || gSysId=="saturn";
		text(port?"PortMaster":gSysId=="psp"?"EasyPSP / PPSSPP":gSysId=="dreamcast"?"EasyCast / Flycast":gSysId=="saturn"?(gSaYab?"Yabadabadoo":"Sega Saturn"):gSysId=="duckstation"?"DuckStation SA":gSysId=="mkxp"?"mkxp-z SA":"EasyRPG Player SA",false,18,20,48,p.muted);
		auto button = [&](float x,float y,float w,float h,const std::string& label) {
			box("slot",false,x,y,w,h);
			auto l=fit(lang::tr(label),true,19,w-12);
			float tw=text(l,true,19,0,0,p.ink,false,0,true);
			text(l,true,19,x+(w-tw)/2,y+(h-24)/2,p.ink);
		};
		if (gRpgConfirm && !keepDashboard) {
			wrapped(gRpgConfirm==1?"Restart this game? Unsaved progress will be lost.":"Quit this game? Unsaved progress will be lost.",24,32,110,576,5,p.ink);
			button(20,365,292,60,"Cancel"); button(328,365,292,60,"Confirm");
			gamePanelEnd();
			if (gRpgMenu && gRpgTopMenu) {
				if(easy) saMenuFrame(1-gScreen);
				else rpgMenuFrame(1-gScreen);
			}
			return;
		}
		box("hero",false,18,88,604,easy?140:198);
		if(port || easy) {
			const bool vmu=!gEasyVmu.empty();
			const int x=vmu?38:(gPortCover?276:38);
            const int stateWidth=vmu?190:590-x;
			if(vmu) easyVmuDraw();
			else if(gPortCover) {
				const float hmax=easy?114.0f:160.0f;
				const float k=std::min(218.0f/gPortCover->w,hmax/gPortCover->h);
				float w=gPortCover->w*k,h=gPortCover->h*k;
				be->draw(gPortCover,X(38+(218-w)/2),X(103+(hmax-h)/2),X(w),X(h),Color(1,1,1,1));
			}
			const char* state=gRpgPaused?"Paused":easy && gRpgPhase=="copying"?"Copying runtime":easy && gRpgPhase=="downloading"?"Downloading runtime":easy && gRpgPhase=="verifying"?"Verifying checksum":easy && gRpgPhase=="installing"?"Installing runtime":easy && gRpgPhase=="starting"?"Starting game...":easy && gRpgPhase=="failed"?"Game could not start":"Game running";
			text(fit(lang::tr(state),true,25,stateWidth),true,25,x,110,p.ink);
			if(easy && !gRpgRuntime.empty()) text(fit(lang::tr(gRpgRuntime),false,17,stateWidth),false,17,x,140,p.accent);
			char elapsed[32];
			snprintf(elapsed,sizeof elapsed,"%02d:%02d:%02d",gPortSeconds/3600,(gPortSeconds/60)%60,gPortSeconds%60);
			text("Play time",false,18,x,164,p.muted);
			text(elapsed,true,28,x,190,p.accent);
			const int bx=(vmu || gPortCover)?475:350;
			text("Battery",false,18,bx,164,p.muted);
			text(gPortBattery>=0?std::to_string(gPortBattery)+"%":"--",true,28,bx,190,p.ink);
			if(easy) {
				text("State slot",true,22,24,239,p.ink);
				text("F + < / >",false,15,24,269,p.muted);
				for(int i=0;i<5;i++) {
					float sx=194+i*86;
					bool on=gSaSlot==i+1;
					box(on?"pick":"slot",on,sx,237,80,52);
					Color fg=on?p.onPick:p.ink;
					auto num=std::to_string(i+1);
					float nw=text(num,true,29,0,0,fg,false,0,true);
					text(num,true,29,sx+40-nw/2,248,fg);
				}
			} else wrapped("Save in the game before quitting.",17,x,252,590-x,1,p.muted);
		} else if (gRpgMenu) {
			if (gRpgRow>=0 && gRpgRow<int(pgRpgChoices.size())) {
				const auto& c=pgRpgChoices[gRpgRow];
				text(fit(lang::tr(c.label),true,23,552),true,23,36,103,p.accent);
				wrapped(lang::tr(c.help),20,36,145,568,4,p.ink);
			}
		} else {
			const char* status=gRpgPaused?"Paused":gRpgPhase=="preflight"?"Checking scripts...":gRpgPhase=="starting"?"Starting game...":gRpgPhase=="retry"?"Trying another Ruby runtime...":gRpgPhase=="restart"?"Restarting game...":gRpgPhase=="failed"?"Game could not start":"Game running";
			text(fit(lang::tr(status),true,25,550),true,25,38,110,p.ink);
			if (!gRpgRuntime.empty()) text(fit(gRpgRuntime,false,20,550),false,20,38,151,p.accent);
			wrapped(gRpgDirty?"Settings saved. Apply / restart to use them.":"Save in the game. Settings apply next launch.",17,38,194,552,3,p.muted);
		}
		static const char* const pauseIcon[12]={"............","..###..###..","..###..###..","..###..###..","..###..###..","..###..###..","..###..###..","..###..###..","..###..###..","..###..###..","..###..###..","............"};
		static const char* const restartIcon[12]={"....####....","..##....##..",".##......##.","##........#.","##..........","##..........","##......####",".##.....####","..##.....###","....####..##","............","............"};
		const char* const* icons[]={pauseIcon,IC_LIST,restartIcon,IC_EXIT,IC_KEY};
		const char* labels[]={gRpgPaused?"Resume":"Pause","Menu","Restart","Quit","Keyboard"};
		const char* shortcuts[]={"F + A","F + X","F + SELECT","F + START","Tap"};
		if(easy) {
			for(int i=0;i<5;i++) {
				const float x=18+i*122,w=114,y=300;
				const bool on=gFlash==i || (i==3 && gSaFast);
				box(on?"pick":"slot",on,x,y,w,120);
				Color fg=on?p.onPick:(i==4?Color::hex(0xff8a96):p.ink);
				int k=std::max(1,int(std::lround(3*s)));
				float ix=std::round(X(x+w/2)-6*k),iy=std::round(X(y+16));
				static const char* const fpsIcon[12]={"............",".........##.",".........##.",".........##.",".....##..##.",".....##..##.",".....##..##.",".##..##..##.",".##..##..##.",".##..##..##.","############","............"};
				const bool saturn=gSysId=="saturn";
				const auto icon=saturn&&!gSaYab&&i==3?fpsIcon:GTILES[i].icon;
				for(int r=0;r<12;r++) for(int c=0;c<12;c++) if(icon[r][c]=='#') be->fill(ix+c*k,iy+r*k,float(k),float(k),fg);
				auto label=fit(saturn&&!gSaYab&&i==3?"FPS":lang::tr("Second screen (RetroArch games)",GTILES[i].label),true,19,w-8);
				float tw=text(label,true,19,0,0,fg,false,0,true);
				text(label,true,19,x+(w-tw)/2,y+60,fg);
				std::string keys=gSaYab&&i==2?"F":saturn&&i==0?"F + R2":saturn&&i==1?"F + L2":saturn&&i==3?"F + L1":GTILES[i].keys;
				float sw=text(keys,false,14,0,0,fg,false,0,true);
				text(keys,false,14,x+(w-sw)/2,y+90,fg);
			}
			wrapped("Touch a tile or use F shortcuts.",16,22,438,596,2,p.muted);
			gamePanelEnd();
            if(keepDashboard) saMenuFrame(1-gScreen);
			return;
		}
		const bool keyboard=mkxpKeyboardAvailable();
		for(int slot=0;slot<rpgPanelSlotCount(port,keyboard);slot++) {
			const int i=rpgPanelSlotAction(slot,port,keyboard);
			const float w=rpgPanelSlotWidth(port,keyboard);
			const float x=18+slot*rpgPanelSlotStep(port,keyboard);
			bool on=gFlash==i || (i==1 && gRpgMenu) || (i==0 && gRpgPaused);
			box(on?"pick":"slot",on,x,300,w,120);
			Color fg=on?p.onPick:(i==3?Color::hex(0xff8a96):p.ink);
			int k=std::max(1,int(std::lround(3*s)));
			float ix=std::round(X(x+w/2)-6*k), iy=std::round(X(314));
			for(int r=0;r<12;r++) for(int c=0;c<12;c++) if(icons[i][r][c]=='#') be->fill(ix+c*k,iy+r*k,float(k),float(k),fg);
			std::string label=fit(lang::tr(labels[i]),true,20,w-10);
			float tw=text(label,true,20,0,0,fg,false,0,true);
			text(label,true,20,x+(w-tw)/2,364,fg);
			float sw=text(shortcuts[i],false,15,0,0,fg,false,0,true);
			text(shortcuts[i],false,15,x+(w-sw)/2,394,fg);
		}
		if(port || easy) wrapped("Touch a tile or use F shortcuts.",16,22,438,596,2,p.muted);
		else if (gRpgMenu) wrapped("Settings apply next launch.",16,22,438,596,2,p.muted);
		gamePanelEnd();
		if (gRpgMenu && gRpgTopMenu) rpgMenuFrame(1-gScreen);
	}

	void Settings::gameFrame()
	{
		if(swanMenuActive()) { swanMenuFrame(); return; }
		if (rpg::isSystem(gSysId) || gSysId=="ports" || gSysId=="psp" || gSysId=="dreamcast" || (gSysId=="duckstation" || gSysId=="saturn")) { rpgPanelFrame(); return; }
		SPal p = pal(light);
		int state;
		std::string game;
		unsigned total = 0, got = 0;
		struct Row { std::string title, desc, badge; long long when; unsigned points; };
		std::vector<Row> rows;
		std::string rpText;
		std::vector<RaWatch::Near> nearList;
		{
			std::lock_guard<std::mutex> l(raw->mu);
			gSeen = raw->gen;
			state = raw->state;
			game = raw->game;
			total = (unsigned)raw->all.size();
			for (auto& a : raw->all)
			{
				auto u = raw->unlocked.find(a.id);
				if (u == raw->unlocked.end()) continue;
				got++;
				rows.push_back({ a.title, a.desc, a.badge, u->second, a.points });
			}
			std::sort(rows.begin(), rows.end(), [](const Row& a, const Row& b) { return a.when > b.when; });
			rpText = raw->rp;
			nearList = raw->nearest;
			// with achievements close to done (the emulator's measured progress): the latest unlock, then the closest
			if (rows.size() > (nearList.empty() ? 2u : 1u)) rows.resize(nearList.empty() ? 2 : 1);
			for (auto& r : rows) raw->wantBadge(raw, r.badge);
		}
		gamePanelBegin(gScreen);
		box("screen", false, 0, 0, 640, 480);
		if (gCombinedOpen) { combinedPanelFrame(p); gamePanelEnd(); return; }
		if (gKeysOpen) { gameKeysFrame(p); gamePanelEnd(); return; }
		if (gMouseOpen && vmouse) { gameMouseFrame(p); gamePanelEnd(); return; }	// (the panel is the keyboard while it is open)
		if (gAchOpen) { gameAchFrame(p); gamePanelEnd(); return; }	// (and the achievements list while it is)
		bool pk = companion && companion->active();
		if (gbaPanel.pagesShown())
		{
			gbaPanel.draw();
			gamePanelEnd();
			return;
		}
		bool gc = !pk && gameComp && gameComp->active();
		if (gc && gcView != GC_GAME)
		{
			gcRender(p);
			gcTabs(p);
			gamePanelEnd();
			return;
		}
		// ---- the header: the game, the system
		box("bubble", false, 18, 14, 604, 54);
		std::string sys = fit(gSystem, true, 17, 200);
		float sw = text(sys, true, 17, 0, 0, p.muted, false, 0, true);
		const float sysEnd = compOn() ? 574 : 602;	// (the companion's icon at the header's right end)
		if (rpText.empty())
		{
			text(sys, true, 17, sysEnd - sw, 31, p.muted);
			text(fit(gTitle, true, 22, sysEnd - 62 - sw), true, 22, 38, 28, p.ink);
		}
		else
		{
			// the game's rich presence under its name (RetroAchievements, any game with a script: "Lv 23, Viridian Forest")
			text(sys, true, 15, sysEnd - sw * 15 / 17, 20, p.muted);
			text(fit(gTitle, true, 19, sysEnd - 62 - sw), true, 19, 38, 18, p.ink);
			text(fit(rpText, false, 15, 564), false, 15, 38, 44, p.accent);
		}
		// ---- the achievements (or, after a tap on them, the save states)
		if (gStates) gameStatesFrame(p);
		else {
		box("slot", false, 18, 80, 604, 206);
		if (gSysId != "scummvm" && !gStateBase.empty() && gTouch)
		{
			float hw = text("Tap: save states", false, 13, 0, 0, p.muted, false, 0, true);
			text("Tap: save states", false, 13, 600 - hw, 264, p.muted);
		}
		text("Latest achievements", true, 15, 40, 96, p.muted, true, 1.2f);
		// the List button: the game's whole list in the panel (a touch panel's: the buttons are the game's)
		float countRight = 600;
		gAchBtnW = 0;
		if (gTouch)
		{
			const std::string lb = lang::tr("All achievements");
			const float lw = text(lb, true, 15, 0, 0, p.accent, false, 0, true);
			gAchBtnW = lw + 28 + 18; gAchBtnX = 606 - gAchBtnW;
			box("bubble", false, gAchBtnX, 86, gAchBtnW, 30);
			int k = std::max(1, (int)std::lround(1 * s));
			float ix = std::round(X(gAchBtnX + 12)), iy = std::round(X(95));
			for (int r = 0; r < 12; r++)
				for (int c = 0; c < 12; c++)
					if (IC_LIST[r][c] == '#') be->fill(ix + c * k, iy + r * k, (float)k, (float)k, p.accent);
			{ AsNamed named(*this); text(lb, true, 15, gAchBtnX + 30, 93, p.accent); }
			countRight = gAchBtnX - 12;
		}
		if (state == 2 && total)
		{
			std::string v = std::to_string(got) + " / " + std::to_string(total);
			float vw = text(v, true, 15, 0, 0, p.muted, false, 0, true);
			text(v, true, 15, countRight - vw, 96, p.accent);
			float bx = 40, bw = 560, by = 122;
			be->fill(X(bx), X(by), X(bw), X(10), p.line);
			be->fill(X(bx + 2), X(by + 2), X((bw - 4) * got / total), X(6), p.accent);
			if (rows.empty() && nearList.empty()) text("None unlocked yet. Good luck!", false, 18, 40, 150, p.muted);
			for (size_t i = 0; i < rows.size(); i++)
			{
				float y = 146 + i * 66;
				auto& r = rows[i];
				// the badge: its picture when cached, else a tile with a star
				rnds::TexPtr tex;
				auto bi = gBadges.find(r.badge);
				if (bi != gBadges.end()) tex = bi->second;
				else
				{
					bool ready = false;
					{ std::lock_guard<std::mutex> l(raw->mu); auto b = raw->badgeReady.find(r.badge); ready = b != raw->badgeReady.end() && b->second; }
					if (ready)
					{
						rnds::Bitmap b = rnds::decodeFile(raw->badgeDir + "/" + r.badge + ".png");
						if (!b.empty()) { tex = be->upload(b, true); gBadges[r.badge] = tex; }
					}
				}
				box("bubble", false, 40, y, 56, 56);
				if (tex) be->draw(tex, X(43), X(y + 3), X(50), X(50), Color(1, 1, 1, 1));
				else text("*", true, 30, 58, y + 10, p.accent);
				// when: "just now", "12 min ago", today's time, or the date
				char w[40];
				long long age = (long long)time(nullptr) - r.when;
				if (age < 60) snprintf(w, sizeof w, "just now");
				else if (age < 3600) snprintf(w, sizeof w, "%lld min ago", age / 60);
				else
				{
					time_t tt = (time_t)r.when, nt = time(nullptr);
					struct tm a, b;
					localtime_r(&tt, &a); localtime_r(&nt, &b);
					if (a.tm_yday == b.tm_yday && a.tm_year == b.tm_year) strftime(w, sizeof w, "today %H:%M", &a);
					else strftime(w, sizeof w, "%d %b %Y", &a);
				}
				float ww = text(w, false, 15, 0, 0, p.muted, false, 0, true);
				text(w, false, 15, 600 - ww, y + 6, p.muted);
				text(fit(r.title, true, 19, 480 - ww), true, 19, 110, y + 4, p.ink);
				text(fit(r.desc, false, 15, 490), false, 15, 110, y + 32, p.muted);
			}
		}
		// the achievements closest to done, with their progress ("34/50"), under the latest unlock
		if ((state == 2 && total) || !nearList.empty())
		{
			float y0 = state == 2 && total ? 146 + rows.size() * 66 : 112;
			for (size_t i = 0; i < nearList.size() && y0 + 56 <= 286; i++, y0 += 58)
			{
				auto& n = nearList[i];
				text(lang::tr("Second screen (RetroArch games)", "Next"), true, 15, 40, y0 + 4, p.muted);
				float mw = text(n.measured, true, 17, 0, 0, p.accent, false, 0, true);
				text(n.measured, true, 17, 600 - mw, y0 + 2, p.accent);
				text(fit(n.title, true, 19, 470 - mw), true, 19, 110, y0 + 2, p.ink);
				be->fill(X(110), X(y0 + 32), X(490), X(8), p.line);
				be->fill(X(111), X(y0 + 33), X(488.0f * std::min(100u, n.percent) / 100), X(6), p.accent);
			}
		}
		if (gSysId!="scummvm" && !(state == 2 && total) && nearList.empty())
		{
			const char* msg = state == 0 ? (raw->fromBlock ? "Waiting for the emulator..." : "Waiting for RetroArch...") : state == 1 ? "Looking the game up..." :
				state == 3 ? "This game has no achievements." :
				state == 4 ? "RetroAchievements is off, or its login failed: check the account in Settings > System > First-time setup." :
				"No connection to RetroAchievements: check Wi-Fi.";
			wrapped(msg, 18, 40, 130, 560, 3, p.muted);
		}
		}
		// ---- the tiles: RetroArch's commands by touch, and their buttons
		int ids[7];
		const int ntiles = gameTileIds(ids);
		const float tstep = ntiles == 7 ? 87 : (ntiles == 6 ? 102 : 122);
		const float tw = ntiles == 7 ? 80 : (ntiles == 6 ? 96 : 114), left = 18;
		for (int n = 0; n < ntiles; ++n)
		{
			const int i = ids[n];
			float x = left + n * tstep, y = 300;
			bool on = i == 3 ? gLibretroFast : gFlash == i;
			box(on ? "pick" : "slot", on, x, y, tw, 120);
			Color fg = on ? p.onPick : (i == 4 ? Color::hex(light ? 0xc8303c : 0xff8a96) : p.ink);	// (Quit: a red that reads on either)
			int k = std::max(1, (int)std::lround(3 * s));
			float ix = std::round(X(x + tw / 2) - 6 * k), iy = std::round(X(y + 16));
			for (int r = 0; r < 12; r++)
				for (int c = 0; c < 12; c++)
					if (i == 6 ? ((r == 1 || r == 10) && c >= 3 && c <= 8) ||
					((c == 2 || c == 9) && r >= 2 && r <= 9) || (r <= 4 && r >= 2 && (c == 5 || c == 6)) :
					GTILES[i].icon[r][c] == '#') be->fill(ix + c * k, iy + r * k, (float)k, (float)k, fg);
			// (the document's own translation for this panel: its "Fast" is fast-forward, the settings' is speed)
			std::string lb = i == 6 ? (lang::current().code == "ko" ? "마우스" : "Mouse") :
				(i == 5 && combinedTile() ? (lang::current().code=="ko"?"조작판":"Controls") : i == 5 && gSysId=="scummvm" ? (lang::current().code=="ko"?"키보드":"Keyboard") :
					lang::tr("Second screen (RetroArch games)", GTILES[i].label));
			float point = 19;
			float lw = text(lb, true, point, 0, 0, fg, false, 0, true);
			while (lw > tw - 14 && point > 11) {
				--point;
				lw = text(lb, true, point, 0, 0, fg, false, 0, true);
			}
			if (lw > tw - 14) {
				lb = fit(lb,true,point,tw-14);
				lw = text(lb, true, point, 0, 0, fg, false, 0, true);
			}
			std::string kk = i == 6 ? "" : GTILES[i].keys;
			const float lh = M ? M->ascent(point) + M->descent(point) : point;
			const float kh = kk.empty() ? 0 : (R ? R->ascent(14) + R->descent(14) : 14);
			const float gap = kk.empty() ? 0 : 5;
			const float top = y + (56 + 116 - lh - gap - kh) / 2;
			text(lb, true, point, x + (tw - lw) / 2, top, fg);
			const float kw = text(kk, false, 14, 0, 0, p.muted, false, 0, true);
			text(kk, false, 14, x + (tw - kw) / 2, top + lh + gap, on ? p.onPickAccent : p.muted);
		}
		std::string hint = gTouch ? "Tap a tile, or hold F with the button under it" : "Hold F with the button under each tile";
		float hw = text(hint, false, 15, 0, 0, p.muted, false, 0, true);
		text(hint, false, 15, 320 - hw / 2, 438, p.muted);
		if (compOn()) compIcon();
		gamePanelEnd();
	}

	// ---- the game panel's drawing bits (the game companion's pages): numbers, chips, bars, the pager. Banana's look:
	// the game panel's boxes, Pixelify Sans, the theme's colours
	namespace
	{
		const uint32_t HP_GREEN = 0x58d068, HP_YELLOW = 0xf8c030, HP_RED = 0xf05848;
	}

	// numbers a character at a time (HP and PP change all the time: one cached texture for each digit, not each value)
	float Settings::num(const std::string& t, float size, float x, float top, const Color& c, bool measureOnly)
	{
		float w = 0;
		for (char ch : t)
		{
			std::string one(1, ch);
			if (ch == ' ') { w += size * 0.3f; continue; }
			w += text(one, true, size, x + w, top, c, false, 0, measureOnly);
		}
		return w;
	}

	void Settings::sprite(const char* const* rows, int h, float x, float y, int k, const std::function<Color(char)>& colour)
	{
		float x0 = std::round(X(x)), y0 = std::round(X(y));
		for (int r = 0; r < h; r++)
			for (int c = 0; rows[r][c]; c++)
				if (rows[r][c] != '.') be->fill(x0 + c * k, y0 + r * k, (float)k, (float)k, colour(rows[r][c]));
	}

	float Settings::chip(const std::string& label, uint32_t rgb, float x, float y, bool measureOnly)
	{
		float w = text(label, true, 12, 0, 0, Color(1, 1, 1, 1), true, 0.5f, true) + 14;
		if (measureOnly) return w;
		be->fill(std::round(X(x)), std::round(X(y)), std::round(X(w)), std::round(X(20)), Color::hex(rgb));
		be->fill(std::round(X(x)), std::round(X(y + 18)), std::round(X(w)), std::round(X(2)), Color(0, 0, 0, 0.25f));	// (its pixel shadow)
		text(label, true, 12, x + 7, y + 4, Color(1, 1, 1, 1), true, 0.5f);
		return w;
	}

	void Settings::hpBar(int hp, int maxHp, float x, float y, float w, uint32_t rgb)
	{
		SPal p = pal(light);
		be->fill(std::round(X(x)), std::round(X(y)), std::round(X(w)), std::round(X(10)), p.line);
		if (maxHp <= 0 || hp <= 0) return;
		float f = std::min(1.0f, (float)hp / maxHp);
		if (!rgb) rgb = f > 0.5f ? HP_GREEN : f > 0.2f ? HP_YELLOW : HP_RED;
		be->fill(std::round(X(x + 2)), std::round(X(y + 2)), std::max(1.0f, std::round(X((w - 4) * f))), std::round(X(6)), Color::hex(rgb));
	}

	// ---- the pager (the game companion's long pages)

	namespace
	{
		const char* const PX_PREV[9] = { "....#", "...##", "..###", ".####", "#####", ".####", "..###", "...##", "....#" };
		const char* const PX_NEXT[9] = { "#....", "##...", "###..", "####.", "#####", "####.", "###..", "##...", "#...." };
	}

	void Settings::pager(const SPal& p, int page, int pages, const std::string& left)
	{
		// the left text and the page in a box; back and on as two buttons at its right, each its whole box to tap
		// (pagerStep), greyed at the first and the last page
		bool paged = pages > 1;
		box("slot", false, 18, 372, paged ? 392 : 604, 40);
		if (!left.empty()) text(fit(left, false, 15, paged ? 280 : 560), false, 15, 34, 384, p.muted);
		if (!paged) return;
		std::string pg = std::to_string(page + 1) + " / " + std::to_string(pages);
		num(pg, 16, 394 - num(pg, 16, 0, 0, p.ink, true), 382, p.ink);
		pagerButtons(p, page, pages, PAGER);
	}

	const Settings::PagerButtons Settings::PAGER = { 418, 372, 98, 40, 8 };

	void Settings::pagerButtons(const SPal& p, int page, int pages, const PagerButtons& b)
	{
		int k = std::max(1, (int)std::lround(2 * s));
		for (int i = 0; i < 2; i++)
		{
			bool on = i ? page < pages - 1 : page > 0;
			float bx = b.x + i * (b.w + b.gap);
			box("slot", false, bx, b.y, b.w, b.h);
			Color c = on ? p.accent : p.line;
			sprite(i ? PX_NEXT : PX_PREV, 9, bx + b.w / 2 - 2.5f * k / s, b.y + b.h / 2 - 4.5f * k / s, k, [&](char) { return c; });
		}
	}

	int Settings::pagerStep(float lx, float ly, const PagerButtons& b) const
	{
		if (ly < b.y - 4 || ly >= b.y + b.h + 6 || lx < b.x - 4) return 0;
		return lx < b.x + b.w + b.gap / 2 ? -1 : 1;
	}

	// ---- the game companion (gamecomp.h): the Pokémon companion's look for any GBA game with a definition. The whole
	// panel: the page's header (its title, "Reference" on a page of notes), its widgets in a box (paged when they don't
	// fit), the tab bar along the bottom (Battle only while the game is in a fight, when its definition can tell; a page
	// whose "when" is false greyed). The game's own colour marks what the theme's accent marks elsewhere. The companion
	// idea is PokeDaisy's (Lidor Itzhari).
	namespace
	{
		const float GC_X = 36, GC_W = 568, GC_TOP = 88;
		std::string gcLower(std::string t) { for (auto& c : t) c = (char)tolower((unsigned char)c); return t; }
		bool gcHpLike(const std::string& l)
		{
			std::string t = gcLower(l);
			return t == "hp" || t.find("health") != std::string::npos || t.find("life") != std::string::npos || t.compare(0, 3, "hp ") == 0;
		}
		std::string gcNum(double v)
		{
			char b[48];
			if (std::fabs(v - std::round(v)) < 1e-9 && std::fabs(v) < 1e15) snprintf(b, sizeof b, "%lld", (long long)std::llround(v));
			else snprintf(b, sizeof b, "%.1f", v);
			return b;
		}
		// the game's colour where it marks text on the panel's dark boxes: lightened when it is too dark to read there
		uint32_t gcInk(uint32_t rgb, bool lightTheme)
		{
			float r = (rgb >> 16 & 255) / 255.0f, g = (rgb >> 8 & 255) / 255.0f, b = (rgb & 255) / 255.0f;
			float l = 0.2126f * r + 0.7152f * g + 0.0722f * b;
			float k = lightTheme ? (l > 0.6f ? -0.45f : 0) : (l < 0.45f ? 0.45f - l : 0);
			auto ch = [&](float c) { float v = k >= 0 ? c + (1 - c) * k : c * (1 + k); return (uint32_t)std::lround(std::min(1.0f, std::max(0.0f, v)) * 255); };
			return ch(r) << 16 | ch(g) << 8 | ch(b);
		}
		std::vector<std::string> gcParas(const std::string& t)
		{
			std::vector<std::string> r;
			size_t a = 0, b;
			while ((b = t.find('\n', a)) != std::string::npos) { if (b > a) r.push_back(t.substr(a, b - a)); a = b + 1; }
			if (a < t.size()) r.push_back(t.substr(a));
			return r;
		}
	}

	int Settings::wrapLines(const std::string& t, float size, float width)
	{
		if (!R || t.empty()) return 0;
		rnds::TextStyle st;
		st.font = R; st.size = size;
		return std::max(1, (int)rnds::layoutWrap(rnds::utf8to32(t), st, (int)width).size());
	}

	std::string Settings::gcValue(const gcomp::Val& v, const std::string& enumName, const std::string& format) const
	{
		if (!v.ok) return "-";
		if (v.v.isStr) return v.v.s;
		double n = v.v.n;
		long long i = std::llround(n);
		const gcomp::Def* d = gameComp ? gameComp->game() : nullptr;
		if (!enumName.empty() && d) return d->enumLabel(enumName, (long)i);
		char b[64];
		if (format == "time60" || format == "secs")
		{
			long long sec = format == "time60" ? i / 60 : i;
			if (sec >= 3600) snprintf(b, sizeof b, "%lld:%02lld:%02lld", sec / 3600, sec / 60 % 60, sec % 60);
			else snprintf(b, sizeof b, "%lld:%02lld", sec / 60, sec % 60);
			return b;
		}
		if (format == "hex") { snprintf(b, sizeof b, "0x%llX", (unsigned long long)i); return b; }
		if (format == "pad2" || format == "pad3" || format == "pad6") { snprintf(b, sizeof b, "%0*lld", format[3] - '0', i); return b; }
		std::string t = gcNum(n);
		if (format == "thousands")
		{
			std::string r;
			bool neg = !t.empty() && t[0] == '-';
			std::string digits = neg ? t.substr(1) : t;
			for (size_t k = 0; k < digits.size(); k++) { if (k && (digits.size() - k) % 3 == 0) r += ','; r += digits[k]; }
			return (neg ? "-" : "") + r;
		}
		size_t at = format.find("{}");
		if (at != std::string::npos) return format.substr(0, at) + t + format.substr(at + 2);
		return t;
	}

	std::vector<Settings::GcBlock> Settings::gcBlocks(const gcomp::Page& pg, float width)
	{
		std::vector<GcBlock> out;
		const gcomp::Snapshot& sn = gameComp->snapshot();
		for (auto& w : pg.widgets)
		{
			if (w.when.set)
			{
				gcomp::Val on = gameComp->eval(w.when);
				if (!on.ok || !on.v.truthy()) continue;
			}
			switch (w.type)
			{
			case gcomp::Widget::NUMBER: case gcomp::Widget::TEXT_W: out.push_back({ &w, 0, 32 }); break;
			case gcomp::Widget::BAR: case gcomp::Widget::COUNT: out.push_back({ &w, 0, 48 }); break;
			case gcomp::Widget::FLAGS:
			{
				// chips in rows across the width
				float cx = 0, h = 26;
				for (auto& it : w.items)
				{
					if (it.empty()) continue;
					float cw = chip(it, 0, 0, 0, true);
					if (cx > 0 && cx + cw > width) { cx = 0; h += 26; }
					cx += cw + 6;
				}
				out.push_back({ &w, 0, h + (w.label.empty() ? 6 : 28) });
				break;
			}
			case gcomp::Widget::GRID:
			{
				int n = 0;
				for (auto& it : w.items) n += !it.empty();
				out.push_back({ &w, 0, (float)((n + 3) / 4) * 26 + (w.label.empty() ? 6 : 28) });
				break;
			}
			case gcomp::Widget::STATIC:
			{
				auto paras = gcParas(w.text);
				for (size_t i = 0; i < paras.size(); i++)
					out.push_back({ &w, (int)i, wrapLines(paras[i], 17, width) * 24.0f + 6 + (i == 0 && !w.label.empty() ? 24 : 0) });
				break;
			}
			case gcomp::Widget::KV:
				for (size_t i = 0; i < w.rows.size(); i++)
					out.push_back({ &w, (int)i, std::max(1, wrapLines(w.rows[i].second, 16, width * 0.6f)) * 22.0f + 8 + (i == 0 && !w.label.empty() ? 24 : 0) });
				break;
			case gcomp::Widget::LIST:
			{
				const auto& rows = w.listId < (int)sn.lists.size() ? sn.lists[w.listId] : std::vector<std::vector<gcomp::Val>>();
				out.push_back({ &w, -1, w.label.empty() ? (rows.empty() ? 30.0f : 4.0f) : (rows.empty() ? 54.0f : 26.0f) });
				for (size_t i = 0; i < rows.size(); i++) out.push_back({ &w, (int)i, 34 });
				break;
			}
			}
		}
		return out;
	}

	void Settings::gcBlock(const SPal& p, const GcBlock& b, float x, float y, float w)
	{
		const gcomp::Widget& wd = *b.w;
		const gcomp::Def& d = *gameComp->game();
		const gcomp::Snapshot& sn = gameComp->snapshot();
		Color acc = Color::hex(gcInk(d.accent, light));
		auto heading = [&](const std::string& l) { text(fit(l, true, 14, w), true, 14, x, y + 2, p.muted, true, 1.0f); };
		switch (wd.type)
		{
		case gcomp::Widget::NUMBER: case gcomp::Widget::TEXT_W:
		{
			gcomp::Val v = gameComp->eval(wd.value);
			std::string t = gcValue(v, wd.enumName, wd.format);
			bool digits = v.ok && !v.v.isStr && wd.enumName.empty();
			float vw = digits ? num(t, 19, 0, 0, p.ink, true) : text(fit(t, true, 19, w * 0.6f), true, 19, 0, 0, p.ink, false, 0, true);
			if (digits) num(t, 19, x + w - vw, y + 4, v.ok ? p.ink : p.muted);
			else text(fit(t, true, 19, w * 0.6f), true, 19, x + w - vw, y + 4, v.ok ? p.ink : p.muted);
			text(fit(wd.label, false, 17, w - vw - 16), false, 17, x, y + 6, p.muted);
			be->fill(std::round(X(x)), std::round(X(y + 30)), std::round(X(w)), std::max(1.0f, std::round(X(1))), p.line);
			break;
		}
		case gcomp::Widget::BAR: case gcomp::Widget::COUNT:
		{
			gcomp::Val v = gameComp->eval(wd.value);
			gcomp::Val m = gameComp->eval(wd.type == gcomp::Widget::BAR ? wd.max : wd.total);
			double a = v.ok ? v.v.num() : 0, z = m.ok ? m.v.num() : 0;
			if (wd.type == gcomp::Widget::COUNT && wd.bits && v.ok) a = __builtin_popcount((uint32_t)(int64_t)a);
			std::string t = (v.ok ? gcNum(a) : "-") + " / " + (m.ok ? gcNum(z) : "-");
			float vw = num(t, 16, 0, 0, p.ink, true);
			num(t, 16, x + w - vw, y + 2, v.ok ? p.ink : p.muted);
			text(fit(wd.label, false, 17, w - vw - 16), false, 17, x, y + 2, p.muted);
			uint32_t rgb = wd.color ? wd.color : wd.type == gcomp::Widget::BAR && gcHpLike(wd.label) ? 0 : d.accent;
			if (wd.type == gcomp::Widget::COUNT) rgb = wd.color ? wd.color : d.accent;
			hpBar(v.ok ? (int)std::lround(std::min(a, 1e9)) : 0, m.ok ? (int)std::lround(std::min(z, 1e9)) : 0, x, y + 28, w, rgb);
			break;
		}
		case gcomp::Widget::FLAGS: case gcomp::Widget::GRID:
		{
			float yy = y;
			if (!wd.label.empty()) { heading(wd.label); yy += 24; }
			gcomp::Val v = gameComp->eval(wd.value);
			uint32_t bits = v.ok ? (uint32_t)(int64_t)v.v.num() : 0;
			if (wd.invert) bits = ~bits;
			float cx = 0;
			int k = 0;
			int sq = std::max(1, (int)std::lround(12 * s));
			for (size_t i = 0; i < wd.items.size() && i < 32; i++)
			{
				const std::string& it = wd.items[i];
				if (it.empty()) continue;
				bool on = v.ok && (bits >> i & 1);
				if (wd.type == gcomp::Widget::GRID)
				{
					float gx = x + (k % 4) * (w / 4), gy = yy + (k / 4) * 26;
					be->fill(std::round(X(gx)), std::round(X(gy + 4)), (float)sq, (float)sq, on ? acc : p.line);
					text(fit(it, false, 15, w / 4 - 24), false, 15, gx + 18, gy + 2, on ? p.ink : p.muted);
					k++;
					continue;
				}
				float cw = chip(it, 0, 0, 0, true);
				if (cx > 0 && cx + cw > w) { cx = 0; yy += 26; }
				chip(it, on ? d.accent : 0x4a4a52, x + cx, yy);
				cx += cw + 6;
			}
			break;
		}
		case gcomp::Widget::STATIC:
		{
			auto paras = gcParas(wd.text);
			float yy = y;
			if (b.part == 0 && !wd.label.empty()) { heading(wd.label); yy += 24; }
			if (b.part >= 0 && b.part < (int)paras.size()) wrapped(paras[b.part], 17, x, yy, w, 0, p.ink);
			break;
		}
		case gcomp::Widget::KV:
		{
			float yy = y;
			if (b.part == 0 && !wd.label.empty()) { heading(wd.label); yy += 24; }
			if (b.part >= 0 && b.part < (int)wd.rows.size())
			{
				text(fit(wd.rows[b.part].first, true, 16, w * 0.38f), true, 16, x, yy + 2, acc);
				wrapped(wd.rows[b.part].second, 16, x + w * 0.4f, yy, w * 0.6f, 0, p.ink);
			}
			break;
		}
		case gcomp::Widget::LIST:
		{
			const auto& rows = wd.listId < (int)sn.lists.size() ? sn.lists[wd.listId] : std::vector<std::vector<gcomp::Val>>();
			if (b.part < 0)
			{
				float yy = y;
				if (!wd.label.empty()) { heading(wd.label); yy += 24; }
				if (rows.empty()) text(sn.seen ? "None right now." : "-", false, 16, x, yy + 4, p.muted);
				break;
			}
			if (b.part >= (int)rows.size()) break;
			const auto& row = rows[b.part];
			be->fill(std::round(X(x)), std::round(X(y + 5)), std::round(X(3)), std::round(X(20)), acc);	// (a row to open)
			be->fill(std::round(X(x)), std::round(X(y + 31)), std::round(X(w)), std::max(1.0f, std::round(X(1))), p.line);
			x += 12; w -= 12;
			// the name (the first field), then up to three others at the right, each "label value"
			float right = x + w - 4;
			for (int f = std::min((int)wd.fields.size(), 4) - 1; f >= 1; f--)
			{
				const gcomp::Field& fd = wd.fields[f];
				std::string v = gcValue(row[f], fd.enumName, fd.format);
				bool digits = row[f].ok && !row[f].v.isStr && fd.enumName.empty();
				float vw = digits ? num(v, 16, 0, 0, p.ink, true) : text(fit(v, true, 16, 120), true, 16, 0, 0, p.ink, false, 0, true);
				if (digits) num(v, 16, right - vw, y + 6, p.ink); else text(fit(v, true, 16, 120), true, 16, right - vw, y + 6, p.ink);
				std::string l = fit(fd.label, false, 14, 90);
				float lw = text(l, false, 14, 0, 0, p.muted, false, 0, true);
				text(l, false, 14, right - vw - 6 - lw, y + 8, p.muted);
				right -= vw + lw + 22;
			}
			std::string nm = gcValue(row[0], wd.fields[0].enumName, wd.fields[0].format);
			text(fit(nm, true, 17, std::max(40.0f, right - x - 8)), true, 17, x + 2, y + 6, p.ink);
			gcHits.push_back({ y, y + 32, wd.listId, b.part });
			break;
		}
		}
	}

	void Settings::gcRowView(const SPal& p)
	{
		// a list's row in full: every field, one a line
		const gcomp::Def& d = *gameComp->game();
		const gcomp::Snapshot& sn = gameComp->snapshot();
		const gcomp::Widget* lw = nullptr;
		for (auto& w : d.pages[gcView].widgets) if (w.type == gcomp::Widget::LIST && w.listId == gcList) lw = &w;
		if (!lw || gcList >= (int)sn.lists.size() || gcRow >= (int)sn.lists[gcList].size()) { gcList = gcRow = -1; return; }
		const auto& row = sn.lists[gcList][gcRow];
		box("bubble", false, 18, 14, 604, 54);
		std::string nm = gcValue(row[0], lw->fields[0].enumName, lw->fields[0].format);
		text(fit(nm, true, 22, 420), true, 22, 36, 28, p.ink);
		std::string back = "Tap: back";
		float bw = text(back, false, 15, 0, 0, p.muted, false, 0, true);
		text(back, false, 15, 504 - bw, 32, p.muted);
		gcMenuButton(p);
		box("bubble", false, 18, 76, 604, 336);
		float y = GC_TOP;
		for (size_t f = lw->fields.size() > 1 ? 1 : 0; f < lw->fields.size() && y + 32 <= 404; f++)
		{
			const gcomp::Field& fd = lw->fields[f];
			std::string v = gcValue(row[f], fd.enumName, fd.format);
			bool digits = row[f].ok && !row[f].v.isStr && fd.enumName.empty();
			float vw = digits ? num(v, 19, 0, 0, p.ink, true) : text(fit(v, true, 19, GC_W * 0.6f), true, 19, 0, 0, p.ink, false, 0, true);
			if (digits) num(v, 19, GC_X + GC_W - vw, y + 4, p.ink); else text(fit(v, true, 19, GC_W * 0.6f), true, 19, GC_X + GC_W - vw, y + 4, p.ink);
			text(fit(fd.label, false, 17, GC_W - vw - 16), false, 17, GC_X, y + 6, p.muted);
			be->fill(std::round(X(GC_X)), std::round(X(y + 30)), std::round(X(GC_W)), std::max(1.0f, std::round(X(1))), p.line);
			y += 34;
		}
	}

	void Settings::gcRender(const SPal& p)
	{
		const gcomp::Def& d = *gameComp->game();
		const gcomp::Snapshot& sn = gameComp->snapshot();
		gcHits.clear();
		if (gcView < 0 || gcView >= gcomp::NUM_PAGES) gcView = gcomp::P_STATUS;
		if (gcView == gcomp::P_BATTLE && d.pages[gcView].when.set && !gameComp->pageOn(gcView)) { gcView = gcomp::P_STATUS; gcList = gcRow = -1; }
		gameComp->want(gcView, gcList);
		const gcomp::Page& pg = d.pages[gcView];
		if (gcRow >= 0) { gcRowView(p); if (gcRow >= 0) return; }
		// ---- the header: the page, the game; "Reference" on a page of notes
		box("bubble", false, 18, 14, 604, 54);
		float rw = 0;
		if (pg.reference)
		{
			rw = chip("Reference", 0x6a6a74, 0, 0, true);
			chip("Reference", 0x6a6a74, 504 - rw, 30);
			rw += 12;
		}
		else
		{
			std::string g = fit(d.title, true, 15, 260);
			rw = text(g, true, 15, 0, 0, p.muted, false, 0, true);
			text(g, true, 15, 504 - rw, 32, Color::hex(gcInk(d.accent, light)));
			rw += 12;
		}
		text(fit(pg.title, true, 22, 468 - rw), true, 22, 36, 28, p.ink);
		gcMenuButton(p);
		// ---- the page
		bool live = !pg.reference;
		if (live && !sn.seen)
		{
			box("bubble", false, 18, 76, 604, 336);
			// one sentence with its placeholder, looked up as that (a line joined with the error has no line of its own)
			std::string why = "Waiting for the game...";
			if (!sn.error.empty())
			{
				why = lang::tr("RetroArch can't read the game's memory with this emulator: %s");
				size_t at = why.find("%s");
				if (at != std::string::npos) why.replace(at, 2, sn.error);
				else why += sn.error;
			}
			wrapped(why, 18, 40, 96, 560, 4, p.muted);
			return;
		}
		if (pg.when.set && !gameComp->pageOn(gcView))
		{
			box("bubble", false, 18, 76, 604, 336);
			wrapped("Nothing here right now: this page fills in when the game gets to it.", 18, 40, 96, 560, 3, p.muted);
			return;
		}
		std::vector<GcBlock> blocks = gcBlocks(pg, GC_W);
		// in screens: all of it when it fits the box, else as much as fits above the pager each time
		const float full = 404 - GC_TOP, paged = 360 - GC_TOP;
		float total = 0;
		for (auto& b : blocks) total += b.h + 6;
		std::vector<int> starts = { 0 };
		if (total > full)
		{
			float h = 0;
			for (size_t i = 0; i < blocks.size(); i++)
			{
				if (h > 0 && h + blocks[i].h > paged) { starts.push_back((int)i); h = 0; }
				h += blocks[i].h + 6;
			}
		}
		gcScreens = (int)starts.size();
		gcScreen = std::max(0, std::min(gcScreen, gcScreens - 1));
		box("bubble", false, 18, 76, 604, gcScreens > 1 ? 290 : 336);
		size_t from = starts[gcScreen], to = gcScreen + 1 < gcScreens ? starts[gcScreen + 1] : blocks.size();
		float y = GC_TOP, bottom = (gcScreens > 1 ? 360 : 404);
		for (size_t i = from; i < to; i++)
		{
			if (y + std::min(blocks[i].h, 24.0f) > bottom) break;
			gcBlock(p, blocks[i], GC_X, y, GC_W);
			y += blocks[i].h + 6;
		}
		if (gcScreens > 1) pager(p, gcScreen, gcScreens, "");
	}

	int Settings::gcAudit(const std::function<void(const std::string&)>& log)
	{
		if (!gameComp || !gameComp->active()) return 0;
		const gcomp::Def& d = *gameComp->game();
		std::string f = d.file.substr(d.file.find_last_of('/') + 1);
		int issues = 0;
		SPal p = pal(light);
		for (int i = 0; i < gcomp::NUM_PAGES; i++)
		{
			gcView = i; gcScreen = 0; gcList = gcRow = -1;
			gamePanelBegin(gScreen);
			gcRender(p);
			gcTabs(p);
			gamePanelEnd();
			const gcomp::Page& pg = d.pages[i];
			char b[256];
			if (gcScreens > 2) { snprintf(b, sizeof b, "%s %s: %d screens", f.c_str(), gcomp::pageIdName(i), gcScreens); log(b); issues++; }
			if (pg.tab.empty() && text(pg.title, true, 13, 0, 0, Color(1, 1, 1, 1), true, 0.5f, true) > 604.0f / 8 - 6)
			{ snprintf(b, sizeof b, "%s %s: the title \"%s\" is too long for its tab (give \"tab\")", f.c_str(), gcomp::pageIdName(i), pg.title.c_str()); log(b); issues++; }
			size_t chars = 0;
			for (auto& w : pg.widgets) { chars += w.text.size(); for (auto& r : w.rows) chars += r.second.size(); for (auto& it : w.items) chars += it.size(); }
			if (pg.reference && chars < 60) { snprintf(b, sizeof b, "%s %s: a reference page with %zu characters", f.c_str(), gcomp::pageIdName(i), chars); log(b); issues++; }
		}
		gcView = gcomp::P_STATUS;
		return issues;
	}

	void Settings::gcMenuButton(const SPal& p)
	{
		// Menu at the header's right end, where the menu's icon is (the same spot switches back)
		box("pick", true, 516, 20, 100, 42);
		const float mw = text("Menu", true, 17, 0, 0, p.onPick, false, 0, true);
		text("Menu", true, 17, 566 - mw / 2, 31, p.onPick);
	}

	void Settings::gcTabs(const SPal& p)
	{
		// the tab bar: the seven pages (Battle only in a fight when the game can tell); the menu is the corner's Menu
		const gcomp::Def& d = *gameComp->game();
		box("bubble", false, 18, 424, 604, 46);
		bool show[GC_TABS];
		int n = 0;
		for (int i = 0; i < GC_TABS; i++)
		{
			show[i] = i < gcomp::NUM_PAGES && d.pages[i].present && (i != gcomp::P_BATTLE || !d.pages[i].when.set || gameComp->pageOn(i));
			n += show[i];
		}
		float cell = 604.0f / n, cx = 18;
		Color acc = Color::hex(gcInk(d.accent, light));
		static const char* const GENERIC[gcomp::NUM_PAGES] = { "Status", "Detail", "Battle", "Map", "Bag", "Collect", "Progress" };
		for (int i = 0; i < GC_TABS; i++)
		{
			gcTabW[i] = 0;
			if (!show[i]) continue;
			bool on = gcView == i;
			bool grey = i < gcomp::NUM_PAGES && d.pages[i].when.set && !gameComp->pageOn(i);
			float size = n > 7 ? 13 : n > 6 ? 14 : 16;
			// the tab's own name, else the page's title when it fits, else what the page is
			std::string l = !d.pages[i].tab.empty() ? d.pages[i].tab : d.pages[i].title;
			if (i < gcomp::NUM_PAGES && d.pages[i].tab.empty() && text(l, true, size, 0, 0, p.ink, true, 0.5f, true) > cell - 6) l = GENERIC[i];
			l = fit(l, true, size, cell - 6);
			float w = text(l, true, size, 0, 0, p.ink, true, 0.5f, true);
			float tx = std::round(cx + cell / 2 - w / 2);
			text(l, true, size, tx, 438, on ? acc : grey ? p.line : p.muted, true, 0.5f);
			if (on) be->fill(std::round(X(tx)), std::round(X(458)), std::round(X(w)), std::round(X(3)), acc);
			gcTabX[i] = cx; gcTabW[i] = cell;
			cx += cell;
		}
	}
}
