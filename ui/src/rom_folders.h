#pragma once
// Optional underscore-marked organization folders. The ROM catalogue stays flat;
// only the browser's visible rows are grouped, so collections keep real ROM paths.
#include <algorithm>
#include <cctype>
#include <filesystem>
#include <functional>
#include <set>
#include <string>
#include <vector>

namespace banana::romfolders {
namespace fs=std::filesystem;
struct Folder {std::string rel,path,name,icon;};
inline bool marked(const std::string& name){return name.size()>1 && name[0]=='_';}
inline std::string lower(std::string s){for(auto& c:s)c=char(std::tolower(static_cast<unsigned char>(c)));return s;}
inline bool ignored(const std::string& name){
 auto n=lower(name);
 return n.empty() || n[0]=='.' || n.find_first_of("\r\n\t")!=std::string::npos ||
  n=="media" || n=="images" || n=="videos" || n=="manuals" || n=="downloaded_images";
}
inline std::string parent(const std::string& rel,const std::set<std::string>& folders){
 std::string result;
 for(size_t at=rel.find('/');at!=std::string::npos;at=rel.find('/',at+1)){
  const auto prefix=rel.substr(0,at);if(folders.count(prefix))result=prefix;
 }
 return result;
}
using FileVisitor=std::function<void(const fs::directory_entry&,const std::string&)>;
inline void walk(const fs::path& root,std::vector<Folder>& folders,int ordinaryLimit,
                 const std::set<std::string>& leaves={},const FileVisitor& file={},
                 const std::function<bool(const std::string&)>& skip={},std::vector<std::string>* watch=nullptr,const std::string& rel="",int ordinary=0,
                 unsigned level=0,std::set<fs::path> ancestors={}){
 if(level>32)return;
 std::error_code ec;
 const auto dir=rel.empty()?root:root/fs::path(rel);
 const auto real=fs::canonical(dir,ec);if(ec || !ancestors.insert(real).second)return;
 if(watch)watch->push_back(dir.string());
 std::vector<fs::directory_entry> entries;
 for(fs::directory_iterator it(dir,fs::directory_options::skip_permission_denied,ec),end;!ec&&it!=end;it.increment(ec))
  entries.push_back(*it);
 std::sort(entries.begin(),entries.end(),[](const auto& a,const auto& b){return a.path().filename().native()<b.path().filename().native();});
 for(const auto& entry:entries){
  const auto name=entry.path().filename().string();if(ignored(name)||(skip&&skip(name)))continue;
  const auto next=rel.empty()?name:rel+"/"+name;
  ec.clear();const bool directory=entry.is_directory(ec);if(ec)continue;
  if(!directory){if(file)file(entry,next);continue;}
  if(leaves.count(next))continue; // A runnable project is a leaf, including one named _Game.
  const bool group=marked(name);
  if(!group && ordinary>=ordinaryLimit)continue;
  if(group){
   Folder f{next,entry.path().string(),name.substr(1),{}};
   std::error_code iconError;
   const auto iconName=lower(name+".png");
   for(fs::directory_iterator it(entry.path(),fs::directory_options::skip_permission_denied,iconError),end;
       !iconError&&it!=end;it.increment(iconError)){
    if(lower(it->path().filename().string())!=iconName)continue;
    std::error_code st;if(it->is_regular_file(st)&&!st){f.icon=it->path().string();break;}
   }
   folders.push_back(std::move(f));
  }
  walk(root,folders,ordinaryLimit,leaves,file,skip,watch,next,group?0:ordinary+1,level+1,ancestors);
 }
}
}
