# Exercise the actual packed plugin rewrite and preserve saved language.
require 'stringio'
compat = File.expand_path('../rpg/mkxp/banana-script-compat.rb', __dir__)
plugin_manager = <<~PLUGIN
  module PluginManager
    def self.runPlugins(code, fname)
      eval(code, TOPLEVEL_BINDING, fname)
    end
  end
PLUGIN
$RGSS_SCRIPTS = [[0, 'PluginManager', nil, plugin_manager],
                 [1, 'PScreen_Bag', nil, "class Window_PokemonBag < Window_DrawableCommand\nend\n"],
                 [2, 'Main', nil, <<~MAIN]]
  LANGUAGES = [['English', 'Data/intl.dat'], ['Korean', 'Data/intl_korean.dat']]
  def load_saved_uranium_language
    config = 'GlobalSettings.rxdata'
    pbLoadMessages(LANGUAGES[$locale_setting.language][1]) rescue nil
  end
MAIN
load compat
class Player
  private
  def activeCharm?(name)
    name == :LINKCHARM
  end
end
$player = Player.new
charm = "# on_map_changed\n$player.activeCharm?(:LINKCHARM)\n"
begin
  eval(charm)
  raise 'original did not fail'
rescue NoMethodError => e
  raise unless e.name == :activeCharm?
end
eval($RGSS_SCRIPTS[0][3])
raise unless PluginManager.runPlugins(charm, '[Charms Compilation] Link_Charm.rb') == true
raise if $player.respond_to?(:activeCharm?)
raise unless BananaScriptCompat.plugin_source(charm, '[Other] Link_Charm.rb') == charm
raise unless BananaScriptCompat.plugin_source(charm + charm, '[Charms Compilation] Link_Charm.rb') == charm + charm
eval($RGSS_SCRIPTS[2][3])
$locale_setting = Struct.new(:language).new(1)
def pbLoadMessages(path)
  raise Errno::ENOENT if path.end_with?('korean.dat')
  path
end
raise unless load_saved_uranium_language.nil? && $locale_setting.language == 1
$locale_setting.language = 0
raise unless load_saved_uranium_language == 'Data/intl.dat' && $locale_setting.language == 0
puts 'PASS Link Charm and Uranium language reporting'
