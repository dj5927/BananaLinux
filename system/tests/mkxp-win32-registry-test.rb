# encoding: UTF-8
# Win32 fixtures run on the host before staging; no actual DLL/registry access.
class Win32API
  attr_reader :native_init
  def initialize(*args)
    @native_init=args
  end
  def call(*args)
    [:native,args]
  end
end

load ARGV.fetch(0)
missing=Win32API.new('C:\WINDOWS\System32\ADVAPI32.DLL','RegOpenKeyExA','LPLLP','L')
query=Win32API.new('advapi32.dll','RegQueryValueExA','LPLPPP','L')
close=Win32API.new('advapi32','RegCloseKey','L','L')
raise 'attempted native load' if [missing,query,close].any?{|api| api.native_init}
root=0x80000002
handle="\xAB"*4
format_type=[0x12345678].pack('V')
size=[16].pack('V')
data="\xCD"*16
# This reproduces the read-only fallback contract without borrowing game code.
actual = missing.call(root,'Software\Example\Assets',0,0x20019,handle)==0 ? :opened : :game_default
raise 'unexpected open result' unless actual==:game_default && handle=="\xAB"*4
raise 'signed root key' unless missing.Call(root-0x100000000,'Missing',0,0x20019,handle)==2
raise 'invalid root' unless missing.call(0,'Missing',0,0x20019,handle)==6
raise 'query' unless query.call(root,'Path',0,format_type,data,size)==2
raise 'buffers modified' unless format_type==[0x12345678].pack('V') && size==[16].pack('V') && data=="\xCD"*16
raise 'invalid query' unless query.call(0,'Path',0,format_type,data,size)==6
raise 'close root' unless close.call(root)==0
raise 'invalid close' unless close.call(0)==6
native=Win32API.new('advapi32','RegSetValueExA','LPLLLL','L')
raise 'write API masked' unless native.native_init && native.call(17)==[:native,[17]]
puts "QA WIN32 REGISTRY ABSENCE PASS #{RUBY_VERSION}"
