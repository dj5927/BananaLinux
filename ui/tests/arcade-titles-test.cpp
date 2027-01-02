// Exercise the production Library scan with the actual bundled table, both cards,
// and the existing per-game title and gamelist metadata precedence.
#include "library.h"
#include "theme.h"
#include "../rnds/RndsRaster.h"
#include <filesystem>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <iostream>
#include <unistd.h>

namespace fs = std::filesystem;
namespace banana { std::string themedIcon(const std::string&, const std::string& def) { return def; } }
namespace rnds { Bitmap romIcon(const std::string&) { return Bitmap(); } }
extern "C" int stbi_write_png(char const*, int, int, int, const void*, int) { return 0; }

static void put(const fs::path& p, const std::string& data)
{
	fs::create_directories(p.parent_path());
	std::ofstream(p) << data;
}

static std::string read(const fs::path& p)
{
	std::ifstream f(p);
	return {std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>()};
}

static void check(bool ok, const char* what)
{
	if (!ok) throw std::runtime_error(what);
}

static banana::Game find(const banana::Library& lib, const std::string& id, const std::string& rel)
{
	for (int i = 0; i < lib.shelfCount(); ++i)
		if (const auto& shelf = lib.shelf(i); shelf.def.id == id && !shelf.favorites)
			for (const auto& g : shelf.games) if (g.rel == rel) return g;
	throw std::runtime_error("game missing: " + id + "/" + rel);
}

int main(int argc, char** argv)
{
	if (argc != 3) return 2;
	const fs::path root = fs::path(argv[2]) / ("arcade-titles-test-" + std::to_string(getpid()));
	const auto roms = root / "sd1/roms", sd2 = root / "sd2/roms", data = root / "data", conf = root / "systems.conf";
	try
	{
		put(conf, "[fbneo]\nname = FinalBurn Neo\nfolder = fbneo\next = zip 7z\n\n"
			"[arcade]\nname = Arcade\nfolder = arcade\next = zip\n\n"
			"[nes]\nname = NES\nfolder = nes\next = zip\n");
		for (const auto* filename : {"1941.zip", "1941j.zip", "SF2.7Z", "mslug.zip", "kof98.zip", "Custom_Rename.zip", "neogeo.zip", "ffight.zip"})
			put(roms / "fbneo" / filename, "fixture");
		put(roms / "arcade/ffight.zip", "fixture");
		put(roms / "nes/mslug.zip", "fixture");
		put(sd2 / "fbneo/sub/mslug.zip", "fixture");
		const auto gamelist = roms / "fbneo/gamelist.xml";
		const std::string xml = "<gameList><game><path>./mslug.zip</path><name>My Metal Slug</name><sortname>Custom sort</sortname></game>"
			"<game><path>./ffight.zip</path><genre>Fighting</genre><developer>Custom studio</developer></game>"
			"<game><path>./kof98.zip</path><name>List Title</name></game></gameList>";
		put(gamelist, xml);
		put(data / "game-titles.tsv", "fbneo/kof98.zip\tMy KOF\tMy sorting\n");
		put(root / "run/sd2/roms", sd2.string() + "\n");
		setenv("BANANA_RUN", (root / "run").c_str(), 1);
		banana::Library lib(conf, roms, data, root / "assets", argv[1]);
		lib.scan();
		check(find(lib,"fbneo","1941.zip").title == "1941: Counter Attack (World 900227)", "world revision suffix lost");
		check(find(lib,"fbneo","1941j.zip").title == "1941: Counter Attack (Japan)", "Japan revision lost");
		check(find(lib,"fbneo","SF2.7Z").title == "Street Fighter II: The World Warrior (World 910522)", "case-insensitive 7z lookup");
		const auto metal = find(lib,"fbneo","mslug.zip");
		check(metal.title == "My Metal Slug" && metal.sort == "Custom sort", "gamelist name/sort overridden");
		const auto kof = find(lib,"fbneo","kof98.zip");
		check(kof.title == "My KOF" && kof.sort == "My sorting" && kof.scraped == "List Title", "user title/sort not first");
		const auto fight = find(lib,"fbneo","ffight.zip");
		check(fight.title == "Final Fight (World, set 1)" && fight.genre == "Fighting" && fight.developer == "Custom studio", "nameless gamelist metadata not preserved");
		check(find(lib,"fbneo","Custom_Rename.zip").title == "Custom Rename", "unknown or custom filename changed");
		check(find(lib,"fbneo","neogeo.zip").title == "neogeo", "BIOS entry became invented title");
		check(find(lib,"arcade","ffight.zip").title == "Final Fight (World, set 1)", "legacy arcade shelf not mapped");
		check(find(lib,"nes","mslug.zip").title == "mslug", "unrelated console altered");
		const auto secondary = find(lib,"fbneo","@sd2/sub/mslug.zip");
		check(secondary.title == "Metal Slug - Super Vehicle-001" && secondary.path == (sd2 / "fbneo/sub/mslug.zip").string(), "SD2 nested path/name");
		check(find(lib,"fbneo","1941.zip").path == (roms / "fbneo/1941.zip").string(), "launch path changed");
		lib.setGameTitles("fbneo/kof98.zip", "", "");
		check(find(lib,"fbneo","kof98.zip").title == "List Title", "reset did not restore gamelist title");
		lib.setGameTitles("fbneo/1941.zip", "My 1941", "");
		check(find(lib,"fbneo","1941.zip").title == "My 1941", "user rename not honored");
		lib.setGameTitles("fbneo/1941.zip", "", "");
		check(find(lib,"fbneo","1941.zip").title == "1941: Counter Attack (World 900227)", "reset did not restore database title");
		check(read(gamelist) == xml && read(roms / "fbneo/1941.zip") == "fixture", "metadata or ROM changed");
		banana::Library missing(conf, roms, data, root / "assets", root / "absent.tsv");
		missing.scan();
		check(find(missing,"fbneo","1941.zip").title == "1941", "missing database fallback");
		check(find(missing,"fbneo","mslug.zip").title == "My Metal Slug", "missing database lost gamelist title");
		std::cout << "FBNEO_ARCADE_TITLES_PASS\n";
		fs::remove_all(root);
		return 0;
	}
	catch (const std::exception& e)
	{
		std::cerr << "FAIL: " << e.what() << "\n";
		fs::remove_all(root);
		return 1;
	}
}
