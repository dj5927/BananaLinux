"""Generate legally synthetic PSP container and list fixtures for psp-icon-test.cpp."""
import sys,struct,zlib
from pathlib import Path
p=Path(sys.argv[1]); S=2048
def png(w,h,color):
    def chunk(t,d):
        return struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+color*w)*h))+chunk(b'IEND',b'')
picture=png(144,80,b'\xf3\x36\x91')
(p/'icon.png').write_bytes(picture)
def record(sector,size,name,flag):
    return bytes([33+len(name)+(1 if len(name)%2==0 else 0),0])+struct.pack('<I',sector)+struct.pack('>I',sector)+struct.pack('<I',size)+struct.pack('>I',size)+bytes(7)+bytes([flag,0,0])+b'\1\0\0\1'+bytes([len(name)])+name+bytes(1 if len(name)%2==0 else 0)
iso=bytearray(S*25)
def put(n,data): iso[n*S:n*S+len(data)]=data
pvd=bytearray(S);pvd[:7]=b'\1CD001\1';pvd[128:132]=b'\0\x08\x08\0';pvd[156:190]=record(20,S,b'\0',2);put(16,pvd)
put(17,b'\xffCD001\1')
put(20,record(20,S,b'\0',2)+record(20,S,b'\1',2)+record(21,S,b'PSP_GAME',2))
def sfo(disc=b"ULUS12345\0"):
    key=b"DISC_ID\0"
    return struct.pack("<4sIIII",b"\0PSF",0x101,36,36+len(key),1)+struct.pack("<HHIII",0,0x0204,len(disc),len(disc),0)+key+disc
param=sfo()
put(21,record(21,S,b'\0',2)+record(20,S,b'\1',2)+record(22,len(picture),b'icon0.png;1',0)+record(23,len(param),b'param.sfo;1',0))
put(23,param)
put(22,picture)
def cso(plain=False):
    frames=[iso[i:i+S] for i in range(0,len(iso),S)]
    index=[]; data=b'';off=24+(len(frames)+1)*4
    for i,f in enumerate(frames):
        raw=plain or i==16
        z=zlib.compressobj(wbits=-15)
        b=f if raw else z.compress(f)+z.flush()
        index.append(off+len(data)|(0x80000000 if raw else 0))
        data+=b
    index.append(off+len(data))
    return struct.pack('<4sIQIBBH',b'CISO',24,len(iso),S,1,0,0)+struct.pack('<'+'I'*len(index),*index)+data
def pbp(img,off=None,metadata=param):
    start=40+len(metadata)
    end=start+len(img) if off is None else off
    return struct.pack('<4sIIIIIIIII',b'\0PBP',0x10000,40,start,*([end]*6))+metadata+img
for name,b in {
 '01-게임.iso':iso,'02-compressed.cso':cso(),'03-package.pbp':pbp(picture),'04-plain.cso':cso(True),
 '05-truncated.iso':iso[:23*S][:22*S+10], '06-missing.iso':iso[:21*S]+bytes(S)+iso[22*S:],
 '07-overlap.pbp':pbp(picture,32), '08-bad-index.cso':cso()[:24+4*16]+bytes(8)+cso()[24+4*18:],
 '11-unsafe-id.pbp':pbp(picture,metadata=sfo(b'../XYZ\0')), '09-bad.png.pbp':pbp(bytes(80)), '10-oversize.pbp':pbp(png(513,80,b'\xf3\x36\x91')),
}.items(): (p/name).write_bytes(b)
roms=p/'roms'/'psp';roms.mkdir(parents=True,exist_ok=True)
(roms/'01 내장 아이콘.iso').write_bytes(iso)
(roms/'02 이미지 우선.pbp').write_bytes(pbp(picture))
(roms/'03 아이콘 없음.pbp').write_bytes(pbp(bytes(80)))
(roms/'custom.png').write_bytes(png(144,80,b'\x13\xef\x21'))
(roms/'gamelist.xml').write_text('<gameList><game><path>./02 이미지 우선.pbp</path><image>./custom.png</image></game></gameList>')
(p/'systems.conf').write_text('[psp]\nname = PlayStation Portable\nmaker = Sony\next = iso cso chd pbp\nrun = true\n')
(p/'data').mkdir(exist_ok=True)
