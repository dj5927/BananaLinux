ENV['BANANA_MKXP_SCRIPT_PATCHES']='off'
require File.expand_path('../rpg/mkxp/banana-script-compat',File.dirname(__FILE__))
name = "[Charms Compilation] 07 - DrDoom76's Charms/Link_Charm.rb"
code = <<'SOURCE'
EventHandlers.add(:on_enter_map, :clear_link_charm,
  proc { |_old_map_id|
    if $player.activeCharm?(:LINKCHARM)
      $player.entered = true
    end
  }
)
EventHandlers.add(:on_wild_pokemon_created, :link_charm_perfect_iv,
  proc { |pkmn|
    if $player.activeCharm?(:LINKCHARM) && pkmn
      $player.wild = true
    end
  }
)
SOURCE
module EventHandlers
 def self.add(event,name,block); block.call(:test); end
end
class TowerTestPlayer
 attr_accessor :entered,:wild
 private
 def activeCharm?(key); key==:LINKCHARM; end
end
$player = TowerTestPlayer.new
begin
 eval(code)
 raise 'original should fail on Ruby private receiver'
rescue NoMethodError => e
 raise unless e.name==:activeCharm?
end
flat = '[Charms Compilation] Link_Charm.rb'
raise 'unrelated charm callback changed' unless BananaScriptCompat.plugin_source(code.sub(':clear_link_charm',':other_event').sub(':link_charm_perfect_iv',':other_wild_event'),'Other.rb').include?('$player.activeCharm?')
[name, flat, "OtherPack/MapEvents.rb"].each do |filename|
  $player = TowerTestPlayer.new
  fixed=BananaScriptCompat.plugin_source(code, filename)
  eval(fixed)
  raise 'missing expected callback' unless $player.entered && $player.wild
  raise 'private method became public' if $player.respond_to?(:activeCharm?)
  raise 'duplicate callback modified' unless BananaScriptCompat.plugin_source(code + code, filename) == code + code
end
map_only = code.split('EventHandlers.add(:on_wild_pokemon_created', 2).first
$player = TowerTestPlayer.new
eval(BananaScriptCompat.plugin_source(map_only, flat))
raise 'flattened map-only variant not handled' unless $player.entered
puts 'TOWER_REAL_LAYOUT_EVENT_COMPAT_PASS'
