ENV['BANANA_MKXP_SCRIPT_PATCHES']='off'
require File.expand_path('../rpg/mkxp/banana-script-compat',File.dirname(__FILE__))
require 'tmpdir'
source="def setup; end\nSCRIPTS = [\n  !$joiplay ? 'Online/DiscordRichPresence' : nil,\n  'Online/Network',\n  'Main',\n]\n"
entry="eval(File.read(\"Scripts/Reborn/Bootstrap.rb\"))\neval(File.read(\"Scripts/ScriptLoader.rb\"))\n"
Dir.mktmpdir do |path|
 Dir.chdir(path) do
  Dir.mkdir('gems')
  File.binwrite('gems/discord.so', "MZ"+"\0"*62)
  $RGSS_SCRIPTS=[[0,'script','',entry]]
  BananaScriptCompat.patch_scripts
  patched=$RGSS_SCRIPTS.first[3]
  raise 'not patched' unless patched.include?('reborn_bootstrap_without_foreign_discord')
  clean=BananaScriptCompat.reborn_bootstrap_without_foreign_discord(source)
  raise 'optional code not suppressed' if clean.include?('DiscordRichPresence')
  raise 'actual online or gameplay code altered' unless clean.include?("'Online/Network'") && clean.include?("'Main'")
  Dir.mkdir('Scripts')
  File.binwrite('Scripts/RenamedInit.rb', source)
  File.binwrite('Scripts/Network.rb', "SCRIPTS = ['Online/Network']\n")
  renamed = "eval(File.read(\"Scripts/RenamedInit.rb\"))\neval(File.read(\"Scripts/Network.rb\"))\n"
  changed = BananaScriptCompat.optional_discord_entry_source(renamed)
  raise 'same optional code in another game not handled' unless changed.lines.first.include?('reborn_bootstrap_without_foreign_discord')
  raise 'unrelated network changed' unless changed.lines.last == renamed.lines.last
  File.binwrite('gems/discord.so', "\x7fELF" + "\0"*62)
  raise 'same-platform module removed' unless BananaScriptCompat.optional_discord_entry_source(renamed)==renamed
  File.delete('gems/discord.so')
  $RGSS_SCRIPTS=[[0,'script','',entry]]
  BananaScriptCompat.patch_scripts
  raise 'without foreign Discord changed' if $RGSS_SCRIPTS.first[3].include?('reborn_bootstrap_without_foreign_discord')
 end
end
puts 'REBORN_OPTIONAL_DISCORD_GUARD_PASS'
