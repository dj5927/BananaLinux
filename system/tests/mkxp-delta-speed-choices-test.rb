ENV['BANANA_MKXP_SCRIPT_PATCHES'] = 'off'
require File.expand_path('../rpg/mkxp/banana-script-compat', File.dirname(__FILE__))

module TestCommands
  def pbCreateMessageWindow(*args); :window; end
  def pbMessageDisplay(window, message, flag, callback, &block); callback.call(window); end
  def pbShowCommands(*args, &b); [self,args,b.call]; end
  private :pbShowCommands
end
ctx = Object.new
ctx.extend(TestCommands)
source = <<'SCRIPT'
def pbMessage(message, commands = nil, cmdIfCancel = 0, skin = nil, defaultCmd = 0, &block)
  msgwindow = pbCreateMessageWindow(nil, skin)
  pbMessageDisplay(msgwindow, message, true,
    proc { |msgwndw|
      next Kernel.pbShowCommands(msgwndw, commands, cmdIfCancel, defaultCmd, &block)
    }, &block)
end
SCRIPT
name = '[Delta Speed Up] _Main_Script.rb'
raise 'renamed plugin not handled' unless BananaScriptCompat.plugin_source(source,'Another.rb') != source
raise 'unrelated signature changed' unless BananaScriptCompat.plugin_source(source.sub('msgwndw, commands','msgwndw, choices'),name).include?('Kernel.pbShowCommands')
ctx.instance_eval(source)
begin
  ctx.pbMessage('test',['yes','no'],-1,nil,1) { 'block' }
  raise 'original plugin should fail'
rescue NoMethodError => e
  raise unless e.name == :pbShowCommands
end
patched=BananaScriptCompat.plugin_source(source,name)
raise 'rewrite missing' if patched==source
ctx.instance_eval(patched)
result=ctx.pbMessage('test',['yes','no'],-1,nil,1) { 'block' }
raise 'receiver, arguments, or block lost' unless result == [ctx,[:window,['yes','no'],-1,1],'block']
raise 'visibility changed' unless ctx.private_methods.include?(:pbShowCommands)
puts 'DELTA_CHOICE_RECEIVER_PASS'
