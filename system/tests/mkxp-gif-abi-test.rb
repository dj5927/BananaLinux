# encoding: UTF-8
class Win32API
  def initialize(*args)
    raise ArgumentError, 'native DLL unavailable'
  end
  def call(*args)
    raise RuntimeError, 'native method called'
  end
end
here = File.expand_path(File.dirname(__FILE__))
load File.join(here, 'banana-win32-gif.rb')
gif = Win32API.new('gif.dll', 'GifToPngFilesInMemory', 'plp', 'l')
copy = Win32API.new('gif.dll', 'CopyDataString', 'lpl', 'l')
free = Win32API.new('gif.dll', 'FreeDataString', 'l', '')
path_api = Win32API.new('gif.dll', 'GifToPngFiles', 'pp', 'l')
begin
  Win32API.new('gif.dll', 'AnythingElse', '', 'l')
  raise 'wrong selection'
rescue ArgumentError
end
# The test can point the fixed firmware path at a QEMU wrapper without changing code.
BananaMkxpGif.send(:remove_const, :HELPER)
BananaMkxpGif.const_set(:HELPER, ARGV.fetch(0))
source = File.open(File.join(here, 'two-frames.gif'), 'rb') { |io| io.read }
Dir.mktmpdir('banana-mkxp-gif-test-') do |dir|
  Dir.chdir(dir) do
    id = gif.call(source, source.size, 'fixture_')
    raise 'decode failed' unless id > 0
    n = copy.call(id, '', 0)
    raise 'bad result buffer size' unless n == 12
    result = '0' * n
    raise 'copy failed' unless copy.call(id, result, n) == n
    raise result.unpack('V*').inspect unless result.unpack('V*') == [0, 7, 20]
    ['decoded-a.png', 'decoded-b.png'].each_with_index do |file, index|
      expected = File.open(File.join(here, file), 'rb') { |io| io.read }
      got = File.open("fixture_#{index}.png", 'rb') { |io| io.read }
      raise 'different decoded pixels' unless got == expected
    end
    free.call(id)
    raise 'invalid result remains' unless copy.call(id, '', 0) == 0
    raise 'prefix escape' unless gif.call(source, source.size, '../bad') == 0
    raise 'malformed input swallowed' unless gif.call('abc', 3, 'bad_') == 0
    raise 'malformed files created' unless Dir.glob('bad_*.png').empty?
    raise 'existing output collision allowed' unless gif.call(source, source.size, 'fixture_') == 0
    raise 'file converter failed' unless path_api.call(File.join(here, 'two-frames.gif'), 'copy_') > 0
  end
end
puts "gif compatibility ok (Ruby #{RUBY_VERSION})"
