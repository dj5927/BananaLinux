# encoding: UTF-8
require 'zlib'
require_relative '../rpg/mkxp/banana-script-compat'
a=Marshal.load(File.binread(ARGV.fetch(0))).map{|i,n,z|[i,n,z,Zlib::Inflate.inflate(z).force_encoding('UTF-8')]}
source=a.find{|x|x[1]=='PField_Weather'}[3]
loose=File.read(ARGV.fetch(1))
[ source,loose ].each do |orig|
  %w[off inherit unknown].each do |v|
    ENV['BANANA_MKXP_PERFORMANCE']=v
    raise 'disabled not a no-op' unless BananaScriptCompat.light_weather_source(orig)==orig
  end
  ENV['BANANA_MKXP_PERFORMANCE']='on'
  patch=BananaScriptCompat.light_weather_source(orig)
  raise 'known effect not recognized' if patch==orig
  raise 'not idempotent' unless BananaScriptCompat.light_weather_source(patch)==patch
  raise 'weather logic or tone changed' unless patch.lines.grep(/tone\.set|\.flash\(|@max[ \t]*=/)==orig.lines.grep(/tone\.set|\.flash\(|@max[ \t]*=/)
  raise 'not limiting only draws and updates' unless patch.scan('banana_weather_visual_limit').length==5
  obj=Object.new
  obj.singleton_class.class_eval(patch[/^    def banana_weather_visual_limit.*?^    end\r?$/m])
  [0,1,4,19,40].each do |power|
    obj.instance_variable_set(:@max,power)
    raise 'bad density' unless obj.banana_weather_visual_limit==(power/2.0).ceil
  end
end
ENV['BANANA_MKXP_PERFORMANCE']='on'
$RGSS_SCRIPTS=a
BananaScriptCompat.patch_scripts
raise 'packed hook missing' unless a.find{|x|x[1]=='PField_Weather'}[3].include?('banana_weather_visual_limit')
raise 'loose hook missing' unless BananaScriptCompat.reborn_loaded_script_source(loose,'Scripts/FieldWeather.rb').include?('banana_weather_visual_limit')
raise 'incompatible lookalike changed' unless BananaScriptCompat.light_weather_source(source.sub('class Weather','class MapEvent'))==source.sub('class Weather','class MapEvent')
puts 'PASS packed and loose weather; density only, no changes when disabled or unrecognized'
