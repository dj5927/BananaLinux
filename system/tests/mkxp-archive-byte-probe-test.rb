require 'zlib'
require_relative '../rpg/mkxp/banana-script-compat'
def check(value,message); raise message unless value; end
bad="# original legacy bytes: \xFF\n".force_encoding('UTF-8')
evo="def pbCheckEvolution(pokemon,item=0)\n  -1\nend\n"
caller="def pbEvolutionCheck(currentlevels)\n  newspecies = Kernel.pbCheckEvolution(pokemon)\n  if newspecies>0\n    PokemonEvolutionScene.new\n  end\nend\n"
$RGSS_SCRIPTS=[[0,'Legacy',nil,bad],[1,'Pokemon_Evolution',nil,evo],[2,'PField_Battles',nil,caller]]
# Stock Ruby exposes this optional alias; the firmware's embedded VM does not.
Encoding.send(:remove_const, :BINARY) if Encoding.const_defined?(:BINARY, false)
BananaScriptCompat.patch_scripts
check($RGSS_SCRIPTS[0][3].equal?(bad)&&!bad.valid_encoding?,'Legacy raw bytes changed')
check($RGSS_SCRIPTS[2][3].include?('newspecies = pbCheckEvolution(pokemon)'),'Unreadable section blocked another patch')
ARGV.each do |path|
  $RGSS_SCRIPTS=Marshal.load(File.binread(path)).map{|r| [r[0],r[1],r[2],Zlib::Inflate.inflate(r[2]).force_encoding('UTF-8')]}
  before=$RGSS_SCRIPTS.select{|r| !r[3].valid_encoding?}.map{|r| [r[0],r[3].bytes]}
  BananaScriptCompat.patch_scripts
  pm=$RGSS_SCRIPTS.find{|r|r[1]=='PluginManager'}
  check(pm && pm[3].include?('BananaScriptCompat.plugin_source(code, fname)'),'Battle UI hook missing')
  check(before.all?{|id,bytes| $RGSS_SCRIPTS.find{|r| r[0]==id}[3].bytes==bytes},'Unsupported source bytes changed')
end
puts 'PASS invalid UTF-8 archive signature probe does not block battle UI or evolution hooks'
