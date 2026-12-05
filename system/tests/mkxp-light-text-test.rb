# encoding: UTF-8
# Optional arguments: trusted local Infinity DrawText section and Reborn
# DrawText/SpriteWindow files. This only executes the exact text helpers
# against recorder objects. The test never loads or changes a save.
require_relative '../rpg/mkxp/banana-script-compat'

class LightTestBitmap
  Font = Struct.new(:color,:size,:bold,:italic,:name)
  attr_reader :font, :draws, :fills, :blits
  def initialize(*)
    @font = Font.new(:initial, 22, false, false, 'test')
    @draws, @fills, @blits = [], [], []
  end
  def text_size(_)
    Struct.new(:width,:height).new(44, 23)
  end
  def draw_text(*args)
    @draws << [args, font.color, font.name, font.size, font.bold, font.italic]
  end
  def fill_rect(*args)
    @fills << args
  end
  def blt(*args)
    @blits << args.map { |value| value.is_a?(LightTestBitmap) ? :image : value }
  end
  def dispose; end
end

FIXTURE = <<'SOURCE'
def pbDrawShadowText(bitmap,x,y,width,height,string,baseColor,shadowColor=nil,align=0)
  return if !bitmap || !string
  width = bitmap.text_size(string).width + 4 if width < 0
  height = bitmap.text_size(string).height + 4 if height < 0
  if shadowColor
    bitmap.font.color = shadowColor
    bitmap.draw_text(x + 2,y,width,height,string,align)
    bitmap.draw_text(x,y + 2,width,height,string,align)
    bitmap.draw_text(x + 2,y + 2,width,height,string,align)
  end
  if baseColor
    bitmap.font.color = baseColor
    bitmap.draw_text(x,y,width,height,string,align)
  end
end
SOURCE

def check(value, message)
  raise message unless value
end

def text_helpers(src)
  mod = Module.new do
    const_set(:Bitmap, LightTestBitmap)
    def isWaitChar(text); text == 'wait'; end
  end
  names = /pbDrawShadowText|pbDrawOutlineText|renderLineBrokenChunksWithShadow|drawSingleFormattedChar/
  src.scan(/^def (?:#{names})\([^\r\n]+\)\r?\n.*?^end(?=\r?$)/m).each { |fn| mod.module_eval(fn) }
  Object.new.extend(mod)
end

def capture(scope, name, *args)
  bm = LightTestBitmap.new
  scope.send(name, bm, *args)
  bm
end

def check_edge(actual, foreground, edge, label)
  args = foreground[0]
  expected = BananaScriptCompat::LIGHT_TEXT_EDGE.map do |dx,dy|
    [[args[0]+dx,args[1]+dy]+args[2..-1],edge]+foreground[2..-1]
  end
  check(actual == expected+[foreground], "#{label}: not a symmetric one-pixel contour")
end

def check_helper_source(src, label)
  light = BananaScriptCompat.light_text_helpers(src)
  check(src != light, "#{label} not matched")
  check(src.count("\n") == light.count("\n"), "#{label} line offsets changed")
  orig, patched = [src, light].map { |program| text_helpers(program) }
  {:pbDrawShadowText=>4, :pbDrawOutlineText=>9}.each do |fn, count|
    next unless orig.respond_to?(fn)
    args = [11, 20, -1, -1, '한글', 'foreground color', 'shadow color', 2]
    a,b = [orig, patched].map { |engine| capture(engine, fn, *args) }
    check(a.draws.length == count, "#{label} #{fn} original draws")
    if fn == :pbDrawShadowText
      check(b.draws == [a.draws.last], "#{label} shadow-only path not one draw")
    else
      check_edge(b.draws, a.draws.last, args[6], "#{label} #{fn}")
    end
    args[5] = nil
    b = capture(patched, fn, *args)
    check(b.draws.length == 1 && b.draws[0][1] == 'shadow color', "#{label} #{fn} shadow-only label omitted")
    check(b.draws[0][0].last == 2, "#{label} #{fn} align changed")
  end
  if orig.respond_to?(:renderLineBrokenChunksWithShadow)
    args = [2,3,[['한글',5,6,15,18], ['outside',0,99,10,18]],20, :fg, :shadow]
    a,b = [orig, patched].map { |engine| capture(engine, :renderLineBrokenChunksWithShadow, *args) }
    check(a.draws.length == 4, "#{label} wrapped original")
    check(b.draws == [a.draws.last], "#{label} wrapped text still has an effect")
  end
  if orig.respond_to?(:drawSingleFormattedChar)
    fg, shadow = Struct.new(:alpha).new(220), Struct.new(:alpha).new(120)
    fn = :drawSingleFormattedChar
    [0,1,2].each do |offset_mode|
      ch = ['각', 7, 13, 21, 22, false, true, true, fg, shadow, true, true, 'Korean', 19, nil, :icon_rect, offset_mode]
      a,b = [orig, patched].map { |engine| capture(engine, fn, ch) }
      check(a.draws.length == (offset_mode == 0 ? 4 : 9), "#{label} original glyph #{offset_mode}")
      if offset_mode == 0
        check(b.draws == [a.draws.last], "#{label} plain glyph gained an outline")
      else
        check_edge(b.draws,a.draws.last,shadow,"#{label} glyph #{offset_mode}")
      end
      check(a.fills.length == 2 && b.fills == a.fills, "#{label} color/underline/strikeout changed")
      ch[5] = true
      a,b = [orig, patched].map { |engine| capture(engine, fn, ch) }
      check(a.blits.length == 1 && b.blits == a.blits && b.draws.empty?, "#{label} inline bitmap changed")
    end
  end
  puts "#{label}: extra effects removed; authored outlines kept; foreground render unchanged"
end

# White text on white must keep a genuinely visible offset even if the
# original shadow is pale or mostly transparent.
Color = Struct.new(:red, :green, :blue, :alpha) unless defined?(Color)
white = Color.new(255, 255, 255, 255)
pale = Color.new(242, 242, 242, 40)
dark = Color.new(32, 32, 32, 220)
light = text_helpers(BananaScriptCompat.light_text_helpers(FIXTURE))
drawn = capture(light, :pbDrawShadowText, 10, 20, 21, 22, '흰 글자', white, pale)
check(drawn.draws.size == 1 && drawn.draws[0][0][0,2] == [10,20] &&
      drawn.draws[0][1] == white, 'shadow-only mode must preserve just the foreground')
check(BananaScriptCompat.light_text_edge_color(dark, white).equal?(dark), 'authored contrast replaced')
check(capture(light, :pbDrawShadowText, 10, 20, 21, 22, 'plain', white, nil).draws.size == 1,
      'added a shadow to plain text')

check_helper_source(FIXTURE, 'synthetic')
check(BananaScriptCompat.light_text_helpers(FIXTURE.sub('x + 2,y,width', 'x + 3,y,width')) ==
      FIXTURE.sub('x + 2,y,width', 'x + 3,y,width'), 'modified custom renderer should be untouched')
ARGV.each { |path| check_helper_source(File.read(path), File.basename(path)) }

ENV['BANANA_MKXP_FONT_EFFECTS'] = 'original'
check(BananaScriptCompat.reborn_loaded_script_source(FIXTURE, 'Scripts/SpriteWindow.rb') == FIXTURE,
      'original Reborn renderer must remain unchanged')
ENV['BANANA_MKXP_FONT_EFFECTS'] = 'lightweight'
check(BananaScriptCompat.reborn_loaded_script_source(FIXTURE, 'Scripts/SpriteWindow.rb') != FIXTURE,
      'Reborn compatibility loader did not enable thin-outline rendering')
check(BananaScriptCompat.reborn_loaded_script_source(FIXTURE, 'patch/Mods/SpriteWindow.rb') == FIXTURE,
      'Reborn optional mod must not be rewritten')
original_loader = 'eval(File.read("Scripts/Reborn/Bootstrap.rb")); eval(File.read("Scripts/ScriptLoader.rb"))'
compat_loader = original_loader.sub('File.read("Scripts/ScriptLoader.rb")',
  'BananaScriptCompat.reborn_script_loader_source(File.read("Scripts/ScriptLoader.rb"))')
$RGSS_SCRIPTS = [[0, 'Loader', nil, original_loader], [1, 'Loader', nil, compat_loader]]
BananaScriptCompat.light_text_scripts
check($RGSS_SCRIPTS[0][3].include?('BananaScriptCompat.light_text_external_loader'),
      'lightweight should work with the script compatibility option disabled')
check($RGSS_SCRIPTS[1][3] == compat_loader, 'existing Reborn compatibility loader must be preserved')
puts 'Global opt-in, original renderer override, and external script loader passed'
