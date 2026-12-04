require_relative '../rpg/mkxp/banana-script-compat'

class FmodEx
  def self.init(channels)
    raise 'FMOD was loaded on MKXP' if $MKXP
    $initialized_windows_channels = channels
  end
end
module Kernel
  def self.load_module(file, symbol)
    raise 'RGSS Linker was loaded on MKXP' if $MKXP
    $loaded_windows_fmod = [file, symbol]
  end
end
module Audio
  def self.bgm_play(*args)
    ['native music', *args]
  end
  def self.se_play(*args)
    ['native effects', *args]
  end
end
native_methods = [:bgm_play, :se_play].map { |name| Audio.method(name) }

original = <<'FMOD'
module Audio
  unless @bgm_play
  Kernel.load_module("RGSS FmodEx.dll","Init_FmodEx")
  ::FmodEx.init(64)
  # Switch the default audio backend.
  @library = ::FmodEx
  @bgm_play = method(:bgm_play)
  @se_play = method(:se_play)
  module_function
  def bgm_play(file, volume=100, pitch=100)
    return @bgm_play.call(file, (volume*0.6).to_i, pitch) if(@library != ::FmodEx)
    ['windows music', file]
  end
  def se_play(file, volume=100, pitch=100)
    return @se_play.call(file, (volume*0.4).to_i, pitch)
  end
  end
end
FMOD
patch = BananaScriptCompat.uranium_native_audio_source(original)
raise 'missed original Windows backend' if patch == original
$MKXP = true
eval(patch)
raise 'native bgm or volume lost' unless Audio.bgm_play('intro.wav', 80, 110) == ['native music', 'intro.wav', 48, 110]
raise 'native sfx or volume lost' unless Audio.se_play('cursor.wav', 50, 90) == ['native effects', 'cursor.wav', 20, 90]
raise 'Windows DLL used on MKXP' if $loaded_windows_fmod || $initialized_windows_channels

Audio.remove_instance_variable(:@bgm_play)
native_methods.each { |m| Audio.define_singleton_method(m.name, m) }
$MKXP = false
eval(patch)
raise 'Windows backend was changed' unless Audio.bgm_play('intro.wav') == ['windows music', 'intro.wav']
raise 'Windows setup altered' unless $loaded_windows_fmod == ['RGSS FmodEx.dll', 'Init_FmodEx'] && $initialized_windows_channels == 64
puts 'Uranium native audio and existing Windows path passed'
