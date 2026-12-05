# encoding: UTF-8
require 'zlib'
require_relative '../rpg/mkxp/banana-script-compat'
$RGSS_SCRIPTS=Marshal.load(File.binread(ARGV.fetch(0))).map{|r|[r[0],r[1],r[2],Zlib::Inflate.inflate(r[2]).force_encoding('UTF-8')]}
def section(n); $RGSS_SCRIPTS.find{|r|r[1]==n}[3]; end
src=section('PScreen_Options')
general=section('SpriteWindow')
message=section('SpriteWindow_text')
draw=section('DrawText')
opts_parent=message[/^class Window_DrawableCommand < SpriteWindow_SelectableEx\r?\n.*?^end\r?$/m] || raise
original_sections=$RGSS_SCRIPTS.map { |r| r.dup }
scope_hook=BananaScriptCompat.method(:preserve_options_bitmap_offset_source)
BananaScriptCompat.define_singleton_method(:preserve_options_bitmap_offset_source){|script| script}
BananaScriptCompat.patch_scripts
baseline=$RGSS_SCRIPTS.map { |r| r.dup }
BananaScriptCompat.define_singleton_method(:preserve_options_bitmap_offset_source, scope_hook)
$RGSS_SCRIPTS=original_sections
BananaScriptCompat.patch_scripts
raise 'changed other scripts' unless $RGSS_SCRIPTS.zip(baseline).all?{|after,before| after[1]=='PScreen_Options' || after==before}
raise 'shared bitmap allocation changed' unless section('SpriteWindow')==general
raise 'options hook missing' if section('PScreen_Options')==src
raise 'non-idempotent' unless BananaScriptCompat.preserve_options_bitmap_offset_source(section('PScreen_Options'))==section('PScreen_Options')
raise 'battle regression' unless section('SpriteWindow_text').sub(/^[ \t]*self\.contents\.text_offset_y = -1 if @banana_infinity_battle_text[^\r\n]*\r?\n/,'')==message
module MessageConfig; DEFAULT_TEXT_OFFSET_Y=-1; end
class Bitmap
  F=Struct.new(:name,:shadow)
  R=Struct.new(:x,:y,:width,:height)
  attr_accessor :font
  attr_reader :width,:height,:observed
  def initialize(w,h); @width=w; @height=h; @font=F.new('PokemonInfinityKR',false); end
  def disposed?; !!@disposed; end
  def dispose; @disposed=true; end
  def clear; end
  def draw_text(*args); @observed=args; end
  def text_size(*); R.new(0,0,115,17); end
end
Rect=Bitmap::R
def pbSetSystemFont(b); b.text_offset_y=-6; end
eval(section('MkxpzScreenFix')[/^  class Bitmap\r?\n.*?^  end\r?$/m] || raise)
eval(general[/^def pbDoEnsureBitmap\(bitmap,dwidth,dheight\)\r?\n.*?^end\r?$/m] || raise)
class SpriteWindow_SelectableEx
  attr_accessor :contents,:width,:height
  def borderX; 0; end
  def borderY; 0; end
end
eval(opts_parent)
eval(section('PScreen_Options')[/^class Window_PokemonOption < Window_DrawableCommand\r?\n.*?^end\r?$/m] || raise)
def test_resize(klass,offset)
  c=klass.allocate; c.instance_variable_set(:@options,[])
  c.width=250; c.height=32; b=c.contents=Bitmap.new(250,32)
  b.text_offset_y=offset unless offset.nil?
  def c.top_item; 0; end
  def c.page_item_max; 1; end
  def c.itemRect(i); Rect.new(0,0,32,32); end
  def c.drawItem(*); end
  c.refresh
  raise 'reuse changed' unless c.contents.equal?(b)
  c.height=64; c.refresh
  raise 'font not retained' unless c.contents.font.equal?(b.font)
  explicit=c.contents.instance_variable_defined?(:@text_offset_y)
  c.contents.draw_text(10,12,115,32,'배경음악 음량')
  [explicit,c.contents.text_offset_y,c.contents.observed.values_at(1,3)]
end
raise 'options reset' unless test_resize(Window_PokemonOption,-6)==[true,-6,[18,17]]
raise 'zero offset lost' unless test_resize(Window_PokemonOption,0)==[true,0,[12,17]]
raise 'missing offset fabricated' unless test_resize(Window_PokemonOption,nil)==[false,-1,[13,17]]
raise 'unrelated command windows modified' unless test_resize(Window_DrawableCommand,-6)==[false,-1,[13,17]]
puts 'PASS real options refresh preserves authored offset; shared helper, dialogue and battle behavior unchanged'
