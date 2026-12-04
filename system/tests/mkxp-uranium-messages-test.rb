# encoding: UTF-8
require_relative '../rpg/mkxp/banana-script-compat'
require 'tmpdir'

fixture = <<'GAME'
class BananaMessagesFixture
  def loadMessageFile(filename)
    begin
      Kernel.pbRgssOpen(filename,"rb"){|f|
         @messages=Marshal.load(f)
      }
      if !@messages.is_a?(Array)
        @messages=nil
        raise "Corrupted data"
      end
      return @messages
    rescue
      @messages=nil
      return nil
    end
  end

  def load_data(filename)
    return [['한국어']] if filename == 'Data/intl_korean.dat'
    return 17 if filename == 'Data/corrupt.dat'
    raise Errno::ENOENT, filename
  end
end
GAME
# Preserve the surrounding caller, validity check, and error handling.
patched = BananaScriptCompat.uranium_message_source(fixture)
raise 'native reader not substituted' if patched == fixture
raise 'duplicate replacement' unless patched.scan('@messages=load_data(filename)').size == 1
raise 'patch not idempotent' unless BananaScriptCompat.uranium_message_source(patched) == patched
raise 'partial method was rewritten' unless BananaScriptCompat.uranium_message_source(fixture.gsub('if !@messages.is_a?(Array)', 'if !@messages')) == fixture.gsub('if !@messages.is_a?(Array)', 'if !@messages')
eval(patched)
game = BananaMessagesFixture.new
raise 'Korean text not decoded' unless game.loadMessageFile('Data/intl_korean.dat') == [['한국어']]
raise 'wrong type accepted' unless game.loadMessageFile('Data/corrupt.dat').nil?
raise 'missing translation not preserved' unless game.loadMessageFile('Data/absent.dat').nil?
Dir.mktmpdir('uranium-loose-localization') do |dir|
  Dir.chdir(dir) do
    Dir.mkdir('Data')
    File.write('Data/Scripts.rxdata', 'test entrypoint marker')
    only_name = [0, 'Config', nil, "LANGUAGES = [['KO', 'intl_koreantest.dat']]"]
    entry = [1, 'Intl_Messages', nil, fixture]
    $RGSS_SCRIPTS = [only_name, entry]
    BananaScriptCompat.patch_scripts
    raise 'unrelated game translated by filename only' unless entry[3] == fixture
    $RGSS_SCRIPTS.push([2, 'Main', nil, %q{$scene = Scene_Intro.new(["PU-Intro1"])}])
    BananaScriptCompat.patch_scripts
    raise 'loose translated variant not patched without original CJK signature' unless entry[3].include?('@messages=load_data(filename)')
  end
end

puts 'Uranium packed and loose message readers passed'
