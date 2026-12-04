ENV['BANANA_MKXP_SCRIPT_PATCHES']='off'
require File.expand_path('../rpg/mkxp/banana-script-compat', __dir__)
legacy = <<~'SOURCE'
  class Player
    attr_accessor :charmsActive
    def initializeCharms
      @charmsActive = { GENECHARM: true }
    end
  end

  def activeCharm?(charm)
    if CharmConfig::ACTIVE_CHARM
      $player.initializeCharms if !$player.charmsActive
      return $player.charmsActive[charm]
    else
      return $bag.has?(charm)
    end
  end
SOURCE
module CharmConfig
  ACTIVE_CHARM = true
end
eval(legacy, TOPLEVEL_BINDING)
$player = Player.new
begin
  $player.activeCharm?(:GENECHARM)
  raise 'unpatched private receiver did not fail'
rescue NoMethodError => e
  raise unless e.name == :activeCharm?
end
wrong = legacy.sub('return $bag.has?(charm)', 'return false')
raise 'unrelated API was altered' unless BananaScriptCompat.player_charm_api_source(wrong) == wrong
eval(BananaScriptCompat.plugin_source(legacy.gsub("\n", "\r\n"), 'alias/legacy.rb'), TOPLEVEL_BINDING)
raise 'charm state lost' unless $player.activeCharm?(:GENECHARM)
raise 'disabled charm forced on' if $player.activeCharm?(:HIDDENCHARM)
raise 'query publicly exposed on Object' if Object.new.respond_to?(:activeCharm?)
raise 'query implementation replaced' unless $player.method(:activeCharm?).source_location[0] == '(eval)'
CharmConfig.send(:remove_const, :ACTIVE_CHARM)
CharmConfig::ACTIVE_CHARM = false
$bag = Object.new
def $bag.has?(charm)
  charm == :HERITAGECHARM
end
raise 'bag fallback lost' unless $player.activeCharm?(:HERITAGECHARM)
puts 'PLAYER_CHARM_API_VISIBILITY_PASS'
