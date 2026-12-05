# encoding: UTF-8
require 'zlib'
require_relative '../rpg/mkxp/banana-script-compat'
$RGSS_SCRIPTS=Marshal.load(File.binread(ARGV.fetch(0))).map{|r|[r[0],r[1],r[2],Zlib::Inflate.inflate(r[2]).force_encoding('UTF-8')]}
script=$RGSS_SCRIPTS.find{|r|r[1]=='SpriteWindow'}
adapter=$RGSS_SCRIPTS.find{|r|r[1]=='MkxpzScreenFix'}[3]
original=script[3]
BananaScriptCompat.patch_scripts
patched=script[3]
raise 'hook missing' if patched==original
raise 'not idempotent' unless BananaScriptCompat.preserve_bitmap_text_offset_source(patched)==patched
unrelated=original.sub('def pbDoEnsureBitmap(bitmap,dwidth,dheight)','def something_else(bitmap,dwidth,dheight)')
raise 'unknown helper changed' unless BananaScriptCompat.preserve_bitmap_text_offset_source(unrelated)==unrelated
module MessageConfig; DEFAULT_TEXT_OFFSET_Y=-1; end
class Bitmap
  Font=Struct.new(:name,:shadow)
  Rect=Struct.new(:x,:y,:width,:height)
  attr_accessor :font
  attr_reader :width,:height,:observed
  def initialize(w,h); @width=w; @height=h; @font=Font.new('PokemonInfinityKR',false); end
  def disposed?; !!@disposed; end
  def dispose; @disposed=true; end
  def draw_text(*args); @observed=args; end
  def text_size(*); Rect.new(0,0,115,17); end
end
Rect=Bitmap::Rect
def pbSetSystemFont(b); b.text_offset_y=-6; end
eval(adapter[/^  class Bitmap\r?\n.*?^  end\r?$/m] || raise)
def test_replace(src, value)
  eval(src[/^def pbDoEnsureBitmap\(bitmap,dwidth,dheight\)\r?\n.*?^end\r?$/m] || raise)
  initial=Bitmap.new(250,32)
  initial.text_offset_y=value unless value.nil?
  raise 'same-size reuse was changed' unless pbDoEnsureBitmap(initial,250,32).equal?(initial)
  replaced=pbDoEnsureBitmap(initial,250,64)
  raise 'font not transferred' unless replaced.font.equal?(initial.font)
  explicit=replaced.instance_variable_defined?(:@text_offset_y)
  replaced.draw_text(10,12,115,32,'배경음악 음량')
  [explicit,replaced.text_offset_y,replaced.observed.values_at(1,3)]
end
raise 'did not recreate physical symptom' unless test_replace(original,-6)==[false,-1,[13,17]]
raise 'authored offset lost' unless test_replace(patched,-6)==[true,-6,[18,17]]
raise 'legal zero lost' unless test_replace(patched,0)==[true,0,[12,17]]
raise 'invented offset' unless test_replace(patched,nil)==[false,-1,[13,17]]
raise 'first allocation broken' unless pbDoEnsureBitmap(nil,250,32).text_offset_y==-6
puts 'PASS restored authored metrics, numeric height unchanged, no forced pixels, defaults and zero preserved'
