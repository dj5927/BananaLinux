# Synthetic modern Ruby test: run on the host; no game files needed.
path = ENV['BANANA_TEST_COMPAT_PRELOAD'] || File.expand_path('../rpg/mkxp/banana-script-compat.rb', __dir__)
original = Encoding::UTF_8
defaults = [Encoding.default_internal, Encoding.default_external]
load path
raise 'stock alias changed' unless original.equal?(Encoding::UTF_8)
ENV['BANANA_MKXP_SCRIPT_PATCHES'] = 'off'
Encoding.send(:remove_const, :UTF_8)
raise 'fixture invalid' if defined?(Encoding::UTF_8)
load path
raise 'encoding must be canonical' unless original.equal?(Encoding::UTF_8)
raise 'encoding defaults mutated' unless defaults == [Encoding.default_internal, Encoding.default_external]
Encoding.default_internal = Encoding::UTF_8
Encoding.default_external = Encoding::UTF_8
str = [0xed,0x95,0x9c,0xea,0xb8,0x80].pack('C*').force_encoding(Encoding::UTF_8)
raise 'UTF-8 conversion' unless str.valid_encoding? && str.size == 2
load path
raise 'alias changed on reload' unless original.equal?(Encoding::UTF_8)
legacy_model = Object.send(:remove_const,:Encoding)
begin
  load path
  raise 'legacy runtime received a fake Encoding class' if defined?(Encoding)
ensure
  Object.const_set(:Encoding, legacy_model)
end
puts 'MKXP encoding alias regression PASS'
