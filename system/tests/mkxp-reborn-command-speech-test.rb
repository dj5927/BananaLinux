require_relative '../rpg/mkxp/banana-script-compat'

# Synthetic rendering/UI shell, exercising the game’s callback signatures.
class Window_DrawableCommand
  attr_accessor :index
  def item_changed
    @parent_callback_ran = true
  end

  def parent_callback_ran?
    @parent_callback_ran
  end
end

def tts(value)
  $banana_spoken << value
end
$banana_spoken = []

window = <<'SOURCE'
class Window_CommandPokemon < Window_DrawableCommand
  attr_accessor :tts
  def initialize(commands, tts: true)
    @tts = tts
    self.commands = commands
  end

  def commands=(value)
    @commands = value
    Kernel.tts(@commands[0]) if @commands && @commands[0] && @tts
    @item_max = @commands.size
  end

  def item_changed
    super
    Kernel.tts(@commands[self.index]) if @commands && @tts
  end
end
SOURCE
name = 'Scripts/SW Subclasses.rb'
compat = BananaScriptCompat
raise 'another file was changed' unless compat.reborn_loaded_script_source(window, 'Scripts/Other.rb') == window

eval(window, TOPLEVEL_BINDING, name)
begin
  Window_CommandPokemon.new(['start'])
  raise 'baseline did not reproduce the private callback failure'
rescue NoMethodError => e
  raise unless e.name == :tts && e.receiver.equal?(Kernel)
end

fixed = compat.reborn_loaded_script_source(window, name)
raise 'initial or selection callback missed' unless fixed.scan('Kernel.__send__(:tts,').length == 2
raise 'not idempotent' unless compat.reborn_loaded_script_source(fixed, name) == fixed
eval(fixed, TOPLEVEL_BINDING, name)
view = Window_CommandPokemon.new(['start', 'other'])
view.index = 1
view.item_changed
raise 'existing renderer/speech callbacks were lost' unless view.parent_callback_ran? && $banana_spoken == ['start', 'other']
mute = Window_CommandPokemon.new(['muted'], tts: false)
mute.index = 0
mute.item_changed
Window_CommandPokemon.new([])
raise 'disabled or empty speech was emitted' unless $banana_spoken == ['start', 'other']
raise 'Kernel visibility changed' unless Kernel.private_methods.include?(:tts) && !Kernel.respond_to?(:tts)
puts 'PASS private narration in initial and highlighted Reborn command callbacks'
