# Two genuine optional windows-module patterns, but no game scripts or assets.
require 'tmpdir'
compat=File.expand_path('../rpg/mkxp/banana-script-compat.rb', __dir__)
section = <<~SRC
# Stat Down/Up Animation V1 by KleinStudio
if defined?(KLEIN_BFUNCS_WORKING) &&
  defined?(klein_bitmap_version) &&
  klein_bitmap_version>=1
  class TestStat
    alias klein_oldcommonanim pbCommonAnimation
  end
end
SRC
old='class Window_PokemonBag < Window_DrawableCommand; end'.sub('; end',"\nend")
replacement=<<~SRC
class Window_DrawableCommandBag < SpriteWindow_SelectableEx
end
class Window_PokemonBag < Window_DrawableCommandBag
end
class PokemonBag_Scene
end
SRC
ENV['BANANA_MKXP_SCRIPT_PATCHES']='off'
load compat
$RGSS_SCRIPTS=[[0,'Klein Stat Animation',nil,section],
               [1,'PScreen_Bag',nil,old],
               [2,'BW_Bag',nil,replacement]]
class Window_DrawableCommand; end
class SpriteWindow_SelectableEx; end
KLEIN_BFUNCS_WORKING=true
def klein_bitmap_version; raise "optional Windows DLL was called"; end
$MKXP=true
BananaScriptCompat.patch_scripts
eval($RGSS_SCRIPTS[0][3],TOPLEVEL_BINDING)
raise 'optional animation intercepted incorrectly' if defined?(TestStat)
eval($RGSS_SCRIPTS[1][3],TOPLEVEL_BINDING)
eval($RGSS_SCRIPTS[2][3],TOPLEVEL_BINDING)
raise 'wrong bag implementation' unless Window_PokemonBag.superclass == Window_DrawableCommandBag
raise 'mutated original strings' unless section.include?('if defined?(KLEIN_BFUNCS_WORKING)') && !replacement.include?('remove_const')
puts 'PASS Uranium native-compatible original animation and replacement bag'
