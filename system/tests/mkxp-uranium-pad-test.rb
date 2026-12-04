# Simulate a native RGSS input binding, then the game overriding its methods
# and constants with a Win32 keyboard wrapper.
module Input
  LEFT = 4
  RIGHT = 6
  def self.press?(key)
    key == 4
  end
  def self.raw_key_states
    Array.new(256, false)
  end
end
require_relative '../rpg/mkxp/banana-win32'
BananaWin32.retain_native_rpg_pad!
module Input
  remove_const(:LEFT)
  LEFT = 101
  def self.press?(key)
    raise 'recursive call into the Windows wrapper'
  end
end
BananaWin32.retain_native_rpg_pad!
raise 'native left state lost' unless BananaWin32.invoke('user32', 'GetAsyncKeyState', [0x25]) == 0x8000
raise 'native right state fabricated' unless BananaWin32.invoke('user32', 'GetAsyncKeyState', [0x27]) == 0
raise 'unmapped key fabricated' unless BananaWin32.invoke('user32', 'GetAsyncKeyState', [0x90]) == 0
puts 'Uranium native pad bridge passed'
