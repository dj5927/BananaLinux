// Test the actual home row assembled by Library::scan, using the shipped systems.conf.
#include "library.h"
#include "lang.h"
#include "theme.h"
#include "../rnds/RndsRaster.h"
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
namespace banana { std::string themedIcon(const std::string&, const std::string& def) { return def; } }
namespace rnds { Bitmap romIcon(const std::string&) { return Bitmap(); } }
extern "C" int stbi_write_png(char const*, int, int, int, const void*, int) { return 0; }
namespace fs = std::filesystem;

int main(int argc, char** argv) {
    if (argc != 3 && argc != 4) return 2;
    if (argc == 4 && !banana::lang::load(argv[3], "ko", banana::lang::uiParts())) return 2;
    auto pattern = (fs::path(argv[2]) / "3ds-shelves.XXXXXX").string();
    if (!mkdtemp(pattern.data())) return 2;
    const fs::path root = pattern, roms = root / "roms", sd2 = root / "sd2", data = root / "data";
    struct Clean { fs::path p; ~Clean() { std::error_code e; fs::remove_all(p, e); } } clean{root};
    auto write = [](const fs::path& p, const std::string& bytes) {
        fs::create_directories(p.parent_path());
        std::ofstream f(p, std::ios::binary);
        if (!(f << bytes)) std::exit(2);
    };
    auto modes = [&](const std::string& standard, const std::string& native) {
        write(data/"settings.conf", "shelf.n3ds = "+standard+"\nshelf.3ds_native = "+native+"\nshelf_order = 3ds_native,n3ds\n");
    };
    setenv("BANANA_RUN", (root/"run").c_str(), 1);
    // Use a private assets path so the fixture is independent of installed themes.
    banana::Library lib(argv[1], roms.string(), data.string(), (root/"assets").string());
    int failures = 0, cases = 0;
    auto check = [&](bool ok, const char* message) {
        if (!ok) { std::cerr << "FAIL " << message << "\n"; ++failures; }
    };
    if (argc == 4) {
        check(banana::lang::tr("Ports") == "Ports", "Korean name of Ports stays English");
        check(banana::lang::tr("Pocket Native") == "Pocket Native", "Korean name of Pocket Native stays English");
        check(banana::lang::tr("Nintendo 3DS") == "Nintendo 3DS", "upstream native name stays English");
        check(banana::lang::tr("Files") != "Files", "utility labels remain localized");
        check(banana::lang::tr("Settings") != "Settings", "app UI remains localized");
    }
    const auto oldConfig = root/"old-systems.conf";
    write(oldConfig, "[3ds_native]\nname = Pocket Native\nmaker = Nintendo\nfolder = 3DS_NATIVE\n");
    banana::Library old(oldConfig.string(),roms.string(),data.string(),(root/"assets").string());
    const auto& oldNative = old.systemDefs().front();
    check(oldNative.name=="Nintendo 3DS" && oldNative.maker=="Pocket Native" &&
        oldNative.folder=="3DS_NATIVE", "old system configuration label refresh does not change folder");
    auto expect = [&](const char* name, bool standard, bool native) {
        lib.scan();
        bool a = false, b = false;
        for (int i = 0; i < lib.systemCount(); ++i) {
            const auto& def = lib.shelf(i).def;
            if (def.id == "n3ds") {
                a = true;
                check(lib.system(i).name == "Nintendo 3DS", "standard carousel name");
                check(banana::platformLabel(def) == "Nintendo 3DS", "standard settings list name");
            }
            if (def.id == "3ds_native") {
                b = true;
                const auto tile = lib.system(i);
                check(tile.name == "Nintendo 3DS" && tile.maker == "Pocket Native", "native carousel name and subtitle");
                check(banana::platformLabel(def) == "Nintendo 3DS (Pocket Native)", "native settings list name");
            }
        }
        ++cases;
        if (a != standard || b != native) {
            std::cerr << "FAIL " << name << " expected " << standard << "/" << native << ", got " << a << "/" << b << "\n";
            ++failures;
        }
    };
    modes("auto","auto");
    expect("missing folders", false, false);
    fs::create_directories(roms/"3ds");
    fs::create_directories(roms/"3DS_NATIVE");
    expect("empty folders", false, false);
    fs::create_directories(roms/"3ds/Empty category");
    fs::create_directories(roms/"3DS_NATIVE/Empty category");
    write(roms/"3ds/updata_dlc/patch.3ds", std::string(512,'x'));
    write(roms/"3ds/Pocket Native/README.txt","kit only");
    write(roms/"3DS_NATIVE/Incomplete/game.3ds",std::string(512,'x'));
    expect("folders, DLC and incomplete kit are not games", false, false);
    modes("show","auto"); expect("always standard only", true, false);
    modes("auto","show"); expect("always native only", false, true);
    modes("auto","auto");
    write(roms/"3ds/Empty category/Game.3ds",std::string(512,'x'));
    expect("nested standard game", true, false);
    write(sd2/"3DS_NATIVE/Second Card/game.3ds",std::string(512,'x'));
    write(sd2/"3DS_NATIVE/Second Card/title.so",std::string(64,'x'));
    write(root/"run/sd2/roms",sd2.string()+"\n");
    expect("legacy compiled folder on SD2 is hidden", true, false);
    write(sd2/"3ds/Pocket Native/sd2-070.sh", "  exec \"$d/engine/run\" 0004000000123401\n");
    write(sd2/"3ds/Pocket Native/games/0004000000123401/title.so",std::string(64,'x'));
    write(sd2/"3ds/Pocket Native/roms/0004000000123401.3ds",std::string(512,'x'));
    expect("standard SD1 and 0.7.0 native SD2", true, true);

    modes("hide","auto"); expect("hidden standard despite game", false, true);
    modes("auto","hide"); expect("hidden native despite game", true, false);
    modes("auto","auto");
    fs::remove(roms/"3ds/Empty category/Game.3ds");
    write(sd2/"3ds/Second.3ds",std::string(512,'x'));
    expect("both games only on SD2", true, true);
    fs::remove(root/"run/sd2/roms");
    expect("last games removed or SD2 unmounted", false, false);
    modes("show","show"); expect("both always despite no games", true, true);
    fs::remove(data/"settings.conf");
    expect("unset display modes", false, false);
    auto kit=roms/"3ds/Pocket Native";
    const auto id="0004000000123400";
    write(kit/"engine/run", "# synthetic helper not a game");
    write(kit/"engine/3ds", "# synthetic helper not a game");
    write(kit/"test070.sh", "#!/bin/bash\nd=\"$(dirname \"$0\")\"; [ -f \"$d/engine/run\" ] || d=\"$d/Pocket Native\"\nexec \"$d/engine/run\" 0004000000123400\n");
    write(kit/"games"/id/"title.so",std::string(64,'x'));
    expect("0.7.0 with missing sibling ROM", false, false);
    write(kit/"roms/0004000000123400.3ds",std::string(512,'x'));
    expect("0.7.0 game on native shelf only", false, true);
    write(kit/"test070.sh", "#!/bin/bash\nexec bash \"$d/engine/run\" 0004000000123400\n");
    expect("0.7.5 bash launcher on native shelf only", false, true);
    write(kit/"legacy.sh", "#!/bin/sh\nexec \"$(dirname \"$0\")/pocket-native/run.sh\" \"0004000000123300\"\n");
    write(kit/"pocket-native/games/0004000000123300/game.3ds",std::string(512,'x'));
    write(kit/"pocket-native/games/0004000000123300/title.so",std::string(64,'x'));
    lib.scan();
    bool oldGame=false,newGame=false;
    for(int n=0;n<lib.systemCount();++n) {
        const auto& sh=lib.shelf(n);
        if(sh.def.id!="3ds_native") continue;
        lib.openLibrary(n);
        check(lib.gameCount() == 1 && lib.game(0).sub == "Nintendo 3DS (Pocket Native)", "native game list platform label");
        check(lib.gameCount() == 1 && lib.game(0).title == "test070", "game title is unchanged");
        for(const auto& game:sh.games) {
            oldGame |= game.title=="legacy";
            newGame |= game.title=="test070";
        }
    }
    if(oldGame || !newGame) { std::cerr << "FAIL only 0.7.0 names should be visible\n"; ++failures; }
    if (!failures) std::cout << "PASS " << cases << " 3DS home-shelf cases\n";
    return failures ? 1 : 0;
}
