# encoding: UTF-8
require 'tmpdir'
dir = File.expand_path('../../system/rpg/mkxp', __dir__)
require File.join(dir,'banana-win32.rb')
def assert(condition, message)
  raise message unless condition
end
Dir.mktmpdir('banana-mkxp-compat-test') do |temp|
  Dir.chdir(temp) do
    path = "compat-fixture.ini"
    File.open(path,'wb') { |f| f.write("[volume]\nblank= \ninvalid=garbage\nhex=0x20\nhex_bad=0xQ\nnumber=42\nplus=+11\nminus=-7\nzero=0\nnegative_hex=-0x10\ntrailing=12 suffix\nzero_prefix=0 banana\n") }
    cases = {'blank'=>73,'invalid'=>73,'hex'=>32,'hex_bad'=>73,'number'=>42,'plus'=>11,'minus'=>-7,'zero'=>0,'negative_hex'=>-16,'trailing'=>12,'zero_prefix'=>0,'missing'=>73}
    cases.each do |key, expected|
      got = BananaWin32.invoke('kernel32','GetPrivateProfileIntA',['volume',key,73,path])
      assert(got==expected,"#{key}: #{got.inspect} != #{expected.inspect}")
    end
    assert(BananaWin32.ini_number('volume','blank',0,path)==0,'zero default')
    assert(BananaWin32.ini_number('volume','blank',-3,path)==-3,'negative default')
    assert(BananaWin32.ini_number('volume','missing',55,'../outside.ini')==55,'relative traversal rejected')
  end
end
puts "INI 15 checks PASS #{RUBY_VERSION}"
src = <<'SOURCE'
class Game_Temp
  attr_accessor :$book1, :valid # preserve comment
  attr_reader :$book2
  attr_writer :$book3, :written
  sample = <<'TEXT'
attr_accessor :$book4
TEXT
  # attr_accessor :$book5
end
class Other
  attr_accessor :$book6
end
SOURCE
$RGSS_SCRIPTS=[[1,'Game_Temp',nil,src]]
require File.join(dir,'banana-script-compat.rb')
patched = $RGSS_SCRIPTS[0][3]
if RUBY_VERSION.to_i >= 3
  assert(patched.include?('attr_accessor :valid # preserve comment'),'valid attr retained')
  assert(!patched.include?(':$book1'),'obsolete accessor removed')
  assert(!patched.include?(':$book2'),'obsolete reader removed')
  assert(patched.include?('attr_writer :written'),'valid writer retained')
  assert(patched.include?('attr_accessor :$book4'),'heredoc untouched')
  assert(patched.include?('# attr_accessor :$book5'),'comment untouched')
  assert(patched.include?('attr_accessor :$book6'),'other class untouched')
  assert(BananaScriptCompat.legacy_game_temp_attrs('Unrelated',src)==src,'unrelated section unchanged')
  assert(BananaScriptCompat.legacy_game_temp_attrs('Game_Temp',"class Game_Temp\n attr_accessor :$book1, variable\nend\n").include?('variable'),'dynamic untouched')
  executable = patched.split("class Other")[0]
  eval(executable)
  instance = Game_Temp.new
  instance.valid=42
  instance.written=12
  assert(instance.valid==42,'valid attr executable')
  assert(instance.instance_variable_get(:@written)==12,'valid writer executable')
  puts "ATTR 11 checks PASS #{RUBY_VERSION}"
else
  assert(patched==src,'legacy Ruby unchanged')
  puts "ATTR legacy unchanged PASS #{RUBY_VERSION}"
end
