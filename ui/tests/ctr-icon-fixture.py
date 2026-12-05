"""Generate synthetic fixtures, without ROM data from commercial games."""
from pathlib import Path
import struct
import sys

p = Path(sys.argv[1])
p.mkdir(parents=True, exist_ok=True)
smdh = bytearray(0x36C0)
smdh[:4] = b'SMDH'
for y in range(48):
    for x in range(48):
        tile = (y//8*6 + x//8)*64
        morton = sum(((x>>b&1)<<(2*b)) | ((y>>b&1)<<(2*b+1)) for b in range(3))
        color = (0xF800, 0x07E0, 0x001F, 0xF800, 0x001F, 0x07E0)[(y+2*x)%6]
        struct.pack_into('<H', smdh, 0x24C0 + (tile+morton)*2, color)

def save(name, data):
    (p/name).write_bytes(data)

def u(buf, off, *v):
    struct.pack_into('<'+'I'*len(v), buf, off, *v)

ncch = bytearray(0x4000)
ncch[0x100:0x104] = b'NCCH'
u(ncch, 0x104, len(ncch)//512)
ncch[0x18F] = 4
u(ncch, 0x1A0, 1, 31)
ncch[0x200:0x208] = b'icon\0\0\0\0'
u(ncch, 0x208, 16, len(smdh))
ncch[0x410:0x410+len(smdh)] = smdh
save('game.cxi', ncch)

ncsd = bytearray(0x800)
ncsd[0x100:0x104] = b'NCSD'
u(ncsd, 0x120, 4, len(ncch)//512)
save('game.3ds', ncsd+ncch)
save('game.cci', ncsd+ncch)
u(ncsd, 0x124, 1)
save('short-partition.3ds', ncsd+ncch)
bad = ncch[:]
bad[0x18F] = 0
save('encrypted.cxi', bad)
bad = ncch[:]
u(bad, 0x208, 0xFFFFFFF0, len(smdh))
save('bad-icon-offset.cxi', bad)

hb = bytearray(0x40)
hb[:4] = b'3DSX'
struct.pack_into('<H', hb, 4, 0x2C)
u(hb, 0x20, len(hb), len(smdh))
save('game.3dsx', hb+smdh)
save('truncated.3dsx', hb+smdh[:-1])

cia = bytearray(0x2100)
# Use unaligned section lengths so the parser must account for padding.
u(cia, 0, 0x2020, 0, 3, 1, 3, 0x400+len(smdh), 0, 0)
save('game.cia', cia+b'\0'*0x400+smdh)
bad = cia[:]
u(bad, 24, 0xFFFFFFFF, 0xFFFFFFFF)
save('bad-content.cia', bad+b'\0'*0x400+smdh)
u(cia, 20, 0, len(ncch), 0)
save('no-meta.cia', cia+ncch)
save('junk.3ds', bytes(0x4000))
