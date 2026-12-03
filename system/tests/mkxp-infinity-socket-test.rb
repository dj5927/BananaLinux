# encoding: UTF-8
# Public regression test using original synthetic stubs, not commercial game scripts.
compat=ARGV.shift || File.expand_path('../rpg/mkxp/banana-script-compat.rb',File.dirname(__FILE__))
mode=ARGV.shift || 'native'
cable=<<'SRC'
if $MKXP
  require 'socket'
  require 'io/wait'
  def cable_test_connection(host, port)
    TCPSocket.open(host, port)
  end
end
SRC
windows=<<'SRC'
# encoding: UTF-8
# This Win32API shim historically opens ws2_32.dll; these are synthetic fixtures.
class Socket
  def self.windows_marker
    "한글"
  end
end
class TCPSocket < Socket
end
class SocketError < StandardError
end
SRC
$MKXP = mode != 'windows'
def row(name,src)
  [0,name,nil,src]
end
# Negative target candidates: similarly named with no Winsock; real stub after
# the native adapter; and an ordinary Winsock use elsewhere in a different section.
$RGSS_SCRIPTS = [row('Sockets',windows.sub('ws2_32.dll','user32.dll')),
                 row('Unrelated',windows),
                 row('Sockets',windows),row('CableClub',cable),
                 row('Sockets',windows)]
ENV['BANANA_MKXP_SCRIPT_PATCHES'] = mode=='off' ? 'off' : 'auto'
load compat
guard='unless defined?($MKXP) && $MKXP'
raise 'unpaired Win32 shim matched' if BananaScriptCompat.cable_club_native_index([row('Sockets',windows)])
raise 'non-native CableClub matched' if BananaScriptCompat.cable_club_native_index([row('CableClub',cable.sub('if $MKXP','if true'))])
if mode=='off'
  raise 'disabled patches changed a section' if $RGSS_SCRIPTS[2][3] != windows
  eval($RGSS_SCRIPTS[2][3],TOPLEVEL_BINDING)
  begin
    eval(cable,TOPLEVEL_BINDING)
  rescue TypeError, NameError => e
    raise e unless e.message =~ /superclass mismatch|already defined/
    puts "PASS reproduced pre-fix socket collision: #{e.class}"
    exit
  end
  raise 'pre-fix supposed conflict not seen'
end
raise 'unrelated section was rewritten' unless $RGSS_SCRIPTS[0][3].include?('user32.dll') &&
  !$RGSS_SCRIPTS[0][3].include?(guard) && $RGSS_SCRIPTS[1][3] == windows &&
  $RGSS_SCRIPTS[3][3] == cable && $RGSS_SCRIPTS[4][3] == windows
raise 'intended section not scoped' unless $RGSS_SCRIPTS[2][3].include?(guard)
raise 'magic encoding lost' unless $RGSS_SCRIPTS[2][3].index('# encoding: UTF-8') == 0
original=$RGSS_SCRIPTS[2][3]
BananaScriptCompat.patch_scripts
raise 'not idempotent' unless $RGSS_SCRIPTS[2][3]==original
if mode=='native'
  eval($RGSS_SCRIPTS[2][3],TOPLEVEL_BINDING)
  raise 'legacy class defined on MKXP' if defined?(TCPSocket)
  eval($RGSS_SCRIPTS[3][3],TOPLEVEL_BINDING)
  raise 'native Ruby socket class missing' unless Socket < BasicSocket && TCPSocket < IPSocket
  has_nread=TCPSocket.instance_methods.map{|m| m.to_s}.include?('nread')
  raise 'modern CableClub socket read helpers missing' if RUBY_VERSION.start_with?('3.') && !has_nread
  puts "io/wait nread=#{has_nread}"
  puts 'PASS native socket + io/wait loaded with no connection attempted'
elsif mode=='windows'
  eval($RGSS_SCRIPTS[2][3],TOPLEVEL_BINDING)
  raise 'legacy shim behavior changed without MKXP' unless TCPSocket < Socket && Socket.windows_marker=='한글'
  puts 'PASS Windows branch preserved'
else
  raise 'invalid test mode'
end
