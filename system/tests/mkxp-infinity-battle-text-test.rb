# encoding: UTF-8
require 'zlib'
require_relative '../rpg/mkxp/banana-script-compat'
def check(c,m); raise m unless c; end
$RGSS_SCRIPTS=Marshal.load(File.binread(ARGV.fetch(0))).map{|r|[r[0],r[1],r[2],Zlib::Inflate.inflate(r[2]).force_encoding('UTF-8')]}
def section(name); $RGSS_SCRIPTS.find{|r|r[1]==name}[3]; end
stock=section('PokeBattle_Scene')
regular=section('hangul')
negative=stock.sub('def pbSetMessageMode(mode)','def custom(mode)')
check(BananaScriptCompat.infinity_battle_window_source('PokeBattle_Scene',negative)==negative,'unknown variant changed')
BananaScriptCompat.patch_scripts
check(section('PokeBattle_Scene').include?('instance_variable_set(:@banana_infinity_battle_text,true)'),'battle window not marked')
check(section('SpriteWindow_text').include?('text_offset_y = -1 if @banana_infinity_battle_text'),'new contents not normalized')
check(section('PokeBattle_Scene').scan('h10px(msg)').size==4,'translation or font size altered')
check(!section('hangul').include?('banana_infinity_battle_text'),'normal formatter changed')
check(regular.scan('<fs=36>').size==section('hangul').scan('<fs=36>').size,'battle size changed')
check(section('Interpreter').include?('eval(BananaScriptCompat.essentials_trainer_event(script))'),'event hook missing')
check(!section('PField_Field').include?('Kernel.pbPlayTrainerIntroME(trtype)'),'intro music still private')
check(!section('PSystem_Utilities').include?('Kernel.pbMoveTowardPlayer(event)'),'approach still private')

def pbGlobalLock; $trace << :lock; end
def pbPlayTrainerIntroME(n); $trace << [:music,n]; end
def pbFacingEachOther(*); false; end
def pbExclaim(event); $trace << [:exclaim,event]; end
def pbTurnTowardEvent(*); $trace << :turn; end
def pbMoveTowardPlayer(event); $trace << [:approach,event]; end
def get_character(i); [:event,i]; end
module PBTrainers; YOUNGSTER=7; end
$trace=[]
eval(section('PField_Field')[/^  def pbTrainerIntro\(symbol\).*?^  end\r?$/m] || raise('intro missing'))
eval(section('PSystem_Utilities')[/^def pbNoticePlayer\(event\).*?^end\r?$/m] || raise('notice missing'))
eval(section('Interpreter')[/^  def pbExecuteScript\(script\).*?^  end\r?$/m] || raise('interpreter missing'))
event="pbTrainerIntro(:YOUNGSTER)\nKernel.pbNoticePlayer(get_character(0))\n"
pbExecuteScript(event)
check($trace==[:lock,[:music,7],[:exclaim,[:event,0]],:turn,[:approach,[:event,0]]],$trace.inspect)
puts 'PASS exact battle archive offsets and Map 43 trainer music/notice/approach'
