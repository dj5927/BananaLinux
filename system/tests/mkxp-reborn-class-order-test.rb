# Test the original class loading order without game data.
require 'tmpdir'
require 'fileutils'
compat = File.expand_path('../rpg/mkxp/banana-script-compat.rb', __dir__)
Dir.mktmpdir('mkxp-reborn') do |project|
  Dir.chdir(project) do
    FileUtils.mkdir_p('Scripts/Reborn')
    org = "class BTPokemon\n  def first; :first; end\nend\n"
    data = "class DataObject\nend\nclass BTPokemon < DataObject\n  def second; :second; end\nend\nclass BTTrainerData < DataObject\nend\n"
    boot = "'OrgBattle',\n'DataObjects',\n"
    File.write('Scripts/Reborn/Bootstrap.rb', boot)
    File.write('Scripts/OrgBattle.rb', org)
    File.write('Scripts/DataObjects.rb', data)
    $RGSS_SCRIPTS = [[0,'script',nil,"eval(File.read('Scripts/Reborn/Bootstrap.rb'))\neval(File.read('Scripts/ScriptLoader.rb'))"]]
    ENV['BANANA_MKXP_SCRIPT_PATCHES'] = 'off'
    load compat
    raise 'opt-out changed classes' if defined?(DataObject) || defined?(BTPokemon)
    File.write('Scripts/Reborn/Bootstrap.rb', "'DataObjects',\n'OrgBattle',\n")
    BananaScriptCompat.prepare_reborn_battle_data
    raise 'changed correct order' if defined?(DataObject) || defined?(BTPokemon)
    File.write('Scripts/Reborn/Bootstrap.rb', boot)
    BananaScriptCompat.prepare_reborn_battle_data
    raise 'repaired hierarchy missing' unless BTPokemon.superclass.equal?(DataObject)
    eval(org, TOPLEVEL_BINDING)
    eval(data, TOPLEVEL_BINDING)
    raise 'original behavior missing' unless [BTPokemon.new.first, BTPokemon.new.second] == [:first,:second]
    raise 'invalid Marshal class hierarchy' unless Marshal.load(Marshal.dump(BTTrainerData.new)).is_a?(DataObject)
    raise 'edited game code' unless File.read('Scripts/OrgBattle.rb') == org && File.read('Scripts/DataObjects.rb') == data
    BananaScriptCompat.prepare_reborn_battle_data
    raise 'subsequent invocation replaced class' unless BTPokemon.new.second == :second
  end
end
puts 'PASS Reborn class order and unchanged source'
