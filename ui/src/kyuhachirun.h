#pragma once
#include <algorithm>
#include <cctype>
#include <string>
#include <unistd.h>

namespace kyuhachi {
class FTap {
    bool held_=false, modified_=false;
public:
    void down() { if(!held_) { held_=true; modified_=false; } }
    bool chord() { if(!held_) return false; modified_=true; return true; }
    bool up() { const bool tap=held_ && !modified_; held_=false; modified_=false; return tap; }
};
inline bool installed() {
    return access("/usr/libexec/banana/run-kyuhachi", X_OK)==0 &&
           access("/usr/lib/banana/kyuhachix/runtime-0.8.0-rgds/kyuhachi-x", X_OK)==0 &&
           access("/usr/lib/banana/kyuhachix/runtime-0.8.0-rgds/lib/libfluidsynth.so.3", R_OK)==0;
}
inline bool supported(std::string path) {
    const auto ext=path.find_last_of('.');
    if(ext==std::string::npos || path.find('/',ext)!=std::string::npos) return false;
    path=path.substr(ext+1);
    for(char& c:path) c=static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    static const char* const extensions[]={"hdm","hdi","fdi","nhd","nfd","d88","d77","88d","98d","img","ima","xdf","dsk","hdd"};
    return std::any_of(std::begin(extensions),std::end(extensions),[&](const char* e){return path==e;});
}
inline bool selected(const std::string& system,const std::string& perGame,const std::string& global,bool runtimeReady) {
    return system=="pc98" && runtimeReady && (perGame.empty()?global:perGame)=="kyuhachi_sa";
}
}
