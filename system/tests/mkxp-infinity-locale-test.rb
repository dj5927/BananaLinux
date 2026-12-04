# encoding: UTF-8
require 'tmpdir'
require 'fileutils'

COMPAT = File.expand_path('../rpg/mkxp/banana-script-compat.rb', File.dirname(__FILE__))

class OrderedHash < Hash
  def initialize
    @keys = []
    super
  end
  def []=(key, value)
    @keys.push(key) unless key?(key)
    super
  end
  def keys
    @keys.dup
  end
end

# Bare calls can reach the original RGSS1 private FileTests helper; Kernel
# as an explicit receiver cannot under the BananaOS embedded Ruby.
def pbRgssOpen(path, mode, &block)
  raise Errno::ENOENT, path if path.include?('/../')
  File.open(path, mode, &block)
end

def check(value, subject)
  raise subject unless value
end

script = <<'RGSS'
class Messages
  def loadMessageFile(filename)
    Kernel.pbRgssOpen(filename,"rb"){|f|
      @messages=Marshal.load(f)
    }
    @messages
  rescue StandardError
    nil
  end
end
def pbLoadMessages(file)
  Messages.new.loadMessageFile(file)
end
RGSS
$RGSS_SCRIPTS = [
  [0, 'MkxpzScreenFix', nil, '# specifically for Pokemon Infinity, PokemonInfinityKR'],
  [1, 'Settings', nil, 'LANGUAGES = [["한국어","../Korean/messages.dat"]]'],
  [2, 'Intl_Messages', nil, script],
  [3, 'Unrelated', nil, script]
]

Dir.mktmpdir do |root|
  Dir.chdir(root) do
    %w[Korean Data].each { |folder| FileUtils.mkdir_p(folder) }
    table = OrderedHash.new
    table['Pokémon'.dup.force_encoding('ASCII-8BIT')] = '포켓몬'.dup.force_encoding('ASCII-8BIT')
    table['String'] = '문자열'.dup.force_encoding('ASCII-8BIT')
    invalid = [255].pack('C').force_encoding('ASCII-8BIT')
    translations = [{17 => table}, table, invalid]
    File.binwrite('Korean/messages.dat', Marshal.dump(translations))
    File.binwrite('Data/messages.dat', Marshal.dump(['Pokémon'.dup.force_encoding('ASCII-8BIT')]))
    eval(script, TOPLEVEL_BINDING)
    check(pbLoadMessages('Data/../Korean/messages.dat').nil?, 'baseline must reproduce silent fallback')
    load COMPAT
    check($RGSS_SCRIPTS[3][3] == script, 'unrelated section not touched')
    patched = $RGSS_SCRIPTS[2][3]
    eval(patched, TOPLEVEL_BINDING)
    messages = pbLoadMessages('Data/../Korean/messages.dat')
    check(messages && messages[0][17]['Pokémon'] == '포켓몬', 'UTF-8 keys/values in map table')
    check(messages[1].keys == ['Pokémon', 'String'], 'OrderedHash class and insertion order preserved')
    check(messages[1].class == OrderedHash, 'OrderedHash type preserved')
    check(messages[1].equal?(messages[0][17]), 'shared table aliases preserved')
    check(messages[2].encoding.name == 'ASCII-8BIT' && messages[2] == invalid, 'non-UTF-8 bytes unchanged')
    check(pbLoadMessages('Data/messages.dat') == ['Pokémon'], 'English fallback restored too')
    File.delete('Korean/messages.dat')
    check(pbLoadMessages('Data/../Korean/messages.dat').nil?, 'missing translation must not be invented')
  end
end

$RGSS_SCRIPTS = [[2, 'Intl_Messages', nil, script]]
BananaScriptCompat.patch_scripts
check($RGSS_SCRIPTS[0][3] == script, 'other games with same Intl_Messages code not patched')
puts 'Infinity locale regression passed'
