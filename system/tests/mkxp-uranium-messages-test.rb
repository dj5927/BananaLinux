# encoding: UTF-8
require_relative '../rpg/mkxp/banana-script-compat'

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
puts 'Uranium message reader passed'
