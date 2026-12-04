compat = File.expand_path('../rpg/mkxp/banana-script-compat.rb', __dir__)
src = <<~SRC
  class TestLoad
    def pbStartLoadScreen
      FontInstaller.install
      :next
    end
  end
  module FontInstaller
    def self.install
      $font_installer_called = true
    end
    # AddFontResource and system('Game') on Windows
  end
SRC
fix = '# Script made specifically for Pokemon Infinity: PokemonInfinityKR'
$RGSS_SCRIPTS = [[0, 'PScreen_Load', nil, src], [1, 'MkxpzScreenFix', nil, fix]]
module Font
  def self.exist?(name)
    $fonts.include?(name)
  end
end
load compat
eval($RGSS_SCRIPTS[0][3])
$MKXP=true
$fonts=['PokemonInfinityKR','PokemonInfinityKRNarrow']
$font_installer_called=false
raise unless TestLoad.new.pbStartLoadScreen == :next && !$font_installer_called
FontInstaller.install # MultiAutoSave calls the same installer directly.
raise if $font_installer_called
$fonts=['PokemonInfinityKR']
raise unless TestLoad.new.pbStartLoadScreen == :next && $font_installer_called
$MKXP=false
$fonts=['PokemonInfinityKR','PokemonInfinityKRNarrow']
$font_installer_called=false
raise unless TestLoad.new.pbStartLoadScreen == :next && $font_installer_called
$RGSS_SCRIPTS=[[0, 'PScreen_Load',nil,src]]
BananaScriptCompat.patch_scripts
raise unless $RGSS_SCRIPTS[0][3] == src
puts 'PASS scoped native-font path, missing font and unrelated game unchanged'
