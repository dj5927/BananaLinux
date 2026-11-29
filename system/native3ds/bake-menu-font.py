from pathlib import Path
import json, struct, sys
sys.path.insert(0, str(Path(__file__).resolve().parent/'python-tools'))
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont

root = Path(__file__).resolve().parent
ttf = Path(sys.argv[1]) if len(sys.argv)>1 else root.parents[1]/'ui/assets/rnds/fonts/fusion-pixel-12px-proportional-zh_hans.ttf'
dest = Path(sys.argv[2]) if len(sys.argv)>2 else root/'generated'
dest.mkdir(parents=True,exist_ok=True)
cmap = TTFont(ttf).getBestCmap()
requested = set(range(32, 127)) | set(range(160, 256)) | set(range(0xac00, 0xd7a4)) | set(range(0x3131, 0x318f))
extra = '°←→↑↓·…□'
chars = sorted({chr(c) for c in requested if c in cmap} | set(extra))
ui = ''.join(json.loads((root/'ko-menu.json').read_text(encoding='utf-8')).values())
missing = sorted({c for c in ui if ord(c)>127 and ord(c) not in cmap})
assert not missing, f'Missing UI glyphs: {missing}'
fonts = [ImageFont.truetype(str(ttf), n) for n in (15, 13)]
width = 2048
placed, x, y, row = [], 1, 1, 0
for font in fonts:
    glyphs=[]
    for char in chars:
        left, top, right, bottom=font.getbbox(char, anchor='ls')
        w,h=max(0,right-left),max(0,bottom-top)
        if x+w+1>width: x,y,row=1,y+row+1,0
        glyphs.append((char,x,y,w,h,left,top,round(font.getlength(char))))
        x,row=x+w+1,max(row,h)
    placed.append(glyphs)
height=y+row+1
assert height <= 8192
atlas=Image.new('L',(width,height),0)
draw=ImageDraw.Draw(atlas)
out=bytearray(b'PNF1'+struct.pack('<HHH',width,height,len(fonts)))
for font,size,glyphs in zip(fonts,(15,13),placed):
    ascent,descent=font.getmetrics()
    out+=struct.pack('<HHHH',size,ascent+descent,ascent,len(glyphs))
    for char,gx,gy,w,h,left,top,advance in glyphs:
        if w and h: draw.text((gx-left,gy-top),char,font=font,fill=255,anchor='ls')
        out+=struct.pack('<IHHHHhhH',ord(char),gx,gy,w,h,left,top,advance)
out+=atlas.tobytes()
(dest/'menu-ko.font').write_bytes(out)
logo=Image.new('L',(170,28),0)
ImageDraw.Draw(logo).text((4,4),'3DS NATIVE',font=fonts[0],fill=255)
(dest/'mono.alpha').write_bytes(struct.pack('<HH',170,28)+logo.tobytes())
print(json.dumps({'glyphs_per_face':len(chars),'hangul_syllables':sum(0xac00<=ord(c)<=0xd7a3 for c in chars),'atlas':[width,height],'bytes':len(out),'missing_ui_glyphs':len(missing)}))
