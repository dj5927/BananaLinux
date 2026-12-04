require 'tmpdir'
require 'fileutils'
module Graphics
  def self.update; end
end
module System
  def self.rpgmp_resource_disk_path(path)
    case path.tr('\\','/').sub(/\A(?:\.\/)+/, '').downcase
    when 'data/korean.dat'; 'patch/Data/korean.dat'
    when 'audio/base.dat'; 'patch/Audio/base.dat'
    end
  end
  def self.rpgmp_resource_disk_directory(path); nil; end
end
preload = File.expand_path(ARGV.fetch(0))
Dir.mktmpdir do |tmp|
  Dir.chdir(tmp) do
    %w[Data patch/Data Audio patch/Audio].each { |p| FileUtils.mkdir_p(p) }
    File.open('Data/korean.dat','wb') {|f| Marshal.dump([{'Hello'=>'English'}],f)}
    File.open('patch/Data/korean.dat','wb') {|f| Marshal.dump([{'Hello'=>'안녕하세요'}],f)}
    File.open('Audio/base.dat','wb') {|f| f.write('base')}
    File.open('patch/Audio/base.dat','wb') {|f| f.write('other')}
    File.open('Settings.dat','wb') {|f| f.write('config')}
    File.open('Data/local.dat','wb') {|f| f.write('base')}
    load preload
    actual=File.open('Data/korean.dat','rb') {|f| Marshal.load(f)}[0]['Hello']
    raise "priority wrong: #{actual.inspect} (#{actual.encoding})" unless actual.bytes==ARGV.fetch(1).bytes && actual.dup.force_encoding('UTF-8').valid_encoding?
    raise 'fallback wrong' unless File.read('Data/local.dat')=='base'
    raise 'normal path changed' unless File.read('Audio/base.dat')=='base' && File.read('Settings.dat')=='config'
    raise 'absolute changed' unless File.open(File.expand_path('Data/korean.dat'),'rb') {|f| Marshal.load(f)}[0]['Hello']=='English'
    File.open('Data/korean.dat','wb') {|f| f.write('write')}
    raise 'write redirected' unless File.read(File.expand_path('Data/korean.dat'))=='write'
    raise 'patch changed' unless File.open('patch/Data/korean.dat','rb') {|f| Marshal.load(f)}[0]['Hello']=='안녕하세요'
    puts "PASS #{File.basename(ARGV[0])} translation=#{actual}"
  end
end
