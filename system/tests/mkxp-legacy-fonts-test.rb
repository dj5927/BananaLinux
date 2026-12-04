ENV['BANANA_MKXP_SCRIPT_PATCHES']='off'
require_relative '../rpg/mkxp/banana-script-compat'
module Font
  def self.exist?(name); $available.include?(name); end
end
src=<<'SOURCE'
module FontInstaller
  Names = ['RPG Local A', 'RPG Local B']
  AFR = 'AddFontResource'
  WPS = 'WriteProfileString'
  def self.install
    (0...Names.length).each { |i| Font.exist?(Names[i]) }
    :legacy_installer_ran
  end
end
SOURCE
$RGSS_SCRIPTS=[[0,'Unrelated project custom script',nil,src]]
BananaScriptCompat.patch_scripts
eval($RGSS_SCRIPTS[0][3])
$MKXP=true
$available=['RPG Local A','RPG Local B']
raise unless FontInstaller.install.nil?
$available.pop
raise unless FontInstaller.install == :legacy_installer_ran
$MKXP=false
$available << 'RPG Local B'
raise unless FontInstaller.install == :legacy_installer_ran
other=src.sub('WriteProfileString','OtherFunction')
raise unless BananaScriptCompat.legacy_font_installer_source(other)==other
puts 'PASS shared local font detection, no skip when a family is missing'
