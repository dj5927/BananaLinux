#include "native3ds_projects.h"
#include <cassert>
#include <cstdlib>
#include <iostream>
#include <unistd.h>
using namespace banana::native3ds;
void put(const fs::path& p, const std::vector<unsigned char>& bytes) {
    fs::create_directories(p.parent_path()); std::ofstream f(p,std::ios::binary);
    f.write(reinterpret_cast<const char*>(bytes.data()),bytes.size());
}
void game(const fs::path& p, bool upper=false) {
    put(p/(upper?"GAME.3DS":"game.3ds"),std::vector<unsigned char>(0x4000));
    put(p/(upper?"TITLE.SO":"title.so"),std::vector<unsigned char>(64));
}
int main() {
    std::string name="/var/tmp/banana-native-folder-test-XXXXXX";
    char* made=mkdtemp(name.data());assert(made);fs::path root=made;
    game(root/"한글 게임");
    game(root/"Pocket Native/pocket-native/games/0004000000012345",true);
    game(root/"반복/data/숨긴 게임"); // never descend into game data
    game(root/"미완성");fs::rename(root/"미완성/title.so",root/"미완성/title.so.part");
    game(root/"중복");put(root/"중복/TITLE.SO",std::vector<unsigned char>(64));
    fs::create_directory_symlink(root,root/"loop");
    auto rom=root/"제목 테스트/game.3ds";game(rom.parent_path());
    std::vector<unsigned char> image(0x4000);
    std::copy_n("NCCH",4,image.begin()+0x100);image[0x1a0]=1;
    std::copy_n("icon",4,image.begin()+0x200);image[0x20c]=0xc0;image[0x20d]=0x36;
    std::copy_n("SMDH",4,image.begin()+0x400);
    const std::u16string title=u"한글 내부 제목";
    for(size_t i=0;i<title.size();i++) {image[0x408+7*0x200+i*2]=title[i]&255;image[0x409+7*0x200+i*2]=title[i]>>8;}
    put(rom,image);
    std::vector<Project> found;std::vector<std::string> watches;scan(root,found,&watches);
    assert(found.size()==3);
    bool internal=false,upper=false,korean=false;
    for(const auto& p:found) {internal|=p.title=="한글 내부 제목";upper|=p.rel.find("0004000000012345")!=std::string::npos;korean|=p.title=="한글 게임";}
    assert(internal&&upper&&korean);
    assert(std::find(watches.begin(),watches.end(),(root/"미완성").string())!=watches.end());
    assert(fs::exists(root/"중복/title.so")&&fs::exists(root/"중복/TITLE.SO"));
    assert(!fs::exists(root/"한글 게임.sh"));
    std::cout<<"PASS direct/nested/case-insensitive folders, SMDH Hangul title, incomplete copy/watch, duplicates, symlink loop, data exclusion, no generated launch files\n";
    std::cout<<"fixtures="<<root<<"\n";
}
