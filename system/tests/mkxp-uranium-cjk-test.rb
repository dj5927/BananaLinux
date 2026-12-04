# encoding: UTF-8
require_relative '../rpg/mkxp/banana-script-compat'

def check(condition, message)
  abort(message) unless condition
end

# Synthetic RGSS sections with the actual signature and compatibility edges;
# no assets or game scripts are copied into the source tree.
lines = %w[HanZi Kana HangulSyllables HangulJamo HangulJamoExtendedA HangulJamoExtendedB HangulCompatibilityJamo FullWidthLatin NotAllowedAtStartFullWidth NotAllowedAtEndFullWidth].map do |name|
  "    #{name} = /a/n"
end
cjk = (['module CJKUtils # UNOWN', '  FONT = "PokemonUraniumKR"', '  module WordRegexp'] + lines + [
  '    FullWidthNumber = /(?:\xef\xbc[\x90-\x99])/',
  '    Hangul = /#{HangulSyllables}|#{HangulJamo}/n',
  '    CJK = /#{HanZi}|#{Kana}|#{Hangul}/n',
  '    WordRegexp = /#{CJK}|#{FullWidthLatin}|[A-Z]+|#{FullWidthNumber}/n',
  "  end", "end", ""
]).join("\r\n")
wrap = <<'WRAP'
def getLineBrokenChunks(bitmap,value,width,dims,plain=false)
  textmsg = value.dup
  out = []
  while (c = textmsg.slice!(/(?:\n|[ \r\t\f]+|#{CJKUtils::WordRegexp::WordRegexp}[ \r\t\f]*)/n)) != nil
    out << c
  end
  out
end
WRAP
weak = <<'WEAK'
class WeakRef
  @@id_map = {}
  def legacy
    __old_status = Thread.critical
    Thread.critical = __old_status
    ObjectSpace._id2ref(@__id)
  end
end
class WeakHashtable
  def set(value)
    WeakRef.new(value)
  end
end
WEAK
bag = "class Window_PokemonBag < Window_DrawableCommand\nend\n"
locales = "LANGUAGES = [['한국어', 'intl_korean.dat']]\n"
audit = "def pbLoadMessages(file)\n  return MessageTypes.loadMessageFile(file)\nend\n"

utilities = <<'UTIL'
def  pbIsJsonString(str)
  stringLiterals=/"[^"\\\n\r\x00-\x1f\x7f-\x9f]*"/
  stringLiterals.match?(str)
end
UTIL
class StringInput < IO; end
packed_stream = <<'STREAM'
class StringInput
  def self.sample(bytes)
    stream = allocate
    stream.instance_variable_set(:@string, bytes)
    stream.instance_variable_set(:@pos, 0)
    stream
  end
  def getc
    raise IOError if @closed
    ch = @string[@pos]
    @pos += 1
    ch
  end
  # Fingerprint for the legacy archived-game reader.
  def sample_marker
    Marshal.neverload=true
  end
end
STREAM
unrelated_game = [[1, 'CJK Utilities', nil, cjk], [2, 'Text', nil, wrap], [3, '*BitmapCache', nil, weak]]
$RGSS_SCRIPTS = Marshal.load(Marshal.dump(unrelated_game))
BananaScriptCompat.patch_scripts
check($RGSS_SCRIPTS == unrelated_game, 'Unrelated archive modified')

$RGSS_SCRIPTS += [[4, 'PScreen_Bag', nil, bag], [5, 'Settings', nil, locales], [6, 'Localize', nil, audit], [7, '* PSystem_Utilities', nil, utilities], [8, 'FileTests v17', nil, packed_stream]]
BananaScriptCompat.patch_scripts
sources = $RGSS_SCRIPTS.map { |entry| entry[3] }
eval(sources[0])
eval(sources[1])
regexp = CJKUtils::WordRegexp
check(regexp::CJK.match?('한') && regexp::CJK.match?('ᄀ') && regexp::CJK.match?('カ') && regexp::CJK.match?('漢'), 'CJK character ranges lost')
check(regexp::FullWidthNumber.match?('０') && regexp::FullWidthNumber.match?('９') && !regexp::FullWidthNumber.match?('9'), 'Fullwidth digit edges lost')
check(regexp::NotAllowedAtStartFullWidth.match?('。') && regexp::NotAllowedAtEndFullWidth.match?('「'), 'CJK punctuation lost')
check(getLineBrokenChunks(nil, "한Ａ９ABC\n", nil, nil) == ["한", "Ａ", "９", "ABC", "\n"], 'dialogue regex did not accept Korean alongside fullwidth and Latin text')
eval(sources[2])
def make_bitmap_reference
  object = Object.new
  reference = WeakHashtable.new.set(object)
  check(reference.__getobj__.equal?(object) && reference.weakref_alive?, 'live animation bitmap reference lost')
  reference
end
weakref = Thread.new { make_bitmap_reference }.value
10.times { GC.start }
check(!weakref.weakref_alive? && weakref.__getobj__.nil?, 'collected bitmap retained')
check(sources[5].include?('audit_language(file)'), 'selected language path not audited')
eval(sources[6])
check(pbIsJsonString('"한글"') && !pbIsJsonString("\"\u0085\""), 'JSON text and prohibited control range not preserved')
eval(sources[7])
packed = StringInput.sample([0x81, 0x23, 0x45, 0x67].pack('C*'))
size = 4.times.map { packed.getc }.pack('C*').unpack('V').first
check(size == 0x67452381 && packed.getc.nil?, 'packed unsigned data fields were read as strings')
BananaScriptCompat.patch_scripts
check($RGSS_SCRIPTS.map { |entry| entry[3] } == sources, 'compatibility pass was not idempotent')

puts 'Uranium CJK, dialogue, bitmap and isolation checks passed'
