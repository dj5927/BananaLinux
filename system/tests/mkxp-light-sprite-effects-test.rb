require 'zlib'
require_relative '../rpg/mkxp/banana-script-compat'
a=Marshal.load(File.binread(ARGV.fetch(0))).map{|i,n,z|[i,n,z,Zlib::Inflate.inflate(z).force_encoding('UTF-8')]}
lookup=lambda{|sections,n| sections.find{|x|x[1]==n}[3]}
shadow=lookup.call(a,'OverworldShadows')
tracks=lookup.call(a,'Marin Footsteps')
core_update=lookup.call(a,'Marin Utilities')
audio=lookup.call(a,'StepSounds')
terrain=lookup.call(a,'PField_Weather')
ENV['BANANA_MKXP_PERFORMANCE']='off'
[shadow, tracks, core_update, audio, terrain].each do |s|
 raise 'disabled alters script' unless BananaScriptCompat.light_map_sprite_effect_source(s)==s
end
ENV['BANANA_MKXP_PERFORMANCE']='on'
$RGSS_SCRIPTS=a
BananaScriptCompat.patch_scripts
shaded=lookup.call(a,'OverworldShadows')
tracked=lookup.call(a,'Marin Footsteps')
raise 'shadow hook missing' unless shaded.include?('return false # BananaOS: cosmetic character shadows only')
raise 'shadow initialization changed' unless shaded.lines.reject{|l|l.include?('# BananaOS:')}.join==shadow
raise 'feet hook missing' unless tracked.match(/footsteps_update\r?\n    return # BananaOS:/)
raise 'base movement changed' unless tracked.lines.reject{|l|l.include?('# BananaOS:')}.join==tracks
raise 'audio or shared utilities changed' unless lookup.call(a,'StepSounds')==audio && lookup.call(a,'Marin Utilities')==core_update
raise 'unknown shape changed' unless BananaScriptCompat.light_map_sprite_effect_source('def update; end')=='def update; end'
[shaded,tracked].each{|s| RubyVM::InstructionSequence.compile(s)}
puts 'PASS authored cosmetic shadows and footprints bypassed without movement, sound, utility, saves, or unmatched-script changes'
