from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
import sys
font=ImageFont.truetype(sys.argv[1],16,index=int(sys.argv[2]))
chars="일시정지 계속하기 배속 음소거 소리켜기 저장 슬롯 불러오기 설정 화면캡처 게임대기 중 실행없음 먼저 재생 사용불가 빈 는 비어있 두번눌러 덮어쓰기 완료 실패 빠른 보조 이전다음 선택"+"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ +-.:/%<>"
target=Path(sys.argv[3])
with target.open("w") as o:
 o.write("// Generated from Noto Sans CJK KR (SIL OFL 1.1). Regenerate with make-dashboard-glyphs.py.\n")
 o.write("struct KoreanGlyph { unsigned codepoint; unsigned short rows[20]; };\nstatic constexpr KoreanGlyph koreanGlyphs[]={\n")
 for c in sorted(set(chars)):
  im=Image.new("L",(16,20))
  ImageDraw.Draw(im).text((8,10),c,font=font,anchor="mm",fill=255)
  rows=[sum(1<<x for x in range(16) if im.getpixel((x,y))>=96) for y in range(20)]
  o.write(" {0x%04x,{%s}},\n"%(ord(c),",".join(hex(x) for x in rows)))
 o.write("};\n")
