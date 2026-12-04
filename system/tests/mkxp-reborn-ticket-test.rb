require_relative '../rpg/mkxp/banana-script-compat'
module Graphics
  def self.width; 512; end
  def self.height; 384; end
end
class Viewport
  attr_accessor :z
  def initialize(*args)
    raise unless args == [0,0,512,384]
    $viewports << self
  end
  def dispose; @disposed = true; end
  def disposed?; @disposed; end
end
class BitmapSprite
  attr_reader :bitmap
  def initialize(w,h,viewport)
    @bitmap = Struct.new(:font).new(Struct.new(:name,:size).new)
    raise unless viewport == $viewports.last
  end
  def disposed?; false; end
end
Color = Struct.new(:r,:g,:b)
def _INTL(text, *values); values.empty? ? text : values.first; end
def pbDrawTextPositions(overlay, positions)
  raise unless overlay.font.name=='PokemonEmerald' && overlay.font.size==36
  $drawn << positions.first.first
end
$viewports=[]; $drawn=[]
$Trainer=Struct.new(:name).new('SET')
$game_variables={:Player_Gender=>0}
root=ARGV.first or abort 'Pass the local Reborn Windows game folder'
core=BananaScriptCompat
interpreter=File.read(File.join(root,'Scripts/Interpreter.rb'))
extras=File.binread(File.join(root,'Scripts/Reborn/RebornScripts.rb')).force_encoding('UTF-8')
loader=File.read(File.join(root,'Scripts/ScriptLoader.rb'))
raise 'loader hook missing' unless core.reborn_script_loader_source(loader).include?('reborn_loaded_script_source')
patched=core.reborn_loaded_script_source(interpreter,'Scripts/Interpreter.rb')
raise 'expected Interpreter shape missing' if patched==interpreter
patched_extras=core.reborn_loaded_script_source(extras,'Scripts/Reborn/RebornScripts.rb')
raise 'expected ticket renderer shape missing' if patched_extras==extras
ticket_pattern=/^def pbTicket(?:Viewport|Text\(textno\)|Clear)\r?\n.*?^end\b/m
raise unless patched_extras.scan(ticket_pattern).length==3
patched_extras.scan(ticket_pattern).each { |body| eval(body,TOPLEVEL_BINDING) }
Harness=Class.new
method_pattern=/^  def pbExecuteScript\(script\)\r?\n.*?^  end\b/m
Harness.class_eval(interpreter[method_pattern])
h=Harness.new
begin
  h.pbExecuteScript('Kernel.pbTicketViewport')
  raise 'the original event should have raised'
rescue NoMethodError => e
  raise unless e.name==:pbTicketViewport
end
Harness.class_eval(patched[method_pattern])
matches=/Kernel\.pbTicket(?:Viewport|Clear|Text\([0-6]\))/
m51=File.binread(File.join(root,'Data/Map051.rxdata')).scan(matches)
m753=File.binread(File.join(root,'Data/Map753.rxdata')).scan(matches)
raise unless m51.include?('Kernel.pbTicketText(6)') && m753.include?('Kernel.pbTicketClear')
# Exercise the actual Map 753 open/close calls, with no sprite created yet.
h.pbExecuteScript(m753.find { |v| v.end_with?('Viewport') })
h.pbExecuteScript(m753.find { |v| v.end_with?('Clear') })
raise unless $viewports.last.disposed?
h.pbExecuteScript(m51.find { |v| v.end_with?('Viewport') })
m51.select { |v| v.include?('TicketText') }.sort.each { |v| h.pbExecuteScript(v) }
h.pbExecuteScript(m51.find { |v| v.end_with?('Clear') })
raise unless $drawn.length==7 && $drawn.first=='SET' && $viewports.last.disposed?
raise if Kernel.respond_to?(:pbTicketViewport)
unchanged=['x.Kernel.pbTicketViewport', 'puts "Kernel.pbTicketViewport"', 'Kernel.pbTicketText(8)', 'other_call']
unchanged.each { |s| raise unless core.reborn_ticket_event_source(s)==s }
raise unless core.reborn_loaded_script_source(interpreter,'Scripts/Other/Interpreter.rb')==patched
unknown=interpreter.sub('def command_355','def command_other')
raise unless core.reborn_loaded_script_source(unknown,'Scripts/Interpreter.rb')==unknown
puts 'PASS: actual Reborn Map051/753 ticket scripts and original rendering methods'
