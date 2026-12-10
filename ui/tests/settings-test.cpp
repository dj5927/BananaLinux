// Legacy split-button settings are inherited without rewriting the card at startup.
#include "settings_defaults.h"
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <map>
#include <string>
#include <unistd.h>
using namespace banana;
static int fails;
static void expect(const std::string& got, const std::string& want, const char* what)
{
	if (got != want) { fprintf(stderr, "FAIL %s: '%s', not '%s'\n", what, got.c_str(), want.c_str()); fails++; }
}
static void card(const std::string& dir, const std::string& text)
{
	std::ofstream(dir + "/settings.conf") << text;
}
static std::string bytes(const std::string& dir)
{
	std::ifstream f(dir + "/settings.conf", std::ios::binary);
	return { std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>() };
}
static std::string value(const std::string& dir, const std::string& key)
{
	auto s = readSettings(dir);
	auto it = s.find(key);
	return it == s.end() ? "(none)" : it->second;
}
int main()
{
	char tmpl[] = "/tmp/settings-test.XXXXXX";
	if (!mkdtemp(tmpl)) { perror("mkdtemp"); return 1; }
	const std::string d = tmpl;

	// a card from before #343: one row swapped A/B and X/Y together; both stay swapped
	const std::string legacy = "# preserve comments and spacing\r\nnds_swap_ab = on\nra_swap_ab.snes = on\nra_swap_ab.gba = off\nexample.unknown = keep\n";
	card(d, legacy);
	expect(normalizeSettings(d) ? "written" : "same", "same", "existing card is not rewritten");
	expect(bytes(d), legacy, "existing settings are preserved byte-for-byte");
	expect(value(d, "nds_swap_ab"), "on", "old card, DS: A/B still swapped");
	expect(value(d, "nds_swap_xy"), "on", "old card, DS: X/Y still swapped");
	expect(value(d, "ra_swap_ab.snes"), "on", "old card, SNES: A/B still swapped");
	expect(value(d, "ra_swap_xy.snes"), "on", "old card, SNES: X/Y still swapped");
	expect(value(d, "ra_swap_xy.gba"), "off", "old card, GBA off: X/Y off");
	expect(bytes(d), legacy, "reading inherited values does not modify the file");
	expect(value(d, "ra_swap_xy.nes"), "(none)", "a system with no line gets none (the template's, else off)");

	// the request (#343): A/B swapped, X/Y as printed; the start leaves the choice alone
	card(d, "nds_swap_ab = on\nnds_swap_xy = off\nra_swap_ab.snes = on\nra_swap_xy.snes = off\n");
	normalizeSettings(d);
	expect(value(d, "nds_swap_xy"), "off", "DS: X/Y off kept with A/B on");
	expect(value(d, "ra_swap_xy.snes"), "off", "SNES: X/Y off kept with A/B on");
	// ...and a second start changes nothing
	expect(normalizeSettings(d) ? "written" : "same", "same", "a second start writes nothing");

	// X/Y alone
	card(d, "nds_swap_ab = off\nnds_swap_xy = on\n");
	normalizeSettings(d);
	expect(value(d, "nds_swap_ab"), "off", "DS: A/B off kept with X/Y on");
	expect(value(d, "nds_swap_xy"), "on", "DS: X/Y on kept");

	// An invalid stored value is ignored at runtime, never rewritten.
	card(d, "nds_swap_xy = bogus\nra_swap_xy.snes = bogus\n");
	normalizeSettings(d);
	expect(value(d, "nds_swap_xy"), "off", "DS: invalid X/Y ignored at runtime");
	expect(value(d, "ra_swap_xy.snes"), "(none)", "SNES: invalid X/Y ignored at runtime");
	expect(settingValid("ra_swap_xy.snes", "on") ? "y" : "n", "y", "ra_swap_xy.<system> is a system's own key");

	// Shader's Display appropriate (#273): kept at the start, as the other looks are; a look it doesn't have is off
	card(d, "ra_shader = auto\n");
	normalizeSettings(d);
	expect(value(d, "ra_shader"), "auto", "Shader: Display appropriate kept");
	card(d, "ra_shader = bogus\n");
	normalizeSettings(d);
	expect(value(d, "ra_shader"), "off", "Shader: a look it doesn't have put back to off");

	// a new card: both off
	unlink((d + "/settings.conf").c_str());
	normalizeSettings(d);
	expect(value(d, "nds_swap_ab"), "off", "new card: A/B off");
	expect(value(d, "nds_swap_xy"), "off", "new card: X/Y off");

	unlink((d + "/settings.conf").c_str());
	rmdir(tmpl);
	if (!fails) fprintf(stderr, "settings-test: all passed\n");
	return fails ? 1 : 0;
}
