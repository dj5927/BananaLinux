#pragma once
#include "standalone_menu_tap.h"
#include "complink.h"
#include "parental.h"
// banana-ui: the settings screen (Start in the menu), drawn in ROCKNIXDS Pixel's look with the engine's own pieces
// (its box styles painted by rnds::paintBox, Pixelify Sans, the theme's pixel icons). Bottom panel: the list, one
// row per setting in the slots' style, ◀ value ▶ on the right, and the B / A chips; top panel: the setting's
// section icon, its name and what it does. Every change is applied and saved at once:
//   /data/banana/settings.conf     the menu's (theme, motion, sounds, clock, splash, Wi-Fi, Bluetooth)
//   /data/banana/bananad.conf      sleep and the LEDs (bananad reloads it on SIGHUP)
//   /data/banana/superdrastic.conf SuperDrastic's shader and CPU clock (run-drastic reads it)
//   /data/bananads/bananads.conf   BananaDS's own settings (shader, 3D resolution, ...; BananaDS reads it)
//   /data/drastic/config/drastic.cfg  the DS's 3D resolution
//   /sys/class/backlight + /data/banana/backlight   brightness
// and the shelf's Files (settings_files.cpp): the cards' folders, copied, moved, renamed and deleted through fileops.h
// and its servers (settings_servers.cpp): banana/nas.conf through banana-fetch, its jobs in banana/downloads
#include "../rnds/RndsUI.h"
#include "input.h"
#include "wifi.h"
#include "bluetooth.h"
#include "colors.h"
#include "speaker_eq.h"
#include "pokemon.h"
#include "gamecomp.h"
#include "gba/panel.h"
#include "achievements.h"
#include "lang.h"
#include "hangul.h"
#include "pc98_pointer.h"
#include <array>
#include <map>
#include <memory>
#include <mutex>
#include <functional>
#include <set>
#include <string>
#include <vector>

namespace banana::gba { class Host; }
namespace banana::files { struct Card; }

namespace banana
{
	struct SPal;	// (settings_draw.h: the palette)
	struct SwanOption;
	class VirtualMouse;
	class VirtualKeyboard;	// (vkbd.h: the panel's keyboard, on /dev/uinput)
	class Settings
	{
	public:
		// every Settings row's help and every game page row's (as the panel would lay it out now: the language's too)
		// that doesn't fit its box at the smallest size, one line each to log; and how many were checked (ui/tests)
		int helpCheck(const std::function<void(const std::string&)>& log);
		bool emulatorDefaultsCheck(const std::function<void(const std::string&)>& log);
		bool pspNativeProfileCheck(const std::string& rom);
        bool forkCompactMenusCheck(const std::function<void(const std::string&)>& log);
		bool retroarchSettingsCheck(const std::function<void(const std::string&)>& log);
        bool n64CoreMenuCheck(const std::string& rom);
		Settings(rnds::Backend* be, const std::string& assets, const std::string& dataDir, float scale, const std::string& variant);
		void setVariant(const std::string& variant);	// "dark", "light", or "carts" (dark, in Inter: setFontDir first)
		void setFontDir(const std::string& dir) { fontDir = dir; }
		// the library's systems.conf and ROM folder (Files: the card is the ROM folder's parent, the systems' folders stay put)
		void setLibraryPaths(const std::string& systems, const std::string& roms) { systemsConf = systems; romRoot = roms; }
		void open();
		void openPower();	// the Power list (Sleep, Restart, Shut down): Y on the groups
		void openSection(const std::string& section);
        bool openPlatformDefaults(const std::string& system);
        bool platformDefaultsCheck(const std::function<void(const std::string&)>& log);

		bool selectHeadlessSetting(const std::string& key);	// a list with no tile (Shown systems)
		// the systems for Shown systems (id, name): settings.conf's shelf.<id>; a change there is SHELVES
		// the systems for Shown systems (id, name); withGames: the ids with games on the card (Scrape artworks > Systems
		// lists those, and any set to Skip)
		void setSystems(const std::vector<std::pair<std::string, std::string>>& systems, const std::set<std::string>& withGames = {});
		void setPocketRomRoots(std::function<std::vector<std::string>()> roots) { pocketRomRoots = std::move(roots); }
		std::vector<std::pair<std::string, std::string>> shelfSystems;
		std::set<std::string> gameSystems;	// (setSystems' withGames)
		void toRow(const std::string& key);
		void addShelfRows();
		void close();
		// the shelf's Files tile: the cards' folders and files, copied, moved, renamed and deleted (settings_files.cpp)
		void openFiles();
		// the headless test's Files jobs on their own thread, as on the handheld (BANANA_FILES_ASYNC; else in sync mode
		// they are done at once)
		bool filesAsync = false;
		bool filesWorking() const;	// a Files job still at work on its thread (the headless test waits for it)
		// a roms folder on the second card not offered to the library yet (a download or an unpacking made it): offered
		void offerSd2Roms();
		// banana-fetch's session (Files' servers) stopped: when Settings closes, and the menu at its end
		void closeServers();
		// a card came or went (the host saw the mount table change): Files' cards again; true when that changed the page
		bool cardsChanged();
		// a line for the log (a Files job's outcome, an action refused): the host's logf
		std::function<void(const std::string&)> log;
		// the first-time setup, from the host: boot = the first boot's (it ends in the host's Welcome and the menu:
		// takeSetupFinished), else as from Settings > System (it ends back in Settings); at: the slide to start on (a
		// setup cut off by a restart or a language change: banana/setup-step)
		void setup(bool boot = true, const std::string& at = "") { mOpen = true; openSetup(boot, at); }
		bool takeSetupFinished() { bool r = setupEnded; setupEnded = false; return r; }
		std::string ownerName() { return dsName(); }
		std::string setupState();	// (the tests) the slide, its choices and the checks' results, as a line	// the DS's name ("" none): the Welcome says it
		// banana/setup-step: the slide a setup was on ("" none) and whether it was the boot's
		static std::string setupStep(const std::string& dataDir, bool* boot = nullptr);
		static bool setupNeeded(const std::string& dataDir);	// no setup-done, or one from before 0.5.0's setup
		static constexpr const char* SETUP_MARK = "setup 2";
		// (the host's library) how many games have a cover, of how many: the Box art slide says so for art fetched before
		std::function<std::pair<int, int>()> artCount;
		// a title card on black (the host's arrival and Welcome): l1 on the top panel at y (CSS px), l2 under it in the
		// muted colour; the bottom panel black
		void renderCard(const std::string& l1, const std::string& l2, float y, float size);
		// the shelf's Bshare tile: files to and from phones and computers with LocalSend (settings_bshare.cpp)
		void openBshare();
		// Bshare's helper serving (seen by LocalSend's apps, receiving): from the start while Receive is on
		static void bshareServe(bool want);
		bool bshareReceiving() const;
		bool isOpen() const { return mOpen; }
		std::vector<std::string> deletedFiles;	// what the last Delete game removed (DELETED)
		int gridCount() const;	// the groups with a tile (Power has none)
		int powerGroup() const;	// -1: none
		// the on-screen keyboard is up (a password or an account being typed): the flight recorder leaves touches'
		// positions out while it is
		bool typing() const { return mOpen && page == KEYBOARD; }
		bool devOn = false;		// System's Developer options row unlocked (settings.conf's developer; PR #94)
		int aboutTaps = 0;		// A's on System > About so far (seven unlock it)
		bool animating() const;	// the highlight or the list still easing into place: frames wanted

		// The game panel (settings.cpp, end): while a RetroArch game runs on one panel through a DRM lease, the other
		// shows the game's RetroAchievements (progress and the latest unlocks with their badges) and touch tiles for
		// RetroArch (save, load, its menu, fast forward, quit), in the in-game menu's look.
		enum GameAction { G_NONE, G_SAVE, G_LOAD, G_MENU, G_FFWD, G_QUIT, G_LOADSLOT, G_RESET, G_FPS, G_TOUCHMODE, G_TUBE };
		void gameOpen(const std::string& title, const std::string& system, int screen, bool touch);
		// the panel's on-screen keyboard (a computer's game: C64, ZX Spectrum): the virtual keyboard the emulator
		// reads as a USB one (vkbd.h), made before the game starts. null: no Keys tile on the panel
		void gameKeyboard(VirtualKeyboard* k) { vkbd = k; }
		void gameMkxpKeyboard(int fd) { gMkxpKeyboardFd = fd; }
		void gameMouse(VirtualMouse* m) { vmouse = m; }
		void gameComputerPanel(const std::string& mode) {
			if (!gTouch) return;
			if ((mode == "pc98" || mode == "combined" || mode == "mouse" || mode == "keyboard") && vmouse && vkbd) {
				gCombinedOpen = true; return;
			}
			if (mode == "mouse" && vmouse) gMouseOpen = true;
			if (mode == "keyboard" && vkbd) gKeysOpen = true;
		}
		// the game's file (before gameOpen): its save states' names (RetroArch's: <name>.state, .state1 ... in
		// /data/states, thumbnails <state>.png) for the panel's States view (a tap on the achievements box)
		void gameRom(const std::string& rom, const std::string& stateDir = "/data/states");
		// the game's system id (systems.conf's [id], before gameOpen): the Achievements list's console when the game panel
		// has no game id from the emulator yet
		void gameSystem(const std::string& id) { gSysId = id; }
		void swanNative(bool on) { gSwanNative=on; }
		bool kyuhachiMenu=false;
		void kyuhachiMenuToggle();
		GameAction kyuhachiTakeAction() { auto action=kyuhachiAction;kyuhachiAction=G_NONE;return action; }
		bool swanMenuActive() const { return gSwanNative && gSwanMenu; }
		bool swanKeyEvent(const InputEvent& ev, GameAction& action);
		void gameProjectKey(const std::string& key) { gProjectKey = key; }
		// PPSSPP's game (before gameOpen, after gameRom): its log for the achievements (run-psp's --log), the account
		// from the setup, its own hotkeys' names on the tiles, and no States view (its states aren't RetroArch's)
		void gamePpsspp(bool on) { gPsp = on; }
		int gameSlot() const { return gSlotPick; }	// G_LOADSLOT's slot
		void gameClose();
		bool gameUpdate(double nowMs);		// true: the panel changed (a log line, a reply, a badge, a flash ending)
		// true once after something the player should see came up on the panel (an achievement unlocked): it wakes a
		// dimmed bottom panel, as a touch does (gameplay buttons don't)
		bool gameWake() { bool w = wake; wake = false; return w; }
		void gameRender();
		// Only the actual game owner may enable this after runtime, lease and audio qualification.
		bool gameTubeOffer(bool available) {
			if (gTubeOffer == available) return false;
			gTubeOffer = available;
			if (!available && gDown == 7) gDown = gFlash = -1;
			return true;
		}
		bool gameLibretroFastForward(bool on) {
			if (gLibretroFast == on) return false;
			gLibretroFast = on;
			return true;
		}
		bool gameQuitPending() const { return gQuitConfirm; }
		bool gameConfirmKey(const InputEvent& ev, GameAction& action);
		void gameRequestQuit();
		bool pc98Touch(const InputEvent& ev, GameAction& action);
        bool setKyuhachiDirectTap(bool on) {
            if(kyuhachiDirectTap==on) return false;
            clearPc98Touch();kyuhachiDirectTap=on;return true;
        }
		GameAction gameTouch(float x, float y, bool down);	// device px on the panel's screen
		GameAction saTopTouch(float x,float y,bool down);
		bool rpgMenuActive() const { return gRpgMenu; }
		int saQuickSlot() const { return gSaSlot; }
		bool saQuickFast() const { return gSaFast; }
		bool rpgPauseRequested() const { return gRpgPaused || gRpgMenu || gRpgConfirm != 0 || gQuitConfirm; }
		bool psp20Settings() const;
        bool psp20ForGame(const std::string& rom);
		void portHotkeyOnly(bool on) { gPortBlind=on; }
		// Only the dual PSP route can lose both Banana scanout surfaces.
		void pspUseNativeMenuFallback() {
			closeRunningGameSettings();
			gRpgTopMenu=gRpgMenu=gRpgPaused=gQuitConfirm=false;
			gRpgConfirm=0;
			gPortBlind=true;
		}
		void easyVmu(const std::string& path) { gEasyVmu=path; }
		void portCover(const std::string& path);
		bool rpgTopMenu() const { return gRpgTopMenu; }
		void rpgSetTopMenu(bool on) { gRpgTopMenu=on; }
		void rpgMenuToggle();
		void rpgMenuKey(Key key);
		bool rpgKeyEvent(const InputEvent& ev, GameAction& action);
		int rpgConfirmation() const { return gRpgConfirm; }
		bool rpgLaunchStatus(const std::string& phase,const std::string& runtime) {
			if (phase==gRpgPhase && runtime==gRpgRuntime) return false;
			if (runtime=="Fast forward on") gSaFast=true;
			else if (runtime=="Fast forward off" || phase=="starting" || phase=="failed" || phase=="user-exit") gSaFast=false;
			gRpgPhase=phase; gRpgRuntime=runtime; return true;
		}
		bool gameKeysOpen() const { return gKeysOpen; }	// (tests: the panel's keyboard page is up)
		// (tests: what the GBA Pokémon companion's panel shows: "game" (the tiles), "pages:<page>", "" without one; the
		// game companion's: "game" or "gc:<page>")
		std::string gamePanelView() const;
		// a Game Boy Advance game's own emulator (the game page; banana/gba-per-game.conf, "<ROM file name> = banana|gbads",
		// no line: as the list; gbarun.h)
		bool gbaOptionsCheck(const std::string& supported,const std::string& plain);
		std::string gbaGameChoice(const std::string& path);
		std::string gbaEmulator(const std::string& romName) { return perGame("gba-per-game.conf", romName); }
		// a button pressed while the game runs (its evdev code; the game has it too): F shows the menu (its tiles, where
		// F's combos are printed), a button whose job is Companion (Settings > Other systems > Buttons > Game Boy
		// Advance: Back's, by default) switches between the menu and the companion. True: the panel changed
		bool gameButton(int code, double nowMs);
		void gameTouchMove(float x, float y);				// a press moving (the GBA companion's pages scroll by drag)
		// the GBA Pokémon companion's pages (gba/panel.h) for the game the host runs one for: host, null none (after
		// gameOpen, with companion set); gbaRelease before the host goes
		void gbaAttach(gba::Host* host);
		void gbaRelease();
		int gbaReady() const { return gbaPanel.ready(); }			// (tests: 1 its data read, -1 none, 0 not yet)
		std::string gbaTitle() const { return gbaPanel.title(); }
		bool gameProgress(int& unlocked, int& total);			// the game's achievements, once the server said
		// the Pokémon companion (pokemon.h), when the host runs one for this game: the party, the battle and the
		// achievements as tabs in the panel's middle box (set before gameOpen, null after gameClose)
		pkmn::Companion* companion = nullptr;
		// the game companion (gamecomp.h) for another GBA game with a definition: its seven pages as tabs, the same way
		// (set before gameOpen, null after gameClose; never both)
		gcomp::Engine* gameComp = nullptr;
		// the emulator's memory export (complink.h), when it attached to it: its RetroAchievements block (rich presence,
		// unlocks, the achievements closest to done) replaces RetroArch's log (set before gameOpen, null after gameClose)
		const CompLink* link = nullptr;
		// (tests) every page of the game companion's game drawn once, its values as read so far: a line for each page
		// that needs more than one screen, a tab that falls back to the page's kind, a short reference page
		int gcAudit(const std::function<void(const std::string&)>& log);
		void gcShow(int view) { gcView = view; gcScreen = 0; gcList = gcRow = -1; if (gameComp) gameComp->want(view >= gcomp::NUM_PAGES ? -1 : view); }	// (tests)
		// box art (banana-scrape) finished since the last call: the library is read again
		bool takeLibraryChanged() { bool r = libChanged; libChanged = false; return r; }

		// what the host has to do after an input (ACTED: a page did something that changes no setting, as Files' copy or
		// rename: the select sound alone, not CHANGED's settings.conf read again and the menu's texts made again)
		enum Result { NONE, MOVED, CHANGED, CLOSED, THEME, REBOOT, POWEROFF, SEARCH, TITLES, LANGUAGE, DELETED, SHELVES, ACTED, PSP_FIRMWARE, PSP_XMB, LAUNCH };
		// LAUNCH: an entry of the library to start (launchPath: Other systems > Open RetroArch; the Settings already closed)
		std::string launchPath;
		static constexpr const char* RA_MENU_ENTRY = "/usr/share/banana/apps/retroarch/RetroArch.app";
		// DELETED: the game page's Delete game removed the ROM (deletedFiles says what went): the library read again
		// SELECT in the menu: the keyboard alone, for a search of the games; SEARCH when it is done, with the text in
		// searchText (empty: the search taken away)
		void openSearch(const std::string& start);
		// X on a DS game in the library: which emulator runs this one game (title shown, ROM file name as the key)
		// X on a game: its own page. A DS game's emulator and shader, and every game's name and sort title (#29):
		// TITLES when one of those was typed, with them in gameName / gameSort for gameKey ("" each: as scraped)
		void openGame(const std::string& title, const std::string& romName, bool nds = true,
			const std::string& key = "", const std::string& name = "", const std::string& sort = "", const std::string& path = "",
			const std::string& scraped = "", const std::string& system = "", bool running = false,
			const std::string& activeEngine = "", bool libraryDirect = false);
		// Same per-game settings/storage as the library X menu, without file/library actions during gameplay.
		bool openRunningGameSettings(const std::string& title,const std::string& romPath,
			const std::string& libraryKey,const std::string& system,const std::string& activeEngine = "",bool direct = false);
		std::string gameCoreOverride(const std::string& system,const std::string& path);
		bool runningGameSettingsOpen() const { return mOpen && pgRunning; }
		void closeRunningGameSettings() { if (runningGameSettingsOpen()) close(); }
		std::string gameKey, gameName, gameSort;
		bool achWorking() const;	// (tests) the Achievements page's list still being made, or its badges fetched
		std::string achState() const;	// (tests) "<state> <items> <unlocked> offline|online", or "closed"
		// a game's Achievements page straight away (its game page under it: B goes there), for a game of the library
		void openAchievements(const std::string& title, const std::string& path, const std::string& system);
		bool gameAchShown() const { return gAchOpen; }	// (tests) the game panel's list is up
		// the display's colour table (main: Display::setColors), for Screen colours: off while its page is up, the saved
		// values when it closes
		std::function<std::string(const ScreenColors&)> setColors;	// "" when it took, else why not
		bool colorsOpen() const { return mOpen && page == COLORS; }
		std::string searchText;
		std::function<int(const std::string&)> searchCount;
		// Parental controls: every game on the card, whatever the controls hide (the host's library), for Allowed games
		std::function<std::vector<parental::GameRef>()> allGames;
		// the menu with Parental controls on: Settings opens on the PIN's keypad, the rest only once it's right
		void openLocked() { open(); openPin(PIN_UNLOCK); }	// the games the text typed so far finds (the host's library)
		// wakes the host's loop from another thread (a Files job finished: update() takes it); unset, the pages look
		// for it on their own wake instead
		std::function<void()> wakeHost;
		Result press(Key k);
		Result touch(float x, float y, bool down);	// bottom panel, device px
		void render();
		bool gamepadOpen() const { return mOpen && page == GAMEPAD; }
		bool gamepadCalibrationOptionsOpen() const
		{
			return gamepadOpen() && gamepadView == PAD_OPTIONS && gamepadCanSave && gamepadHaveRaw;
		}
		std::function<gamepad::Pad()> gamepadSample;
		Result gamepadInput(const InputEvent& e);
		// the textures the pages keep (the headless test's mem): their entries, the bytes they hold, the byte budget
		struct CacheStats { size_t entries = 0, bytes = 0, budget = 0; };
		CacheStats cacheStats() const;
		void trimCache();	// a game is starting: what the pages last drew stays, the rest of the cache goes
		// background work (the Wi-Fi scan, joining a network): true when something changed and wants a frame
		bool update(double nowMs);
		// ms until update() has something to do, -1 nothing pending
		int nextWake(double nowMs) const;
		int pageWake(double nowMs) const;	// (the pages' own)
		// run commands at once instead of in the background (the headless test)
		void setSync(bool on) { sync = on; }

		// a notification over the screen being drawn (between the backend's beginScreen and endScreen): a banner across
		// the top as the toasts' (one look for all of them), its sign in the accent's square, a title and a line or
		// two. notice: the battery at percent in the square; banner: sign 1 a tick, 2 a cross, 3 an exclamation mark
		void notice(const std::string& title, const std::string& body, int percent);
		void banner(const std::string& title, const std::string& body, int sign, uint32_t accent);
		// the volume or brightness keys' level: a small bubble near the bottom of the panel, its label, the percent and
		// a bar (drawn like notice)
		void level(const std::string& label, int percent);
		void levelOn(rnds::Backend* target,const std::string& label,int percent);
		// Parental controls' play time left today (minutes, rounded up), as a pill centred on (cx, cy) on the top
		// screen, over every theme's status bar: in the accent, red for the last 5 minutes; "20 min" and no "left" when
		// it wouldn't fit in room
		void timeLeftPill(long minutes, float cx, float cy, float room = 640);
		// a pop-up along the top of the top panel in ROCKNIXDS's look (the RetroAchievements account check's result);
		// the host draws it over the top panel while Settings is open
		void drawToast(double nowMs);
		// banana-ui's own arguments for drawing a theme's picture headless (--assets, --banana, --systems, --roms)
		std::string thumbArgs;
		// the same pop-up for the menu (Settings closed): the host's own message ("i" sign, the accent colour)
		void popup(const std::string& l1, const std::string& l2);
		void pspFirmwareNotice(const std::string& title, const std::string& detail, int icon = 0);

	private:
		struct Item
		{
			std::string section, icon, label, help;
			std::string mirror;						// a hotkeys page's L2 to R3 (INFO): the row whose value it shows
			std::string file, key;					// where it is kept ("" for the special ones)
			std::vector<std::string> names, values;	// shown, stored
			std::vector<std::string> hints;			// what each option does, a short line (optional; the top screen)
			std::string def;						// the value shown while the file has none, when it isn't the first choice
			int at = 0;
			enum Kind { CHOICE, BRIGHTNESS, VOLUME, INFO, ACTION, PAGE } kind = CHOICE;
		};
		rnds::Backend* be;
		std::string assets, data;
		float s;
		bool light = false, mOpen = false;
        // Only the root opened from the home platform's X shortcut exits to the carousel.
        std::string homeDefaultsSection;
        bool homeDefaultsRa = false;
		std::vector<Item> items;
		struct PageReturn { std::string target, section, key; };
		std::vector<PageReturn> pageReturns;
		std::string langHelp;	// (the Language row's help: who translated each)
		std::string coreSig;	// the RetroArch cores installed when the rows were made (coreSignature)
		int sel = 0, top = 0, armed = -1;			// armed: an action waiting for its second A
		std::map<std::string, std::pair<int, int>> returnTo;	// a subpage's row key -> its parent row's sel and top
		// the groups (the items' sections, in order): Settings opens on a grid of them, as the in-game menu's main page;
		// A opens one's list, B goes back to the grid
		std::vector<std::string> groups;
		std::map<std::string, std::string> groupIcon;	// a section's icon: its first row's as build adds them, whatever ORDER puts first
		int gsel = 0;
		bool inGroups = true;
		int groupOf(int item) const;			// the group an item is in
		int groupStart(int g) const, groupEnd(int g) const;	// its items: [start, end)
		std::string groupHint(int g, int names = 2) const;	// what is in it, for its tile (its first rows' names)
		// a section's place: the tile's section down to its own, through the rows that open each subpage
		// (Nintendo DS, SuperDrastic, SuperDrastic hotkeys); a tile's section alone
		std::vector<std::string> sectionPath(const std::string& section) const;
		const Item* itemByKey(const std::string& key) const;	// the first row with that key, or none
		Result pressGroups(Key k);
		void renderGroups();
		bool downOnRow = false;
		float downX = 0, downY = 0;
		std::string about, wifiInfo, ip;
		// System > About's facts, a label and its value each, for the top screen while the row is on (refreshInfo)
		std::vector<std::pair<std::string, std::string>> aboutFacts;

		// the Wi-Fi pages: the networks around, and the keyboard for a password (settings-wifi.cpp)
		enum Page { LIST, NETWORKS, KEYBOARD, UPDATES, SETUP, GAME, ARTPICK, COLORS, BLUETOOTH, THEMES, CREDITS, PICKGAMES, FILES, BSHARE, SERVERS, SPEAKEREQ, ACHIEVEMENTS, GAMEPAD, SHELF_ORDER, RASETTINGS, TEXT, MKXP_PAD, PIN, KIDGAMES } page = LIST;
		struct RaOption { std::string key,label,help,category,base,current; std::vector<std::string> values,names; bool own=false,locked=false; };
		struct RaRow { int option; std::string id,label,help; };
		std::vector<RaOption> raOptions;
		std::vector<RaRow> raRows;
		std::map<std::string,std::string> raCategories;
		std::string raSystem,raGame,raCoreName,raFrontend,raGroup,raError,raStandalone,raCoreOverride,raResolvedCore;
		std::function<std::vector<std::string>()> pocketRomRoots;
		std::string raPocketKit; // the common editor saves only to the kit it loaded
		bool raFromGame=false,raBusy=false,raResetAsk=false,raChanges=false,raOpenControls=false;
		bool raSaving=false,raCloseAfterSave=false,raResetPending=false;
		bool raDiscardResult=false,raReopenAfterDiscard=false;
		std::map<std::string,std::string> raEdits;
		std::set<std::string> raRemoved;
		int raTab=0,raSel=0,raTop=0,raModified=0;
		wifi::Job raJob;
		wifi::Job perfectOverlayJob;
		bool perfectOverlayBusy = false;
		bool raSettingsAvailable(const std::string& system) const;
		std::string standaloneSettings(const std::string& system) const;
		void openRaSettings(const std::string& system,const std::string& game,bool fromGame,const std::string& standalone="",const std::string& core="",bool controls=false);
		void startRaJob(const std::string& action,const std::string& key="",const std::string& value="");
		bool pollRaJob();
		void rebuildRaRows();
		Result pressRaSettings(Key k);
		GameAction kyuhachiAction=G_NONE, kyuhachiAfterSave=G_NONE;
		int kyuhachiConfirm=0;
		bool kyuhachiPausePage() const { return pgRunning && raStandalone=="kyuhachi"; }
        // Every emulator helper editor shares the same compact geometry.
        bool compactRaPage() const { return true; }
        using NativeTabs = std::vector<std::pair<int,std::vector<int>>>;
        struct NativeRow { std::string label,value; bool choice=false,action=false,named=false; };
        bool compactNativeList() const;
        NativeTabs nativeTabs(bool game) const;
        int nativeTabOf(const NativeTabs& tabs,int selected) const;
        void nativeSelect(bool game,int row);
        Result nativeNavigate(bool game,Key key);
        Result nativeTouch(bool game,float cx,float cy);
        bool nativeGameAction(int row) const;
        void renderNativeCompact(bool game,const std::string& title,const std::string& detail,
            const std::function<NativeRow(int)>& rowOf,const char* action);
        bool pocketNativeGamePage() const { return !pgRunning && pgSystem=="3ds_native" && !pgPath.empty(); }
        static constexpr int COMPACT_TAB_Y=62, COMPACT_TAB_H=34, COMPACT_LIST_Y=106;
        static constexpr int COMPACT_ROW_H=34, COMPACT_ROWS=8, COMPACT_HELP_Y=382, COMPACT_FOOTER_Y=422;
        static constexpr int COMPACT_LIST_END=COMPACT_LIST_Y+COMPACT_ROWS*COMPACT_ROW_H;
		Result pressKyuhachiPause(Key key);
		void finishRaSettings();
		Result touchRaSettings(float x,float y);
		void renderRaSettings();
		// Shown systems > manual order. Edits remain staged until START.
		std::vector<std::string> orderDefaults, orderAtOpen, orderEdit;
		int orderSel = 0, orderTop = 0;
		bool orderHolding = false;
		std::vector<std::string> orderBeforeGrab;
		void openShelfOrder();
		void moveShelfOrder(int target);
		Result pressShelfOrder(Key k);
		Result touchShelfOrder(float x, float y);
		void renderShelfOrder();
		// Home server > Choose games: the server's games (banana-sync games), a system at a time, ticked to sync
		struct PickGame { std::string sys, key, title; long long bytes = 0; bool on = false, there = false; };
		std::vector<PickGame> pickGames;
		std::vector<std::string> pickSys;		// the systems' folders, in the server's order
		int pickLevel = 0, pickSysSel = 0, pickSel = 0, pickTop = 0;	// level 0: the systems, 1: a system's games
		bool pickLoading = false, pickDirty = false;
		std::string pickError;
		wifi::Job pickJob;
		void openPickGames();
		bool pollPickGames();
		Result pressPickGames(Key k);
		void renderPickGames();
		void savePickGames();
		std::vector<int> pickList() const;		// the games of the system open (indices into pickGames)
		void stopSync();
		// System > Parental controls (settings_parental.cpp, parental.h): the PIN's keypad, to unlock Settings, or to
		// choose a new PIN (typed twice); and the Allowed games, a system at a time, ticked
		enum PinMode { PIN_UNLOCK, PIN_NEW, PIN_AGAIN } pinMode = PIN_UNLOCK;
		std::string pinTyped, pinFirst, pinNote;	// pinNote: the line under the prompt (a wrong PIN, two that differ)
		int pinSel = 0, pinFails = 0;
		double pinWaitUntil = 0;					// after 5 wrong PINs: none taken until then (wall clock, s)
		bool pinThenOn = false;						// the PIN chosen on the way to turning the controls on
		void openPin(PinMode m);
		Result pressPin(Key k);
		Result touchPin(float cx, float cy);
		Result pinKey(int key);						// 0-9 a digit, 10 delete, 11 OK
		void renderPin();
		struct KidGame { std::string sys, key, title; bool on = false; };
		std::vector<KidGame> kidGames;
		std::vector<std::string> kidSys;			// the systems, in the library's order
		int kidLevel = 0, kidSysSel = 0, kidRow = 0, kidSysRow = 0, kidTop = 0;
		bool kidDirty = false;
		void openKidGames();
		std::vector<int> kidList() const;
		Result kidSet(bool on);						// Select all (true) or Deselect all: every game, or the system's
		Result pressKidGames(Key k);
		Result touchKidGames(float cx, float cy);
		void renderKidGames();
		// System > Credits: the people who made this version, from the image's /etc/banana/credits.txt ("[Section]",
		// then "Name = Title" lines; BANANA_CREDITS another file, the host's tests). Never the card's: they belong to the
		// build. No file, or nothing in it: no row
		struct Credit { std::string section, name, title; };
		std::vector<Credit> credits;
		int crSel = 0, crTop = 0;
		static std::vector<Credit> readCredits();
		void openCredits();
		Result pressCredits(Key k);
		void renderCredits();
		// the credits list's lines: a section's heading, then its names (index into credits; -1 - section for a heading)
		std::vector<int> crLines;
		// Display & sound > Theme, A: the themes as a gallery, each a picture of its home screen (the theme's own
		// "preview", else drawn by banana-ui itself, headless, once per theme file, kept in banana/themes/.thumbs)
		std::vector<std::string> thNames, thValues;
		int thSel = 0, thTop = 0;
		wifi::Job thumbJob;
		std::map<std::string, rnds::TexPtr> thumbTex;	// by file (with its time: a picture made again is read again)
		double thumbPoll = 0;
		void openThemes();
		Result pressThemes(Key k);
		Result touchThemes(float cx, float cy);
		void renderThemes();
		std::string thumbFile(const std::string& value, bool bottom) const;
		rnds::TexPtr thumb(const std::string& value, bool bottom);
		void startThumbs();
		// the game page (X on a DS game in the library): its emulator, this game only (banana/nds-per-game.conf, read by
		// run-nds: "<ROM file name> = superdrastic|bananads", no line = Settings > Nintendo DS > Emulator)
		// the game page (X on a DS game): its own emulator and shader, each "As in Settings" (index 0) or a choice
		std::string pgTitle, pgRom;
		int pgRow = 0, pgTop = 0, pgEmu = 0, pgShader = 0, pg3d = 0, pgMic = 0, pgRes = 0, pgTiming = 0, pgCpu = 0;	// (pg3d, pgMic, pgRes, pgTiming, pgCpu: 0 as in Settings)
		bool pgNds = true, pgDsiOnly = false;
		enum PgRow { PG_EMU, PG_SHADER, PG_3D, PG_MIC, PG_NAME, PG_SORT, PG_ART, PG_DELETE, PG_RES, PG_TIMING, PG_CPU, PG_ACH, PG_RPG_RGSS, PG_RPG_SCALE, PG_RPG_FONT1, PG_RPG_FONT2, PG_RPG_FONT1_SIZE, PG_RPG_FONT2_SIZE, PG_RPG_MIDI, PG_RPG_ENCODING, PG_RPG_MKXP_FONT, PG_RPG_FONT_HINT, PG_RPG_FONT_SCALE, PG_RPG_RENDER, PG_RPG_FILENAME_ENCODING, PG_RPG_RUBY, PG_RPG_PATCHES, PG_RPG_FONT_EFFECTS, PG_RPG_PERFORMANCE, PG_MKXP_PAD, PG_RPG_KEY_A, PG_RPG_KEY_B, PG_RPG_KEY_C, PG_RPG_KEY_X, PG_RPG_KEY_Y, PG_RPG_KEY_Z, PG_RPG_KEY_L, PG_RPG_KEY_R, PG_DSCORE_RENDER, PG_DSCORE_RES, PG_DSCORE_RGA, PG_DSCORE_FILTER, PG_DSCORE_EFFECT, PG_DSCORE_INTEGER, PG_DSCORE_BEZEL, PG_DSCORE_ADAPTIVE, PG_DSCORE_AA, PG_DSCORE_FPS, PG_DSCORE_FRAMESKIP, PG_DSCORE_VOLUME, PG_DSCORE_MIC, PG_DSCORE_SHADER, PG_3DS_CIA, PG_3DS_FONT, PG_GUIDE, PG_ART_TOP, PG_ART_BOTTOM, PG_GBA };
		static constexpr PgRow PG_POCKET_GLOBAL=static_cast<PgRow>(int(PG_GBA)+40);
		static constexpr PgRow PG_RA_SETTINGS=static_cast<PgRow>(int(PG_GBA)+1);
		static constexpr PgRow PG_RESET=static_cast<PgRow>(int(PG_GBA)+2);
		static constexpr PgRow PG_PCE_CARD=static_cast<PgRow>(int(PG_GBA)+3);
		static constexpr PgRow PG_BANANADS_SOUND=static_cast<PgRow>(int(PG_GBA)+4);
		static constexpr PgRow PG_CORE=static_cast<PgRow>(int(PG_GBA)+5);
		bool bananaDsGameSound(std::string& current, std::string& base, const char* value = nullptr);
	public:
		bool dsCoreMenuCheck(const std::string& path, const std::function<bool(const char*)>& capture={});
    bool pocketNativeMenuCheck(const std::string& path, const std::function<bool(const char*)>& capture={});
		bool bananaDsSoundCheck(const std::function<void(const std::string&)>& log);
	private:
		bool pgResetArmed=false,pgResetBusy=false;
		wifi::Job pgResetJob;
		void startGameReset();
		bool pollGameReset();
		struct RpgChoice { PgRow row; const char* key; const char* label; const char* help; std::vector<std::string> names, values; };
		std::vector<RpgChoice> rpgChoices(const std::string& system);
		void loadRpgChoices(const std::string& system, const std::string& key, const std::string& rom = {});
		bool setRpgGameOption(const std::string& system, const std::string& key,
			const std::string& field, const std::string& value, bool running);
		std::string pspNativeDisc;
		std::vector<RpgChoice> pgRpgChoices;
		std::vector<RpgChoice> pgDsChoices;
		int globalDsEmulator() const;
		int effectiveDsEmulator() const;
		void rebuildNdsGameRows();
		std::string pgDsIni, pgSaveError;
		std::map<PgRow,int> pgDsValues;
		const RpgChoice* rpgChoice(PgRow row) const;
		const RpgChoice* dsChoice(PgRow row) const;
		std::map<PgRow,int> pgRpg;
		int pgGba = 0;	// a Game Boy Advance game's own emulator (PG_GBA, with GBA DS on the card): 0 as the list, GBA_EMUS
		bool pgDelAll = false, pgDelArmed = false;	// Delete game: its saves, states and art too; A pressed once
		wifi::Job pgCiaJob;
		std::string pgCiaFile, pgCiaStatus, pgCiaHelp;
		bool pg3dsUxbx = false;
		bool pgCiaBusy = false, pgCiaInstall = false, pgCiaAvailable = false;
		void startGameCia(bool install);
		bool pollGameCia();
		std::string pgPath;	// the game's file (Box art: banana-scrape --match)
		std::string pgScraped;	// the game's title without its own name (the page's name compares with it)
		bool pgRunning = false, pgRunningDirect = false;
		bool pgLibraryDirect = false, pgLibraryReturn = false;
		std::string pgActiveEngine;
		std::vector<std::string> pgCoreNames, pgCoreValues;
		int pgCore=0;
		std::string pgSystem;	// the game's system id (the Achievements row's console)
		std::string pgAchValue;	// the Achievements row's value: "12 / 40" from the card's cache, else "Show the list"
		// the game's guide (#203): a text file beside it with its name (<name>.txt or .md), read in the reader; "" none
		std::string pgGuide;
		// ---- the Achievements page (settings_achievements.cpp): a game's whole list from RetroAchievements, read-only.
		// The loader (achievements.h) does the hashing and the network on its threads; the page draws its snapshots
		std::shared_ptr<ach::Loader> achLoader;
		int achSel = 0, achTop = 0, achSeen = -1;
		std::map<std::string, rnds::TexPtr> achTex;	// badge textures by name (name_lock: the greyed one)
		void openAch();
		Result pressAch(Key k);
		Result touchAch(float cx, float cy);
		void renderAch();
		std::string achCacheDir() const { return data + "/cache/ra"; }
		std::string achBadgeDir() const { return data + "/cache/ra-badges"; }
		// the list's pieces, shared with the game panel's list: a row (badge, title, description in up to descLines
		// lines, points, when or Locked), the header's line, an item's state line, a state's sentence
		void achRow(const SPal& p, const ach::Item& it, float y, float h, int descLines, bool on, const rnds::TexPtr& badge);
		rnds::TexPtr achBadge(const std::string& file, std::map<std::string, rnds::TexPtr>& texs);
		static std::string achCounts(const ach::List& l);
		static std::string achStatus(const ach::Item& it);
		static std::string achDate(long long t);
		static std::string achAsOf(const ach::List& l);
		static std::string achStateText(ach::Loader::State st);
		static std::string achPoints(unsigned n);
		void achPlaceholder(const SPal& p, bool unlocked, float x, float y, float size);	// a badge not there (yet)
		bool pgArtDone = false;
		bool pgArtPicked = false;	// a screen's cover changed on the page: the library read again when it closes
		int pgArtTop = 0, pgArtBottom = 0;	// the game's own cover for each screen: GAME_ART_VALUES (0 as for its system)
		std::string pgArtTopOf, pgArtBottomOf;	// what "As for <system>" means now (its system's or all games')	// a cover fetched on the page: the library read again when it closes
		std::vector<PgRow> pgRows;
		std::vector<std::string> pgShaderNames, pgShaderValues;
		std::string gameEmulator(const std::string& rom);
		void setGameEmulator(const std::string& rom, const std::string& emu);
		std::string perGame(const std::string& file, const std::string& rom);
		void setPerGame(const std::string& file, const std::string& rom, const std::string& value);
		Result pressGame(Key k);
		Result touchGame(float cx, float cy);
		void renderGame();
        Page mkxpPadBack = LIST;
        std::vector<unsigned> mkxpPadMap, mkxpHoldMap;
        int mkxpPadAt = 0, mkxpTargetAt = 0;
        bool mkxpPadLong = false, mkxpPadPicking = false, mkxpPadDirty = false, mkxpPadInherit = false;
        std::string mkxpPadError;
        void openMkxpPad(Page back);
        Result pressMkxpPad(Key k);
        Result touchMkxpPad(float x, float y);
        void renderMkxpPad();
		// the keyboard types a text for a purpose: a Wi-Fi password, or an account's name or password
		// (banana/accounts.conf: RetroAchievements for DraStic and RetroArch, ScreenScraper for the scraper to come)
		enum Entry { ENTRY_WIFI, ENTRY_RA_USER, ENTRY_RA_PASS, ENTRY_SS_USER, ENTRY_SS_PASS, ENTRY_IGDB_ID, ENTRY_IGDB_SECRET, ENTRY_SMB_USER, ENTRY_SMB_PASS, ENTRY_SSH_PASS, ENTRY_SSH_CONFIRM, ENTRY_GAME_NAME, ENTRY_GAME_SORT, ENTRY_ART_SEARCH, ENTRY_DS_NAME, ENTRY_SEARCH, ENTRY_HS_ADDR, ENTRY_HS_CODE, ENTRY_BETA_PASS, ENTRY_FOLDER, ENTRY_RENAME, ENTRY_BSHARE_PIN, ENTRY_BSHARE_MYPIN, ENTRY_SERVER } entry = ENTRY_WIFI;
		std::string sshNewPassword;
		std::string entryTitle, entrySub;
		std::string entryHelp;		// what the keyboard is for, when the purpose says it itself (Files' names, Bshare's PINs)
		size_t entryMax = 63;		// the longest text (Wi-Fi's 63; a path or an address is longer)
		Page entryBack = NETWORKS;
		bool entrySecret = false;
		void startEntry(Entry e, const std::string& title, const std::string& sub, Page back, const std::string& start = "");
		Result finishEntry();
		std::string account(const char* key);
		std::string shareUser();
		static void popChar(std::string& t);
		bool koreanEntry() const;
		void keyboardSymbols();
		bool koreanKeys = false;
		HangulComposer koreanComposer;
		std::string smbNewUser;	// the sharing name typed, kept with the password (both at once, or neither)
		std::string dsName();
		void setDsName(const std::string& name);
		std::string sharePassword();
		// the RetroAchievements account typed in the setup, checked with the server at once (on a thread: libcurl)
		struct RaCheck { std::mutex mu; bool done = false; int kind = 0; std::string l2; };	// kind: 1 ok, 2 refused, 3 no network
		std::shared_ptr<RaCheck> raCheck;
		void startRaCheck(const std::string& user, const std::string& pass, const std::string& token = "");
		std::string toast1, toast2;
		uint32_t toastAccent = 0;
		int toastIcon = 0;			// 0 "i", 1 a tick, 2 a cross
		double toastUntil = 0;
		void toast(const std::string& l1, const std::string& l2, uint32_t accent, int icon, double ms);
		void drawPopup();
		// the first-time setup (owner, 2026-10-27: "one thing at a time"): a slide per step, each a title, what it is
		// for, the result so far and its choices (bottom panel), B back and A on a choice, START past it. Run once after
		// the installation (banana/setup-done written at the end) and from Settings > System > First-time setup
		enum Slide { SL_LANG, SL_WIFI, SL_TZ, SL_NAME, SL_RA, SL_ART, SL_DONE };
		enum SetupAct { SA_NEXT, SA_SKIP, SA_LANG, SA_NETWORKS, SA_TEST, SA_TZ, SA_NAME, SA_RA, SA_RACHECK, SA_ART, SA_FINISH, SA_WAIT };
		struct Choice { std::string label, value; SetupAct act; };
		std::vector<Slide> slides;
		std::vector<bool> wskipped;		// the slides passed with Skip (the summary says so)
		bool wizard = false, wizardBoot = false, setupEnded = false;
		int wsel = 0, wpick = 0;		// the slide, the choice picked on it
		int langAt = -1;				// the Language slide's choice (saved with Next: a change restarts the menu)
		// Wi-Fi's test (wifi test: connected with an address, the internet, the clock), its lines as they come in
		// runDir/wifi-test; -1 not known yet, 0 failed, 1 fine
		wifi::Job testJob;
		int tLink = -1, tNet = -1, tTime = -1;
		std::string tIp, tSsid;
		bool testing = false, testAfterJoin = false, autoTested = false, raAuto = false;
		bool statusKnown = false;		// the Wi-Fi status has come in since the setup opened
		double testPoll = 0;
		void startTest();
		bool pollTest();				// true when something to show changed
		// the RetroAchievements check as the slide shows it: 0 not checked, 1 logged in, 2 refused, 3 no answer
		int raKind = 0;
		std::string raLine;
		void openSetup(bool boot, const std::string& at);
		void setupGo(int slide);
		std::vector<Choice> setupChoices();
		Result setupAct(SetupAct a);
		Result pressSetup(Key k);
		void renderSetup();
		void setupDone();
		static const char* slideKey(Slide s);
		std::string wifiTool, wifiConf;
		bool sync = false;
		wifi::Job scanJob, statusJob;
		wifi::Job volJob;			// the Volume row's level (the volume script), read as Settings opens without waiting on it
		bool volPending = false;	// its answer still to be shown (a press on the row first: the press's level stays)
		// the game page's Box art (#28): the names banana-scrape --search found for the words typed, one picked, and
		// banana-scrape --match fetching its pictures
		wifi::Job artJob;
		std::vector<std::string> artNames;
		int asel = 0, atop = 0;
		bool artMatching = false;
		std::string artWords;
		void saveGameRows();
		bool pgChanged = false;	// a DS row changed (and kept) since the game page opened
		Result pressArt(Key k);
		Result touchArt(float cx, float cy);
		void renderArt();
		std::string scrapeTool() const;
		// Screen colours (#N3): the values being tried (drawn in software over the test pattern of the screen they
		// correct; the hardware table is off while the page is up) and the pattern shown
		ScreenColors colEdit, colSaved;
		int colRow = 0, colPattern = 0;
		void openColors();
		Result pressColors(Key k);
		Result touchColors(float cx, float cy);
		void renderColors();
		void colorsPattern(int screen, float y0, float h);
		// Speaker EQ: what is being tried (playing already: the plugin follows the file) and what was kept; the
		// profiles Profile offers, read when the page opens
		speakereq::State eqEdit, eqSaved;
		std::vector<speakereq::Choice> eqChoices;
		int eqRow = 0;
		std::string eqText;				// what the plugin was given last (the curve drawn is its)
		std::vector<double> eqCurve, eqProfCurve;	// eqText's curve and the profile's own, at the graph's frequencies (dB)
		// what each slider shows: the curve's level at its frequency (the profile with the changes made to it), and the
		// profile's own there (the tick on its track)
		double eqBand[speakereq::BANDS] = {}, eqBandProfile[speakereq::BANDS] = {};
		std::string eqShare() const { return speakereq::shareDir(assets); }	// (/usr/share/banana/speaker-eq)
		void openEq();
		void eqLive(const speakereq::State& s);
		Result pressEq(Key k);
		Result touchEq(float cx, float cy);
		void renderEq();
		std::vector<wifi::Network> nets;
		wifi::Status wstat;
		bool scanning = false, scannedOnce = false, wifiEnabled = true;
		int nsel = 0, ntop = 0;
		std::string joining, message;	// the network being joined; the last thing to tell
		std::string failed;				// the last network that couldn't be joined: A on it asks for the password again
		double joinStart = 0, nextStatus = 0, nextScan = 0, now = 0;
		wifi::Network target;			// the network the keyboard is for
		std::string pw;
		int kcol = 0, krow = 1, layer = 0;	// the keyboard's selection (column 0..9, row 0..4), lower / upper / symbols

		// the updates page: the packages in banana/updates on the card, one being applied (settings-update)
		struct Pkg { std::string path, version, board; };
		std::vector<Pkg> pkgs;
		int usel = 0;
		std::string ustatus;			// the updater's status line ("writing 42%", "done 0.2.0", "failed: ...")
		bool applying = false, updated = false;
		// the install's own screen: from A on a package (or Install) until the result is read (QA: a single line on
		// the top panel was all that showed the install, while the package list stayed on the bottom one)
		bool installView = false;
		bool emmcMode = false;
		bool emmcConsent = false;
		bool reinstallMode = false;
        std::string reinstallToken;
        void openReinstall();
        void renderReinstall();
        bool sdFormatMode = false;
        bool storageSubmitted = false;
        bool userdataMode = false, userdataRestore = false;
        std::string userdataToken;
        void renderUserdata();
		int sdFormatFs = 1;	// FAT32, exFAT (default), NTFS
		int sdFormatStage = 0;
		std::string sdFormatToken;
		void renderSdFormat();
		void renderEmmc();
		std::string bootDisk, bootMedia;
		bool bootOsSd = false;
		std::string installVersion;
		void renderInstall();
		double nextStatus2 = 0;
		std::string slot, version, board;
		void openUpdates();
		void listPkgs();
		// the owner's request (2026-10-27): old update packages can go from the card. Y on a package deletes it, X removes
		// every package not newer than the version running now (each after a second press); only banana/updates' own
		// .update.tar files, never while a slot is being written or a download runs
		bool pkgOld(const Pkg& k) const;			// not newer than the running version (the same one included)
		int oldPkgs(long long* bytes) const;		// how many of those, and their size
		bool deletePkg(int i);
		int deleteOldPkgs();
		void pollUpdate();
		void startApply(int pkg);
		Result pressUpdates(Key k);
		void renderUpdates();
		// over the air (#69): the update script's check (the newest release on GitHub for this board, its answer kept
		// in banana/updates/.check) and its download (a process of its own, which goes on when the page is left: its
		// line in /run/banana/update-download, polled). The page's first row is the online one, the packages follow.
		struct Online
		{
			std::string state, lastState, current, latest, file, notes, error, board, preSetting, channel;
			bool pre = false;
			long long size = 0, checked = 0;
		};
		Online online;
		wifi::Job checkJob;
		std::string dlLine;				// "downloading <bytes> <total>", "verifying", "ready <package>", "failed: ..."
		bool downloading = false;
		double dlStarted = 0, nextDl = 0;
		int utop = 0;					// the page's first row shown
		std::string updateTool, runDir, updatesDir;
		std::string backlightDir, volumeTool;	// /sys/class/backlight and the volume script (the tests name their own)
		double nextLevels = 0;		// when the open Volume and brightness rows look at their levels again (#362: the keys change them)
		bool levelsShowing() const;
	public:
		std::string levelsLine() const;	// the Volume and brightness rows' steps, for the test script's "levels"
	private:
		void readOnline();
		void pollDownload();
		void startCheck();
		bool checkDone();				// the check's answer taken (true when there was one)
		void startDownload();
		bool onlineNewer() const;		// the last check found a newer version for this board
		int onlinePkg() const;			// that version's package among pkgs (downloaded), or -1
		long long partialBytes() const;	// how much of it an unfinished download left in banana/updates/.partial
		std::string onlineRow(std::string& tag, std::string& act) const;
		Result pressOnline();
		// the beta channel (the page's second row): test builds from the BananaOS site's password-protected folder
		// instead of GitHub. The password typed once, checked with the site by the update script (beta-login, the
		// password on its stdin: never on a command line), kept on the card for the script alone (banana/updates/.beta)
		wifi::Job betaJob;
		bool betaOn() const;
		bool betaKept() const;					// the beta password on the card (on or only turned off)
		std::string betaRun(const char* what);	// update beta-on / beta-off / beta-forget			// the password is there: check and download ask the beta server
		bool betaDone();				// the password check's answer taken
		Result pressBeta();
	public:
		std::string updateState() const;	// the page as text (the headless test's "upstate")
		void typeText(const std::string& t) { if (page == KEYBOARD) pw += t; }	// (the headless test: text typed at once)
	private:

		// Bluetooth (Settings > Network > Bluetooth > Bluetooth devices): the devices known and found, paired, connected, through
		// the bluetooth script (BANANA_BLUETOOTH: the test's stand-in)
		std::string btTool;
		std::string zramTool;
		wifi::Job btListJob, btScanJob, btActJob;
		std::vector<bt::Device> btDevs;
		int bsel = 0, btop = 0;
		bool btScanning = false, btScanned = false, btEnabled = false;
		std::string btBusy, btBusyName, btVerb;	// the device a pair / connect / ... is running for, its name, the verb
		double btNextList = 0;
		bool btOn() const;
		bool btUpdate();	// (update's part: the jobs' answers) true when something changed
		void btSetOn(bool on);
		void openBluetooth();
		void btScan();
		void btAct(const char* verb, const bt::Device& d);
		Result pressBluetooth(Key k);
		Result touchBluetooth(float cx, float cy);
		void renderBluetooth();
		std::string btRow() const;	// the Bluetooth devices row: what is connected

		bool wifiOn() const;
		void openNetworks();
		void startScan();
		void pollStatus();
		void markNetworks(const std::string* selected = nullptr);
		void join(const wifi::Network& n, const std::string& password);
		Result pressNetworks(Key k);
		Result pressKeyboard(Key k);
		Result touchNetworks(float cx, float cy);
		Result touchKeyboard(float cx, float cy);
		Result keyboardKey(int row, int col);
		void renderNetworks();
		void renderKeyboard();
		void bars(int n, float x, float y, const rnds::Color& on, const rnds::Color& off);
		void lock(float x, float y, const rnds::Color& c);
		// (upper, ls: the style the text is drawn in, as text() takes them: measured otherwise, a label in capitals and
		// letter-spaced ran past its width)
		std::string fit(const std::string& t, bool medium, float size, float width, bool upper = false, float ls = 0);
		std::string fitEnd(const std::string& t, bool medium, float size, float width, bool upper = false, float ls = 0);	// "..." and the end that fits

		std::shared_ptr<rnds::Font> R, M;
		std::string fontDir;		// Inter's TTFs (the Carts theme)
		bool cleanFonts = false;
		std::string fontsLoaded;	// the fonts R and M are (setVariant): a user theme's, or "carts"
		std::string drawnLook;	// what the cache's pictures were drawn for (setVariant): the same look again keeps them
		// what the pages draw, by what it is (a box's kind and size, a line's text and style, an icon): its texture, and a
		// line's width. A line only measured (a value's width, a name too long for its row, which fit() cuts) is laid out,
		// not drawn: its bitmap is made when something draws it. After each frame (render(), gameRender()) the least
		// recently used go while the cache holds more than its budget (evict): Files lists any number of names
		struct Cached { rnds::TexPtr tex; int ox = 0, oy = 0; float w = 0; bool drawn = false; size_t bytes = 0; uint64_t used = 0; };
		std::map<std::string, Cached> cache;
		uint64_t frame = 0;					// render()'s count: an entry's used is the last frame that drew or measured it
		size_t cacheBytes = 0, budget = 0;	// what the entries hold; CACHE_1X at this scale
		std::map<std::string, Cached>::iterator put(const std::string& key, Cached c, const rnds::Bitmap& b);
		Cached& keep(std::map<std::string, Cached>::iterator it) { it->second.used = frame; return it->second; }
		void evict();
		void renderPage();	// render()'s frame: the page open
		void gameFrame();	// gameRender()'s frame: the game panel, a companion's view or the tiles

		enum GamepadView { PAD_TEST, PAD_OPTIONS, PAD_CENTER, PAD_RANGE, PAD_RESET, PAD_DIRECTION_STICK, PAD_DIRECTION_HOLD } gamepadView = PAD_TEST;
		int gamepadRow = 0;
		double gamepadNext = 0;
		bool gamepadDirectionSupported = false;
		bool gamepadFn = false, gamepadHaveRaw = false, gamepadCanSave = false, gamepadProfileOk = false;
		unsigned gamepadSeen = 0;
		std::string gamepadRawPath, gamepadNotice;
		gamepad::Pad gamepadLast;
		gamepad::Axes gamepadRawAxes{};
		gamepad::Profile gamepadEdit, gamepadBefore;
		gamepad::Capture gamepadCapture;
		gamepad::DirectionCapture gamepadDirectionCapture;
		gamepad::Reach gamepadNewReach{};
		int gamepadDirectionStick = 0, gamepadDirectionStep = 0;
		void openGamepad();
		Result pressGamepad(Key k);
		Result touchGamepad(float x, float y);
		void renderGamepad();
		bool updateGamepad(double t);
		void build();
		void load(Item& it);
		Result change(int dir);
		// the language switch asked first (owner: "Are you sure?"), in the language now and the one picked, No first:
		// langAsk the picked choice's index on the Language row (-1: not asking), langYes the button on
		int langAsk = -1;
		bool langYes = false;
		// the language list (2026-11-04, owner: "a list instead of left or right"): the Language row and the setup's
		// language slide open it; UP/DOWN pick, A takes it (Settings: then asked first, as before; the setup: the slide's
		// pick), B leaves it. langPick: the row picked, -1 closed
		int langPick = -1, langTop = 0;
		bool langPickSetup = false;
		std::vector<lang::Info> langList;
		void openLangPick(bool setup);
		Result pressLangPick(Key k);
		void renderLangPick();
		void loadCjkFont();
		bool rawText = false;	// text() draws the string as it is (not through the menu's language): the other language's
		// while one is alive, text() and fit() draw names as they are: a game's, a file's, a network's, a device's
		struct AsNamed
		{
			Settings& s; bool was;
			explicit AsNamed(Settings& x, bool on = true) : s(x), was(x.rawText) { s.rawText = was || on; }
			~AsNamed() { s.rawText = was; }
			AsNamed(const AsNamed&) = delete;
			AsNamed& operator=(const AsNamed&) = delete;
		};
		bool cjkLoaded = false;
		Result pressLangAsk(Key k);
		void renderLangAsk();
		// the same question's look for 4x (owner: it runs hot and drains the battery): asked before a DS 3D resolution
		// is set to 4x, the Settings row (1) or a game's own (2); hotAt the value it would get, hotOld the one kept
		int hotAsk = 0, hotAt = 0;
		bool hotYes = false;
		std::string hotOld;
		Result pressHotAsk(Key k);
		void renderHotAsk();
		// the questions' bottom panel: a line, then No and Yes (each its words in the menu's language, and a second line
		// under it when there is one), B Back and A OK; and a tap on it: -1 nothing, 0 the other button picked, 1 OK
		void askButtons(const std::string& title, const std::string& no1, const std::string& no2, const std::string& yes1,
			const std::string& yes2, bool yes);
		int askTouch(float cx, float cy, bool& yes);
		Result resetApply(bool emulator);	// the Reset rows: schema defaults written, live bits applied, rows reloaded
		void save(const Item& it);
		void refreshInfo();

		// drawing, in CSS px of a 640x480 panel
		float X(float v) const { return v * s; }
		// motion: the list's highlight and scroll ease toward sel and top (in rows), the groups' highlight toward gsel
		// (column and row); advanced at each render by the time since the last one
		float aPick = -1, aTop = -1, aCol = -1, aRow = -1;
		int aGroup = -1;
		double aLast = 0;
		bool aMoving = false;
		void advance();
		// box art: banana-scrape runs on its own and says how far it got in /run/banana/scrape.status
		std::string scrapeLine;				// that file's line, as last read
		double scrapeNext = 0;
		bool libChanged = false;
		bool scraping() const { return scrapeLine.compare(0, 8, "running ") == 0; }
		bool pollScrape(double nowMs);		// true when the line changed
		void startScrape();
	public:
		// a download or unpacking brought files: box art for the new games (the ones without; Wi-Fi on, none running),
		// so their covers and logos come by themselves. True when it started
		bool artForNewGames();
		// with Settings closed: that box art's run followed (the library read again once it's done: takeLibraryChanged)
		void followArt(double nowMs) { if (scraping()) pollScrape(nowMs); }
	private:
		std::string artShort() const;		// Look & sound's row: "410 of 530 games", "None yet", "120 / 530"
		std::string scrapeShort() const;	// for a row: "Not yet", "120 / 530", "410 of 530 found", "No connection"
		// home server sync (Network > Home server): banana-sync runs on its own and says how far it got in
		// /run/banana/sync.status; the pairing is in banana/romsync.json
		std::string syncLine;				// that file's line, as last read
		double syncNext = 0;
		std::string hsUrl, hsName, hsKind;	// the server being paired with
		int hsStep = 0;						// pairing: 0 not, 1 looking on the LAN, 2 asking an address, 3 banana-sync pair running
		wifi::Job hsJob;
		bool syncing() const { return syncLine.compare(0, 8, "running ") == 0; }
		bool pollSync(double t);			// true when something to show changed
		void startSync();
		void startPairing();
		void hsRun(const std::string& args);	// banana-sync <args> in the background
		std::string syncShort() const;		// for the Sync now row: "Not yet", "12 / 300", "Done", "Didn't work"
		std::string homeServer() const;		// the paired server's name, "" when none
		mutable std::string hsPaired;
		mutable double hsPairedAt = -1e18;
		void syncBar(float x, float y, float w);
		std::string syncTool() const;
		void scrapeBar(float x, float y, float w);	// the progress bar and the game being fetched, while it runs
		struct RaWatch;							// the achievements: RetroArch's log and the server (settings.cpp)
		std::shared_ptr<RaWatch> raw;
		// Files (settings_files.cpp): its pages' state, the job copying, moving or deleting (fileops.h)
		struct Files;
		std::shared_ptr<Files> fm;
		bool fileHub = false, fileHubLocal = false;
		void drawFileHubLocal();
		struct Chip;
		std::vector<Chip> fileHubChips();
		Result touchFileHubLocal(float cy);
		Result pressFileHubLocal(Key k);
		// Empty successful destination: the top pane has not chosen a folder.
		bool fileHubDestination(std::string& destination, bool validate = true);
		void refreshFileHubLocal();
		bool filesBootedEmmc() const;
		static bool writableDownloadFolder(const files::Card& card, const std::string& path);
		const files::Card* defaultDownloadCard(const std::vector<files::Card>& cards, const std::string& relative) const;
		std::string systemsConf = "/etc/banana/systems.conf", romRoot = "/data/roms";
		Result pressFiles(Key k);
		Result touchFiles(float cx, float cy);
		void renderFiles();
		bool updateFiles(double nowMs);
		int filesWake(double nowMs) const;
		Result finishFilesEntry();
		void sd2Scan();	// the sd2 script again (Files: a roms folder made on the second card is offered to the library)
		// Files and its servers' pages (settings_servers.cpp), each other's ways in. Files lists the servers beside the
		// cards and chooses a folder by its own navigation; a server's files copied wait in Files' clipboard
		struct RemoteClip
		{
			struct Item { std::string name; bool dir = false, link = false; int64_t size = -1; };
			std::string server, title, dir;	// the server's id and name, the folder the items are in
			std::vector<Item> items;
		};
		struct ServerInfo { std::string id, title, protocol, address; bool plainFtp = false; };
		void filesShow(const std::string& dir, const std::string& focus, bool actions);	// Files on a folder (its actions open)
		void filesRoot(const std::string& focus, const std::string& message);	// Files' list: "job", "server:<id>"; its settings: "add", "options"
		void pickFolder(int purpose, const std::string& start, const std::string& what);	// 1 a download's folder, 2 an unpacking's
		void setRemoteClip(const RemoteClip& c);
		// Files' servers (settings_servers.cpp): a server's folders, a download's or an unpacking's page, the job in the
		// background, a server's editor, the options; banana-fetch does the network and the unpacking (nas.h)
		struct Servers;
		std::shared_ptr<Servers> srv;
		Servers& servers();
		void serversRefresh();			// the servers' list and the job read again (Files opened)
		std::vector<ServerInfo> serverList();
		// the job in the background, for Files' list: false when there is none
		bool fetchJobRow(std::string& label, std::string& value, std::string& title, std::string& state, bool& warn);
		std::set<std::string> fetchParts();	// the .part files the job at work still writes (Files leaves them alone)
		void openServer(const std::string& id);
		void addFileHubCloud(const std::string& protocol);
		void editServer(const std::string& id);	// "" a new one
		void openServerOptions();
		void openFetchJob();
		void openDownloadHistory();
		std::string pasteDownload(const RemoteClip& c, const std::string& dir);	// "" when its page opened, else why not
		void unpackArchives(const std::vector<std::string>& archives, const std::string& dir);
		void folderPicked(const std::string& dir);
		void pickCancelled();
		bool serversCardsChanged();
		Result pressServers(Key k);
		Result touchServers(float cx, float cy);
		void renderServers();
		bool updateServers(double nowMs);
		int serversWake(double nowMs) const;
		Result finishServersEntry();
		// Bshare (settings_bshare.cpp): its pages, reading banana-bshare's files in /run/banana
		struct Bshare;
		std::shared_ptr<Bshare> bs;
		Result pressBshare(Key k);
		Result touchBshare(float cx, float cy);
		void renderBshare();
		bool updateBshare(double nowMs);
		int bshareWake(double nowMs) const;
		Result finishBshareEntry();
		void closeBshare();
		void tick(float x, float y, const rnds::Color& c);	// a mark on a 2 px grid (a chosen file)
		void meter(float x, float y, float w, double fraction);	// a progress bar
		std::string gTitle, gSystem;
		bool gQuitConfirm=false, gQuitF=false;
		int gQuitDown=-1, gDrawScreen=1;
		std::set<int> gQuitHeld;
		GameAction gameQuitTouch(float x,float y,bool down);
		void gamePanelBegin(int screen);
		void gamePanelEnd();
		void gameQuitOverlay();
		bool gPsp = false;	// (gamePpsspp)
		int gScreen = 1, gFlash = -1, gDown = -1;
		bool gLibretroFast = false;  // from the emulator, not the tap flash
		// the States view (universal companion tier 0): slots 0-9 with their thumbnails; a slot tapped twice loads it
		bool gStates = false;
		int gSlotSel = -1, gSlotPick = -1;
		std::string gStateBase;			// <state dir>/<the game's name> (the dir found at each scan)
		std::string gStateRoot, gStateName;	// /data/states, the game's name
		struct StateFile { long long mtime = 0; rnds::TexPtr tex; };
		StateFile gStateFiles[10];
		double gStatesScan = 0;
		void gameStatesScan();
		void gameStatesFrame(const SPal& p);
		bool gTouch = true, gTubeOffer = false;
		bool gPanelDark = false;	// the game panel is dark under a light theme (retroarch_panel_theme): gameClose puts the theme back
		// the panel's on-screen keyboard (a computer's game: the C64's LOAD"*",8,1 with a finger on the bottom screen).
		// vkbd is the emulator's own keyboard (vkbd.h), made before the game started and gone after it; the Keys tile
		// opens the pages, a tap types the key into the game
		VirtualKeyboard* vkbd = nullptr;
		VirtualMouse* vmouse = nullptr;
		bool gMouseOpen = false, gMouseDrag = false, gMouseMoved = false, gKeysFromMouse = false;
		int gMouseButton = -1;
		float gMouseX = 0, gMouseY = 0;
		double gMouseTapUntil = 0;
		pc98::Pointer gPc98Pointer;
		int gPc98KeyFinger=-1;
        bool kyuhachiDirectTap=false;
        int kyuhachiTapFinger=-1;
        float kyuhachiTapX=0,kyuhachiTapY=0;
		void clearPc98Touch();
		int gameTileIds(int* ids) const;
		void gameMouseFrame(const SPal& p);
		bool gCombinedOpen = false;
		int gCombinedDown = -1;
		bool gCombinedSymbols = false;
		bool combinedTile() const { return (gSysId=="pc98" || gSysId=="dos" || gSysId=="scummvm") && vmouse && vkbd && gTouch; }
		void combinedPanelFrame(const SPal& p);
		GameAction combinedPanelTouch(float x, float y, bool down);
		bool gKeysOpen = false;
		int gKeyPage = 0, gKeyShift = 0;
		int gMkxpKeyboardFd = -1;
		HangulComposer gMkxpHangul;
		bool mkxpKeyboardAvailable() const { return gSysId=="mkxp" && gTouch && gMkxpKeyboardFd>=0; }
		bool mkxpKeyboardSend(char action, const std::string& text);
		void mkxpKeyboardTap(float x, float y);
		void mkxpKeyboardFrame(const SPal& p);
		std::string gKeyTyped;
		void gameKeysFrame(const SPal& p);
		void gameKeyTap(int code, bool shift, const char* label);
		double gFlashUntil = 0;
		int gSeen = -1;						// the watch's generation last drawn
		int awardsSeen = 0; bool wake = false;	// (gameWake)
		std::map<std::string, rnds::TexPtr> gBadges;	// badge textures by file
		// the panel's achievements list (the List button on the achievements box): the game's whole list in the panel, a
		// page of rows at a time; from the watch once the server answered, else the card's cache (the last one seen)
		std::string gSysId, gRomPath, gProjectKey;
		bool gSwanNative=false, gSwanMenu=false, gSwanOptions=false, gSwanF=false;
		int gSwanTab=0, gSwanRow=0, gSwanDown=-1, gSwanConfirm=0;
		std::set<int> gSwanHeld, gSwanMenuButtons;
		std::vector<int> gSwanValues;
		void swanMenuToggle();
		const std::vector<SwanOption>& swanMenuOptions() const;
		std::string swanMenuFile() const;
		std::string swanMenuOptionKey(const SwanOption& opt) const;
		void swanMenuRead();
		GameAction swanMenuKey(Key key);
		GameAction swanMenuTouch(float x,float y,bool down);
		void swanMenuFrame(int screen);
		struct SaChoice { std::string key,label,help; std::vector<std::string> names,values; bool perGame; };
		std::vector<SaChoice> gSaChoices;
		std::vector<int> gSaValues;
		std::set<int> gSaHeld;
		int gSaSlot=1, gSaRow=0, gSaDown=-1;
		bool gSaOptions=false,gSaFast=false;
		bool gSaYab=false;
		bool saKeepDashboard() const { return gRpgTopMenu && (!gEasyVmu.empty() || gSysId=="duckstation" || gSaYab); }
		bool saQuickPanel() const { return gSysId=="psp" || gSysId=="dreamcast" || gSysId=="duckstation" || gSysId=="saturn"; }
		void saQuickOpen();
        void compactStandaloneHeader(const std::string& title);
        void compactStandaloneHelp(const std::string& hint);
		void saMenuToggle();
		void saSlotStep(int step);
		GameAction saTile(int i);
		GameAction saMenuKey(Key key);
		bool saKeyEvent(const InputEvent& ev,GameAction& action);
		GameAction saTouch(float x,float y,bool down,bool top=false);
		void saMenuFrame(int screen);
		void saMenuNavFrame();
		int gRpgPage = 0;
		int gRpgConfirm = 0;
		bool gRpgDirty = false;
		bool gRpgMenu = false, gRpgPaused = false, gRpgTopMenu = false;
		StandaloneMenuTap gStandaloneMenuTap;
		bool gRpgFHeld = false;
		std::set<Key> gRpgHeld;
		int gRpgRow = 0;
		std::string gRpgPhase, gRpgRuntime;
		bool gPortBlind=false;
		double gPortStart=-1;
		int gPortSeconds=0, gPortBattery=-1, gPortBatteryTick=-1;
		rnds::TexPtr gPortCover;
        std::string gEasyVmu;
        std::array<unsigned char,1537> gEasyVmuFrame{};
        double gEasyVmuPoll=0;
        bool easyVmuUpdate(double t);
        void easyVmuDraw();
		void rpgMenuFrame(int screen);
		void rpgPanelFrame();
		GameAction rpgPanelTouch(float x, float y, bool down);
		bool gAchOpen = false;
		int gAchPage = 0;
		ach::List gAchCache;		// (read once as the list opens, while the watch has none)
		void gameAchOpen();
		void gameAchFrame(const SPal& p);
		ach::List gameAchList(int& state, bool& cached);	// what the list shows now
		static constexpr float GACH_Y = 80, GACH_PITCH = 72, GACH_H = 66;
		static constexpr int GACH_ROWS = 4;
		float gAchBtnX = 0, gAchBtnW = 0;	// the List button on the achievements box, as last drawn (0: none)
		gba::Panel gbaPanel;		// the GBA Pokémon companion's pages
		// the companion's switch (either companion): the icon on the menu's header, the button that switches
		std::vector<int> gCompKeys;	// (the buttons whose job is Companion: evdev codes, read at gameOpen)
		rnds::TexPtr gIconTex;
		int gIconBadge = -1;
		bool compOn() const;
		bool compCorner(float lx, float ly) const;	// (CSS px: the top-right corner, the icon's and Menu's place)
		void compIcon();
		void compToggle();
		void compMenu();
		void pager(const SPal& p, int page, int pages, const std::string& left);
		// a pager's back and on buttons, side by side (w x h each, gap between): drawn, greyed at the first and the
		// last page; a tap on them: -1 back, 1 on, 0 neither (each button's whole box and a little around it)
		struct PagerButtons { float x, y, w, h, gap; };
		static const PagerButtons PAGER;	// (the game companion's pages)
		void pagerButtons(const SPal& p, int page, int pages, const PagerButtons& b);
		int pagerStep(float lx, float ly, const PagerButtons& b) const;
		// the game companion's views: a page (gcomp::PageId) or GC_GAME (the panel's tiles); within a page, its screen
		// (a page longer than the panel is paged); a list's row opened (its fields in full); where the tabs and the
		// rows were drawn (for touch)
		enum { GC_GAME = gcomp::NUM_PAGES, GC_TABS = gcomp::NUM_PAGES + 1 };	// (GC_GAME: the menu)
		int gcView = 0, gcScreen = 0, gcScreens = 1, gcList = -1, gcRow = -1, gcLast = 0;	// (gcLast: the page the menu left)
		bool gcFightAtMenu = false;	// (a fight was on when the menu was shown: back to the page left, not Battle)
		bool gcBattle = false;
		float gcTabX[GC_TABS] = {}, gcTabW[GC_TABS] = {};
		struct GcHit { float y0, y1; int list, row; };
		std::vector<GcHit> gcHits;
		struct GcBlock { const gcomp::Widget* w; int part; float h; };	// a widget, or one of its rows/paragraphs
		void gcRender(const SPal& p);
		void gcTabs(const SPal& p);
		void gcMenuButton(const SPal& p);
		void gcRowView(const SPal& p);
		std::vector<GcBlock> gcBlocks(const gcomp::Page& pg, float width);
		void gcBlock(const SPal& p, const GcBlock& b, float x, float y, float w);
		std::string gcValue(const gcomp::Val& v, const std::string& enumName, const std::string& format) const;
		int wrapLines(const std::string& t, float size, float width);
		float num(const std::string& t, float size, float x, float top, const rnds::Color& c, bool measureOnly = false);
		float chip(const std::string& label, uint32_t rgb, float x, float y, bool measureOnly = false);
		void hpBar(int hp, int maxHp, float x, float y, float w, uint32_t rgb = 0);
		void sprite(const char* const* rows, int h, float x, float y, int k, const std::function<rnds::Color(char)>& colour);
		void box(const std::string& kind, bool on, float x, float y, float w, float h);
		bool glassBox(const std::string& kind, bool on, float x, float y, float w, float h);
		// the screen being drawn (a Glass theme's panels show their screen's picture)
		int scr = 0;
		void beginScreen(int n) { scr = n; be->beginScreen(n); }
		float text(const std::string& t, bool medium, float size, float x, float top, const rnds::Color& c, bool upper = false, float ls = 0, bool measureOnly = false);
        float textImpl(const std::string&, bool, float, float, float, const rnds::Color&, bool, float, bool, bool);
        float textCentered(const std::string&, bool, float, float, float, const rnds::Color&);
        float textFitCentered(const std::string&, bool, float, float, float, float, const rnds::Color&, bool, bool right = false);
        void wrappedImpl(const std::string&, float, float, float, float, int, const rnds::Color&, bool);
        void faceImpl(const std::string&, const std::string&, float, float, bool);
		void wrapped(const std::string& t, float size, float x, float top, float width, int maxLines, const rnds::Color& c);
		// text in a box of `width`: as it is when it fits, else cut with "...", or scrolling while picked (a marquee);
		// right: against the box's right edge
		float textFit(const std::string& t, bool medium, float size, float x, float top, float width, const rnds::Color& c, bool picked, bool right = false);
		float fileNameFit(const std::string& name, float x, float top, float width, const rnds::Color& c, bool picked, const std::string& location);
		float textFitImpl(const std::string& t, bool medium, float size, float x, float top, float width, const rnds::Color& c, bool picked, bool right, const std::string& key, double initialAdvance, bool centered = false);
		void marqueeFrame();
		static constexpr float FACE_MAX = 196;	// a button chip's widest (the bottom bar's B / Y / A)	// (each render: the marquees drawn this frame start counting)
		std::map<std::string, std::pair<double, long>> mqSince;	// a marquee's text -> when it was first drawn picked, the frame last drawn
		long mqFrame = 0;
		bool mqMoving = false;
		double mqWake = -1;
		// the top panel's header and help text (Settings' rows and a game's page): where they go, in 640x480 CSS px
		static constexpr float HEAD_ICON_Y = 42, HEAD_SECTION_Y = 46, HEAD_LABEL_Y = 70, HEAD_VALUE_Y = 110;
		static constexpr float HELP_X = 50, HELP_W = 540, HELP_TOP = 152, HELP_BOTTOM = 438;
		static constexpr float LANG_Y = 80, LANG_H = 52, LANG_PITCH = 58;	// the language list's rows (bottom panel)
		static constexpr int LANG_VIS = 5;
		static constexpr float ZRAM_FACTS = 358;	// Compressed memory's figures, under its hint
		void zramFacts(const rnds::Color& label, const rnds::Color& value);
		static constexpr float HINT_TOP = 300;	// a choice's hint, under the row's sentence
		bool helpFit(const std::string& t, float top, float bottom, float& size, int& lines) const;
		void helpText(const std::string& t, float top, float bottom, const rnds::Color& c);
		std::string helpOf(int item);
		std::string gameHelpOf(int row);
		void icon(const std::string& name, float x, float y, int scale);
		bool pictureIcon(const std::string& name, float x, float y, int scale, bool centred);
		void iconCentred(const std::string& name, float cx, float y, int scale);
		void arrow(bool right, float x, float y, const rnds::Color& c);
		std::string fileChipLabel(const std::string& label) const;
		// a theme's "switches": an off/on row's switch (its state 0 or 1; -1 not such a row), Brightness and Volume's slider
		int switchOf(const Item& it) const;
		void pill(float x, float y, float w, float h, const rnds::Color& c);
		void drawSwitch(float x, float y, bool state, bool picked);
		void drawSlider(float x, float y, float w, float frac, bool picked);
		void face(const std::string& key, const std::string& label, float x, float w);
		float faceWidth(const std::string& key, const std::string& label, float most = FACE_MAX);
		// a page's buttons along the bottom panel: B and the page's others from the left, its main one (right) at the
		// right. Drawn and tapped from the same list, so a tap presses the chip it is on (or the nearest one).
		struct Chip { Key key; std::string face, label; bool right = false; };
		void drawChips(const std::vector<Chip>& cs);
		Key chipAt(const std::vector<Chip>& cs, float x);	// Key::NONE with no chips
		std::vector<float> chipXs(const std::vector<Chip>& cs, std::vector<float>& ws);
		std::vector<Chip> keyboardChips();
		std::vector<Chip> shelfOrderChips() const;
		std::vector<Chip> achChips(int n);	// the Achievements page's buttons: Back, and L / R Page for a list longer than the panel
		// the reader (settings_text.cpp, #173, #203): a text file on both panels, read-only, opened by Files and by a game's
		// page (its guide); B goes back to textBack. openText: "" when it opened, else why not (a file that isn't text).
		// The place in each file is kept for the session in Files' own store of where each folder was (readAt)
		struct Reader;
		std::shared_ptr<Reader> rd;
		Page textBack = FILES;
		std::string openText(const std::string& path, Page back);
		Result pressText(Key k);
		Result textTo(int line);
		Result touchText(float cx, float cy);
		void renderText();
		std::vector<Chip> textChips();
		int readAt(const std::string& path);
		void keepReadAt(const std::string& path, int line);
		static constexpr int ROWS = 5;
		static constexpr float SETUP_Y = 82, SETUP_PITCH = 66, SETUP_H = 58;	// the setup's choices on the bottom panel
	};

	// key = value files: the line for key changed (or added), the rest kept; written beside and renamed over
	void setConfValue(const std::string& path, const std::string& key, const std::string& value, const char* sep = " = ");
	std::string getConfValue(const std::string& path, const std::string& key, const std::string& def);
}
