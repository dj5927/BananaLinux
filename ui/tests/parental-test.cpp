#include "parental.h"
#include <cassert>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <unistd.h>

namespace pc = banana::parental;

int main()
{
    char path[] = "/tmp/banana-parental.XXXXXX";
    assert(mkdtemp(path));
    const std::string d(path);
    auto put = [&](const std::string& f, const std::string& data) { std::ofstream out(d + "/" + f); out << data; assert(out); };
    assert(pc::sha256Hex("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    assert(!pc::on(d) && !pc::hasPin(d) && pc::playLeft(d) == -1);
    put("settings.conf", "parental = on\nparental_minutes = 30\n");
    assert(!pc::on(d) && pc::playLeft(d) == -1); // never lock without a PIN
    assert(pc::setPin(d, "1234") && pc::hasPin(d) && pc::on(d));
    assert(pc::checkPin(d, "1234") && !pc::checkPin(d, "1111"));
    assert(pc::playLeft(d) == 1800);
    const std::set<std::string> allowed = { "nds/가족 게임.nds", "gba/_Category/ABC.gba" };
    assert(pc::saveGames(d, allowed) && pc::games(d) == allowed);
    assert(pc::saveGames(d, {}) && pc::games(d).empty());
    const auto now = std::time(nullptr);
    char day[16];
    std::strftime(day, sizeof day, "%Y-%m-%d", std::localtime(&now));
    put("playtime.txt", std::string(day) + " 600\n");
    assert(pc::playLeft(d) == 1200);
    put("playtime.txt", std::string(day) + " 1840\n");
    assert(pc::playLeft(d) == 0);
    put("playtime.txt", "2000-01-01 1800\n");
    assert(pc::playLeft(d) == 1800);
    put("settings.conf", "parental = off\nparental_minutes = 30\n");
    assert(!pc::on(d) && pc::playLeft(d) == -1 && pc::checkPin(d, "1234"));
    assert(pc::setPin(d, "12345678") && !pc::checkPin(d, "1234") && pc::checkPin(d, "12345678"));
    std::filesystem::remove_all(d);
    std::cout << "parental: SHA-256, OFF default, PIN, UTF-8 allowlist, limit/reset passed\n";
}
