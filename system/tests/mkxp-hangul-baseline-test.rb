# encoding: UTF-8
require 'zlib'
ENV['BANANA_MKXP_SCRIPT_PATCHES']='off'
require_relative '../rpg/mkxp/banana-script-compat'

def check(x,message)
  raise message unless x
end

def renderer(source)
  source[/^def drawSingleFormattedChar\(bitmap,[ \t]*ch\).*?^end\r?$/m] || raise('Renderer not found')
end
def isWaitChar(_char); false; end
class BaselineCaseFont
  attr_accessor :size,:bold,:italic,:name,:color
end
class BaselineCaseBitmap
  attr_reader :font,:drawn
  def initialize; @font=BaselineCaseFont.new; @drawn=[]; end
  def draw_text(x,y,w,h,c);@drawn << [x,y,w,h,c,@font.color]; end
end
def drawn(src, font, char, shadow=nil)
  eval(renderer(src))
  ch=[char,10,32,38,32,false,false,false,:white,shadow,false,false,font,36,0,nil,0]
  b=BaselineCaseBitmap.new
  drawSingleFormattedChar(b,ch)
  check(ch[2]==32,'Mutated caller layout')
  b.drawn
end
def verify(src, font, char, lift)
  fixed=BananaScriptCompat.formatted_hangul_baseline_source(src)
  check(src!=fixed,'No baseline change')
  check(BananaScriptCompat.formatted_hangul_baseline_source(fixed)==fixed,'Double shift')
  old=drawn(src,font,char,:gray); new=drawn(fixed,font,char,:gray)
  check(old.size==4,'Missing stock shadow')
  check(new==old.map{|x,y,w,h,c,k| [x,y-lift,w,h,c,k]},'Changed more than glyph y')
  check(drawn(fixed,font,'V',:gray)==drawn(src,font,'V',:gray),'Latin shifted')
  check(drawn(fixed,'Unrelated',char)==drawn(src,'Unrelated',char),'Unrelated font shifted')
  old_light=BananaScriptCompat.light_text_helpers(src)
  new_light=BananaScriptCompat.light_text_helpers(fixed)
  check(drawn(new_light,font,char,:gray).size==1,'Shadow-only mode gained extra draws')
  check(drawn(new_light,font,char,:gray)==drawn(old_light,font,char,:gray).map{|x,y,w,h,c,k| [x,y-lift,w,h,c,k]},'Contour not aligned')
end

if ARGV[0]
  reborn=File.read(ARGV[0])
  infinity = Zlib::Inflate.inflate(Marshal.load(File.binread(ARGV[1])).find{|x|x[1]=='DrawText'}[2]).force_encoding('UTF-8')
  verify(reborn,'PokemonEmerald','승',3)
  hook=BananaScriptCompat.reborn_loaded_script_source(reborn,'Scripts/DrawText.rb')
  check(drawn(hook,'PokemonEmerald','승')==drawn(reborn,'PokemonEmerald','승').map{|x,y,w,h,c,k| [x,y-3,w,h,c,k]},'Loose script hook missing')
  $RGSS_SCRIPTS = [[0,'DrawText',nil,infinity]]
  BananaScriptCompat.patch_scripts
  ['PokemonInfinityKR','PokemonInfinityKRNarrow'].each do |font|
    stock=drawn(infinity,font,'몸',:gray)
    check(drawn($RGSS_SCRIPTS[0][3],font,'몸',:gray)==stock,'Infinity dialogue moved off the stock baseline')
    stock_light=BananaScriptCompat.light_text_helpers(infinity)
    fixed_light=BananaScriptCompat.light_text_helpers($RGSS_SCRIPTS[0][3])
    check(drawn(fixed_light,font,'몸',:gray)==drawn(stock_light,font,'몸',:gray),'Infinity lightweight text moved')
    check(BananaScriptCompat.formatted_hangul_y_adjustment(font,'몸')==0,'Infinity lift reintroduced')
  end
end
check(BananaScriptCompat.formatted_hangul_y_adjustment('PokemonEmerald',"\xFF")==0,'Invalid text')
check(BananaScriptCompat.formatted_hangul_y_adjustment('PokemonEmerald','。')==0,'Non-Hangul glyph')
puts 'PASS original Reborn and Infinity glyph positions, original/light effects, no unrelated shift'
