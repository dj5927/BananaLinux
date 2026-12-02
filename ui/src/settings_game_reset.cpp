#include "settings.h"
#include "json.h"
#include <algorithm>
#include <cstdlib>

namespace banana {
namespace {
std::string resetQuote(const std::string& s) {
    std::string out="'";for(char c:s)out+=c=='\''?"'\\''":std::string(1,c);return out+"'";
}
}
void Settings::startGameReset() {
    const char* helper=getenv("BANANA_GAME_SETTINGS_HELPER");
    std::string cmd="/usr/bin/python3 "+resetQuote(helper&&*helper?helper:"/usr/libexec/banana/game-settings-reset.py")+
        " --data "+resetQuote(data)+" --system "+resetQuote(pgSystem)+" --game "+resetQuote(pgPath)+
        " --key "+resetQuote(gameKey)+" --rom-name "+resetQuote(pgRom);
    pgResetBusy=true;message.clear();pgSaveError.clear();
    pgResetJob.start(cmd+" 2>/dev/null",getenv("BANANA_GAME_SETTINGS_SYNC")!=nullptr);
}
bool Settings::pollGameReset() {
    if(!pgResetBusy)return false;
    std::string output;if(!pgResetJob.take(output))return false;
    pgResetBusy=false;
    auto doc=parseJson(output);
    if(!doc||!doc->flag("ok")) {
        message=doc?doc->str("error"):"Game settings could not be reset.";return true;
    }
    const auto title=pgTitle,rom=pgRom,key=gameKey,name=gameName,sort=gameSort,path=pgPath,scraped=pgScraped,sys=pgSystem;
    const bool nds=pgNds;
    openGame(title,rom,nds,key,name,sort,path,scraped,sys);
    pgChanged=true;message=doc->flag("shared")
        ?"Game settings reset. Shared settings with the same ROM name were kept."
        :"Game settings reset. This game now follows emulator defaults.";
    const auto it=std::find(pgRows.begin(),pgRows.end(),PG_RESET);
    if(it!=pgRows.end())pgTop=pgRow=int(it-pgRows.begin());
    return true;
}
}
