# Usage: ruby mkxp-evolution-callback-test.rb [unmodified Scripts.rxdata]
require 'zlib'
ENV['BANANA_MKXP_SCRIPT_PATCHES']='off'
require_relative '../rpg/mkxp/banana-script-compat'
name='PField_Battles'
fixture = <<~SCRIPT
  def pbEvolutionCheck(currentlevels)
    pokemon = $Trainer.party[0]
    newspecies = Kernel.pbCheckEvolution(pokemon)
    if newspecies>0
      evo = PokemonEvolutionScene.new
      evo.pbStartScreen(pokemon,newspecies)
      evo.pbEvolution
      evo.pbEndScreen
    end
  end
SCRIPT
if ARGV[0]
  sections=Marshal.load(File.binread(ARGV[0]))
  all=Zlib::Inflate.inflate(sections.find{|s| s[1]==name}[2])
  fixture=all[/^def pbEvolutionCheck\(currentlevels\).*?^end\r?$/m] || abort('Original callback not found')
end
module Kernel
  private
  def pbCheckEvolution(pokemon,item=0)
    $trace << [:called,pokemon.level,item]
    pokemon.level==6 ? 25 : -1
  end
end
$trace=[]
$Trainer=Struct.new(:party).new([Struct.new(:hp,:level).new(10,6)])
USENEWBATTLEMECHANICS=true
class PokemonEvolutionScene
  def pbStartScreen(pokemon,species,*)
    $trace << [:started,pokemon.level,species]
  end
  def pbEvolution(*); $trace << :evolved; end
  def pbEndScreen(*); $trace << :ended; end
end
edit=BananaScriptCompat.legacy_evolution_call_source(name,fixture)
raise 'Unrelated script changed' unless BananaScriptCompat.legacy_evolution_call_source('Custom',fixture)==fixture
raise 'Changed more than receiver' unless edit==fixture.sub('Kernel.pbCheckEvolution','pbCheckEvolution')
eval(fixture)
begin
  pbEvolutionCheck([5])
  raise 'Fixture should crash before patch'
rescue NoMethodError => e
  raise unless e.name==:pbCheckEvolution
end
eval(edit)
pbEvolutionCheck([5])
raise $trace.inspect unless $trace==[[:called,6,0],[:started,6,25],:evolved,:ended]
$trace.clear
$Trainer.party[0].level=7
pbEvolutionCheck([6])
raise $trace.inspect unless $trace==[[:called,7,0]]
raise 'Kernel visibility changed' if Kernel.respond_to?(:pbCheckEvolution)
puts 'PASS original evolution callback, exact call-site fix, both evolution outcomes'
