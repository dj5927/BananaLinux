#include "rom_folders.h"
#include <cassert>
#include <cstdlib>
#include <fstream>
#include <iostream>
using namespace banana::romfolders;
static void file(const fs::path& root,const std::string& rel){auto p=root/fs::path(rel);fs::create_directories(p.parent_path());std::ofstream(p)<<"fixture";}
int main(){
 char temporary[]="/tmp/banana-rom-folders-XXXXXX";auto* created=mkdtemp(temporary);assert(created);const fs::path root=created;
 file(root,"Plain/Visible.nes");file(root,"Plain/Region/Visible2.nes");file(root,"Plain/Region/TooDeep/Hidden.nes");
 file(root,"Loose.nes");file(root,"_Name.nes");
 file(root,"_액션/_액션.PNG");file(root,"_액션/A.nes");file(root,"_액션/_고전/B.nes");
 file(root,"_액션/Normal/Inside.nes");file(root,"_액션/Normal/Region/Inside2.nes");
 file(root,"_액션/Normal/Region/_더깊이/Extra/Last.nes");
 file(root,"_액션/_고전/_다음/_끝/C.nes");
 file(root,"media/_NotAFolder/Hidden.nes");fs::create_directories(root/"_비어있음");
 file(root,"_An_Exact_Name/Thing.nes");file(root,"_An_Exact_Name.png");
 fs::create_directory_symlink(root,root/"_액션/_cycle");
 std::vector<Folder> folders;std::vector<std::string> files,watches;
 walk(root,folders,2,{},[&](const auto& e,const auto& rel){if(e.path().extension()==".nes")files.push_back(rel);},{},&watches);
 auto found=[&](const std::string& rel)->const Folder&{for(const auto& f:folders)if(f.rel==rel)return f;assert(false);std::abort();};
 assert(found("_액션").name=="액션");assert(found("_액션").icon==(root/"_액션/_액션.PNG").string());
 assert(found("_액션/_고전").icon.empty());assert(found("_비어있음").icon.empty());
 assert(found("_An_Exact_Name").name=="An_Exact_Name");assert(found("_An_Exact_Name").icon.empty());
 assert(std::find(files.begin(),files.end(),"Plain/Visible.nes")!=files.end());
 assert(std::find(files.begin(),files.end(),"Plain/Region/Visible2.nes")!=files.end());
 assert(std::find(files.begin(),files.end(),"Plain/Region/TooDeep/Hidden.nes")==files.end());
 assert(std::find(files.begin(),files.end(),"_액션/_고전/_다음/_끝/C.nes")!=files.end());
 assert(std::find(files.begin(),files.end(),"_액션/Normal/Region/_더깊이/Extra/Last.nes")!=files.end());
 assert(std::find(files.begin(),files.end(),"media/_NotAFolder/Hidden.nes")==files.end());
 assert(files.size()==11); // Each actual ROM once; no symlink cycle duplicates.
 std::set<std::string> names;for(const auto& f:folders)names.insert(f.rel);
 assert(parent("_액션/A.nes",names)=="_액션");assert(parent("_액션/_고전/B.nes",names)=="_액션/_고전");
 assert(parent("_액션/_고전",names)=="_액션");assert(parent("_Name.nes",names).empty());
 assert(std::find(watches.begin(),watches.end(),(root/"_액션/_고전/_다음/_끝").string())!=watches.end());
 auto ports=root/"ports";file(ports,"Root.sh");file(ports,"Assets/Ignore.sh");file(ports,"_Action/Play.sh");file(ports,"_Action/_Sub/Run.sh");
 folders.clear();files.clear();walk(ports,folders,0,{},[&](const auto&,const auto& r){if(r.size()>3&&r.substr(r.size()-3)==".sh")files.push_back(r);});
 assert(folders.size()==2);assert(files.size()==3);
 auto projects=root/"projects";file(projects,"_Game/title.so");file(projects,"_Game/_assets/Ignore.nes");file(projects,"_Group/Runnable/Game.ini");
 folders.clear();walk(projects,folders,2,{"_Game","_Group/Runnable"});assert(folders.size()==1&&folders[0].rel=="_Group");
 names={"_Action","@sd2/_Action"};assert(parent("@sd2/_Action/A.nes",names)=="@sd2/_Action");
 std::cout<<"ROM_FOLDER_TRAVERSAL_PASS folders, icons, UTF8, nesting, flat systems, projects, watchers, cycles and SD namespaces\n";
}
