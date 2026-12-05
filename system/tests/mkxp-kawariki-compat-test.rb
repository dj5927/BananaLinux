# encoding: UTF-8
require 'tmpdir'
class Win32API
  def initialize(*args); raise 'unexpected native Win32 call'; end
  def call(*args); raise 'unexpected native Win32 call'; end
end
module Input
  def self.update; end
  def self.raw_key_states; @keys ||= Array.new(512,false); end
  def self.press?(key); key == @pad; end
  def self.pad=(value); @pad = value; end
end
root = File.expand_path('../rpg/mkxp',File.dirname(__FILE__))
require File.join(root,'banana-win32')
require File.join(root,'banana-script-compat')
def check(message)
  raise message unless yield
end
def write(path, bytes)
  File.open(path, 'wb') { |f| f.write(bytes) }
end
def read(path)
  File.open(path,'rb') { |f| f.read }
end

# Minimal behavioural fixture for the published Event Trigger Labels bridge.
plugin = <<'PLUGIN'
$imported[:TH_EventTriggerLabels] = true
module Input
  class << self
    alias :th_any_key_pressed_check_update :update
  end
  GetKeyboardState = Win32API.new("user32.dll", "GetKeyboardState", "I", "I")
  DOWN_STATE_MASK = 128
  @state = DL::CPtr.new(DL.malloc(256), 256)
  Keys_To_Check = 0.upto(255).to_a - [0x19]
  def self.update
    th_any_key_pressed_check_update
    GetKeyboardState.call(@state.to_i)
    @any_key_pressed = Keys_To_Check.any?{|key| @state[key] & DOWN_STATE_MASK == DOWN_STATE_MASK}
  end
  def self.any_key_pressed?
    @any_key_pressed
  end
end
PLUGIN
$imported = {}
$RGSS_SCRIPTS = [[0,'Renamed plugin',nil,plugin.gsub("\n","\r\n")],[1,'Different script',nil,plugin.sub('DL.malloc(256)','DL.malloc(64)')]]
BananaScriptCompat.patch_scripts
patched = $RGSS_SCRIPTS[0][3]
check('matched known shape') { !patched.include?('DL::CPtr') && patched.include?("\r\n") }
check('unmatched script unchanged') { $RGSS_SCRIPTS[1][3].include?('DL.malloc(64)') }
check('idempotent') { patched == BananaScriptCompat.kawariki_event_keys(patched) }
eval(patched)
Input.update
check('idle does not report a key') { !Input.any_key_pressed? }
Input.raw_key_states[4] = true
Input.update
check('keyboard input') { Input.any_key_pressed? }
Input.raw_key_states[4] = false
Input.pad = :C
Input.update
check('mapped gamepad input') { Input.any_key_pressed? }
Input.pad = nil
keys = Win32API.new('user32','GetKeyboardState','p','i')
async = Win32API.new('user32','GetAsyncKeyState','i','i')
[ [0x31,30], [0x30,39], [0x2e,76], [0x0d,40], [0x61,89], [0xbd,45] ].each do |vk,scan|
  status = [0].pack('C') * 256
  Input.raw_key_states[scan] = true
  check('Win32 key buffer mapping') { keys.call(status) == 1 && status.unpack('C*')[vk] == 128 }
  check('Win32 direct key mapping') { async.call(vk) == 0x8000 }
  Input.raw_key_states[scan] = false
  check('Win32 direct key release') { async.call(vk) == 0 }
end

num = Win32API.new('kernel32','GetPrivateProfileIntA','ppip','i')
put = Win32API.new('Kernel32.dll','WritePrivateProfileStringA','pppp','i')
Dir.mktmpdir('mkxp-profile') do |dir|
  Dir.mkdir(File.join(dir,'game'))
  Dir.chdir(File.join(dir,'game')) do
    write('SETTINGS.INI',"; saved by Windows\r\n[Options]\r\nLevel=0x10\r\nFlag=1\r\n[Other]\r\nX=x\r\n")
    check('read integer, case-insensitive') { num.call('options','level',3,'settings.ini') == 16 }
    check('absent key returns default') { num.call('opt','level',7,'settings.ini') == 7 }
    check('write integer') { put.call('options','level','25','settings.ini') == 1 }
    check('write in existing section') { put.call('Options','Added','31','SETTINGS.INI') == 1 }
    check('write in new section') { put.call('Third','Thing','2','SETTINGS.INI') == 1 }
    check('preserve other entries and CRLF') { read('SETTINGS.INI') == "; saved by Windows\r\n[Options]\r\nLevel=25\r\nFlag=1\r\nAdded=31\r\n[Other]\r\nX=x\r\n[Third]\r\nThing=2\r\n" }
    get = Win32API.new('kernel32','GetPrivateProfileStringA','ppppip','i')
    buf = "\0"*32
    check('read string through the same lookup') { get.call('OPTIONS','aDdEd','',buf,32,'settings.ini') == 2 && buf[0,3] == "31\0" }
    check('enumerate sections') { get.call(nil,nil,'',buf,32,'settings.ini') == 20 && buf[0,21] == "Options\0Other\0Third\0\0" }
    check('enumerate options only') { get.call('Options',nil,'',buf,32,'settings.ini') == 17 && buf[0,18] == "Level\0Flag\0Added\0\0" }
    check('byte count and termination when truncated') { get.call('Other','missing',"\xB0\xA1\xB0\xA2",buf,4,'settings.ini') == 3 && buf[0,4].unpack('C*') == [176,161,176,0] }
    check('new file') { put.call('Options','V','4','New.ini') == 1 && num.call('Options','V',0,'New.ini') == 4 }
    check('do not overwrite save data') { put.call('Options','V',nil,'New.ini') == 0 && put.call('Options','V','1','save.rxdata') == 0 }
    outside = File.join(dir,'outside.ini')
    write(outside, 'sentinel')
    File.symlink(outside,'link.ini')
    check('sensitive paths untouched') { put.call('Options','V','3','link.ini') == 0 && put.call('Options','V','3','../outside.ini') == 0 && put.call('Options','V','3',outside) == 0 && read(outside) == 'sentinel' }
    check('embedded newlines not written') { put.call("Options\nOther",'V','3','New.ini') == 0 && put.call('Options','V',"3\nB=N",'New.ini') == 0 }
    check('no leaked temporary files') { Dir.glob('.mkxp-ini-*').empty? }
  end
end
puts 'Kawariki native key-state and local INI tests passed'
