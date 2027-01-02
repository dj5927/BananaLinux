#include "gbarun.h"
#include "library.h"
#include "lang.h"
#include "shelf_order.h"
#include "settings_defaults.h"
#include "rom_folders.h"
#include "rpg_projects.h"
#include "native3ds_projects.h"
#include "pinyin_initials.h"
#include "playtime.h"
#include "psp_icon.h"
#include "ctr_icon.h"
#include "theme.h"
#include "lang.h"
#include <algorithm>
#include <cerrno>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dirent.h>
#include <fstream>
#include <sstream>
#include <sys/stat.h>
#include <unistd.h>
#include <glob.h>
#include <map>
#include <mutex>
#include <unordered_map>
#include "../rnds/RndsRaster.h"
#include "../third_party/stb_image_write.h"
#include "../third_party/stb_image.h"

namespace banana
{
	static std::string trim(const std::string& s)
	{
		size_t a = s.find_first_not_of(" \t\r\n"), b = s.find_last_not_of(" \t\r\n");
		return a == std::string::npos ? "" : s.substr(a, b - a + 1);
	}

	static std::string lower(std::string s)
	{
		for (auto& c : s) c = (char)tolower((unsigned char)c);
		return s;
	}

	static bool exists(const std::string& p)
	{
		struct stat st;
		return !p.empty() && stat(p.c_str(), &st) == 0;
	}

	static std::string readLine(const std::string& path)
	{
		std::ifstream f(path);
		std::string s;
		std::getline(f, s);
		return trim(s);
	}

	// a name as the engine shows it: no file-name leftovers ("(USA, Europe)", "[!]", underscores), as ROCKNIXDS does
	static std::string cleanTitle(std::string t)
	{
		for (auto& c : t) if (c == '_') c = ' ';
		std::string r = trim(t);
		for (;;)
		{
			if (r.size() < 3) break;
			char e = r.back();
			char o = e == ')' ? '(' : (e == ']' ? '[' : 0);
			if (!o) break;
			size_t at = r.rfind(o);
			if (at == std::string::npos || at == 0) break;
			std::string rest = trim(r.substr(0, at));
			if (rest.empty()) break;
			r = rest;
		}
		return r.empty() ? trim(t) : r;
	}

	// FBNeo uses short set names as ROM filenames. Load the bundled title table only when
	// a scan first needs it, then release it at the end of the scan (including on RG DS Plus).
	// A missing table or unrecognised set must leave the existing filename fallback intact.
	static bool arcadeTitleSystem(const std::string& id)
	{
		return id == "fbneo" || id == "arcade" || id == "neogeo" ||
			id == "cps1" || id == "cps2" || id == "cps3";
	}

	class ArcadeTitles
	{
		const std::string& path;
		bool loaded = false;
		std::unordered_map<std::string, std::string> names;
	public:
		explicit ArcadeTitles(const std::string& p) : path(p) {}
		std::string name(const std::string& stem)
		{
			if (!loaded)
			{
				loaded = true;
				std::ifstream f(path);
				std::string line;
				while (std::getline(f, line))
				{
					auto tab = line.find('\t');
					if (tab == std::string::npos || tab == 0) continue;
					std::string title = trim(line.substr(tab + 1));
					if (!title.empty()) names.emplace(lower(line.substr(0, tab)), std::move(title));
				}
			}
			auto it = names.find(lower(stem));
			return it == names.end() ? std::string() : it->second;
		}
	};

	static std::string fmtTime(long secs)
	{
		long h = secs / 3600, m = (secs % 3600) / 60;
		char b[32];
		if (h > 0) snprintf(b, sizeof b, "%ldh %02ldm", h, m);
		else snprintf(b, sizeof b, "%ldm", m);
		return b;
	}

	static std::string relDay(time_t t)
	{
		if (t <= 0) return "Never";
		time_t now = time(nullptr);
		struct tm a, b;
		localtime_r(&t, &a);
		localtime_r(&now, &b);
		struct tm da = a, db = b;
		da.tm_hour = db.tm_hour = 12; da.tm_min = db.tm_min = 0; da.tm_sec = db.tm_sec = 0;
		long days = (long)std::lround(difftime(mktime(&db), mktime(&da)) / 86400.0);
		static const char* wd[] = { "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday" };
		static const char* mo[] = { "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec" };
		if (days <= 0) return "Today";
		if (days == 1) return "Yesterday";
		if (days < 7) return wd[a.tm_wday];
		if (days < 14) return "Last week";
		char buf[32];
		if (days < 330) snprintf(buf, sizeof buf, "%s %d", mo[a.tm_mon], a.tm_mday);
		else snprintf(buf, sizeof buf, "%s %d", mo[a.tm_mon], a.tm_year + 1900);
		return buf;
	}

	// ---- gamelist.xml: just the fields the shelf shows -------------------------------------------------------------
	// the order a list is in: the sort title where there is one, else the title, without case
	static std::string sortKey(const Game& g) { return lower(g.sort.empty() ? g.title : g.sort); }

	struct GlEntry { std::string name, sortname, genre, date, image, thumb, cart, boxback, marquee, developer, publisher, players, esrb; };

	static std::string xmlText(const std::string& block, const char* tag)
	{
		std::string open = std::string("<") + tag + ">", close = std::string("</") + tag + ">";
		size_t a = block.find(open);
		if (a == std::string::npos) return "";
		a += open.size();
		size_t b = block.find(close, a);
		if (b == std::string::npos) return "";
		std::string s = block.substr(a, b - a), r;
		static const std::pair<const char*, char> ents[] = { { "&amp;", '&' }, { "&lt;", '<' }, { "&gt;", '>' }, { "&quot;", '"' }, { "&apos;", '\'' } };
		for (size_t i = 0; i < s.size();)
		{
			bool hit = false;
			if (s[i] == '&')
				for (auto& e : ents)
					if (!s.compare(i, strlen(e.first), e.first)) { r += e.second; i += strlen(e.first); hit = true; break; }
			if (!hit) r += s[i++];
		}
		return trim(r);
	}

	// Match an actual <game> opening tag, not <gameList> (or examples
	// inside comments). With a <folder> before the first game, treating
	// the wrapper as a game would read the folder's path and title.
	static size_t nextGamelistGame(const std::string& xml, size_t at)
	{
		while ((at = xml.find('<', at)) != std::string::npos)
		{
			const char* endMarker = nullptr;
			size_t prefix = 0;
			if (!xml.compare(at, 4, "<!--")) { prefix = 4; endMarker = "-->"; }
			else if (!xml.compare(at, 9, "<![CDATA[")) { prefix = 9; endMarker = "]]>"; }
			else if (!xml.compare(at, 2, "<?")) { prefix = 2; endMarker = "?>"; }
			if (endMarker)
			{
				at = xml.find(endMarker, at + prefix);
				if (at == std::string::npos) break;
				at += strlen(endMarker);
				continue;
			}
			if (!xml.compare(at, 5, "<game") && at + 5 < xml.size() &&
				(xml[at + 5] == '>' || std::isspace((unsigned char)xml[at + 5]))) return at;
			++at;
		}
		return std::string::npos;
	}

	// file: the folder's gamelist.xml, or another list in the same form whose paths are the folder's too (a port's
	// gameinfo.xml); entries already in out are kept
	static void readGamelistFile(const std::string& dir, const std::string& file, std::map<std::string, GlEntry>& out, bool fallback)
	{
		std::ifstream f(file);
		if (!f) return;
		std::stringstream ss;
		ss << f.rdbuf();
		std::string x = ss.str();
		size_t at = 0;
		auto rel = [&dir](std::string p)
		{
			if (p.empty()) return p;
			if (p.compare(0, 2, "./") == 0) return dir + "/" + p.substr(2);
			if (p[0] != '/') return dir + "/" + p;
			return p;
		};
		while ((at = nextGamelistGame(x, at)) != std::string::npos)
		{
			size_t end = x.find("</game>", at);
			if (end == std::string::npos) break;
			std::string b = x.substr(at, end - at);
			at = end + 7;
			std::string path = xmlText(b, "path");
			if (path.compare(0, 2, "./") == 0) path = path.substr(2);
			if (path.empty()) continue;
			GlEntry e;
			e.name = xmlText(b, "name"); e.sortname = xmlText(b, "sortname"); e.genre = xmlText(b, "genre"); e.date = xmlText(b, "releasedate");
			e.image = rel(xmlText(b, "image")); e.thumb = rel(xmlText(b, "thumbnail"));
			e.cart = rel(xmlText(b, "cartridge")); e.boxback = rel(xmlText(b, "boxback")); e.marquee = rel(xmlText(b, "marquee"));
			e.developer = xmlText(b, "developer"); e.publisher = xmlText(b, "publisher"); e.players = xmlText(b, "players"); e.esrb = xmlText(b, "esrb");
			if (!fallback) { out[path] = std::move(e); continue; }
			auto it = out.find(path);
			if (it == out.end()) { out.emplace(std::move(path), std::move(e)); continue; }
			// A user's gamelist wins field by field; a name-only entry need not hide a port's own artwork.
			GlEntry& current = it->second;
			if (current.name.empty()) current.name = e.name;
			if (current.sortname.empty()) current.sortname = e.sortname;
			if (current.genre.empty()) current.genre = e.genre;
			if (current.date.empty()) current.date = e.date;
			if (current.image.empty() && current.thumb.empty()) { current.image = e.image; current.thumb = e.thumb; }
			if (current.cart.empty()) current.cart = e.cart;
			if (current.boxback.empty()) current.boxback = e.boxback;
			if (current.marquee.empty()) current.marquee = e.marquee;
		}
	}

	// PortMaster's installed gameinfo.xml paths are relative to the ports root, like gamelist.xml.
	static std::map<std::string, GlEntry> readGamelist(const std::string& dir, bool ports = false)
	{
		std::map<std::string, GlEntry> out;
		readGamelistFile(dir, dir + "/gamelist.xml", out, false);
		if (ports)
			if (DIR* d = opendir(dir.c_str()))
			{
				while (dirent* e = readdir(d))
					if (e->d_name[0] != '.') readGamelistFile(dir, dir + "/" + e->d_name + "/gameinfo.xml", out, true);
				closedir(d);
			}
		return out;
	}

	// ---- setup ------------------------------------------------------------------------------------------------------
	// A DS game with no box art: its own icon (the banner's 32x32, as the bottom screen's cartridge shows it) drawn up
	// with hard pixel edges to the cover's size on this panel (the cover frame is 214 CSS px wide, 1.6x on the RG DS
	// Plus's 1024x768), written once to <data>/cache/icons, so the top screen's cover and the home screen's
	// last-played cartridge show the game instead of the system's console. "" when the ROM has no icon.
	// Its cache name has the ROM's whole path (a hash), size and time: two games of one name in two folders or on two
	// cards each have their own, and a ROM replaced under its name is read again. Worked out once per scan per ROM (a
	// stat of the card each time the top screen asks otherwise).
	static std::mutex iconNamesLock;
	static std::unordered_map<std::string, std::string> iconNames;	// the ROM's path -> its cache name, "" when it can't be read
	static void forgetIconNames() { std::lock_guard<std::mutex> l(iconNamesLock); iconNames.clear(); }
	static std::string iconName(const std::string& rom)
	{
		std::lock_guard<std::mutex> l(iconNamesLock);
		auto known = iconNames.find(rom);
		if (known != iconNames.end()) return known->second;
		struct stat rs;
		if (stat(rom.c_str(), &rs) != 0) return "";	// (not remembered: a card that comes back)
		// the file's name for whoever looks in the folder, cut on a character's start to leave room in a name (255 bytes)
		std::string base = rom.substr(rom.find_last_of('/') + 1);
		if (base.size() > 160)
		{
			size_t cut = 160;
			while (cut > 0 && ((unsigned char)base[cut] & 0xc0) == 0x80) cut--;
			base.resize(cut);
		}
		for (char& c : base) if (c == '\\') c = '_';
		uint64_t h = 0xcbf29ce484222325ULL;	// FNV-1a
		for (unsigned char c : rom) { h ^= c; h *= 0x100000001b3ULL; }
		char tail[80];
		snprintf(tail, sizeof tail, ".%016llx.%llx.%llx", (unsigned long long)h, (unsigned long long)rs.st_size, (unsigned long long)rs.st_mtime);
		return iconNames[rom] = base + tail;
	}

	static std::string romIconCover(const std::string& dataDir, const std::string& rom)
	{
		static int size = 0;
		if (!size)
		{
			int w = 640;
			glob_t g;
			if (!glob("/sys/class/drm/card*-DSI-*/modes", 0, nullptr, &g))
			{
				for (size_t i = 0; i < g.gl_pathc && w == 640; i++)
					if (FILE* f = fopen(g.gl_pathv[i], "r")) { int a, b; if (fscanf(f, "%dx%d", &a, &b) == 2 && a > 0) w = a; fclose(f); }
				globfree(&g);
			}
			size = (int)std::lround(214.0 * w / 640);
		}
		std::string name = iconName(rom);
		if (name.empty()) return "";
		std::string dir = dataDir + "/cache/icons", out = dir + "/" + name + "." + std::to_string(size) + ".png";
		struct stat st;
		if (!stat(out.c_str(), &st)) return st.st_size > 0 ? out : "";
		// (this icon's picture under the name it had before the path and time were in it: gone)
		unlink((dir + "/" + rom.substr(rom.find_last_of('/') + 1) + "." + std::to_string(size) + ".png").c_str());
		rnds::Bitmap ic = rnds::romIcon(rom);
		if (mkdir((dataDir + "/cache").c_str(), 0755) && errno != EEXIST) return "";
		if (mkdir(dir.c_str(), 0755) && errno != EEXIST) return "";
		if (ic.empty() || ic.alpha || ic.px.size() < (size_t)ic.w * ic.h * 4)
		{
			if (FILE* f = fopen(out.c_str(), "w")) fclose(f);	// (an empty file: no icon, asked once)
			return "";
		}
		std::vector<uint8_t> big((size_t)size * size * 4);
		for (int y = 0; y < size; y++)
			for (int x = 0; x < size; x++)
				memcpy(&big[((size_t)y * size + x) * 4], &ic.px[((size_t)(y * ic.h / size) * ic.w + x * ic.w / size) * 4], 4);
		std::string tmp = out + ".tmp";
		if (!stbi_write_png(tmp.c_str(), size, size, 4, big.data(), size * 4) || rename(tmp.c_str(), out.c_str())) { unlink(tmp.c_str()); return ""; }
		return out;
	}
	// PSP embeds a rectangular thumbnail, not a square banner. Preserve it for
	// both renderers. Existing custom covers and cartridge art stay preferred.
	static std::string pspIconCover(const std::string& dataDir, const std::string& rom)
	{
		std::string name = iconName(rom);
		if (name.empty()) return "";
		std::string base = dataDir + "/cache", dir = base + "/icons";
		std::string out = dir + "/" + name + ".psp-icon-v1.png";
		struct stat st;
		if (!stat(out.c_str(), &st)) return st.st_size > 0 ? out : "";
		if ((mkdir(base.c_str(), 0755) && errno != EEXIST) || (mkdir(dir.c_str(), 0755) && errno != EEXIST)) return "";
		auto png = readPspIcon(rom);
		if (!png.empty())
		{
			int w, h, n;
			unsigned char* pixels = stbi_load_from_memory(png.data(), (int)png.size(), &w, &h, &n, 4);
			if (!pixels) png.clear();
			stbi_image_free(pixels);
		}
		std::string tmp = out + ".XXXXXX";
		int fd = mkstemp(&tmp[0]);
		if (fd < 0) return "";
		FILE* f = fdopen(fd, "wb");
		if (!f) { close(fd); unlink(tmp.c_str()); return ""; }
		bool written = png.empty() || fwrite(png.data(), 1, png.size(), f) == png.size();
		if (fclose(f) || !written || rename(tmp.c_str(), out.c_str())) { unlink(tmp.c_str()); return ""; }
		return png.empty() ? "" : out;
	}
	// Keep original art priority and cache by ROM identity, just like PSP.
	static std::string ctrIconCover(const std::string& dataDir, const std::string& rom)
	{
		std::string ext = lower(rom.substr(rom.rfind('.') + 1));
		if (ext != "3ds" && ext != "cci" && ext != "cxi" && ext != "app" && ext != "cia" && ext != "3dsx") return "";
		std::string name = iconName(rom);
		if (name.empty()) return "";
		std::string base = dataDir + "/cache", dir = base + "/icons";
		std::string out = dir + "/" + name + ".ctr-icon-v1.png";
		struct stat st;
		if (!stat(out.c_str(), &st)) return st.st_size > 0 ? out : "";
		if ((mkdir(base.c_str(), 0755) && errno != EEXIST) || (mkdir(dir.c_str(), 0755) && errno != EEXIST)) return "";
		auto rgba = readCtrIcon(rom);
		std::string tmp = out + ".XXXXXX";
		int fd = mkstemp(&tmp[0]);
		if (fd < 0) return "";
		if (close(fd) || (!rgba.empty() && !stbi_write_png(tmp.c_str(), 48, 48, 4, rgba.data(), 48 * 4)) ||
		    rename(tmp.c_str(), out.c_str())) { unlink(tmp.c_str()); return ""; }
		return rgba.empty() ? "" : out;
	}
	static bool isDsRom(const std::string& path, const std::string& system)
	{
		std::string ext = path.substr(path.rfind('.') + 1);
		for (char& c : ext) c = (char)tolower((unsigned char)c);
		return ext == "nds" || ((ext == "zip" || ext == "7z") && system == "nds");
	}

	// a system's folder: under the card's roms, or an absolute path (an app shipped with the system, whose one entry
	// is in /usr/share/banana/apps/<id>)
	static std::string folderPath(const std::string& romRoot, const std::string& folder)
	{
		return !folder.empty() && folder[0] == '/' ? folder : romRoot + "/" + folder;
	}

	Library::Library(const std::string& conf, const std::string& roms, const std::string& data, const std::string& a,
		const std::string& arcadeDb)
		: confPath(conf), romRoot(roms), dataDir(data), assets(a), arcadeTitlesPath(arcadeDb)
	{
		loadDefs();
		loadLooks();
	}

	// systems.conf: [id] sections of key = value (name, maker, folder, ext, run, pick, perf, always, flat, changed, group)
	void Library::loadDefs()
	{
		defs.clear();
		std::ifstream f(confPath);
		std::string ln;
		SystemDef* cur = nullptr;
		while (std::getline(f, ln))
		{
			ln = trim(ln);
			if (ln.empty() || ln[0] == '#') continue;
			if (ln[0] == '[' && ln.back() == ']')
			{
				defs.push_back(SystemDef());
				cur = &defs.back();
				cur->id = cur->folder = lower(ln.substr(1, ln.size() - 2));
				continue;
			}
			size_t eq = ln.find('=');
			if (!cur || eq == std::string::npos) continue;
			std::string k = trim(ln.substr(0, eq)), v = trim(ln.substr(eq + 1));
			if (k == "name") cur->name = v;
			else if (k == "maker") cur->maker = v;
			else if (k == "folder") cur->folder = v;
			else if (k == "run") cur->run = v;
			else if (k == "perf") cur->perf = v;
			else if (k == "always") cur->always = v == "yes" || v == "1" || v == "true";
			else if (k == "flat") cur->flat = v == "yes" || v == "1" || v == "true";
			else if (k == "changed") cur->changed = v;
			else if (k == "group") cur->group = lower(v);
			else if (k == "ext")
			{
				std::istringstream is(v);
				std::string e;
				while (is >> e) cur->exts.push_back(lower(e[0] == '.' ? e.substr(1) : e));
			}
		}
		// An SD card may keep a copy of the system configuration across OTA
		// updates. Refresh the previously bundled label without altering paths,
		// launch rules, or a genuinely custom name.
		for (auto& def : defs)
			if (native3ds::isSystem(def.id) && (def.name.empty() || def.name == "Pocket Native" || def.name == "포켓 네이티브"))
			{
				def.name = "Nintendo 3DS";
				def.maker = "Pocket Native";
			}
        // The Apps shelf must exist even on a pre-Store custom systems.conf.
        if (std::none_of(defs.begin(), defs.end(), [](const SystemDef& d) { return d.id == "storeapps"; })) {
            SystemDef d;
            d.id="storeapps"; d.name="Apps"; d.maker="Store"; d.folder="/data/store/tiles";
            d.exts={"sh"}; d.run="/usr/libexec/banana/run-store-app %ROM%"; d.perf="balanced"; d.flat=true;
            defs.push_back(std::move(d));
        }
		// Keep bundled RetroArch reachable on cards whose custom systems.conf predates it.
		if (std::none_of(defs.begin(), defs.end(), [](const SystemDef& d) { return d.id == "retroarch"; }))
		{
			SystemDef d;
			d.id = "retroarch"; d.name = "RetroArch"; d.maker = "Libretro";
			d.folder = "/usr/share/banana/apps/retroarch"; d.exts = { "app" };
			d.run = "/usr/libexec/banana/run-ra-menu %ROM%"; d.perf = "balanced";
			defs.push_back(std::move(d));
		}
		// the menu's own Files page on a user's copy too: banana/systems.conf replaces this file, and one made before
		// Files came has no [files] (no way to it otherwise). A [files] of the user's own is taken as it is (an empty
		// folder and always = no hide the tile)
		if (std::none_of(defs.begin(), defs.end(), [](const SystemDef& d) { return d.id == "files" || d.run == "banana:files"; }))
		{
			SystemDef d;
			d.id = "files"; d.name = "Files"; d.maker = "Banana"; d.folder = "/usr/share/banana/apps/files";
			d.exts = { "app" }; d.run = "banana:files"; d.always = true;
			defs.push_back(d);
		}
	}

	// the theme's systems.cfg, read the way ROCKNIXDS reads it (RndsEs.cpp)
	void Library::loadLooks()
	{
		looks.clear();
		std::ifstream f(assets + "/systems.cfg");
		std::string ln;
		while (std::getline(f, ln))
		{
			if (ln.empty() || ln[0] == '#') continue;
			if (ln[0] == '@')
			{
				size_t hash = ln.rfind('#');
				if (hash == std::string::npos) continue;
				Look mk;
				mk.accent = rnds::Color::hex((uint32_t)strtoul(ln.c_str() + hash + 1, nullptr, 16));
				mk.hasAccent = true;
				looks["@" + lower(trim(ln.substr(1, hash - 1)))] = mk;
				continue;
			}
			std::istringstream is(ln);
			std::string names, icon, accent, maker;
			is >> names >> icon >> accent;
			std::getline(is, maker);
			maker = trim(maker);
			Look look;
			look.icon = icon == "-" ? "" : assets + "/icons/" + icon;
			if (accent.size() == 7 && accent[0] == '#')
			{
				look.accent = rnds::Color::hex((uint32_t)strtoul(accent.c_str() + 1, nullptr, 16));
				look.hasAccent = true;
			}
			if (maker.size() >= 5 && maker.compare(maker.size() - 5, 5, "[app]") == 0)
			{
				look.app = true;
				maker = trim(maker.substr(0, maker.size() - 5));
			}
			look.maker = maker;
			std::stringstream ns(names);
			std::string n;
			while (std::getline(ns, n, ',')) looks[lower(n)] = look;
		}
	}

	Library::Look Library::lookOf(const std::string& id) const
	{
		auto it = looks.find(lower(id));
		if (it == looks.end()) it = looks.find("*");
		return it == looks.end() ? Look() : it->second;
	}

	void Library::loadState()
	{
		favGames.clear(); favSystems.clear();
		std::string ln;
		{
			std::ifstream f(dataDir + "/favorites.txt");
			while (std::getline(f, ln)) if (!trim(ln).empty()) favGames.insert(trim(ln));
		}
		{
			std::ifstream f(dataDir + "/favorite-systems.txt");
			while (std::getline(f, ln)) if (!trim(ln).empty()) favSystems.insert(trim(ln));
		}
		{
			// <system>/<rel> TAB plays TAB seconds TAB last (epoch) [TAB achievements unlocked TAB total]. A file that is
			// there and can't be read keeps the play times read before (none at the first read: then saveStats leaves the
			// file alone until a read works), so the next game's end doesn't write the others away (#442)
			std::string text;
			if (!readPlayStats(dataDir + "/playstats.tsv", text))
				fprintf(stderr, "banana-ui: playstats.tsv can't be read (%s): the play times read before are kept\n", strerror(errno));
			else
			{
				stats.clear();
				statsRead = true;
				std::stringstream f(text);
				while (std::getline(f, ln))
				{
					std::vector<std::string> c;
					std::stringstream ls(ln);
					std::string part;
					while (std::getline(ls, part, '\t')) c.push_back(part);
					if (c.size() < 4) continue;
					Stat s;
					s.plays = atoi(c[1].c_str()); s.seconds = atol(c[2].c_str()); s.last = (time_t)atoll(c[3].c_str());
					if (c.size() >= 6) { s.achA = atoi(c[4].c_str()); s.achB = atoi(c[5].c_str()); }
					stats[c[0]] = s;
				}
			}
		}
		kids = parental::on(dataDir);
		kidsGames = kids ? parental::games(dataDir) : std::set<std::string>();
		hidden.clear();
		{
			// the built-in apps removed in the Store (Döda Kvarter, Poketool): their systems, one per line, left out
			std::ifstream f(storeDir() + "/hidden-systems");
			while (std::getline(f, ln)) if (!trim(ln).empty() && trim(ln)[0] != '#') hidden.insert(lower(trim(ln)));
			hidden.erase("rocknixdsstore");	// never the Store itself or its Apps shelf: they'd be gone for good
			hidden.erase("storeapps");
		}
		matched.clear();
		{
			// the games whose cover was picked by name on their page (banana-scrape --match): that cover over a
			// gamelist.xml's picture
			std::ifstream f(dataDir + "/boxart-match.tsv");
			while (std::getline(f, ln)) { size_t t = ln.find('\t'); if (t != std::string::npos) matched.insert(ln.substr(0, t)); }
		}
		// the screens' box art sources: settings.conf's boxart_top/boxart_bottom (and .<system>), the games' own
		artPrefs.load({ dataDir + "/settings.conf" }, dataDir + "/boxart-pick.tsv");
		titles.clear();
		{
			// <system>/<rel> TAB name TAB sort title (the game page's; either may be empty)
			std::ifstream f(dataDir + "/game-titles.tsv");
			while (std::getline(f, ln))
			{
				std::vector<std::string> c;
				std::stringstream ls(ln);
				std::string part;
				while (std::getline(ls, part, '\t')) c.push_back(part);
				if (c.size() < 2 || c[0].empty()) continue;
				titles[c[0]] = { trim(c[1]), c.size() > 2 ? trim(c[2]) : "" };
			}
		}
	}


	// written beside and renamed over, so a power cut leaves the old file or the new one (and a full card, a write
	// that fell short: the old one, not the short copy over it)
	static void writeAtomic(const std::string& path, const std::string& body)
	{
		std::string tmp = path + ".new";
		FILE* f = fopen(tmp.c_str(), "w");
		if (!f) return;
		bool ok = fwrite(body.data(), 1, body.size(), f) == body.size();
		ok &= fflush(f) == 0 && fsync(fileno(f)) == 0;
		ok &= fclose(f) == 0;
		if (!ok || rename(tmp.c_str(), path.c_str()) != 0) unlink(tmp.c_str());
	}

	void Library::setGameTitles(const std::string& key, const std::string& name, const std::string& sort)
	{
		auto clean = [](std::string s) { for (auto& ch : s) if (ch == '\t' || ch == '\n' || ch == '\r') ch = ' '; return trim(s); };
		Titles was = gameTitles(key), now = { clean(name), clean(sort) };
		if (was.name == now.name && was.sort == now.sort) { scan(); return; }	// (only the library again: a new cover)
		if (now.name.empty() && now.sort.empty()) titles.erase(key);
		else titles[key] = now;
		std::string out;
		for (auto& kv : titles) out += kv.first + "\t" + kv.second.name + "\t" + kv.second.sort + "\n";
		writeAtomic(dataDir + "/game-titles.tsv", out);
		scan();
	}

	void Library::saveFavs()
	{
		std::string a, b;
		for (auto& g : favGames) a += g + "\n";
		for (auto& s : favSystems) b += s + "\n";
		writeAtomic(dataDir + "/favorites.txt", a);
		writeAtomic(dataDir + "/favorite-systems.txt", b);
	}

	void Library::saveStats()
	{
		if (!statsRead)	// playstats.tsv was there and never read: written now, it would hold only this play (#442)
		{
			fprintf(stderr, "banana-ui: playstats.tsv not written: it couldn't be read yet\n");
			return;
		}
		std::string out;
		for (auto& kv : stats)
		{
			out += kv.first + "\t" + std::to_string(kv.second.plays) + "\t" + std::to_string(kv.second.seconds) + "\t" + std::to_string((long long)kv.second.last);
			if (kv.second.achB > 0) out += "\t" + std::to_string(kv.second.achA) + "\t" + std::to_string(kv.second.achB);
			out += "\n";
		}
		writeAtomic(dataDir + "/playstats.tsv", out);
	}

    // Pocket Native kit launchers are declarative links to the matching compiled title.
    // This scan never executes a card script; the native launcher validates it again.
    static void nativeKitGames(const std::string& romRoot,
                               std::vector<std::pair<std::string, std::string>>& out,
                               std::vector<std::string>* watch=nullptr)
    {
        namespace fs = std::filesystem;
        auto plainDir=[](const fs::path& p) {
            std::error_code err;
            return fs::is_directory(fs::symlink_status(p,err)) && !err;
        };
        const auto shelf = fs::path(romRoot) / "3ds";
        if (watch) watch->push_back(shelf.string());
        if (!plainDir(shelf)) return;
        for (const auto& kit : native3ds::entries(shelf))
        {
            const auto dir=kit.path();
            if (lower(dir.filename().string()) != "pocket native" || !plainDir(dir)) continue;
            if(watch) watch->push_back(dir.string());
            const auto games070=dir/"games", roms070=dir/"roms";
            if(watch) { watch->push_back(games070.string()); watch->push_back(roms070.string()); }
            if (plainDir(games070) && plainDir(roms070)) {
                std::map<std::string,fs::path> ids, roms;
                auto plain=[&](const fs::directory_entry& e, std::uintmax_t min) {
                    std::error_code err;
                    return fs::is_regular_file(e.symlink_status(err)) && !err && e.file_size(err)>=min && !err;
                };
                for (const auto& e : native3ds::entries(games070)) {
                    if (!plainDir(e.path())) continue;
                    const auto id=lower(e.path().filename().string());
                    if (!ids.emplace(id,e.path()).second) ids[id].clear();
                }
                for (const auto& e : native3ds::entries(roms070)) {
                    if(lower(e.path().extension().string())!=".3ds" || !plain(e,0x200)) continue;
                    const auto id=lower(e.path().stem().string());
                    if (!roms.emplace(id,e.path()).second) roms[id].clear();
                }
                for (const auto& e : native3ds::entries(dir)) {
                    const auto p=e.path();
                    const auto name=p.filename().string();
                    if(name.empty() || name.front()=='.' || name.find_first_of("\r\n\t")!=std::string::npos ||
                       lower(p.extension().string())!=".sh" || !plain(e,1)) continue;
                    std::error_code err;
                    if(e.file_size(err)>8192 || err) continue;
                    std::ifstream f(p);
                    std::string line,id;
                    const std::string oldPrefix="exec \"$d/engine/run\" ", newPrefix="exec bash \"$d/engine/run\" ";
                    bool malformed=false;
                    while (std::getline(f,line)) {
                        if(line.find("pocket-native/run.sh")!=std::string::npos) malformed=true;
                        const auto start=line.find_first_not_of(" \t");
                        if(start==std::string::npos) continue;
                        const auto& prefix=line.compare(start,newPrefix.size(),newPrefix)==0 ? newPrefix : oldPrefix;
                        if(line.compare(start,prefix.size(),prefix)!=0) continue;
                        if(!id.empty()) { malformed=true; break; }
                        id=lower(line.substr(start+prefix.size()));
                        while(!id.empty() && (id.back()=='\r' || id.back()==' ' || id.back()=='\t')) id.pop_back();
                        if(id.size()!=16 || id.find_first_not_of("0123456789abcdef")!=std::string::npos) { malformed=true; break; }
                    }
                    if(malformed || !ids.count(id) || !roms.count(id) || ids[id].empty() || roms[id].empty()) continue;
                    if(watch) watch->push_back(ids[id].string());
                    unsigned codeCount=0;
                    for(const auto& file : native3ds::entries(ids[id]))
                        if(lower(file.path().filename().string())=="title.so" && plain(file,64)) ++codeCount;
                    if(codeCount!=1) continue;
                    auto display=native3ds::romTitle(roms[id]);
                    if(display.empty()) display=p.stem().string();
                    out.emplace_back(p.string(),std::move(display));
                }
            }

        }
    }

    static void listRoms(const std::string& dir, const std::vector<std::string>& exts,
                         std::vector<std::string>& out, int maxDepth, std::vector<romfolders::Folder>& folders, bool n3ds)
    {
        romfolders::walk(dir,folders,maxDepth,{},[&](const auto& entry,const std::string& rel){
            std::error_code ec;if(!entry.is_regular_file(ec)||ec)return;
            const auto name=entry.path().filename().string();
            const auto parent=entry.path().parent_path().filename().string();
            if(romfolders::marked(parent)&&lower(name)==lower(parent+".png"))return;
            const auto ln=lower(name);
            for(const auto& ext:exts)
                if(ln.size()>ext.size()+1 && ln.compare(ln.size()-ext.size()-1,std::string::npos,"."+ext)==0){out.push_back(rel);break;}
        }, [n3ds](const std::string& name) { const auto n = lower(name); return n3ds && (n == "updata_dlc" || n == "pocket native" || n == "pocket-native"); });
    }

	// media/<kind>/<rom name>.png or .jpg. Each folder is listed once a scan and looked up in memory: a name that
	// isn't there walks the whole folder on exFAT, and every game missed in box/, cart/ and label/ and as .png before
	// .jpg (a thousand games: thousands of walks of a thousand names). Matched without case, as exFAT opens them
	struct MediaIndex
	{
		std::map<std::string, std::unordered_map<std::string, std::string>> dirs;	// folder -> lower-case name -> name
		std::string find(const std::string& sysDir, const char* kind, const std::string& stem)
		{
			std::string d = sysDir + "/media/" + kind;
			auto it = dirs.find(d);
			if (it == dirs.end())
			{
				std::unordered_map<std::string, std::string> names;
				if (DIR* dd = opendir(d.c_str()))
				{
					while (dirent* e = readdir(dd)) if (e->d_name[0] != '.') names.emplace(lower(e->d_name), e->d_name);
					closedir(dd);
				}
				it = dirs.emplace(d, std::move(names)).first;
			}
			if (it->second.empty()) return "";
			for (const char* ext : { ".png", ".jpg" })
			{
				auto n = it->second.find(lower(stem + ext));
				if (n != it->second.end()) return d + "/" + n->second;
			}
			return "";
		}
	};

	// the Store's folder beside Banana's own (/data/store next to /data/banana)
	std::string Library::storeDir() const
	{
		size_t cut = dataDir.find_last_of('/');
		return (cut == std::string::npos ? std::string(".") : dataDir.substr(0, cut)) + "/store";
	}

	static std::string sd2RomsPath()
	{
		const char* run = getenv("BANANA_RUN");	// (the tests' stand-in for /run/banana, as Settings')
		std::ifstream f(std::string(run ? run : "/run/banana") + "/sd2/roms");
		std::string ln;
		return f && std::getline(f, ln) ? trim(ln) : "";
	}

	std::vector<std::string> Library::roots() const
	{
		std::vector<std::string> r = { romRoot };
		std::string sd2 = sd2RomsPath();
		if (!sd2.empty() && sd2 != romRoot) r.push_back(sd2);
		return r;
	}

	bool Library::sd2RootAppeared() const
	{
		std::string sd2 = sd2RomsPath();
		return !sd2.empty() && sd2 != romRoot &&
			std::find(scannedRoots.begin(), scannedRoots.end(), sd2) == scannedRoots.end();
	}

	// the folders under a system's folder that listRoms looks into (not art's or ES's own), to watch them as well: a game
	// copied into one of them otherwise went unseen until the next scan for another reason
    static void gameDirs(const std::string& dir, int maxPlainDepth, std::vector<std::string>& out, bool n3ds)
    {
        std::vector<romfolders::Folder> folders;
        romfolders::walk(dir,folders,maxPlainDepth,{},{},[n3ds](const std::string& name) { const auto n = lower(name); return n3ds && (n == "updata_dlc" || n == "pocket native" || n == "pocket-native"); },&out);
    }

	std::vector<std::string> Library::watchDirs() const
	{
		// a built-in app removed or put back in the Store: a new scan
		std::vector<std::string> r = { storeDir() };
		for (auto& root : roots())
		{
			r.push_back(root);
			for (auto& d : defs)
			{
				if (root != romRoot && !d.folder.empty() && d.folder[0] == '/') continue;	// an absolute folder: one place
				std::string dir = folderPath(root, d.folder);
				r.push_back(dir);
				r.push_back(dir + "/media");
				for (const char* m : { "box", "cart", "label", "marquee" }) r.push_back(dir + "/media/" + m);
				// the folders games are found in too (listRoms looks 2 deep); a system with a "changed" command, its
				// folders' files too (Game & Watch's artwork zips, in artwork/)
				if (native3ds::isSystem(d.id)) {
                    std::vector<std::pair<std::string, std::string>> kit;
                    nativeKitGames(root, kit, &r);
                }
				else gameDirs(dir, d.flat && d.changed.empty()?0:2, r, d.id == "n3ds");
			}
		}
		return r;
	}

	std::vector<std::string> Library::changedCommands() const
	{
		std::vector<std::string> r;
		for (auto& d : defs)
		{
			if (!d.changed.empty() && std::find(r.begin(), r.end(), d.changed) == r.end())
			{
				r.push_back(d.changed);
			}
		}
		return r;
	}

	std::vector<std::string> Library::changedRuns(const std::set<std::string>& dirs) const
	{
		std::vector<std::string> r;
		// the second card came in (bananad names its roms folder in /run/banana/sd2): every system's folder on it is
		// new to the menu, so it counts as changed (a card in at boot is mounted after the menu started)
		bool card = dirs.count("/run/banana/sd2") > 0;
		for (auto& d : defs)
		{
			if (d.changed.empty())
			{
				continue;
			}
			bool hit = false;
			for (auto& root : roots())
			{
				if (card && root != romRoot)
				{
					hit = true;
				}
				std::string dir = folderPath(root, d.folder);
				for (auto& c : dirs)
				{
					if (c == dir || c.compare(0, dir.size() + 1, dir + "/") == 0)
					{
						hit = true;
					}
				}
			}
			if (hit && std::find(r.begin(), r.end(), d.changed) == r.end())
			{
				r.push_back(d.changed);
			}
		}
		return r;
	}

	// one key's value in settings.conf ("" when it isn't there)
	static std::string settingOf(const std::string& file, const std::string& key)
	{
		std::ifstream f(file);
		std::string ln, v;
		while (std::getline(f, ln))
		{
			size_t eq = ln.find('=');
			if (eq != std::string::npos && trim(ln.substr(0, eq)) == key) v = trim(ln.substr(eq + 1));
		}
		return v;
	}

	// Settings > Look & sound > Shown systems: settings.conf's shelf.<id> = auto (on the home row when it has
	// something to start), hide or show (always, with nothing in it too)
	std::map<std::string, std::string> Library::shelfModes() const
	{
		std::map<std::string, std::string> m;
		std::ifstream f(dataDir + "/settings.conf");
		std::string ln;
		while (std::getline(f, ln))
		{
			size_t eq = ln.find('=');
			if (eq == std::string::npos) continue;
			std::string k = trim(ln.substr(0, eq)), v = trim(ln.substr(eq + 1));
			if (k.compare(0, 6, "shelf.") == 0) m[k.substr(6)] = v;
		}
		return m;
	}

	void Library::scan()
	{
        mdDual.reset();
		forgetIconNames();
        scope.clear();visible.clear();folderNames.clear();
		loadState();
		shelves.clear();
		everything.clear();
		MediaIndex media;
		ArcadeTitles arcadeTitles(arcadeTitlesPath);
		std::map<std::string, std::string> modes = shelfModes();
		std::vector<std::string> defaults;
		for (const auto& def : defs) defaults.push_back(def.id);
		const auto config = readSettings(dataDir);
		const auto saved = config.find(shelf_order::key);
		const auto order = shelf_order::resolve(defaults, saved == config.end() ? "" : saved->second);
		std::unordered_map<std::string, int> rank;
		for (size_t i = 0; i < order.size(); ++i) rank.emplace(order[i], (int)i);
		// Settings > Look & sound > Arcade systems: settings.conf's <group>_tile = off puts that group's systems on the
		// home row a tile each, as before there were groups (arcade_tile)
		loose.clear();
		for (auto& d : defs)
			if (!d.group.empty() && settingOf(dataDir + "/settings.conf", d.group + "_tile") == "off") loose.insert(d.group);
		// the roots once for the whole read: the second card's roms folder is named while its mount is being made, and
		// read per system it gave a library with some systems from the card and some not. A card that comes in after
		// this is a change the menu hears (its watches are installed before this read), or sd2RootAppeared() names it.
		std::vector<std::string> rootList = roots();
		scannedRoots = rootList;
		// the Apps tile: what systems.cfg marks [app], the menu's own pages (Files, Bshare) and the Store's apps
		Shelf apps;
		apps.apps = true;
		apps.order = 1 << 22;
		apps.def.id = "storeapps"; apps.def.name = "Apps"; apps.def.maker = "Apps & tools";
		auto isApp = [this](const SystemDef& d) { return lookOf(d.id).app || d.id == "storeapps" || d.id == "retroarch" || d.run.compare(0, 7, "banana:") == 0; };
		for (auto& def : defs)
		{
			if (hidden.count(def.id)) continue;
			std::string mode = modes.count(def.id) ? modes[def.id] : "auto";
			if (mode == "hide") continue;
			Shelf sh;
			sh.def = def;
			sh.order = rank.at(def.id);
			const bool arcadeNames = arcadeTitleSystem(def.id);
			std::set<std::string> namedArcadeGames;
			for (size_t ri = 0; ri < rootList.size(); ri++)
			{
				if (ri > 0 && !def.folder.empty() && def.folder[0] == '/') continue;	// an absolute folder: one place
				std::string dir = folderPath(rootList[ri], def.folder);
				std::vector<std::string> rels;
				std::map<std::string, rpg::Project> projects;
                std::vector<romfolders::Folder> folders;
				std::map<std::string, std::string> nativeNames;
				std::map<std::string, std::string> kitPaths;
				if (rpg::isSystem(def.id))
				{
					std::vector<rpg::Project> found;
					rpg::scan(dir, def.id, found);
					for (const auto& p : found) { rels.push_back(p.rel); projects.emplace(p.rel, p); }
				}
				else if (native3ds::isSystem(def.id)) {
                    std::vector<std::pair<std::string, std::string>> kit;
                    nativeKitGames(rootList[ri], kit);
                    for(const auto& [path,title] : kit) {
                        const auto rel="@pocket-native/" + std::filesystem::path(path).filename().string();
                        if(!kitPaths.emplace(rel,path).second) continue;
                        rels.push_back(rel);
                        nativeNames.emplace(rel,title);
                    }
                }
                else listRoms(dir, def.exts, rels, def.flat ? 0 : 2, folders, def.id == "n3ds");
                if(rpg::isSystem(def.id)) {
                    std::set<std::string> leaves;
                    for(const auto& p:projects)if(!p.second.archive)leaves.insert(p.first);
                    auto skip=[&](const std::string& n){
                        const auto l=lower(n);
                        return rpg::ignored(n)||l=="data"||l=="graphics"||l=="audio";
                    };
                    romfolders::walk(dir,folders,2,leaves,{},skip);
                }
                for(const auto& f:folders){
                    Game g;g.folder=true;g.rel=(ri>0?"@sd2/":"")+f.rel;g.path=f.path;
                    g.title=f.name;g.box=f.icon;
                    sh.folders.push_back(std::move(g));
                }
				auto gl = readGamelist(dir, def.id == "ports");
				// PortMaster is the system card's (roms/ports/PortMaster there is where every port looks for it, and the
				// Store installs and removes it). A second card with its entry too (a card PortMaster was once put on)
				// made a second PortMaster on the Ports shelf, which started the same one and which nothing took away (#235)
				bool ownPortMaster = ri > 0 && def.id == "ports" && exists(folderPath(rootList[0], def.folder) + "/PortMaster.sh");
				for (auto& rel : rels)
				{
					if (ownPortMaster && rel == "PortMaster.sh") continue;
                    if (def.id=="storeapps" && rel=="Peel 3DS (BananaOS).sh") continue; // the system tile below replaces only our old tile
					Game g;
					g.rel = (ri > 0 ? "@sd2/" : "") + rel; g.path = dir + "/" + rel;
					if(const auto kit=kitPaths.find(rel); kit!=kitPaths.end()) {
                        g.path=kit->second; g.genre="Pocket Native";
                    }
					std::string base = rel.substr(rel.rfind('/') == std::string::npos ? 0 : rel.rfind('/') + 1);
					const auto project = projects.find(rel);
					const bool folderGame = project != projects.end();
					if (folderGame) { g.path = dir + "/" + project->second.entry; g.genre = project->second.engine; }
					std::string stem = folderGame && !project->second.archive ? base : base.substr(0, base.rfind('.'));
					if (lower(stem).size() > 3 && lower(stem).compare(stem.size() - 3, 3, ".p8") == 0) stem.resize(stem.size() - 3);	// a .p8.png cart
					g.title = folderGame ? stem : cleanTitle(stem);
                    if (nativeNames.count(rel)) g.title = nativeNames.at(rel);
					auto it = gl.find(rel);
					if (folderGame && it == gl.end()) it = gl.find(project->second.entry);
					if (arcadeNames && (it == gl.end() || it->second.name.empty()))
					{
						const auto ext = lower(base.substr(base.rfind('.') == std::string::npos ? base.size() : base.rfind('.') + 1));
						if (ext == "zip" || ext == "7z")
							if (auto title = arcadeTitles.name(stem); !title.empty())
							{
								g.title = std::move(title); // preserve revision/region suffixes from the supplied DB
								namedArcadeGames.insert(g.rel);
							}
					}
					if (it != gl.end())
					{
						if (!it->second.name.empty())
						{
							g.title = cleanTitle(it->second.name);
							if (arcadeNames) namedArcadeGames.insert(g.rel);
						}
						std::string genre = it->second.genre;
						size_t cut = genre.find_first_of(",;/|");
						if (!genre.empty()) g.genre = trim(cut == std::string::npos ? genre : genre.substr(0, cut));
						const std::string& d = it->second.date;
						if (d.size() >= 4 && d.compare(0, 4, "0000") && std::all_of(d.begin(), d.begin() + 4, ::isdigit)) g.year = d.substr(0, 4);
						g.developer = trim(it->second.developer); g.publisher = trim(it->second.publisher);
						g.players = trim(it->second.players); g.esrb = trim(it->second.esrb);
						if (g.esrb == "NOT RATED" || g.esrb == "RP") g.esrb.clear();	// (no rating to show)
						g.box = exists(it->second.thumb) ? it->second.thumb : (exists(it->second.image) ? it->second.image : "");
						if (exists(it->second.cart)) g.cart = it->second.cart;
						if (exists(it->second.boxback)) g.label = it->second.boxback;
						if (exists(it->second.marquee)) g.marquee = it->second.marquee;
					}
					if (matched.count(def.id + "/" + stem))
					{
						std::string b = media.find(dir, "box", stem), l = media.find(dir, "label", stem);
						if (!b.empty()) g.box = b;
						if (!l.empty()) g.label = l;
						if (std::string mq = media.find(dir, "marquee", stem); !mq.empty()) g.marquee = mq;
					}
					if (g.box.empty()) g.box = media.find(dir, "box", stem);
					// a PICO-8 cart is a picture itself (its label on a cartridge): its art when nothing else is
					if (g.box.empty() && lower(base).size() > 7 && lower(base).compare(base.size() - 7, 7, ".p8.png") == 0) g.box = g.path;
					// PICO-8's Splore (an empty Splore.p8 opens its cart browser): a tool, not a game. Its picture is PICO-8's
					// own icon from the owner's copy beside pico8_64 (PICO-8's license: not ours to ship), else our pixel globe
					if (def.id == "pico-8" && lower(stem) == "splore")
					{
						std::string own = dir + "/lexaloffle-pico8.png";
						g.toolIcon = exists(own) ? own : assets + "/splore.png";
						if (g.box.empty()) g.box = g.toolIcon;
						if (g.marquee.empty()) g.marquee = g.toolIcon;
					}
					// PortMaster's own entry: a tool too, its picture PortMaster's app icon (the ship and "PM", from its
					// release's trimui/icon.png, MIT, cropped to the tile)
					if (def.id == "ports" && rel == "PortMaster.sh")
					{
						g.toolIcon = assets + "/portmaster.png";
						if (g.box.empty()) g.box = g.toolIcon;
						if (g.marquee.empty()) g.marquee = g.toolIcon;
					}
					if (g.cart.empty()) g.cart = media.find(dir, "cart", stem);
					if (g.label.empty()) g.label = media.find(dir, "label", stem);
					// a source picked for a screen (the game's, its system's, all games'): its cover from
					// media/box-<source>, when the scrape fetched one; else the screen keeps the cover above
					{
						const std::string top = artPrefs.pick(def.id, g.rel, false), bottom = artPrefs.pick(def.id, g.rel, true);
						const std::string scraped = g.box;
						if (top != "auto")
						{
							std::string b = media.find(dir, boxart::mediaKind(top).c_str(), stem);
							if (!b.empty()) { g.box = b; g.topPicked = true; }
						}
						if (bottom != "auto")
						{
							std::string b = media.find(dir, boxart::mediaKind(bottom).c_str(), stem);
							if (!b.empty()) { g.boxBottom = b; g.bottomPicked = true; }
						}
						if (g.topPicked && !g.bottomPicked) g.boxBottom = scraped;	// (the bottom as it was)
					}
					if (g.marquee.empty()) g.marquee = media.find(dir, "marquee", stem);
					std::string key = def.id + "/" + g.rel;
					if (it != gl.end()) g.sort = it->second.sortname;
					g.scraped = g.title;
					auto tt = titles.find(key);
					if (tt != titles.end())
					{
						if (!tt->second.name.empty())
						{
							g.title = tt->second.name;
							if (arcadeNames) namedArcadeGames.insert(g.rel);
						}
						if (!tt->second.sort.empty()) g.sort = tt->second.sort;
					}
					auto st = stats.find(key);
					if (st != stats.end()) { g.plays = st->second.plays; g.seconds = st->second.seconds; g.last = st->second.last; g.achA = st->second.achA; g.achB = st->second.achB; }
					g.fav = favGames.count(key) > 0;
					const bool kioskGame = def.run.compare(0, 7, "banana:") != 0 && !playtimeApp(def.id, g.rel);
					if (kioskGame) everything.push_back({ def.name, key, g.title });
					if (kids && (!kioskGame || !kidsGames.count(key))) continue;	// only allowed games, never management apps
					sh.games.push_back(g);
				}
			}
			// games whose names come out the same once "(USA)" and "[Hack v1.0]" are off them (a game and its hacks, two
			// regions, two revisions: one name twice on the shelf, and no telling which is which, #137) keep their file
			// names, underscores aside. Only names made from the file's: one from a gamelist or given on the game's page
			// (X) is somebody's choice
			{
				std::map<std::string, int> seen;
				for (auto& g : sh.games) seen[lower(g.title)]++;
				for (auto& g : sh.games)
				{
					if (rpg::isSystem(def.id) || native3ds::isSystem(def.id)) continue;
					if (arcadeNames && namedArcadeGames.count(g.rel)) continue;
					if (seen[lower(g.title)] < 2) continue;
					size_t sl = g.rel.rfind('/');
					std::string stem = g.rel.substr(sl == std::string::npos ? 0 : sl + 1);
					stem = stem.substr(0, stem.rfind('.'));
					if (cleanTitle(stem) != g.title) continue;
					for (auto& c : stem) if (c == '_') c = ' ';
					g.title = trim(stem);
				}
			}
            if (def.id=="storeapps" && !kids) {
                Game peel;
                peel.rel="Peel 3DS (BananaOS).sh";
                peel.path="/usr/share/banana/apps/"+peel.rel;
                peel.title=peel.scraped="Peel 3DS (BananaOS)";
                peel.fav=favGames.count(def.id+"/"+peel.rel)>0;
                sh.games.push_back(std::move(peel));
                if (access("/etc/banana/tube-runtime-pin.json", R_OK)==0 &&
                    access("/usr/share/banana/apps/Tube-AIO (BananaOS).sh", X_OK)==0 &&
                    access("/usr/libexec/banana/tube/standalone-owner", X_OK)==0) {
                    Game tube;
                    tube.rel="Tube-AIO (BananaOS).sh";
                    tube.path="/usr/share/banana/apps/"+tube.rel;
                    tube.title=tube.scraped="Tube-AIO";
                    tube.fav=favGames.count(def.id+"/"+tube.rel)>0;
                    sh.games.push_back(std::move(tube));
                }
            }
			std::sort(sh.games.begin(), sh.games.end(), [](const Game& a, const Game& b) { return sortKey(a) < sortKey(b); });
			if (def.id == "psp" && access("/usr/share/banana/easypsp-2.0/psp/PPSSPPSDL", X_OK) == 0 &&
			    access((dataDir + "/easyemu/userdata/psp-2.0-trial/config/ppsspp/PSP/NAND/flash0/vsh/module/vshmain.prx").c_str(), R_OK) == 0) {
				Game tool;
				tool.path = "banana:psp-xmb"; tool.rel = "banana:psp-xmb";
				tool.title = lang::tr("Boot into XMB");
				tool.scraped = tool.title;
				sh.games.insert(sh.games.begin(), std::move(tool));
			}
			// on the home row with something to start in it. PortMaster's own entry counts: it is what gets ports, and
			// with it left out, deleting the last port took PortMaster off the row too (reachable again only through
			// Shown systems > Ports > Always; QA 2026-10-26). Shown systems > Ports > Hidden takes it off
			if (isApp(def))
			{
				// one entry for an app always there with nothing in its folder (a card's own systems.conf, the host's tests)
				if (sh.games.empty() && def.always)
				{
					Game g;
					g.title = def.name.empty() ? def.id : def.name;
					g.rel = g.title + ".app"; g.path = folderPath(romRoot, def.folder) + "/" + g.rel;
					sh.games.push_back(g);
				}
				if (appsTile)
				{
					for (auto& g : sh.games) { apps.games.push_back(g); apps.appDefs.push_back(def); }
					continue;
				}
				// (Apps: With the systems: the app's own tile on the row, as upstream's Banana has it)
				if (!sh.games.empty()) shelves.push_back(sh);
				continue;
			}
			std::map<std::string,size_t> folderIndex;
            for(size_t i=0;i<sh.folders.size();i++)folderIndex.emplace(sh.folders[i].rel,i);
            for(const auto& g:sh.games)
                for(size_t slash=g.rel.find('/');slash!=std::string::npos;slash=g.rel.find('/',slash+1)){
                    const auto f=folderIndex.find(g.rel.substr(0,slash));
                    if(f!=folderIndex.end())++sh.folders[f->second].folderGames;
                }
            if (kids) sh.folders.erase(std::remove_if(sh.folders.begin(), sh.folders.end(),
                [](const Game& folder) { return folder.folderGames == 0; }), sh.folders.end());
            // A 3DS folder may contain only the kit, assets, or empty categories.
            // Count launchable entries, not folders, and let the user's mode control the tile.
            const bool is3ds = def.id == "n3ds" || native3ds::isSystem(def.id);
            const bool launchable = !sh.games.empty() || (!is3ds && !sh.folders.empty());
            const bool showEmpty = mode == "show" || (!is3ds && def.always);
            if (launchable || (!kids && showEmpty)) shelves.push_back(sh);
		}
		if (!apps.games.empty()) shelves.push_back(apps);
		arrange();
		if (lib >= (int)shelves.size()) lib = 0;
	}

	// the shelf's order and the Favorites collection, from the systems' games and the favourites as they are now
	// a search's words, lower case; a game matches when its name, file name, genre or year has each of them. A short name
	// people type for a genre the box-art scrape spells out ("Role Playing Game", "Shooter / FPV") also matches by those
	// words: "rpg" finds a Role Playing Game and Super Mario RPG
	struct SearchWord { std::string word; std::vector<std::string> genre; };

	static std::vector<SearchWord> searchWords(const std::string& q)
	{
		std::vector<SearchWord> words;
		std::istringstream ws(lower(q));
		for (std::string w; ws >> w;)
		{
			SearchWord sw;
			sw.word = w;
			if (w == "rpg" || w == "jrpg") sw.genre = { "role", "playing" };
			else if (w == "fps" || w == "shmup") sw.genre = { "shoot" };
			words.push_back(sw);
		}
		return words;
	}

	// a Chinese name as the first letters of its pinyin (#212: "sed" finds 塞尔达, Sai Er Da, with no input method on the
	// keyboard): each character that has one (pinyin_initials.h) becomes its letter, everything else stays, so a name
	// with Latin in it still reads on. Empty when the name has no such character
	static std::string pinyinInitials(const std::string& s)
	{
		std::string out;
		bool any = false;
		for (size_t i = 0; i < s.size();)
		{
			unsigned char c = (unsigned char)s[i];
			if ((c & 0xf0) == 0xe0 && i + 2 < s.size() && ((unsigned char)s[i + 1] & 0xc0) == 0x80 && ((unsigned char)s[i + 2] & 0xc0) == 0x80)
			{
				unsigned cp = (c & 0x0fu) << 12 | ((unsigned char)s[i + 1] & 0x3fu) << 6 | ((unsigned char)s[i + 2] & 0x3fu);
				char l = cp >= PINYIN_FIRST && cp <= PINYIN_LAST ? PINYIN_INITIALS[cp - PINYIN_FIRST] : '.';
				if (l != '.') { out += l; any = true; i += 3; continue; }
			}
			out += s[i++];
		}
		return any ? out : std::string();
	}

	static bool searchMatch(const Game& g, const std::vector<SearchWord>& words)
	{
		if (g.path == "banana:psp-xmb") return false;
		if (words.empty()) return false;
		std::string t = lower(g.title) + " " + lower(g.rel) + " " + lower(g.genre) + " " + g.year;
		const std::string py = pinyinInitials(t);
		if (!py.empty()) t += " " + py;
		auto has = [&](const std::string& w) { return t.find(w) != std::string::npos; };
		for (auto& w : words)
			if (!has(w.word) && (w.genre.empty() || !std::all_of(w.genre.begin(), w.genre.end(), has))) return false;
		return true;
	}

	int Library::countMatches(const std::string& q) const
	{
		std::vector<SearchWord> words = searchWords(q);
		int n = 0;
		for (auto& sh : shelves)
			if (!sh.favorites)
				for (auto& g : sh.games) n += searchMatch(g, words);
		return n;
	}

	void Library::arrange()
	{
		shelves.erase(std::remove_if(shelves.begin(), shelves.end(), [](const Shelf& s) { return s.favorites; }), shelves.end());
		// the configured order, favourite systems first, the Apps tile last
		std::stable_sort(shelves.begin(), shelves.end(), [this](const Shelf& a, const Shelf& b)
		{
			if (a.apps != b.apps) return b.apps;
			return shelf_order::before(favSystems.count(a.def.id) != 0, a.order,
			                           favSystems.count(b.def.id) != 0, b.order);
		});
		// the collections, first on the row: Search (while there is a query), Recently played, Favorites. Their games
		// point into the systems (sysOf), which move along by as many collections as go before them
		std::vector<Shelf> front;
		if (!query.empty())
		{
			// Search: the games of every system whose name (or file name) has each of its words, case aside
			std::vector<SearchWord> words = searchWords(query);
			Shelf srch;
			srch.favorites = srch.search = true;
			srch.def.id = "search"; srch.def.name = "Search"; srch.def.maker = "\u201c" + query + "\u201d";
			for (int s = 0; s < (int)shelves.size(); s++)
			{
				if (shelves[s].apps) continue;
				for (auto& g : shelves[s].games)
					if (searchMatch(g, words)) { srch.games.push_back(g); srch.sysOf.push_back(s); }
			}
			std::vector<size_t> ix(srch.games.size());
			for (size_t k = 0; k < ix.size(); k++) ix[k] = k;
			std::stable_sort(ix.begin(), ix.end(), [&](size_t a, size_t b) { return sortKey(srch.games[a]) < sortKey(srch.games[b]); });
			Shelf sorted = srch;
			for (size_t k = 0; k < ix.size(); k++) { sorted.games[k] = srch.games[ix[k]]; sorted.sysOf[k] = srch.sysOf[ix[k]]; }
			front.push_back(sorted);
		}
		{
			// Recently played: the last games played on any system, newest first; where the row starts
			Shelf rec;
			rec.favorites = rec.recent = true;
			rec.order = 1 << 21;
			rec.def.id = "recently-played"; rec.def.name = "Recently played"; rec.def.maker = "Collection";
			std::vector<std::pair<time_t, std::pair<int, size_t>>> played;	// last play, (system, game)
			for (int s = 0; s < (int)shelves.size(); s++)
				if (!shelves[s].apps)
					for (size_t i = 0; i < shelves[s].games.size(); i++)
						if (shelves[s].games[i].last > 0) played.push_back({ shelves[s].games[i].last, { s, i } });
			std::sort(played.begin(), played.end(), [](const auto& a, const auto& b) { return a.first > b.first; });
			for (size_t k = 0; k < played.size() && k < 12; k++)
			{
				rec.games.push_back(shelves[played[k].second.first].games[played[k].second.second]);
				rec.sysOf.push_back(played[k].second.first);
			}
			if (!rec.games.empty()) front.push_back(rec);
		}
		{
			// Favorites: the starred games of every system, by name
			Shelf fav;
			fav.favorites = true;
			fav.order = 1 << 20;
			fav.def.id = "favorites"; fav.def.name = "Favorites"; fav.def.maker = "Collection";
			std::vector<std::pair<Game, int>> fs;
			for (int s = 0; s < (int)shelves.size(); s++)
				if (!shelves[s].apps)
					for (auto& g : shelves[s].games)
						if (g.fav) fs.push_back({ g, s });
			std::stable_sort(fs.begin(), fs.end(), [](const auto& a, const auto& b) { return sortKey(a.first) < sortKey(b.first); });
			for (auto& f : fs) { fav.games.push_back(f.first); fav.sysOf.push_back(f.second); }
			if (!fav.games.empty()) front.push_back(fav);
		}
		for (auto& c : front) for (int& s : c.sysOf) s += (int)front.size();
		shelves.insert(shelves.begin(), front.begin(), front.end());
		if (lib >= (int)shelves.size()) lib = 0;
		groupRows();
		viewShelf=-1;rebuildView();
		changed = false;
	}

	// The groups' tiles (library.h): the shelves put in the order the row shows them, the row's first. On the home row
	// a group with two or more of its systems here has one tile, where the first of them was (a favourite system's
	// place too), and its systems go after the row; one with a single system shows that system as before, one with
	// none nothing. Inside a group, its systems are the row and everything else goes after it. Hidden systems (Shown
	// systems, Parental controls) aren't shelves at all, so they count for nothing. The collections' sysOf and the
	// shelf in use follow their shelves to their new places.
	void Library::groupRows()
	{
		const int n = (int)shelves.size();
		rows = n;
		std::map<std::string, int> count;
		for (auto& s : shelves)
			if (!s.favorites && !s.def.group.empty() && !loose.count(s.def.group)) count[s.def.group]++;
		auto many = [&](const std::string& g) { auto it = count.find(g); return it != count.end() && it->second >= 2; };
		auto tiled = [&](const Shelf& s) { return !s.favorites && many(s.def.group); };
		if (!inGroup.empty() && !many(inGroup)) inGroup.clear();	// (its systems gone meanwhile, or the setting off)
		if (inGroup.empty() && std::none_of(shelves.begin(), shelves.end(), tiled)) return;
		// the new order, by old place; a group's tile as -1 - (its number in tiles)
		std::vector<int> row, rest;
		std::vector<std::string> tiles;
		for (int i = 0; i < n; i++)
		{
			const Shelf& s = shelves[i];
			if (!inGroup.empty()) { (tiled(s) && s.def.group == inGroup ? row : rest).push_back(i); continue; }
			if (!tiled(s)) { row.push_back(i); continue; }
			if (std::find(tiles.begin(), tiles.end(), s.def.group) == tiles.end())
			{
				tiles.push_back(s.def.group);
				row.push_back(-(int)tiles.size());
			}
			rest.push_back(i);
		}
		std::vector<int> to(n, -1);
		std::vector<Shelf> out;
		out.reserve(row.size() + rest.size());
		for (auto* part : { &row, &rest })
			for (int k : *part)
			{
				if (k >= 0) { to[k] = (int)out.size(); out.push_back(std::move(shelves[k])); continue; }
				Shelf t;
				t.favorites = true;	// (copies with sysOf, as the collections: sourceOf and systemOf find their systems)
				t.group = t.def.id = tiles[-k - 1];
				out.push_back(t);
			}
		for (auto& s : out)
			if (s.favorites) for (int& k : s.sysOf) k = to[k];
		// each tile: its name and look from the system whose id is the group's (Arcade), the makers of its systems, and
		// their games, in the row's order
		for (auto& t : out)
		{
			if (t.group.empty()) continue;
			t.def.name = t.group;
			for (auto& d : defs) if (d.id == t.group && !d.name.empty()) t.def.name = d.name;
			std::vector<std::string> makers;
			for (int j = 0; j < (int)out.size(); j++)
			{
				const Shelf& s = out[j];
				if (s.favorites || s.def.group != t.group) continue;
				std::string mk = !s.def.maker.empty() ? s.def.maker : lookOf(s.def.id).maker;
				if (!mk.empty() && std::find(makers.begin(), makers.end(), mk) == makers.end()) makers.push_back(mk);
				for (auto& g : s.games) { t.games.push_back(g); t.sysOf.push_back(j); }
			}
			for (auto& mk : makers) t.def.maker += (t.def.maker.empty() ? "" : ", ") + mk;
		}
		shelves = std::move(out);
		rows = (int)row.size();
		lib = lib >= 0 && lib < n && to[lib] >= 0 ? to[lib] : 0;
	}

	int Library::enterGroup(int sys, bool onLast)
	{
		if (!isGroupTile(sys)) return -1;
		const Shelf& t = shelves[sys];
		std::string want = groupAt[t.group];
		int last = onLast ? resumeIndex(t) : -1;
		if (last >= 0) want = shelves[t.sysOf[last]].def.id;
		tileAt = sys;
		inGroup = t.group;
		arrange();
		int at = 0;
		for (int i = 0; i < rows; i++)
			if (!shelves[i].favorites && shelves[i].def.id == want) at = i;
		lib = at;
		return at;
	}

	int Library::leaveGroup(int at)
	{
		if (inGroup.empty()) return -1;
		const std::string g = inGroup;
		if (at >= 0 && at < rows) groupAt[g] = shelves[at].def.id;
		inGroup.clear();
		arrange();
		for (int i = 0; i < rows; i++)
			if (shelves[i].group == g) return i;
		return std::max(0, std::min(tileAt, rows - 1));	// (its systems gone meanwhile)
	}

	int Library::reveal(int s)
	{
		if (s < 0 || s >= (int)shelves.size() || shelves[s].favorites) return -1;
		if (s < rows) return s;
		const std::string id = shelves[s].def.id;
		auto find = [&](int upto) { for (int i = 0; i < upto; i++) if (!shelves[i].favorites && shelves[i].def.id == id) return i; return -1; };
		moved = true;
		// the home row; and if it's one of a group's systems there, that group's row
		inGroup.clear();
		arrange();
		int at = find(rows);
		if (at >= 0) return at;
		int all = find((int)shelves.size());
		if (all < 0) return -1;
		const std::string g = shelves[all].def.group;
		for (int i = 0; i < rows; i++)
			if (shelves[i].group == g) tileAt = i;
		inGroup = g;
		arrange();
		return find(rows);
	}

	Game* Library::sourceOf(int shelf, int game, int* sys)
	{
		if (shelf < 0 || shelf >= (int)shelves.size()) return nullptr;
		if(shelf==lib)game=rawGame(game);
		Shelf& sh = shelves[shelf];
		if (game < 0 || game >= (int)sh.games.size()) return nullptr;
		if (!sh.favorites) { if (sys) *sys = shelf; return &sh.games[game]; }
		int s = sh.sysOf[game];
		if (sys) *sys = s;
		for (auto& g : shelves[s].games)
			if (g.path == sh.games[game].path) return &g;
		return nullptr;
	}

	std::string Library::gameKey(int game)
	{
		int sys = -1;
		Game* g = sourceOf(lib, game, &sys);
		return g && sys >= 0 ? systemOf(game).id + "/" + g->rel : "";	// (an app on the Apps tile: its own system's)
	}

	const SystemDef& Library::systemOf(int game) const
	{
		const Shelf& sh = shelves[lib];
        game=rawGame(game);
		if (sh.favorites && game >= 0 && game < (int)sh.sysOf.size()) return shelves[sh.sysOf[game]].def;
		if (sh.apps && game >= 0 && game < (int)sh.appDefs.size()) return sh.appDefs[game];
		return sh.def;
	}

	void Library::recordPlay(int game, long seconds, int achA, int achB, bool countApps)
	{
		int sys = lib;
		Game* g = sourceOf(lib, game, &sys);
		if (!g) return;
		const std::string sid = systemOf(game).id;
		if (!countApps && playtimeApp(sid, g->rel)) return;	// (#348: nothing written, not even the last play)
		Stat& st = stats[sid + "/" + g->rel];
		if (seconds >= 5)	// a start that failed straight away isn't a play
		{
			st.plays++;
			st.seconds += seconds;
			st.last = time(nullptr);
		}
		if (achB > 0) { st.achA = achA; st.achB = achB; }
		saveStats();
		g->plays = st.plays; g->seconds = st.seconds; g->last = st.last; g->achA = st.achA; g->achB = st.achB;
		changed = true;	// Recently played is arranged again once the shelf shows
		if (shelves[lib].favorites) { Game& f = shelves[lib].games[game]; f.plays = st.plays; f.seconds = st.seconds; f.last = st.last; f.achA = st.achA; f.achB = st.achB; }
	}

	// ---- Source -----------------------------------------------------------------------------------------------------
	int Library::resumeIndex(const Shelf& s) const
	{
		int best = -1;
		for (int i = 0; i < (int)s.games.size(); i++)
			if (s.games[i].last > 0 && (best < 0 || s.games[i].last > s.games[best].last)) best = i;
		return best >= 0 ? best : (s.games.empty() ? -1 : 0);
	}

	// a system's colour: its look's, else its maker's, else blue
	rnds::Color Library::accentOf(const SystemDef& d) const
	{
		Look look = lookOf(d.id);
		if (look.hasAccent) return look.accent;
		auto mk = looks.find("@" + lower(!d.maker.empty() ? d.maker : look.maker));
		if (mk != looks.end()) return mk->second.accent;
		if (!d.group.empty())
		{
			auto m2 = looks.find("@" + lower(look.maker));	// (a group's maker line is its systems' makers)
			if (m2 != looks.end()) return m2->second.accent;
		}
		return rnds::Color::hex(0x3d8ec4);
	}

	std::string platformLabel(const SystemDef& system)
	{
		const std::string name = system.name.empty() ? system.id : system.name;
		return native3ds::isSystem(system.id) && name != "Pocket Native" ? name + " (Pocket Native)" : name;
	}

	rnds::SysInfo Library::system(int i)
	{
		rnds::SysInfo r;
		if (i < 0 || i >= (int)shelves.size()) return r;
		const Shelf& s = shelves[i];
		// a group's tile looks like the system its id names (Arcade's icon and colour, the theme's own icon for it);
		// a group named after none of its systems, like its first one
		std::string lookId = s.def.id;
		if (!s.group.empty() && !looks.count(lower(lookId)) && themedIcon(lookId, "").empty())
			for (auto& o : shelves) if (!o.favorites && o.def.group == s.group) { lookId = o.def.id; break; }
		Look look = lookOf(lookId);
		r.id = lookId;
		r.name = s.def.name.empty() ? s.def.id : s.def.name;
		r.maker = !s.def.maker.empty() ? s.def.maker : look.maker;
		r.accent = accentOf(s.def);
		r.icon = themedIcon(lookId, look.icon);	// a user theme's own icon for the system (theme.h)
		r.app = look.app;
		r.apps = s.apps;
        r.platformDefaults = platformDefaultsAvailable(i);
		r.games = (int)s.games.size();
		long secs = 0;
		for (auto& g : s.games) { if (g.plays > 0) r.played++; secs += g.seconds; }
		r.time = fmtTime(secs);
		r.fav = favSystems.count(s.def.id) > 0;
		// (one of the menu's own pages, as Files: never played, so no "Not played yet" chip for its one entry, nor "Last
		// played: Files"; X on it opens the page as A does)
		int res = s.apps || s.def.run.compare(0, 7, "banana:") == 0 ? -1 : resumeIndex(s);
		if (res >= 0)
		{
			const Game& g = s.games[res];
			r.hasResume = true;
			r.resumeEyebrow = g.last > 0 ? "Last played" : "Not played yet";
			r.resumeTitle = g.title;
			r.resumeBox = g.box; r.resumeCart = g.cart; r.resumeLabel = g.label;
			if (s.def.id == "psp" && g.box.empty() && g.cart.empty() && g.label.empty() && !g.bottomPicked)
				r.resumeLabel = pspIconCover(dataDir, g.path);
			if (s.def.id == "n3ds" && g.box.empty() && g.cart.empty() && g.label.empty() && !g.bottomPicked)
				r.resumeLabel = ctrIconCover(dataDir, g.path);
			if (g.box.empty() && g.cart.empty() && g.label.empty() && isDsRom(g.path, s.def.id))
				r.resumeLabel = romIconCover(dataDir, g.path);	// the game's own icon on the chip's cartridge
			else if (dsCartIcons && isDsRom(g.path, s.def.id))
			{
				// DS cartridges: Game icon, as the reel has it (#107): over the label art and the card's scan, the box
				// kept for an icon that doesn't decode ("" without an icon: the art, as before)
				std::string ic = romIconCover(dataDir, g.path);
				if (!ic.empty()) { r.resumeLabel = ic; r.resumeCart.clear(); }
			}
		}
		return r;
	}

    const Game& Library::gameAt(int row) const {
        const int index=visible.at(static_cast<size_t>(row));
        return index<0?shelves[lib].folders.at(static_cast<size_t>(-index-1)):shelves[lib].games.at(static_cast<size_t>(index));
    }
    int Library::rawGame(int row) const {
        return row>=0 && row<(int)visible.size() && visible[row]>=0?visible[row]:-1;
    }
    bool Library::isFolder(int row) const {
        return row>=0 && row<(int)visible.size() && visible[row]<0;
    }
    void Library::rebuildView() {
        visible.clear();
        if(lib<0 || lib>=(int)shelves.size()){folderNames.clear();scopeRows.clear();scope.clear();viewShelf=-1;return;}
        if(viewShelf!=lib){
            scopeRows.clear();folderNames.clear();scopeRows[""];
            const auto& shelf=shelves[lib];
            for(const auto& f:shelf.folders){folderNames.insert(f.rel);scopeRows[f.rel];}
            for(size_t i=0;i<shelf.folders.size();i++)
                scopeRows[romfolders::parent(shelf.folders[i].rel,folderNames)].push_back(-1-int(i));
            for(size_t i=0;i<shelf.games.size();i++)
                scopeRows[romfolders::parent(shelf.games[i].rel,folderNames)].push_back(int(i));
            for(auto& rows:scopeRows)std::stable_sort(rows.second.begin(),rows.second.end(),[&](int a,int b){
                if((a<0)!=(b<0))return a<0;
                if(a>=0)return a<b; // Keep the catalogue's title/sort-name ordering.
                return lower(shelf.folders[-a-1].title)<lower(shelf.folders[-b-1].title);
            });
            viewShelf=lib;
        }
        if(!scopeRows.count(scope))scope.clear();
        visible=scopeRows.at(scope);
    }
    int Library::rowForGame(int raw) const {
        if(raw<0 || lib<0 || lib>=(int)shelves.size() || raw>=(int)shelves[lib].games.size())return -1;
        const auto& rel=shelves[lib].games[raw].rel;
        for(size_t i=0;i<visible.size();i++){
            const int row=visible[i];
            if(row==raw)return int(i);
            if(row<0){const auto prefix=shelves[lib].folders[-row-1].rel+"/";if(rel.compare(0,prefix.size(),prefix)==0)return int(i);}
        }
        return -1;
    }
    int Library::openFolder(int row) {
        if(!isFolder(row))return -1;
        scope=gameAt(row).rel;rebuildView();return 0;
    }
    int Library::backLibrary() {
        if(scope.empty())return -1;
        const auto child=scope;scope=romfolders::parent(scope,folderNames);rebuildView();
        for(size_t i=0;i<visible.size();i++)if(visible[i]<0 && shelves[lib].folders[-visible[i]-1].rel==child)return int(i);
        return 0;
    }
    int Library::setFolder(int sys,const std::string& path) {
        if(sys<0 || sys>=(int)shelves.size())return 0;
        lib=sys;scope=path;rebuildView();return 0;
    }
    int Library::focusGame(int sys,const std::string& path) {
        if(sys<0 || sys>=(int)shelves.size())return -1;
        const auto& shelf=shelves[sys];
        for(size_t i=0;i<shelf.games.size();i++)if(shelf.games[i].path==path){
            lib=sys;scope.clear();rebuildView();scope=romfolders::parent(shelf.games[i].rel,folderNames);rebuildView();
            return rowForGame(int(i));
        }
        return -1;
    }
    std::string Library::libraryPath() const {
        if(scope.empty() || lib<0 || lib>=(int)shelves.size())return {};
        std::vector<std::string> names;
        for(auto p=scope;!p.empty();p=romfolders::parent(p,folderNames))
            for(const auto& f:shelves[lib].folders)if(f.rel==p){names.push_back(f.title);break;}
        std::string out=platformLabel(shelves[lib].def);
        for(auto i=names.rbegin();i!=names.rend();++i){if(!out.empty())out+=" / ";out+=*i;}
        return out;
    }

	int Library::gameCount()
	{
		return (int)visible.size();
	}

	rnds::GameInfo Library::game(int i)
	{
		rnds::GameInfo r;
		if (i < 0 || i >= gameCount()) return r;
		const Game& g = gameAt(i);
        if(g.folder){
            r.title=g.title;r.folder=true;r.box=g.box;r.sub="Folder";
            r.plays=std::to_string(g.folderGames);
            return r;
        }
		r.title = g.title;
		const auto& system = systemOf(i);
		if ((system.id == "gba" && gbarun::dual(gbarun::installed(dataDir), g.path)) ||
            (system.id == "megadrive" && mdDual.dual(g.path)))
			r.dualBadge = lang::current().code == "ko" ? "\ub4c0\uc5bc" : "DUAL";
		r.sub = r.dualBadge.empty() ? (!g.genre.empty() && !g.year.empty() ? g.genre + " · " + g.year : (!g.genre.empty() ? g.genre : (!g.year.empty() ? g.year : system.name))) : system.name;
		if (native3ds::isSystem(system.id)) r.sub = platformLabel(system);
		r.genre = g.genre; r.year = g.year;
		r.developer = g.developer; r.publisher = g.publisher; r.players = g.players; r.esrb = g.esrb;
		r.plays = std::to_string(g.plays);
		r.last = relDay(g.last);
		r.time = fmtTime(g.seconds);
		r.box = g.box; r.cart = g.cart; r.label = g.label;
		if (g.topPicked) r.topArt = g.box;
		if (g.topPicked || g.bottomPicked) r.bottomBox = g.boxBottom;
		r.bottomPicked = g.bottomPicked;
		const std::string& bottomBox = g.topPicked || g.bottomPicked ? g.boxBottom : g.box;
		bool psp = systemOf(i).id == "psp";
		if (psp || systemOf(i).id == "n3ds")
		{
			bool topFallback = r.box.empty() && !g.topPicked;
			bool bottomFallback = bottomBox.empty() && g.cart.empty() && g.label.empty() && !g.bottomPicked;
			if (topFallback || bottomFallback)
			{
				std::string icon = psp ? pspIconCover(dataDir, g.path) : ctrIconCover(dataDir, g.path);
				if (topFallback) r.box = icon;
				if (bottomFallback) r.label = icon;
			}
		}
		if (r.box.empty() && isDsRom(g.path, systemOf(i).id)) r.box = romIconCover(dataDir, g.path);	// its own icon
		r.marquee = isDsRom(g.path, systemOf(i).id) ? romIconCover(dataDir, g.path) : g.marquee;	// (a DS game: its icon)
		std::string ext = lower(g.path.substr(g.path.rfind('.') + 1));
		// the DS ROM's own icon on the cartridge: when there is no art (from inside a .zip too), or on every one when the
		// owner picked the icons (DS cartridges: Game icon). Never over a source picked for the bottom screen
		if (isDsRom(g.path, systemOf(i).id) && !g.bottomPicked)
		{
			if (dsCartIcons || bottomBox.empty()) r.rom = g.path;
			if (dsCartIcons) r.cartArt = romIconCover(dataDir, g.path);	// ("" without an icon: the art, as before)
		}
		r.icon = themedIcon(systemOf(i).id, lookOf(systemOf(i).id).icon);
		r.accent = accentOf(systemOf(i));
		if (!g.toolIcon.empty()) { r.tool = true; r.icon = g.toolIcon; }
		// an app from the Store (an entry of the Apps system, storeapps): its own icon, the one the Store gave its entry
		// (eReaderDS's icon.png), not the Apps tile's (the Glass themes' four squares)
		const bool storeApp = systemOf(i).id == "storeapps";
		if (storeApp && !g.box.empty()) r.icon = g.box;
		// an app on the Apps tile with an icon from the theme (the Glass themes' reader): that icon as its picture, over
		// the one the app brings (eReaderDS's icon.png), so the tile keeps the theme's look
		if (lib < (int)shelves.size() && shelves[lib].apps && !r.tool && !storeApp && !themedIcon(systemOf(i).id, "").empty())
		{
			r.cart.clear(); r.label.clear(); r.marquee.clear();
			r.box = r.icon;
		}
		// an app on the Apps tile with no picture of its own (Files, Bshare, Poketool...): its icon as its picture
		if (lib < (int)shelves.size() && shelves[lib].apps && r.box.empty() && r.cart.empty() && r.label.empty() && r.marquee.empty()) r.box = r.icon;
		// what the emulator last said of its RetroAchievements (the block is left out until a game has said so)
		if (g.achB > 0)
		{
			r.achA = std::max(0, g.achA); r.achB = g.achB;
			r.achLabel = std::to_string(r.achA) + " / " + std::to_string(r.achB) + " achievements";
		}
		r.fav = g.fav;
		return r;
	}

	// the clock the status bar draws: the real one, or the one a test names. Two headless renders a minute apart
	// must draw the same picture (the verbatim check compares them pixel for pixel), and the wall clock alone made
	// that fail whenever a minute boundary fell between them.
	static time_t clockNow()
	{
		const char* f = getenv("BANANA_FAKE_NOW");
		return f && *f ? (time_t)strtoll(f, nullptr, 10) : time(nullptr);
	}

	std::string Library::clockText()
	{
		time_t now = clockNow();
		struct tm t;
		localtime_r(&now, &t);
		char b[16];
		strftime(b, sizeof b, twelveHour ? "%I:%M %p" : "%H:%M", &t);
		return b;
	}

	std::string Library::dateText()
	{
		time_t now = clockNow();
		struct tm t;
		localtime_r(&now, &t);
		return lang::date(dateFormat, t);	// (Settings > Look & sound > Date)
	}

	// (BOOTTIME: it counts the time asleep, so the first look after a wake reads /sys again)
	static double monoSec()
	{
		timespec ts;
		clock_gettime(CLOCK_BOOTTIME, &ts);
		return ts.tv_sec + ts.tv_nsec / 1e9;
	}

	int Library::zoom(const std::string& view)
	{
		if (!zoomsRead)
		{
			zoomsRead = true;
			std::ifstream f(dataDir + "/zoom.txt");
			std::string k;
			int v;
			while (f >> k >> v) zooms[k] = v;
		}
		auto it = zooms.find(view);
		return it == zooms.end() ? -1 : it->second;
	}

	void Library::setZoom(const std::string& view, int level)
	{
		zoom(view);	// (the file read first: its other views kept)
		zooms[view] = level;
		std::string a;
		for (auto& e : zooms) a += e.first + " " + std::to_string(e.second) + "\n";
		writeAtomic(dataDir + "/zoom.txt", a);
	}

	Library::Power Library::power()
	{
		if (testPower.percent >= 0) return testPower;
		double now = monoSec();
		if (powerAt > 0 && now - powerAt < 2) return powerSeen;
		powerAt = now;
		Power r;
		bool charger = false;
		DIR* d = opendir("/sys/class/power_supply");
		if (!d) return powerSeen = r;
		while (dirent* e = readdir(d))
		{
			if (e->d_name[0] == '.') continue;
			std::string base = std::string("/sys/class/power_supply/") + e->d_name;
			if (readLine(base + "/type") != "Battery")
			{
				// a charger plugged in (USB, Mains): the rk817's gauge says "Discharging" while it charges, so its own
				// status alone showed no bolt and kept the low-battery notice up on the cable (as bananad's LED)
				if (readLine(base + "/online") == "1") charger = true;
				continue;
			}
			if (r.percent >= 0) continue;
			std::string cap = readLine(base + "/capacity");
			if (cap.empty()) continue;
			r.percent = std::min(100, std::max(0, atoi(cap.c_str())));
			std::string st = readLine(base + "/status");
			r.charging = st == "Charging" || st == "Full";
		}
		closedir(d);
		if (charger && r.percent >= 0) r.charging = true;
		return powerSeen = r;
	}

	float Library::battery()
	{
		Power p = power();
		return p.percent < 0 ? -1 : p.percent / 100.0f;
	}

	bool Library::online()
	{
		double now = monoSec();
		if (onlineAt > 0 && now - onlineAt < 2) return onlineSeen;
		onlineAt = now;
		return onlineSeen = readLine("/sys/class/net/wlan0/operstate") == "up";
	}

	int Library::openLibrary(int sys)
	{
		if (sys < 0 || sys >= (int)shelves.size()) return 0;
        lib=sys;scope.clear();rebuildView();
        const int r=rowForGame(resumeIndex(shelves[sys]));
        return r<0?0:r;
	}

    bool Library::platformDefaultsAvailable(int sys) const
    {
        if(sys<0 || sys>=rows) return false;
        const auto& shelf=shelves[sys];
        if(shelf.apps || shelf.favorites || shelf.search || shelf.recent ||
           shelf.def.run.compare(0,7,"banana:")==0) return false;
        return !lookOf(shelf.def.id).app;
    }

	int Library::resumeGame(int sys)
	{
		if (sys < 0 || sys >= (int)shelves.size()) return -1;
		// a group's tile: nothing started from it; the menu opens its row on the system of its last game and resumes
		// there (main.cpp), so the game ends back in that system's list, as from its own tile
		if (isGroupTile(sys)) { groupResume = sys; return -1; }
        const int raw=resumeIndex(shelves[sys]);
        return raw<0?-1:focusGame(sys,shelves[sys].games[raw].path);
	}

	void Library::toggleSystemFav(int sys)
	{
		if (sys < 0 || sys >= (int)shelves.size() || shelves[sys].apps) return;	// (the Apps tile stays last)
		const std::string& id = shelves[sys].def.id;
		if (!favSystems.erase(id)) favSystems.insert(id);
		saveFavs();
		changed = true;
	}

	void Library::toggleGameFav(int game)
	{
		if (gameAt(game).path == "banana:psp-xmb") return;
		int sys = lib;
		if (lib >= 0 && lib < (int)shelves.size() && shelves[lib].apps) return;	// (an app: no favourite, it's on the Apps tile)
		Game* g = sourceOf(lib, game, &sys);
		if (!g) return;
		std::string key = shelves[sys].def.id + "/" + g->rel;
		g->fav = !g->fav;
		if (g->fav) favGames.insert(key); else favGames.erase(key);
		if (shelves[lib].favorites) shelves[lib].games[game].fav = g->fav;
		saveFavs();
		changed = true;
	}

	// rcS couldn't mount the card's data partition (a tmpfs stands in for it)
	static bool dataFailed() { return access("/run/banana/data-failed", F_OK) == 0; }

	std::string Library::emptyTitle()
	{
		if (dataFailed()) return "Can't read the card's games";
        if(!scope.empty())return "No games yet";
		if (lib < (int)shelves.size() && shelves[lib].search) return "No games match";
		return lib < (int)shelves.size() && shelves[lib].favorites ? "Nothing here yet" : "No games yet";
	}

	// the bottom bar's hints for Banana's own buttons: SELECT searches (main.cpp), X on a DS game picks its emulator
	std::vector<std::pair<std::string, std::string>> Library::hints(bool library, int /*sys*/, int game)
	{
		std::vector<std::pair<std::string, std::string>> r;
		// the settings (and from them Y: Sleep, Restart, Shut down) said on the home screen, where nothing showed START;
		// first, as the bar keeps the hints that fit in order: in Russian SELECT's came first and START's was left out
		// (bug hunt 0.5.1.1 BUG-ui-10), and a player who can't find Settings can't find anything else either
		if (!library) r.push_back({ "START", "Settings" });
		if (!kids && library && game >= 0 && game < gameCount() && !isFolder(game) && !shelves[lib].apps) r.push_back({ "X", "Options" });	// (the game page: a DS game's emulator and shader, any game's name)
		r.push_back({ "SELECT", "Search" });
		return r;
	}

	std::string Library::emptyHint()
	{
		if (dataFailed()) return "The BANANA partition needs exFAT";
        if(!scope.empty())return libraryPath();
		if (lib >= (int)shelves.size()) return "";
		const Shelf& s = shelves[lib];
		if (s.search) return "SELECT searches again";
		if (s.favorites) return "Y on a game adds it here";
		if (native3ds::isSystem(s.def.id)) return lang::current().code=="ko" ? "Pocket Native 0.7.0 게임을 roms/3ds/Pocket Native에 넣으세요" : "Copy Pocket Native 0.7.0 games to roms/3ds/Pocket Native";
		if (rpg::isSystem(s.def.id)) return "Copy game folders to roms/" + s.def.folder;
		std::string ext = s.def.exts.empty() ? "" : "." + s.def.exts[0] + " ";
		return "Copy " + ext + "files to roms/" + s.def.folder;
	}

	long Library::playLeft()
	{
		double now = monoSec();
		if (now - playLeftAt < 20) return playLeftSeen;
		playLeftAt = now;
		return playLeftSeen = parental::playLeft(dataDir);
	}
}
