// Native settings for installed libretro cores. The helper reads metadata in an
// isolated child; this page never starts RetroArch or a game.
#include "settings.h"
#include "psp_icon.h"
#include "rpg_projects.h"
#include "settings_draw.h"
#include "json.h"
#include <algorithm>
#include <cstdlib>
#include <chrono>
#include <cstdio>
#include <fstream>

namespace banana {
namespace {
std::string raQuote(const std::string& s) {
    std::string out="'";
    for(char c:s) out+=c=='\''?"'\\''":std::string(1,c);
    return out+"'";
}
const char* raTabs[]={"Screen","Audio","Controls","Launch","Core","Manage"};
std::string raJsonQuote(const std::string& s) {
    std::string out="\"";
    for(unsigned char c:s) {
        if(c=='"'||c=='\\') {out+='\\';out+=char(c);}
        else if(c<32) {char b[7];std::snprintf(b,sizeof b,"\\u%04x",c);out+=b;}
        else out+=char(c);
    }
    return out+"\"";
}
const char* raIds[]={"screen","audio","input","run","core","manage"};
const char* saTabs[]={"Screen","Audio","Controls","Launch","System","Advanced","Game patches","Quick settings","Key bindings","Manage"};
const char* saIds[]={"screen","audio","input","run","system","advanced","core/patches","quick","keys","manage"};
constexpr int raCount=6, saCount=10;
constexpr const char* pc98BiosKey="pc98.bios_folder";
constexpr const char* pceCardKey="pcecd.system_card";
constexpr const char* pceCardDirect="pcecd.system_card.direct";
bool isBiosKey(const std::string& key) { return key==pceCardKey || key==pc98BiosKey; }
bool pceCardPicker(const std::string& group) {
    return isBiosKey(group) || group==pceCardDirect;
}
constexpr const char* frontendHotkeysGroup="controls.frontend";
constexpr const char* gamepadSettingsGroup="controls.gamepad";
constexpr const char* frontendHotkeysLabel="Frontend hotkeys";
constexpr const char* gamepadSettingsLabel="Gamepad settings";
bool frontendHotkey(const std::string& key) {
    return key=="job.ra_btn_l2" || key=="job.ra_btn_r2" || key=="job.ra_btn_l3" || key=="job.ra_btn_r3";
}
template<class Options>
bool hasFrontendHotkeys(const Options& options) {
    return std::any_of(options.begin(),options.end(),[](const auto& o) {
        return o.category=="input" && frontendHotkey(o.key);
    });
}
bool controlsGroup(const std::string& id) {
    return id==frontendHotkeysGroup || id==gamepadSettingsGroup;
}
bool saCategory(const std::string& name,int index) {
    return name==saIds[index] || (index==5 && name.compare(0,5,"core/")==0 && name!="core/patches");
}
template<class Options>
std::vector<int> visibleSaTabs(const Options& options,bool nintendo3ds,bool kyuhachi=false) {
    if(kyuhachi) return {-1,0,1,2,3,4,8,9};
    std::vector<int> tabs;
    for(int i=0;i<saCount-1;++i) {
        if(i==6&&!nintendo3ds) continue;
        if(options.empty() || std::any_of(options.begin(),options.end(),
            [i](const auto& o){return saCategory(o.category,i);})) tabs.push_back(i);
    }
    const auto quick=std::find(tabs.begin(),tabs.end(),7);
    if(quick!=tabs.end() && !options.empty()) std::rotate(tabs.begin(),quick,quick+1);
    tabs.push_back(saCount-1);
    return tabs;
}
std::string raGroupName(const std::string& s) {
    if(s=="video") return "Video";
    if(s=="audio") return "Audio";
    if(s=="input") return "Controls";
    if(s=="performance") return "Performance & timing";
    if(s=="system") return "System & BIOS";
    if(s=="other") return "Other core options";
    return s;
}
}

// Share the same path-keyed, atomic store as BananaDS's launch and existing profiles.
bool Settings::bananaDsGameSound(std::string& current, std::string& base, const char* value) {
    const char* helper=getenv("BANANA_SA_BANANADS_SETTINGS_HELPER");
    std::string cmd="/usr/bin/python3 "+raQuote(helper && *helper ? helper :
        "/usr/libexec/banana/sa-settings-bananads.py")+" sound --data "+raQuote(data)+" --game "+raQuote(pgPath);
    if(value) cmd+=" --value "+raQuote(value);
    FILE* p=popen((cmd+" 2>/dev/null").c_str(),"r");
    if(!p) return false;
    char own[8]={}, inherited[8]={};
    const int count=fscanf(p,"%7s %7s",own,inherited);
    const int status=pclose(p);
    if(status || count!=2) return false;
    current=own; base=inherited;
    return (current=="inherit" || current=="on" || current=="off") &&
           (base=="on" || base=="off");
}

void Settings::openRaSettings(const std::string& system,const std::string& game,bool fromGame,const std::string& standalone,const std::string& core,bool controls) {
    raSystem=system;raGame=game;raFromGame=fromGame;raStandalone=standalone;raCoreOverride=core;
    raOpenControls=controls;
    raTab=controls?2:0;raSel=raTop=0;raGroup.clear();raRows.clear();raOptions.clear();
    raError.clear();raCoreName.clear();raResolvedCore.clear();raPocketKit.clear();raModified=0;raResetAsk=false;raChanges=false;
    raEdits.clear();raRemoved.clear();raResetPending=raCloseAfterSave=raSaving=false;
    page=RASETTINGS;
    if(raStandalone=="rpg-profile") {
        // Reuse the same validated RPG choices and per-game store used by
        // the X menu. Never promote these settings to emulator defaults.
        raCoreName=system=="mkxp"?"MKXP":"EasyRPG";
        raCategories.clear();
        for(const auto& c:pgRpgChoices) {
            RaOption o;
            o.key=c.key; o.label=c.label; o.help=c.help;
            if(o.key=="midi" || o.key=="midi_sf" || o.key=="soundfont" ||
               o.key.find("sound")!=std::string::npos) o.category="audio";
            else if(o.key=="performance" || o.key=="ruby_runtime" || o.key=="rgss") o.category="run";
            else if(o.key=="patches") o.category="advanced";
            else o.category="screen";
            const std::string inheritFile=data+"/emulator-defaults.conf";
            o.base=getConfValue(inheritFile,system+"."+c.key,
                c.values.empty() || c.values.front().empty()?"auto":c.values.front());
            const auto picked=perGame("rpg-per-game.conf",rpg::key(gameKey)+"."+c.key);
            for(size_t i=0;i<c.values.size();++i) if(!c.values[i].empty()) {
                o.values.push_back(c.values[i]);o.names.push_back(c.names[i]);
            }
            if(o.values.empty()) continue;
            if(std::find(o.values.begin(),o.values.end(),o.base)==o.values.end()) o.base=o.values[0];
            o.own=!picked.empty() && std::find(o.values.begin(),o.values.end(),picked)!=o.values.end();
            o.current=o.own?picked:o.base;raModified+=o.own;
            raOptions.push_back(std::move(o));
        }
        // MKXP keeps its existing per-game visual key editor accessible as a category.
        if(system=="mkxp") raOptions.push_back({"rpg.visual_keys","Visual key bindings","Change the controls only for this game.","input","","",{}, {},false,true});
        rebuildRaRows();
        return;
    }
    if(kyuhachiPausePage()) {kyuhachiAction=kyuhachiAfterSave=G_NONE;kyuhachiConfirm=0;rebuildRaRows();}
    if(raBusy && raDiscardResult) raReopenAfterDiscard=true;
    else startRaJob("view");
}

void Settings::startRaJob(const std::string& action,const std::string& key,const std::string& value) {
    if(raBusy) return;
    const char* helper=getenv(raStandalone=="3ds"?"BANANA_SA_3DS_SETTINGS_HELPER":
                              raStandalone=="peel"?"BANANA_SA_PEEL_SETTINGS_HELPER":
                              raStandalone=="duck"?"BANANA_SA_DUCK_SETTINGS_HELPER":
                              raStandalone=="bananads"?"BANANA_SA_BANANADS_SETTINGS_HELPER":
                              raStandalone=="nanods"?"BANANA_SA_NANODS_SETTINGS_HELPER":
                              raStandalone=="dscore"?"BANANA_SA_DSCORE_SETTINGS_HELPER":
                              raStandalone=="psp"?"BANANA_SA_PSP_SETTINGS_HELPER":
                              raStandalone=="dreamcast"?"BANANA_SA_DREAMCAST_SETTINGS_HELPER":
                              raStandalone=="scummvm"?"BANANA_SA_SCUMMVM_SETTINGS_HELPER":
                              raStandalone=="saturn"?"BANANA_SA_SATURN_SETTINGS_HELPER":
                              raStandalone=="yabadabadoo"?"BANANA_SA_YABADABADOO_SETTINGS_HELPER":
                              raStandalone=="pocket-native"?"BANANA_SA_POCKET_NATIVE_SETTINGS_HELPER":
                              raStandalone=="kyuhachi"?"BANANA_SA_KYUHACHI_SETTINGS_HELPER":"BANANA_RA_SETTINGS_HELPER");
    const std::string installed=raStandalone.empty()?"/usr/libexec/banana/ra-settings.py":
        "/usr/libexec/banana/sa-settings-"+(raStandalone=="3ds"?std::string("lizahar"):raStandalone)+".py";
    std::string cmd="/usr/bin/python3 "+raQuote(helper&&*helper?helper:installed)+" "+action+
        " --system "+raQuote(raSystem)+" --data "+raQuote(data);
    if(raStandalone.empty()) {
        cmd+=" --systems "+raQuote(systemsConf)+" --language "+raQuote(lang::current().code);
        if(!raCoreOverride.empty()) cmd+=" --core "+raQuote(raCoreOverride);
    }
    if(raStandalone=="pocket-native") {
        if(raCoreOverride=="kit-global") cmd+=" --pocket-global";
        if(raGame.empty()) {
            // Neither settings entry point needs a game. Share the library's
            // actual SD roots instead of guessing from the settings directory.
            if(pocketRomRoots) for(const auto& root:pocketRomRoots()) cmd+=" --rom-root "+raQuote(root);
            if(action=="batch" && !raPocketKit.empty()) cmd+=" --kit "+raQuote(raPocketKit);
        }
    }
    if(raStandalone=="yabadabadoo" || raStandalone=="kyuhachi" || raStandalone=="pocket-native" || raStandalone=="dscore") cmd+=" --language "+raQuote(lang::current().code);
    if(!raGame.empty()) cmd+=" --game "+raQuote(raGame);
    if(raStandalone=="psp" && !raGame.empty()) {
        if(raCoreOverride=="easypsp_old" || raCoreOverride=="easypsp_20") cmd+=" --psp-engine "+raQuote(raCoreOverride);
        const auto disc=readPspDiscId(raGame);
        if(!disc.empty()) cmd+=" --disc-id "+raQuote(disc)+(pgRunning?" --defer":"");
    }
    if(!raGame.empty() && !gameKey.empty() &&
       (raStandalone=="psp" || raStandalone=="dreamcast" || raStandalone=="scummvm" || raStandalone=="saturn" || raStandalone=="yabadabadoo"))
        cmd+=" --profile-key "+raQuote(gameKey);
    if(!key.empty()) cmd+=" --key "+raQuote(key);
    if(action=="set") cmd+=" --value "+raQuote(value);
    if(action=="batch") cmd+=" --edits "+raQuote(value);
    raSaving=action=="batch";
    raBusy=true;raError.clear();
    raJob.start(cmd+" 2>/dev/null",getenv("BANANA_RA_SETTINGS_SYNC")!=nullptr);
}

bool Settings::pollRaJob() {
    if(!raBusy) return false;
    std::string output;
    if(!raJob.take(output)) return false;
    raBusy=false;
    if(raDiscardResult) {
        raDiscardResult=false;
        const bool reopen=raReopenAfterDiscard;
        raReopenAfterDiscard=false;
        if(reopen && page==RASETTINGS) startRaJob("view");
        return true;
    }
    std::string why;auto doc=parseJson(output,&why);
    if(!doc||!doc->flag("ok")) {
        raCloseAfterSave=raSaving=false;
        kyuhachiAfterSave=G_NONE;
        raError=doc?doc->str("error"):"Core settings could not be read.";
        return true;
    }
    raCoreName=doc->str("name");if(raCoreName.empty())raCoreName=doc->str("core_name");raFrontend=doc->str("frontend");raResolvedCore=doc->str("core");
    if(raStandalone=="pocket-native" && raGame.empty()) raPocketKit=doc->str("kit");
    raModified=int(doc->num("modified"));raOptions.clear();raCategories.clear();
    if(const auto* cats=doc->get("categories"))
        for(const auto& c:cats->obj) if(c.second&&c.second->isStr()) raCategories[c.first]=c.second->s;
    if(const auto* opts=doc->get("options")) for(const auto& p:opts->arr) {
        if(!p||!p->isObj()) continue;
        RaOption o;o.key=p->str("key");o.label=p->str("label");o.help=p->str("help");
        o.category=p->str("category");o.base=p->str("base");o.current=p->str("current");o.own=p->flag("own");o.locked=p->flag("locked");
        if(const auto* vs=p->get("values")) for(const auto& v:vs->arr)
            if(v&&v->arr.size()==2&&v->arr[0]->isStr()&&v->arr[1]->isStr()) {
                o.values.push_back(v->arr[0]->s);o.names.push_back(v->arr[1]->s);
            }
        if(!o.key.empty()&&!o.values.empty()) raOptions.push_back(std::move(o));
    }
    if(raOpenControls) {
        if(!raStandalone.empty()) {
            const auto visible=visibleSaTabs(raOptions,raStandalone=="3ds",kyuhachiPausePage());
            const auto input=std::find(visible.begin(),visible.end(),2);
            raTab=input==visible.end()?0:int(input-visible.begin());
        } else raTab=2;
        raOpenControls=false;
    }
    rebuildRaRows();
    if(raSaving) {
        raSaving=false;raEdits.clear();raRemoved.clear();raResetPending=false;
        if(raCloseAfterSave) {
            raCloseAfterSave=false;
            if(raFromGame) pgChanged=true;
            finishRaSettings();
        }
    }
    return true;
}

void Settings::rebuildRaRows() {
    raRows.clear();
    const bool sa=!raStandalone.empty();
    const auto visible=visibleSaTabs(raOptions,raStandalone=="3ds",kyuhachiPausePage());
    raTab=std::min(raTab,sa?int(visible.size())-1:raCount-1);
    const bool input=sa?visible[raTab]==2:raTab==2;
    const bool flatInput=sa&&input&&!hasFrontendHotkeys(raOptions);
    if(kyuhachiPausePage() && raTab==0) {
        raRows={{-1,"play","계속하기","게임으로 돌아갑니다."},
                {-1,"fps","FPS 표시 전환","게임의 프레임 표시를 켜거나 끕니다."},
                {-1,"fast","빨리 감기 전환","배속을 켜거나 끕니다."},
                {-1,"save","상태 저장","현재 진행 상태를 빠른 저장 슬롯에 저장합니다."},
                {-1,"load","상태 불러오기","빠른 저장 슬롯을 불러옵니다."},
                {-1,"reset-game","다시 시작","게임을 처음부터 다시 실행합니다."},
                {-1,"quit","끝내기","게임을 종료하고 목록으로 돌아갑니다."}};
        if(lang::current().code!="ko") {
            const char* labels[]={"Resume","Toggle FPS","Toggle fast-forward","Save state","Load state","Restart","Quit"};
            const char* hints[]={"Return to the game.","Toggle the frame-rate display.","Toggle fast-forward.",
                "Save progress to the quick slot.","Restore the quick slot.","Restart this game.","Return to the game list."};
            for(int i=0;i<7;++i) {raRows[i].label=labels[i];raRows[i].help=hints[i];}
        }
    } else if(pceCardPicker(raGroup)) {
        const auto card=std::find_if(raOptions.begin(),raOptions.end(),[&](const RaOption& o){return o.key==(raSystem=="pc98"?pc98BiosKey:pceCardKey);});
        if(card!=raOptions.end()) for(size_t i=0;i<card->values.size();++i)
            raRows.push_back({-1,card->values[i],
                std::string(card->current==card->values[i]?"> ":"")+card->names[i],card->help});
    } else if(raTab==(sa?int(visible.size()):raCount)-1&&!raChanges) {
        raRows={{-1,"changes","Changed settings","Show only values assigned to this scope."},
            {-1,"reset","Reset these settings","Only settings in this scope are reset. Game files and saves are kept."}};
        if(pgLibraryDirect && raStandalone=="rpg-profile") raRows.push_back({-1,"rpg.library",lang::current().code=="ko"?u8"\ub77c\uc774\ube0c\ub7ec\ub9ac \uc124\uc815":"Library settings",
            lang::current().code=="ko"?u8"\uac8c\uc784 \uc774\ub984, \uc815\ub82c \uc774\ub984, \uac00\uc774\ub4dc, \uac8c\uc784\ubcc4 \uc124\uc815 \uc804\uccb4 \ucd08\uae30\ud654.":"Game name, sort title, guide and reset all per-game settings."});
    } else if(input&&!flatInput&&raGroup.empty()&&!raChanges) {
        const bool hasGamepad=std::any_of(raOptions.begin(),raOptions.end(),[](const RaOption& o) {
            return o.category=="input" && !frontendHotkey(o.key);
        });
        if(hasFrontendHotkeys(raOptions)) raRows.push_back({-1,frontendHotkeysGroup,frontendHotkeysLabel,
            "Choose the frontend action when L2, R2, L3 or R3 is pressed alone. F combinations stay fixed."});
        if(hasGamepad) raRows.push_back({-1,gamepadSettingsGroup,gamepadSettingsLabel,
            "Set the controller type, analog behavior and buttons sent to the game, not frontend shortcuts."});
    } else if(!sa&&raTab==4&&raGroup.empty()&&!raChanges) {
        for(const auto& o:raOptions) if(o.category.compare(0,5,"core/")==0) {
            const auto g=o.category.substr(5);
            if(std::none_of(raRows.begin(),raRows.end(),[&](const RaRow& r){return r.id==g;}))
                raRows.push_back({-1,g,raCategories.count(g)?raCategories.at(g):raGroupName(g),"Options provided by the selected core."});
        }
    } else {
        for(size_t i=0;i<raOptions.size();++i) {
            const auto& o=raOptions[i];
            if(raChanges?o.own:input?(o.category=="input" &&
                frontendHotkey(o.key)==(raGroup==frontendHotkeysGroup)):sa?saCategory(o.category,visible[raTab]):
                (raTab==4?o.category=="core/"+raGroup:o.category==raIds[raTab]))
                raRows.push_back({int(i),o.key,o.label,o.help});
        }
    }
    raSel=std::max(0,std::min(raSel,int(raRows.size())-1));
    const int pageSize=compactRaPage()?COMPACT_ROWS:4;
    raTop=raSel/pageSize*pageSize;
}

Settings::Result Settings::pressRaSettings(Key k) {
    if(kyuhachiPausePage() && raTab==0 && k!=Key::L && k!=Key::R &&
       k!=Key::START && k!=Key::MENU && (k!=Key::B || kyuhachiConfirm!=0)) return pressKyuhachiPause(k);
    if(raBusy) {
        if (homeDefaultsRa && !raSaving && k == Key::B) {
            // A read in flight must not trap the user in a just-opened shortcut.
            raDiscardResult = true;
            raReopenAfterDiscard = false;
            close();
            return CLOSED;
        }
        if(kyuhachiPausePage() && !raSaving && (k==Key::B||k==Key::MENU||k==Key::START)) {
            finishRaSettings();return MOVED;
        }
        return NONE;
    }
    if(kyuhachiPausePage() && k==Key::MENU) {kyuhachiConfirm=0;raResetAsk=false;k=Key::START;}
    if(kyuhachiPausePage() && kyuhachiConfirm) return NONE;
    if(raResetAsk) {
        if(k==Key::B) {raResetAsk=false;return MOVED;}
        if(k==Key::A) {
            raResetAsk=false;raResetPending=true;raEdits.clear();raRemoved.clear();raModified=0;
            for(auto& o:raOptions) if(!o.locked) {o.own=false;o.current=o.base;}
            rebuildRaRows();return MOVED;
        }
        return NONE;
    }
    if(k==Key::B||k==Key::START) {
        if(raGroup==pceCardDirect) raGroup.clear();
        if(k==Key::B&&(raChanges||!raGroup.empty())) {
            const auto parent=raGroup;raChanges=false;raGroup.clear();raSel=raTop=0;rebuildRaRows();
            if(controlsGroup(parent)) {
                const auto previous=std::find_if(raRows.begin(),raRows.end(),[&](const RaRow& r){return r.id==parent;});
                if(previous!=raRows.end()){raSel=int(previous-raRows.begin());const int n=compactRaPage()?COMPACT_ROWS:4;raTop=raSel/n*n;}
            }
            return MOVED;
        }
        if(raResetPending||!raEdits.empty()||!raRemoved.empty()) {
            if(raStandalone=="rpg-profile") {
                bool ok=true;
                for(const auto& o:raOptions) if(!o.locked) {
                    auto edit=raEdits.find(o.key);
                    if(edit!=raEdits.end()) ok=setRpgGameOption(raSystem,gameKey,o.key,edit->second,true)&&ok;
                    else if(raResetPending||raRemoved.count(o.key))
                        ok=setRpgGameOption(raSystem,gameKey,o.key,"",true)&&ok;
                }
                if(!ok) {raError="Could not save game settings.";return MOVED;}
                pgChanged=true;
                const bool closingLibrary=pgLibraryDirect && !pgLibraryReturn;
                finishRaSettings();
                return closingLibrary?CHANGED:MOVED;
            }
            std::string edits="{\"reset\":"+std::string(raResetPending?"true":"false")+",\"values\":{";
            bool first=true;
            for(const auto& e:raEdits) {if(!first)edits+=',';first=false;edits+=raJsonQuote(e.first)+":"+raJsonQuote(e.second);}
            for(const auto& e:raRemoved) {if(!first)edits+=',';first=false;edits+=raJsonQuote(e)+":null";}
            edits+="}}";raCloseAfterSave=true;startRaJob("batch","",edits);return MOVED;
        }
        const bool closingHomeDefaults = homeDefaultsRa && !raFromGame;
        const bool closingLibrary=pgLibraryDirect && !pgLibraryReturn;
        finishRaSettings();
        return closingLibrary?(pgChanged?CHANGED:CLOSED):closingHomeDefaults?CLOSED:MOVED;
    }
    if(k==Key::L||k==Key::R) {
        if(raGroup==pceCardDirect) return NONE;
        const int tabs=raStandalone.empty()?raCount:int(visibleSaTabs(raOptions,raStandalone=="3ds",kyuhachiPausePage()).size());
        raTab=(raTab+(k==Key::L?tabs-1:1))%tabs;raGroup.clear();raChanges=false;raSel=raTop=0;rebuildRaRows();return MOVED;
    }
    const int n=int(raRows.size());
    if(!n) return NONE;
    if(k==Key::UP||k==Key::DOWN) {
        raSel=(raSel+(k==Key::UP?n-1:1))%n;
        const int pageSize=compactRaPage()?COMPACT_ROWS:4;raTop=raSel/pageSize*pageSize;return MOVED;
    }
    const auto row=raRows[raSel];
    if(pceCardPicker(raGroup)) {
        if(k!=Key::A) return NONE;
        auto card=std::find_if(raOptions.begin(),raOptions.end(),[&](const RaOption& o){return o.key==(raSystem=="pc98"?pc98BiosKey:pceCardKey);});
        if(card==raOptions.end() || std::find(card->values.begin(),card->values.end(),row.id)==card->values.end())
            return NONE;
        const bool own=row.id!="auto";
        if(card->current!=row.id || card->own!=own) {
            raModified+=int(own)-int(card->own);
            card->own=own;
            card->current=row.id;
            if(own) {raRemoved.erase(card->key);raEdits[card->key]=row.id;}
            else {raEdits.erase(card->key);raRemoved.insert(card->key);}
        }
        const bool direct=raGroup==pceCardDirect;
        raGroup.clear();raSel=raTop=0;
        if(direct) return pressRaSettings(Key::B);  // Save via the ordinary batch handler.
        rebuildRaRows();return MOVED;
    }
    if(row.option<0) {
        if(k!=Key::A&&k!=Key::RIGHT) return NONE;
        if(controlsGroup(row.id)||(raStandalone.empty()&&raTab==4)) {raGroup=row.id;raSel=raTop=0;rebuildRaRows();}
        else if(row.id=="changes") {raChanges=true;raSel=raTop=0;rebuildRaRows();}
        else if(row.id=="reset") raResetAsk=true;
        else if(row.id=="rpg.library" && pgLibraryDirect) {pgLibraryReturn=true;return pressRaSettings(Key::START);}
        return MOVED;
    }
    auto& o=raOptions[row.option];
    if(raStandalone=="rpg-profile" && o.key=="rpg.visual_keys") {
        if(k==Key::A) {openMkxpPad(RASETTINGS);return MOVED;}
        return NONE;
    }
    if(o.locked)return NONE;
    if(isBiosKey(o.key) && (k==Key::A || k==Key::RIGHT)) {
        raGroup=o.key;
        const auto at=std::find(o.values.begin(),o.values.end(),o.current);
        raSel=at==o.values.end()?0:int(at-o.values.begin());
        rebuildRaRows();return MOVED;
    }
    if(isBiosKey(o.key) && k==Key::LEFT) return NONE;
    if(k==Key::X) {
        raModified-=o.own?1:0;o.own=false;o.current=o.base;
        raEdits.erase(o.key);raRemoved.insert(o.key);rebuildRaRows();return MOVED;
    }
    if(k==Key::A||k==Key::LEFT||k==Key::RIGHT) {
        auto it=std::find(o.values.begin(),o.values.end(),o.current);
        const int at=it==o.values.end()?0:int(it-o.values.begin());
        const int to=(at+(k==Key::LEFT?int(o.values.size())-1:1))%int(o.values.size());
        raModified+=o.own?0:1;o.own=true;o.current=o.values[to];
        raRemoved.erase(o.key);raEdits[o.key]=o.current;rebuildRaRows();return MOVED;
    }
    return NONE;
}

void Settings::kyuhachiMenuToggle() {
    if(kyuhachiPausePage()) {pressRaSettings(Key::MENU);return;}
    clearPc98Touch();
    openRunningGameSettings(gTitle,gRomPath,gProjectKey,gSysId,"kyuhachi_sa",true);
}

Settings::Result Settings::pressKyuhachiPause(Key key) {
    if(raSaving) return NONE;
    if(kyuhachiConfirm) {
        if(key==Key::B) {kyuhachiConfirm=0;return MOVED;}
        if(key==Key::A) {
            kyuhachiAfterSave=kyuhachiConfirm==1?G_RESET:G_QUIT;
            kyuhachiConfirm=0;
            return pressRaSettings(Key::START);
        }
        return NONE;
    }
    if(key==Key::UP||key==Key::DOWN) {
        const int n=int(raRows.size());
        if(n) raSel=(raSel+(key==Key::UP?n-1:1))%n;
        return MOVED;
    }
    if(key!=Key::A || raRows.empty()) return NONE;
    switch(raSel) {
        case 0: return pressRaSettings(Key::START);
        case 1: kyuhachiAction=G_FPS;break;
        case 2: kyuhachiAction=G_FFWD;break;
        case 3: kyuhachiAction=G_SAVE;break;
        case 4: kyuhachiAction=G_LOAD;break;
        case 5: kyuhachiConfirm=1;break;
        case 6: kyuhachiConfirm=2;break;
    }
    return MOVED;
}

Settings::Result Settings::touchRaSettings(float x,float y) {
    if(compactRaPage()) {
        const bool pause=kyuhachiPausePage();
        const bool actions=pause && raTab==0;
        if(y>=COMPACT_FOOTER_Y && y<=466) {
            if(x>=205 && x<415 && (actions || raResetAsk || kyuhachiConfirm)) return NONE;
            return pressRaSettings(x<205?Key::B:x<415?(pceCardPicker(raGroup)?Key::A:Key::X):Key::START);
        }
        if(raSaving) return NONE;
        if((pause && kyuhachiConfirm) || raResetAsk)
            return y>=265&&y<=319?pressRaSettings(x<320?Key::B:Key::A):NONE;
        if(y>=COMPACT_TAB_Y && y<COMPACT_TAB_Y+COMPACT_TAB_H && x>=16 && x<624 && !raBusy) {
            if(raGroup==pceCardDirect)return NONE;
            const int count=raStandalone.empty()?raCount:int(visibleSaTabs(raOptions,raStandalone=="3ds",pause).size());
            raTab=std::min(count-1,int((x-16)/(608.f/count)));
            raGroup.clear();raChanges=false;raSel=raTop=0;rebuildRaRows();return MOVED;
        }
        if(!actions && y>=COMPACT_HELP_Y && y<COMPACT_FOOTER_Y && x>=540 && raRows.size()>COMPACT_ROWS) {
            const int pages=(int(raRows.size())+COMPACT_ROWS-1)/COMPACT_ROWS;
            raSel=raTop=((raTop/COMPACT_ROWS+(x<581?pages-1:1))%pages)*COMPACT_ROWS;return MOVED;
        }
        if(y>=COMPACT_LIST_Y && y<COMPACT_LIST_END && x>=16 && x<624 && (!raBusy||actions)) {
            const int offset=int(y-COMPACT_LIST_Y);
            if(offset%COMPACT_ROW_H>=31) return NONE;
            const int row=raTop+offset/COMPACT_ROW_H;
            if(row>=int(raRows.size())) return NONE;
            if(row!=raSel) {raSel=row;return MOVED;}
            return pressRaSettings(actions||pceCardPicker(raGroup)||x<332?Key::A:x<363?Key::LEFT:x<576?Key::A:Key::RIGHT);
        }
        return NONE;
    }
    if(raBusy) return NONE;
    if(y>=418&&y<=466) return pressRaSettings(x<200?Key::B:x<410?(pceCardPicker(raGroup)?Key::A:Key::X):Key::START);
    if(raResetAsk) {
        if(y>=250&&y<=320) return pressRaSettings(x<320?Key::B:Key::A);
        return NONE;
    }
    if(y>=64&&y<=108) {
        if(raGroup==pceCardDirect) return NONE;
        const int tabs=raStandalone.empty()?raCount:int(visibleSaTabs(raOptions,raStandalone=="3ds",kyuhachiPausePage()).size());
        const float tabWidth=raStandalone.empty()?101.f:606.f/tabs;
        raTab=std::max(0,std::min(tabs-1,int((x-18)/tabWidth)));raGroup.clear();raChanges=false;raSel=raTop=0;rebuildRaRows();return MOVED;
    }
    if(y>=122&&y<370) {
        const int row=raTop+int((y-122)/62);
        if(row>=int(raRows.size())) return NONE;
        if(row!=raSel) {raSel=row;return MOVED;}
        return pressRaSettings(pceCardPicker(raGroup)||x<425?Key::A:x<480?Key::LEFT:Key::RIGHT);
    }
    if(y>=376&&y<410&&raRows.size()>4) {
        const int pages=(int(raRows.size())+3)/4;
        const int to=(raSel/4+(x<320?pages-1:1))%pages;
        raSel=raTop=to*4;return MOVED;
    }
    return NONE;
}

void Settings::renderRaSettings() {
    const SPal p=pal(light);
    const RaRow* row=raRows.empty()?nullptr:&raRows[raSel];
    const RaOption* opt=row&&row->option>=0&&row->id!="rpg.visual_keys"?&raOptions[row->option]:nullptr;
    const bool cards=pceCardPicker(raGroup);
    const bool direct=raGroup==pceCardDirect;
    const bool ko=lang::current().code=="ko";
    const std::string cardLabel=raSystem=="pc98"?(ko?"BIOS 폴더":"BIOS folder"):(ko?"시스템카드":"System Card");
    auto valueName=[](const RaOption& o,const std::string& v) {
        auto i=std::find(o.values.begin(),o.values.end(),v);
        return i==o.values.end()?v:o.names[i-o.values.begin()];
    };
    if(!kyuhachiPausePage()) {
        be->beginScreen(0);
        box("screen",false,0,0,640,480);box("hero",false,18,20,604,436);
        icon("gamepad",50,HEAD_ICON_Y,3);
        text(raStandalone=="pocket-native"&&!raFrontend.empty()?raFrontend:(raFromGame?"Game settings":"Emulator defaults"),true,17,170,HEAD_SECTION_Y,p.muted);
        textFit(raCoreName.empty()?raSystem:raCoreName,true,28,170,HEAD_LABEL_Y,420,p.ink,true);
        textFit(!raStandalone.empty()?"Standalone emulator":raFrontend=="bananafront"?"BananaFront / libretro":"RetroArch / libretro",true,19,170,HEAD_VALUE_Y,420,p.accent,true);
        textFit(raFromGame?pgTitle:lang::tr(raCoreOverride.empty()&&raStandalone.empty()?"Default for this platform":"Default for this emulator"),true,21,50,154,540,p.ink,true);
        textFit(row?row->label:lang::tr(raBusy?"Reading core options...":"No available settings"),!cards,24,50,199,540,p.ink,true);
        std::string help=!raError.empty()?raError:raBusy?lang::tr(raSaving?"Saving settings...":"Reading core options..."):
            row?lang::tr(row->help):lang::tr("This frontend does not provide options in this category.");
        helpText(help,241,354,p.muted);
        if(opt) {
            textFit(lang::tr("Inherited value")+": "+lang::tr(valueName(*opt,opt->base)),true,18,50,365,540,p.muted,false);
            textFit(opt->locked?"Locked for compatibility":opt->own?"Assigned to this scope":"Following defaults",true,18,50,397,540,p.accent,false);
        } else textFit(raFromGame && raCoreOverride!="kit-global"?"Changes apply only to this game.":"Games without overrides follow these defaults.",true,17,50,397,540,p.muted,false);
        be->endScreen();
    }

    // Only the in-game editor's lower pane needs the Korean baseline correction.
    // Screen coordinates are logical; keep the correction two physical pixels on both panels.
    const bool alignHangul = ko && raFromGame;
    auto lowerY = [&](const std::string& label, float y) {
        if (!alignHangul) return y;
        for (char32_t cp : rnds::utf8to32(lang::tr(label))) {
            if ((cp >= 0xac00 && cp <= 0xd7a3) || (cp >= 0x1100 && cp <= 0x11ff)
                || (cp >= 0x3130 && cp <= 0x318f)) return y + 2.f / this->s;
        }
        return y;
    };
    if(compactRaPage()) {
        const bool pause=kyuhachiPausePage();
        const bool actions=pause && raTab==0;
        const bool common=!raFromGame || raCoreOverride=="kit-global";
        be->beginScreen(1);box("screen",false,0,0,640,480);
        const bool dirty=raResetPending||!raEdits.empty()||!raRemoved.empty();
        box("bubble",false,16,10,608,43);
        const bool dsCore=raStandalone=="dscore";
        const bool pocket=raStandalone=="pocket-native";
        const std::string heading=pause?(ko?"PC-98 설정":"PC-98 Settings"):
            dsCore?"DSCore":raStandalone=="nanods"?"NanoDS":pocket?"Pocket Native":
            !raCoreName.empty()?raCoreName:raStandalone.empty()?raSystem:raStandalone;
        textFitCentered(heading,false,21,30,31.5f,206,p.ink,false);
        const std::string tabsHint=ko?"L/R · 탭 이동":"L/R · Switch tab";
        textCentered(tabsHint,false,14,250,31.5f,p.muted);
        const std::string scope=common?(ko?(pocket?"공통 설정":"전역 설정"):(pocket?"Kit defaults":"Global defaults")):
            (ko?"게임별 설정":"Per-game settings");
        textFitCentered(dirty?scope+(ko?" · 변경됨":" · Edited"):scope,
            false,15,413,31.5f,195,dirty?p.accent:p.muted,false,true);

        const auto visible=visibleSaTabs(raOptions,raStandalone=="3ds",pause);
        const int count=raStandalone.empty()?raCount:int(visible.size());
        const float width=608.f/count;
        const char* koRaTabs[]={"화면","소리","조작","구동","코어","관리"};
        const char* koTabs[]={"화면","소리","조작","구동","시스템","고급","게임 패치","빠른 설정","키 설정","관리"};
        if(direct) {
            box("pc98-tab",true,16,COMPACT_TAB_Y,604,COMPACT_TAB_H);
            textFitCentered(cardLabel,false,17,30,COMPACT_TAB_Y+COMPACT_TAB_H*.5f,576,p.onPick,true);
        }
        for(int i=0;!direct && i<count;++i) {
            const bool on=i==raTab;
            const float x=16+width*i;
            box("pc98-tab",on,x,COMPACT_TAB_Y,width-4,COMPACT_TAB_H);
            const int tab=raStandalone.empty()?i:visible[i];
            std::string title=raStandalone.empty()?(ko?koRaTabs[tab]:raTabs[tab]):
                tab<0?(ko?"일시정지":"Pause"):ko?koTabs[tab]:tab==8?"Keys":saTabs[tab];
            // Busy standalone editors can have up to nine category tabs.
            const float font=count>7?12.f:15.f;
            if(!ko && count>7 && !raStandalone.empty()) {
                if(tab==6)title="Patches";else if(tab==7)title="Quick";
                else if(tab==5)title="Advanced";else if(tab==2)title="Input";
            }
            const auto w=text(title,false,font,0,0,p.ink,false,0,true);
            textFitCentered(title,false,font,x+std::max(4.f,(width-4-w)/2),COMPACT_TAB_Y+COMPACT_TAB_H*.5f,width-12,on?p.onPick:p.muted,on);
        }
        if((pause && kyuhachiConfirm) || raResetAsk) {
            const bool reset=kyuhachiConfirm==1;
            const std::string ask=raResetAsk?(ko?"이 범위의 설정을 초기화할까요?":"Reset these settings?"):
                reset?(ko?"게임을 다시 시작할까요?":"Restart this game?"):(ko?"게임을 끝낼까요?":"Quit this game?");
            textFit(ask,false,26,34,161,572,p.ink,true);
            const std::string hint=ko?"저장하지 않은 게임 진행은 사라질 수 있습니다.":"Unsaved game progress may be lost.";
            if(!raResetAsk) textFit(hint,false,17,34,215,572,p.muted,false);
            box("slot",false,38,265,270,54);textCentered("Cancel",true,22,110,292,p.ink);
            box("pick",true,332,265,270,54);textCentered(raResetAsk?"Reset":"Confirm",true,22,410,292,p.onPick);
        } else if(!pause && raRows.empty() && (raBusy || !raError.empty())) {
            // On the compact page, put setup/media errors in the main body,
            // not the narrow help strip below what looks like an empty list.
            box("bubble",false,16,COMPACT_LIST_Y,608,148);
            const auto state=raBusy?(ko?"설정 읽는 중…":"Loading settings…"):
                (dsCore?(ko?"DSCore 설정을 열 수 없어요":"Could not open DSCore settings"):
                        pocket?(ko?"Pocket Native 설정을 열 수 없어요":"Could not open Pocket Native settings"):
                        (ko?"에뮬레이터 설정을 열 수 없어요":"Could not open emulator settings"));
            textFit(state,false,22,34,COMPACT_LIST_Y+31,566,p.ink,true);
            if(!raError.empty()) wrappedImpl(raError,17,34,COMPACT_LIST_Y+79,566,4,p.muted,true);
        } else {
            for(int i=raTop;i<int(raRows.size())&&i<raTop+COMPACT_ROWS;++i) {
                const auto& r=raRows[i];const bool on=i==raSel;const auto c=on?p.onPick:p.ink;
                const float y=COMPACT_LIST_Y+(i-raTop)*COMPACT_ROW_H;
                constexpr float rowHeight=31;
                box("pc98-row",on,16,y,608,rowHeight);
                const RaOption* o=r.option>=0 && r.id!="rpg.visual_keys"?&raOptions[r.option]:nullptr;
                float left=34;
                if(actions && i<7) {
                    // Monochrome action marks follow the selected row and current theme.
                    static constexpr unsigned glyph[7][9]={
                        {64,96,112,120,124,120,112,96,64},
                        {0,60,66,129,137,145,129,255,0},
                        {0,136,204,238,255,238,204,136,0},
                        {126,147,147,255,129,189,165,165,255},
                        {0,24,24,24,126,60,24,129,255},
                        {30,33,64,128,135,129,66,60,0},
                        {248,136,138,137,159,137,138,136,248}
                    };
                    for(int yy=0;yy<9;++yy) for(int xx=0;xx<8;++xx)
                        if(glyph[i][yy]&(128>>xx)) be->fill(X(27+2*xx),X(y+7+2*yy),X(2),X(2),c);
                    left=55;
                }
                textFitCentered(r.label,!cards,18,left,y+rowHeight*.5f,o?286:530,c,on);
                if(o) {
                    auto v=lang::tr(valueName(*o,o->current));
                    if(!pause && !o->locked && !o->own) v=lang::tr("Default")+": "+v;
                    textFitCentered(v,false,16,374,y+rowHeight*.5f,186,on?p.onPick:(o->own?p.accent:p.ink),on,true);
                    if(!o->locked) {
                        if(!isBiosKey(o->key)) arrow(false,340,y+8,c);
                        arrow(true,586,y+8,c);
                    }
                } else if(!cards && on) arrow(true,586,y+8,c);
            }
            box("bubble",false,16,COMPACT_HELP_Y,608,37);
            const auto detail=!raError.empty()?lang::tr(raError):raSaving?(ko?"저장 중…":"Saving…"):
                row?lang::tr(row->help):raBusy?(ko?"설정 읽는 중…":"Loading settings…"):
                (ko?"이 항목에는 설정이 없습니다.":"No settings in this category.");
            wrappedImpl(detail,14,29,COMPACT_HELP_Y+18.5f,raRows.size()>COMPACT_ROWS?496:580,2,p.muted,true);
            if(raRows.size()>COMPACT_ROWS) {
                const auto pages=std::to_string(raTop/COMPACT_ROWS+1)+"/"+std::to_string((raRows.size()+COMPACT_ROWS-1)/COMPACT_ROWS);
                arrow(false,547,COMPACT_HELP_Y+12,p.muted);arrow(true,603,COMPACT_HELP_Y+12,p.muted);
                const auto width=text(pages,false,14,0,0,p.ink,false,0,true);
                textCentered(pages,false,14,580-width/2,COMPACT_HELP_Y+18.5f,p.muted);
            }
        }
        faceImpl("B","Back",16,faceWidth("B","Back"),true);
        const float aw=faceWidth("START","Save and close");faceImpl("START","Save and close",624-aw,aw,true);
        if(!actions && !raResetAsk && !(pause&&kyuhachiConfirm)) {
            const char* mid=cards?"A":"X";const char* midLabel=cards?"Select":"Default";
            const float xw=faceWidth(mid,midLabel);faceImpl(mid,midLabel,320-xw/2,xw,true);
        }
        be->endScreen();return;
    }
    be->beginScreen(1);box("screen",false,0,0,640,480);
    box("bubble",false,18,14,604,42);
    const char* paneTitle=pgRunning?"Performance settings":raFromGame?"Game settings":"Emulator defaults";
    text(paneTitle,true,21,34,lowerY(paneTitle,23),p.ink);
    const auto status=raBusy?lang::tr(raSaving?"Saving settings...":"Reading core options..."):
        (raResetPending||!raEdits.empty()||!raRemoved.empty())?lang::tr("Unsaved changes"):
        std::to_string(raModified)+" "+lang::tr("assigned");
    textFit(status,true,16,400,lowerY(status,26),200,p.muted,false,true);
    const bool sa=!raStandalone.empty();
    const auto visible=visibleSaTabs(raOptions,raStandalone=="3ds",kyuhachiPausePage());
    const int tabs=sa?int(visible.size()):raCount;
    const float width=sa?606.f/tabs:101.f;
    if(direct) {
        box("slot",false,18,64,604,44);
        text(cardLabel,false,21,34,lowerY(cardLabel,75),p.ink);
    }
    for(int i=0;!direct&&i<tabs;++i) {
        const bool on=i==raTab;
        const float x=18+i*width;
        box(on?"pick":"slot",on,x,64,width-3,44);
        const auto label=sa&&visible[i]==8&&ko?std::string("키 설정"):lang::tr(sa?saTabs[visible[i]]:raTabs[i]);
        const float font=sa?17.f:18.f;
        const float w=text(label,true,font,0,0,p.ink,false,0,true);
        text(label,true,font,x+(width-3-w)/2,lowerY(label,76),on?p.onPick:p.muted);
    }
    if(raResetAsk) {
        textFit("Reset these settings?",true,25,38,156,564,p.ink,true);
        wrapped("Game files, saves and other profiles are kept.",18,38,206,564,2,p.muted);
        box("slot",false,38,265,270,54);text("Cancel",true,22,110,280,p.ink);
        box("pick",true,332,265,270,54);text("Reset",true,22,410,280,p.onPick);
    } else if(raRows.empty()) {
        wrapped(raBusy?"Reading core options...":!raError.empty()?raError:"No available settings",20,38,158,564,6,p.muted);
    } else {
        for(int i=raTop;i<int(raRows.size())&&i<raTop+4;++i) {
            const auto& r=raRows[i];const bool on=i==raSel;const auto c=on?p.onPick:p.muted;
            const float y=122+(i-raTop)*62;box(on?"pick":"slot",on,18,y,604,56);
            const RaOption* o=r.option>=0?&raOptions[r.option]:nullptr;
            textFit(r.label,!cards,19,34,lowerY(r.label,y+16),o?290:500,c,on);
            if(o) {
                auto v=valueName(*o,o->current);if(o->locked) v=lang::tr("Locked")+": "+lang::tr(v);
                else if(!o->own) v=lang::tr("Default")+": "+lang::tr(v);
                textFit(v,true,18,354,lowerY(v,y+17),212,c,on,true);
                if(!o->locked){if(!isBiosKey(o->key)) arrow(false,334,y+21,c);arrow(true,588,y+21,c);}
            } else if(!cards) arrow(true,588,y+21,c);
        }
        if(!direct) text(raStandalone=="pocket-native"&&ko?"L/R: 분류":"L/R: Category",true,15,34,lowerY("L/R: Category",383),p.muted);
        const bool flatInput=sa&&visible[raTab]==2&&!raChanges&&!hasFrontendHotkeys(raOptions);
        if(cards&&!direct) textFit(cardLabel,false,16,235,382,294,p.ink,false);
        if(controlsGroup(raGroup)||flatInput)
            textFit(raGroup==frontendHotkeysGroup?frontendHotkeysLabel:gamepadSettingsLabel,true,16,235,382,294,p.ink,false);
        text(std::to_string(raSel/4+1)+" / "+std::to_string((raRows.size()+3)/4),true,16,550,382,p.muted);
    }
    if((raStandalone=="kyuhachi" || raStandalone=="pocket-native") && row && !raBusy && !raResetAsk)
        wrapped(row->help,14,31,403,578,2,p.muted);
    face("B","Back",18,faceWidth("B","Back"));
    const char* middleButton=cards?"A":"X";
    const char* middleLabel=cards?"Select":"Default";
    const float xw=faceWidth(middleButton,middleLabel);face(middleButton,middleLabel,320-xw/2,xw);
    const float aw=faceWidth("START","Save and close");face("START","Save and close",622-aw,aw);
    be->endScreen();
}

bool Settings::forkCompactMenusCheck(const std::function<void(const std::string&)>& log) {
    struct Route { const char* platform; const char* standalone; const char* core; bool compact; };
    const Route routes[]={
        {"psp","psp","easypsp_20",true}, {"dreamcast","dreamcast","",true},
        {"psx","duck","",true}, {"scummvm","scummvm","",true},
        {"saturn","saturn","",true}, {"saturn","yabadabadoo","",true},
        {"nds","dscore","",true}, {"pc98","","kairo98",true},
        {"pc98","","np2kai",true}, {"n3ds","peel","",true}, {"n3ds","3ds","",true},
        {"nds","bananads","",true}, {"nds","nanods","",true},
        {"gba","","mgba",true}, {"psx","","swanstation",true}
    };
    const std::string rom=data+"/roms/test";
    for(const auto& r:routes) {
        open();
        openRaSettings(r.platform,rom,true,r.standalone,r.core);
        if(!pollRaJob() || !raError.empty() || compactRaPage()!=r.compact || raRows.size()!=10) {
            log(std::string("FAIL standalone style ") + r.platform + "/" + r.standalone + "/" + r.core);
            return false;
        }
        for(int n=0;n<8;++n) pressRaSettings(Key::DOWN);
        if(raTop!=8 || raSel!=8) return false;
        pressRaSettings(Key::R);
        if(raTop || raSel) return false;
        if(r.compact && (touchRaSettings(24,COMPACT_TAB_Y+3)!=MOVED || raTab!=0)) return false;
        if(std::string(r.standalone)=="3ds") {
            const auto tabs=visibleSaTabs(raOptions,true,false);
            const auto patch=std::find(tabs.begin(),tabs.end(),6);
            if(patch==tabs.end())return false;
            const int index=int(patch-tabs.begin());
            if(touchRaSettings(16+608.f*(index+.5f)/tabs.size(),COMPACT_TAB_Y+8)!=MOVED ||
               raTab!=index || raRows.empty() || raRows.front().id!="core/patches.0")return false;
            log("PASS Lizahar compact game patches tab touch");
        }
        renderRaSettings();
        log(std::string("PASS standalone style ") + r.platform + "/" + r.standalone + "/" + r.core);
        close();
        open();
        openRaSettings(r.platform,"",false,r.standalone,r.core);
        if(!pollRaJob() || !raError.empty() || !compactRaPage() || raFromGame || raRows.size()!=10)return false;
        renderRaSettings();
        close();log(std::string("PASS global helper style ")+r.platform+"/"+r.standalone+"/"+r.core);
    }
    for(const auto system:{"easyrpg","mkxp"}) {
        const std::string project=std::string(system)+"/Test";
        const std::string entry=std::string(system)=="mkxp"?"Game.ini":"RPG_RT.ldb";
        const auto path=rom+"/"+entry;
        const bool mkxp=std::string(system)=="mkxp";
        openGame("Game fixture",entry,false,project,"","",path,"",system,false,"",true);
        const auto option=std::find(pgRows.begin(),pgRows.end(),PG_RA_SETTINGS);
        if(option==pgRows.end()) return false;
        if(page!=RASETTINGS || raStandalone!="rpg-profile" || !compactRaPage() || raOptions.empty())return false;
        {
            // X must arrive at exactly this lower-pane compact layout, with the existing library-only entries preserved.
            if(!pgLibraryDirect || std::find(pgRows.begin(),pgRows.end(),PG_NAME)==pgRows.end() ||
               std::find(pgRows.begin(),pgRows.end(),PG_SORT)==pgRows.end() || std::find(pgRows.begin(),pgRows.end(),PG_RESET)==pgRows.end()) return false;
            if(mkxp) {
                const auto global=getConfValue(data+"/emulator-defaults.conf","mkxp.pad_profile","");
                openMkxpPad(RASETTINGS);mkxpPadDirty=true;mkxpPadInherit=false;
                mkxpPadMap[0]=0;pressMkxpPad(Key::START);
                if(page!=RASETTINGS || perGame("rpg-per-game.conf",rpg::key(project)+".pad_profile").empty() ||
                   getConfValue(data+"/emulator-defaults.conf","mkxp.pad_profile","")!=global) return false;
            }
            pressRaSettings(Key::RIGHT); // a real pending per-game value
            const auto edited=raEdits;
            pressRaSettings(Key::L); // wrap to management
            const auto library=std::find_if(raRows.begin(),raRows.end(),[](const RaRow& r){return r.id=="rpg.library";});
            if(library==raRows.end() || edited.empty())return false;
            if(lang::current().code=="ko" &&
               (library->label!=u8"라이브러리 설정" ||
                library->help!=u8"게임 이름, 정렬 이름, 가이드, 게임별 설정 전체 초기화."))return false;
            raSel=int(library-raRows.begin());
            if(pressRaSettings(Key::A)!=MOVED || page!=GAME || !pgLibraryDirect) return false;
            for(const auto& e:edited) if(perGame("rpg-per-game.conf",rpg::key(project)+"."+e.first)!=e.second)return false;
            pgRow=int(option-pgRows.begin()); // re-open the same editor from management
            if(pressGame(Key::A)!=MOVED || page!=RASETTINGS || !compactRaPage())return false;
            renderRaSettings();
            pressRaSettings(Key::B);if(isOpen())return false;
            log(mkxp?"PASS MKXP direct library X, per-game visual bindings, edited values and management return":"PASS EasyRPG direct library X, edited values and management return");
        }
        gameSystem(system);gameRom(path);gameProjectKey(project);
        gameOpen("Game fixture",system,1,true);
        GameAction action=G_NONE;
        InputEvent ev{}; ev.type=InputEvent::PRESS;ev.key=Key::MENU;ev.code=BTN_MODE; rpgKeyEvent(ev,action);
        ev.key=Key::X;ev.code=BTN_WEST; rpgKeyEvent(ev,action);
        if(action!=G_NONE || !rpgMenuActive() || !rpgPauseRequested()) return false;
        ev.type=InputEvent::RELEASE; rpgKeyEvent(ev,action);
        ev.key=Key::MENU;ev.code=BTN_MODE;rpgKeyEvent(ev,action);
        if(!runningGameSettingsOpen() || !compactRaPage() || !rpgPauseRequested()) return false;
        if(pressRaSettings(Key::B)!=MOVED || runningGameSettingsOpen() || rpgMenuActive())return false;
        if(rpgPauseRequested()) return false;
        gameClose();
        log(std::string("PASS library X and running F+X settings roundtrip ") + system);
    }
    // The same global/per-game definitions must support CP936 for EasyRPG only.
    const std::string gbk="936", cn="Simplified Chinese (GBK)";
    if(lang::current().code=="ko" && lang::tr(cn)!=u8"중국어 간체 (GBK)")return false;
    open();
    openSection("EasyRPG defaults");
    for(const std::string key:{"encoding","filename_encoding"}) {
        const auto full="easyrpg."+key;
        auto it=std::find_if(items.begin(),items.end(),[&](const Item& row){return row.key==full;});
        if(it==items.end())return false;
        sel=int(it-items.begin());load(items[sel]);
        const auto at=std::find(items[sel].values.begin(),items[sel].values.end(),gbk);
        if(at==items[sel].values.end() || items[sel].names[at-items[sel].values.begin()]!=cn)return false;
        for(size_t step=0;step<items[sel].values.size() && items[sel].values[items[sel].at]!=gbk;++step)
            if(press(Key::RIGHT)!=CHANGED)return false;
        if(getConfValue(data+"/emulator-defaults.conf",full,"")!=gbk)return false;
    }
    openSection("MKXP defaults");
    for(const auto& row:items) if(row.key=="mkxp.filename_encoding" || row.key=="mkxp.encoding")
        if(std::find(row.values.begin(),row.values.end(),gbk)!=row.values.end())return false;
    close();
    const std::string project="easyrpg/GBK QA", path=rom+"/RPG_RT.ldb";
    openGame("GBK QA","RPG_RT.ldb",false,project,"","",path,"","easyrpg",false,"",true);
    if(page!=RASETTINGS || !pgLibraryDirect)return false;
    for(const std::string key:{"encoding","filename_encoding"}) {
        const auto opt=std::find_if(raOptions.begin(),raOptions.end(),[&](const RaOption& o){return o.key==key;});
        if(opt==raOptions.end() || opt->current!=gbk || opt->own)return false;
        const auto row=std::find_if(raRows.begin(),raRows.end(),[&](const RaRow& r){return r.option==int(opt-raOptions.begin());});
        if(row==raRows.end())return false;
        raSel=int(row-raRows.begin());
        // Inherit 936 first, then explicitly select 936 through the actual option handler.
        for(size_t step=0;step<opt->values.size() && (!opt->own || opt->current!=gbk);++step)
            if(pressRaSettings(Key::RIGHT)!=MOVED)return false;
        if(!opt->own || opt->current!=gbk)return false;
    }
    if(pressRaSettings(Key::B)!=CHANGED || isOpen())return false;
    for(const std::string key:{"encoding","filename_encoding"})
        if(perGame("rpg-per-game.conf",rpg::key(project)+"."+key)!=gbk)return false;
    gameSystem("easyrpg");gameRom(path);gameProjectKey(project);gameOpen("GBK QA","EasyRPG",1,true);
    rpgMenuToggle();
    if(!runningGameSettingsOpen() || !rpgPauseRequested())return false;
    for(const std::string key:{"encoding","filename_encoding"}) {
        const auto opt=std::find_if(raOptions.begin(),raOptions.end(),[&](const RaOption& o){return o.key==key;});
        if(opt==raOptions.end() || opt->current!=gbk || !opt->own)return false;
    }
    if(pressRaSettings(Key::B)!=MOVED || runningGameSettingsOpen() || rpgPauseRequested())return false;
    gameClose();
    log("PASS EasyRPG-only GBK/CP936 defaults and per-game X save, F reload and Korean label");
    // Exercise the actual global entry and game X call sites for all platforms.
    const std::vector<std::string> platformIds={"gba","gbc","gb","arduboy","nes","snes",
        "megadrive","dos","c64","pcengine","pcenginecd","pc98","wonderswan","wonderswancolor",
        "msx","ngp","ngpc","zxspectrum","psx","n64","fbneo","pico-8","scummvm","easyrpg",
        "mkxp","ports","psp","dreamcast","saturn","n3ds","gameandwatch","nds"};
    bool overflow=false;
    const auto nativeCheck=[&](bool game) {
        if(game?page!=GAME:page!=LIST || !compactNativeList())return false;
        const auto tabs=nativeTabs(game);if(tabs.empty())return false;
        std::set<int> seen;
        const int start=game?0:groupStart(groupOf(sel)), end=game?int(pgRows.size()):groupEnd(groupOf(sel));
        for(const auto& tab:tabs)for(int row:tab.second)if(row<start || row>=end || !seen.insert(row).second)return false;
        if(seen.size()!=size_t(end-start))return false;
        for(int tab=0;tab<int(tabs.size());++tab) {
            const auto& rows=tabs[tab].second;
            const float tx=(16+608.f*(tab+.5f)/tabs.size())*s, ty=(COMPACT_TAB_Y+10)*s;
            touch(tx,ty,true);
            if(touch(tx,ty,false)!=MOVED || (game?pgRow:sel)!=rows.front())return false;
            for(size_t i=1;i<rows.size();++i)
                if(press(Key::DOWN)!=MOVED || (game?pgRow:sel)!=rows[i])return false;
            if(press(Key::DOWN)!=MOVED || (game?pgRow:sel)!=rows.front())return false;
            if(rows.size()>COMPACT_ROWS) {
                const float x=603*s, y=(COMPACT_HELP_Y+15)*s;
                touch(x,y,true);
                if(touch(x,y,false)!=MOVED || (game?pgRow:sel)!=rows[COMPACT_ROWS])return false;
                overflow=true;
            }
        }
        render();
        return true;
    };
    for(const auto& id:platformIds) {
        open();
        if(!itemByKey("emu_defaults."+id)) {
            if(id=="saturn") {close();log("SKIP not installed Sega Saturn global page");}
            else return false;
        } else {
            if(!openPlatformDefaults(id) || !nativeCheck(false)) {log("FAIL global native tabs "+id);return false;}
            if(press(Key::B)!=CLOSED || isOpen())return false;
            log("PASS global compact route "+id);
        }
        if(rpg::isSystem(id))continue; // verified above via their direct X/F route.
        const std::string key=id+"/overview.fixture", path=data+"/roms/"+key;
        openGame("Overview fixture","overview.fixture",id=="nds",key,"","",path,"",id,false,"",true);
        if(!nativeCheck(true)) {log("FAIL game native tabs "+id);return false;}
        if(std::find(pgRows.begin(),pgRows.end(),PG_NAME)==pgRows.end() ||
           std::find(pgRows.begin(),pgRows.end(),PG_SORT)==pgRows.end() ||
           std::find(pgRows.begin(),pgRows.end(),PG_RESET)==pgRows.end())return false;
        close();log("PASS per-game X compact route "+id);
    }
    // Dedicated native pages and input pages keep their original entries.
    for(const auto section:{"SuperDrastic","BananaDS","GBA DS settings","SwanStation performance",
                            "MKXP buttons","Nintendo DS emulators","Other systems buttons"}) {
        open();
        const bool exists=std::any_of(items.begin(),items.end(),[&](const Item& x){return x.section==section;});
        if(exists) {
            openSection(section);
            if(!nativeCheck(false)) {log(std::string("FAIL native nested ")+section);return false;}
            log(std::string("PASS nested compact route ")+section);
        }
        close();
    }
    if(!overflow)return false;
    // Touch an actual global choice and a game-only choice. All other config
    // lines (including the opposite scope) must remain byte-equivalent.
    const auto lines=[&](const std::string& file,const std::string& except="") {
        std::ifstream f(data+"/"+file);std::vector<std::string> result;
        std::string line;while(std::getline(f,line))if(except.empty() || line.rfind(except+" =",0)!=0)result.push_back(line);
        std::sort(result.begin(),result.end());return result;
    };
    const auto tapRight=[&](bool game) {
        const auto tabs=nativeTabs(game);const int selected=game?pgRow:sel;
        const auto& rows=tabs[nativeTabOf(tabs,selected)].second;
        const auto it=std::find(rows.begin(),rows.end(),selected);
        if(it==rows.end())return false;
        const float x=586*s, y=(COMPACT_LIST_Y+COMPACT_ROW_H*((it-rows.begin())%COMPACT_ROWS)+15)*s;
        touch(x,y,true);
        return touch(x,y,false)==(game?MOVED:CHANGED);
    };
    if(!openPlatformDefaults("mkxp") || !selectHeadlessSetting("mkxp.scale"))return false;
    const std::string globalKey="mkxp.scale";
    const auto globalOther=lines("emulator-defaults.conf",globalKey);
    const auto gameBefore=lines("rpg-per-game.conf");
    const auto target=items[sel].values[(items[sel].at+1)%items[sel].values.size()];
    if(!tapRight(false) || getConfValue(data+"/emulator-defaults.conf",globalKey,"")!=target ||
       lines("emulator-defaults.conf",globalKey)!=globalOther || lines("rpg-per-game.conf")!=gameBefore)return false;
    close();
    const std::string portKey="ports/scope.fixture", portPath=data+"/roms/"+portKey;
    const std::string savedKey=rpg::key(portKey)+".gpu_driver";
    const auto globalBefore=lines("emulator-defaults.conf"), gameOther=lines("rpg-per-game.conf",savedKey);
    openGame("Scope fixture","scope.fixture",false,portKey,"","",portPath,"","ports",false,"",true);
    const auto row=std::find(pgRows.begin(),pgRows.end(),PG_RPG_RENDER);
    if(row==pgRows.end())return false;
    pgRow=int(row-pgRows.begin());
    if(!tapRight(true) || perGame("rpg-per-game.conf",savedKey)!="panfrost" ||
       lines("rpg-per-game.conf",savedKey)!=gameOther || lines("emulator-defaults.conf")!=globalBefore)return false;
    close();log("PASS native compact touch changes only the intended global or per-game config key");
    // Actual nested RA global entry and game helper must also render compact.
    if(!openPlatformDefaults("snes") || !selectHeadlessSetting("ra_settings.snes") ||
       press(Key::A)!=MOVED || page!=RASETTINGS || raFromGame || !pollRaJob() || !compactRaPage())return false;
    render();
    close();log("PASS actual global RetroArch helper compact entry");
    const std::string ek="snes/helper.fixture", ep=data+"/roms/"+ek;
    openGame("Helper fixture","helper.fixture",false,ek,"","",ep,"","snes",false,"",true);
    auto entry=std::find(pgRows.begin(),pgRows.end(),PG_RA_SETTINGS);
    if(entry==pgRows.end())return false;
    pgRow=int(entry-pgRows.begin());
    if(pressGame(Key::A)!=MOVED || page!=RASETTINGS || !raFromGame || !pollRaJob() || !compactRaPage())return false;
    render();close();log("PASS actual per-game RetroArch helper compact entry");
    // Direct system-card picker: no tab action may escape the dedicated selector.
    const std::string ck="pcenginecd/card.fixture", cp=data+"/roms/"+ck;
    openGame("Card fixture","card.fixture",false,ck,"","",cp,"","pcenginecd",false,"",true);
    entry=std::find(pgRows.begin(),pgRows.end(),PG_PCE_CARD);
    if(entry==pgRows.end())return false;
    pgRow=int(entry-pgRows.begin());
    if(pressGame(Key::A)!=MOVED || !pollRaJob() || raGroup!=pceCardDirect || !compactRaPage())return false;
    const int cardTab=raTab;
    if(touchRaSettings(600,COMPACT_TAB_Y+5)!=NONE || raTab!=cardTab || raGroup!=pceCardDirect)return false;
    if(pressRaSettings(Key::L)!=NONE || raGroup!=pceCardDirect)return false;
    if(raRows.size()!=2 || raRows[1].id!="syscard3.pce")return false;
    if(touchRaSettings(120,COMPACT_LIST_Y+COMPACT_ROW_H+15)!=MOVED || raSel!=1)return false;
    if(touchRaSettings(320,COMPACT_FOOTER_Y+10)!=MOVED || !raSaving ||
       raEdits[pceCardKey]!="syscard3.pce")return false;
    if(!pollRaJob() || page!=GAME || raFromGame==false)return false;
    render();close();log("PASS direct PCE-CD card picker compact tab isolation and select/save");
    return true;
}

bool Settings::bananaDsSoundCheck(const std::function<void(const std::string&)>& log) {
    auto check=[&](bool ok,const std::string& what) {log(std::string(ok?"PASS ":"FAIL ")+what);return ok;};
    const std::string game=data+"/roms/nds/테스트 'DS'.nds";
    setPerGame("nds-per-game.conf","테스트 'DS'.nds","bananads");
    openGame("BananaDS sound test","테스트 'DS'.nds",true,"nds/test","","",game,"","nds");
    const auto row=std::find(pgRows.begin(),pgRows.end(),PG_BANANADS_SOUND);
    if (!check(row!=pgRows.end() && std::count(pgRows.begin(),pgRows.end(),PG_BANANADS_SOUND)==1 &&
        std::find(pgRows.begin(),pgRows.end(),PG_RA_SETTINGS)==pgRows.end(), "BananaDS X menu has one direct sound row and no duplicate editor")) return false;
    pgRow=int(row-pgRows.begin());
    if (!check(dsChoice(*row)->names[0].find(lang::tr("On"))!=std::string::npos &&
        lang::tr("Fast-forward sound")=="배속 중 사운드","Korean sound label and inherited On are shown")) return false;
    pressGame(Key::LEFT);
    std::string current,base;
    if (!check(pgSaveError.empty() && page==GAME && bananaDsGameSound(current,base) && current=="off" && base=="on",
        "X menu turns sound off and saves directly without a second page")) return false;
    renderGame();
    pressGame(Key::RIGHT);
    if (!check(pgSaveError.empty() && bananaDsGameSound(current,base) && current=="inherit" && base=="on",
        "X menu restores the sound default")) return false;
    setPerGame("nds-per-game.conf","테스트 'DS'.nds","superdrastic");
    openGame("BananaDS sound test","테스트 'DS'.nds",true,"nds/test","","",game,"","nds");
    return check(std::find(pgRows.begin(),pgRows.end(),PG_BANANADS_SOUND)==pgRows.end() &&
        std::find(pgRows.begin(),pgRows.end(),PG_3D)!=pgRows.end(),"SuperDrastic retains its own options only");
}

bool Settings::retroarchSettingsCheck(const std::function<void(const std::string&)>& log) {
    auto check=[&](bool ok,const std::string& what) {log(std::string(ok?"PASS ":"FAIL ")+what);return ok;};
    auto settle=[&]() {
        for(int i=0;raBusy&&i<1000;++i) {pollRaJob();if(raBusy)std::this_thread::sleep_for(std::chrono::milliseconds(10));}
        return !raBusy&&raError.empty();
    };
    const char* file=getenv("BANANA_RA_UI_GAME");
    const std::string game=file&&*file?file:"/data/roms/snes/same.sfc";
    openGame("Native core settings test","same.sfc",false,"snes/same.sfc","","",game,"","snes");
    const auto originalRows=pgRows;
    const auto entry=std::find(pgRows.begin(),pgRows.end(),PG_RA_SETTINGS);
    if(!check(entry!=pgRows.end(),"X menu keeps rows and adds native settings")) return false;
    pgRow=int(entry-pgRows.begin());pressGame(Key::A);
    if(!check(page==RASETTINGS&&settle()&&!raOptions.empty(),"X entry reads installed core options")) return false;
    raSel=0;
    for(size_t i=0;i<raRows.size();++i) if(raRows[i].id=="ra.video_scale_integer") raSel=int(i);
    pressRaSettings(Key::RIGHT);
    if(!check(!raBusy&&!raEdits.empty()&&raModified>0,"option edits stay local without starting a helper")) return false;
    for(int i=0;i<20;++i)pressRaSettings(Key::RIGHT);
    if(!check(!raBusy&&raEdits.size()==1,"repeated edits remain responsive and coalesce")) return false;
    pressRaSettings(Key::X);
    if(!check(settle()&&raModified==0,"X restores inheritance")) return false;
    for(int i=0;i<4;++i) pressRaSettings(Key::R);
    if(!check(raTab==4&&!raRows.empty(),"core category groups available")) return false;
    pressRaSettings(Key::A);
    if(!check(!raGroup.empty()&&!raRows.empty()&&raRows[0].option>=0,"core subgroup opens")) return false;
    renderRaSettings();
    pressRaSettings(Key::B);pressRaSettings(Key::B);if(!settle())return false;
    if(!check(page==GAME&&pgRows==originalRows,"B restores unchanged X menu")) return false;
    openSection("Super Nintendo defaults");
    int at=-1;
    for(size_t i=0;i<items.size();++i) if(items[i].key=="ra_settings.snes") at=int(i);
    if(!check(at>=0,"emulator defaults exposes the same native settings")) return false;
    sel=at;change(1);
    if(!check(page==RASETTINGS&&settle()&&raGame.empty(),"defaults entry has platform scope")) return false;
    for(int i=0;i<5;++i) pressRaSettings(Key::R);
    pressRaSettings(Key::DOWN);pressRaSettings(Key::A);
    if(!check(raResetAsk,"reset requires confirmation")) return false;
    pressRaSettings(Key::B);
    if(!check(!raResetAsk,"reset can be cancelled")) return false;
    pressRaSettings(Key::START);
    if(!check(page==LIST,"Done restores emulator defaults")) return false;
    // The native Quick Settings activation selects the exact same X editor
    // without asking for another A on the overview. Leaving it returns to the
    // pause menu, including after an asynchronous save.
    if(!check(openRunningGameSettings("Native core settings test",game,"snes/same.sfc","snes","snes9x",true)
        && page==RASETTINGS && settle() && raCoreOverride=="snes9x",
        "running native Game settings opens the exact editor with one action"))return false;
    pressRaSettings(Key::B);
    if(!check(!runningGameSettingsOpen(),"running direct editor closes without a second overview"))return false;
    if(!check(openRunningGameSettings("Native core settings test",game,"snes/same.sfc","snes","snes9x",true)
        && page==RASETTINGS && settle(),"running direct editor opens again"))return false;
    const auto scale=std::find_if(raRows.begin(),raRows.end(),[](const auto& row){return row.id=="ra.video_scale_integer";});
    if(!check(scale!=raRows.end(),"running direct editor exposes original X options"))return false;
    raSel=int(scale-raRows.begin());pressRaSettings(Key::RIGHT);
    if(!check(!raEdits.empty(),"running direct editor queues profile edit"))return false;
    pressRaSettings(Key::START);
    if(!check(settle()&&!runningGameSettingsOpen(),"running direct editor closes only after saving"))return false;
    openRaSettings("snes",game,true);settle();
    if(!check(raModified==1,"X editor reads the running editor's saved profile"))return false;
    raSel=int(std::find_if(raRows.begin(),raRows.end(),[](const auto& row){return row.id=="ra.video_scale_integer";})-raRows.begin());
    if(!check(raSel<int(raRows.size()),"saved running edit can be reset"))return false;
    pressRaSettings(Key::X);pressRaSettings(Key::START);if(!settle())return false;
    openRaSettings("snes",game,true);settle();
    if(!check(raModified==0,"final batch unset persisted inheritance"))return false;
    for(int i=0;i<4;++i)pressRaSettings(Key::R);
    if(!raRows.empty())pressRaSettings(Key::A);
    return check(raError.empty(),"final native core page ready for screenshot");
}
}
