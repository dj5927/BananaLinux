# encoding: UTF-8
require_relative '../rpg/mkxp/banana-script-compat'

def check(value, message)
  raise message unless value
end

# Private, as when defined at top level by the original localizer.
def with_josa(arg); self + arg; end
def with_josa2(arg); self + arg; end
def with_josa3(arg); self + '이' + arg; end
def with_josa4(arg); self + arg; end
def with_josa5(arg); self + arg; end
def with_josa6(arg); self + arg; end

callback = <<'CALLBACK'
  text.gsub!(/(.)\\\[이\]/) {$1.with_josa3("")}
  text.gsub!(/(.)\\\[으로\]/) {$1.with_josa2("으로")}
  text.gsub!(/(.)\\\[이4\]/) {$1.with_josa4("이")}
  text.gsub!(/(.)\\\[이5\]/) {$1.with_josa5("이")}
  text.gsub!(/(.)\\\[이6\]/) {$1.with_josa6("이")}
  text.gsub!(/(.)\\\[이7\]/) {$1.with_josa("이")}
  text.gsub!(/(.)\\\[이8\]/) {$1.with_josa("이")}
  text.gsub!(/(.)\\\[이9\]/) {$1.with_josa("이")}
  text.gsub!(/(.)\\\[이10\]/) {$1.with_josa("이")}
  text.gsub!(/(.)\\\[이11\]/) {$1.with_josa("이")}
  text.gsub!(/(.)\\\[이12\]/) {$1.with_josa("이")}
CALLBACK
hangul = <<'HANGUL'
def separate
  separated = []
  ch = self
  ch.unpack('U*').each do |c|
    separated << c.to_a.pack('U')
  end
  separated
end
def with_josa3(josa)
  self + '이' + josa
end
HANGUL
text = "ㅉ\\[이]"
begin
  eval(callback, binding)
  raise 'original callbacks did not reproduce crash'
rescue NoMethodError => e
  check(e.name == :with_josa3, 'wrong original crash')
end
$RGSS_SCRIPTS = [[1, 'Messages', nil, callback], [2, 'Other', nil, callback],
                 [3, 'Intl_Messages', nil, callback], [4, 'hangul', nil, hangul]]
BananaScriptCompat.patch_scripts
check($RGSS_SCRIPTS[0][3] == callback, 'unrelated game not rewritten')
$RGSS_SCRIPTS += [
  [5, 'MkxpzScreenFix', nil, '# specifically for Pokemon Infinity, PokemonInfinityKR'],
  [6, 'Settings', nil, 'LANGUAGES = [["한국어","../Korean/messages.dat"]]'],
]
BananaScriptCompat.patch_scripts
eval($RGSS_SCRIPTS[3][3], binding)
check("…".__send__(:separate) == ["…"], 'unmapped punctuation did not round-trip')
[0, 2].each do |index|
  text = "ㅉ\\[이]"
  eval($RGSS_SCRIPTS[index][3], binding)
  check(text == 'ㅉ이', 'particle callback result incorrect')
end
check(!text.respond_to?(:with_josa3), 'private method globally exposed')
check($RGSS_SCRIPTS[1][3] == callback, 'unrelated section rewritten')
check(BananaScriptCompat.infinity_josa_source('Messages', callback.lines.take(10).join) ==
      callback.lines.take(10).join, 'unknown variant rewritten')
puts 'Infinity Korean particle callbacks passed'
