// Compile with -ffunction-sections -fdata-sections and link with --gc-sections.
// Include the production parser; the linker discards unrelated UI functions.
#ifndef GAMELIST_LIBRARY_SOURCE
#define GAMELIST_LIBRARY_SOURCE "../src/library.cpp"
#endif
#include GAMELIST_LIBRARY_SOURCE
#include <cassert>
#include <cstdlib>

int main()
{
    char tmp[] = "/tmp/banana-gamelist-test.XXXXXX";
    if (!mkdtemp(tmp)) return 5;
    const std::string xml = std::string(tmp) + "/gamelist.xml";
    // EmulationStation accepts folder metadata before game entries. The
    // v66 prefix match consumed hook under the folder's <path>.
    std::ofstream(xml) << R"(<?xml version="1.0" encoding="utf-8"?>
<gameList>
  <folder><path>./_01</path><name>첫번째 폴더</name></folder>
  <game><path>./_01/hook.zip</path><name>[0001] 후크</name><sortname>0001</sortname></game>
  <game id="2"><path>./_01/second.zip</path><name>[0002] 두번째</name></game>
  <!-- <game><path>./bogus.zip</path><name>Ignore</name></game> -->
  <folder><path>./_02</path><name>두번째 폴더</name></folder>
  <game
  ><path>./_02/first.zip</path><name>[0001] 첫번째</name></game>
</gameList>)";
    const auto gl = banana::readGamelist(tmp);
    unlink(xml.c_str());
    rmdir(tmp);
    auto hook = gl.find("_01/hook.zip");
    if (hook == gl.end()) { std::fprintf(stderr, "first game absent from gamelist metadata\n"); return 3; }
    assert(banana::cleanTitle(hook->second.name) == "[0001] 후크");
    assert(hook->second.sortname == "0001");
    assert(gl.at("_01/second.zip").name == "[0002] 두번째");
    assert(gl.at("_02/first.zip").name == "[0001] 첫번째");
    assert(!gl.count("_01"));
    assert(!gl.count("bogus.zip"));
    assert(gl.size() == 3);
    std::puts("GAMELIST_FIRST_FOLDER_FIRST_GAME_PASS");
}
