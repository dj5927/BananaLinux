class Sprite; end
class BitmapWrapper; end
# Synthetic fixture. Definitions below are not copied from any game.
module Battle
  class Scene
    class PokemonDataBox < ::Sprite
    end
  end
end

src = <<'PLUGIN'
class Battle::Scene::PokemonDataBox < BitmapWrapper
  def synthetic_first; :first; end
end
class Battle::Scene::PokemonDataBox < Sprite
  def synthetic_second; :second; end
end
PLUGIN
name = "[NPB's Battle UI v21.1] Script.rb"
begin
  eval(src, TOPLEVEL_BINDING, name)
  raise 'fixture did not reproduce mismatch'
rescue TypeError => e
  raise unless e.message.include?('superclass mismatch')
end
mgr = <<'MANAGER'
module PluginManager
  def self.runPlugins(code, fname)
    eval(code, TOPLEVEL_BINDING, fname)
  end
end
MANAGER
$RGSS_SCRIPTS = [[0,'PluginManager',nil,mgr], [1,'Unrelated',nil,mgr]]
preload = ENV['BANANA_TEST_COMPAT_PRELOAD'] || File.expand_path('../rpg/mkxp/banana-script-compat.rb', __dir__)
load preload
raise 'wrong logger scope' unless $RGSS_SCRIPTS[1][3] == mgr
eval($RGSS_SCRIPTS[0][3], TOPLEVEL_BINDING)
PluginManager.runPlugins(src, name)
obj = Battle::Scene::PokemonDataBox.new
raise 'method preservation' unless obj.synthetic_first == :first && obj.synthetic_second == :second
raise 'unexpected superclass' unless obj.class.superclass == Sprite
raise 'mutated source' unless src.include?('< BitmapWrapper')
raise 'wrong plugin name' unless BananaScriptCompat.npb_battle_ui_source(src, '[Different] Script.rb').equal?(src)
raise 'unchecked shape' unless BananaScriptCompat.npb_battle_ui_source(src.sub('< Sprite','< Object'),name).include?('< BitmapWrapper')
puts 'MKXP NPB plugin regression PASS'
