from pathlib import Path
import subprocess,shutil,struct
W=Path('/home/banana-builder/dscore-ff2');ROOT=W/'source';SRC=ROOT/'bench/ds';O=W/'qa/3d-probe';O.mkdir(exist_ok=True)
clang=shutil.which('clang');lld=shutil.which('ld.lld')
if not lld:
 candidates=list(Path('/usr/lib').glob('llvm-*/bin/ld.lld'))+[Path('/usr/local/swift/usr/bin/ld.lld')];lld=next((str(p) for p in candidates if p.is_file()),None)
assert clang and lld,'clang and ld.lld required'
def run(a):subprocess.run(list(map(str,a)),check=True)
def build(cpu,at,source,start,tag):
 flags=['-target','arm-none-eabi','-mcpu='+cpu,'-mfloat-abi=soft','-marm','-O2','-std=gnu11','-ffreestanding','-fno-builtin','-fno-unwind-tables','-fno-asynchronous-unwind-tables','-I'+str(SRC)]
 run([clang,*flags,'-c',source,'-o',O/(tag+'.o')]);run([clang,*flags,'-c',start,'-o',O/(tag+'-start.o')])
 script=O/(tag+'.ld');script.write_text('ENTRY(_start)\nSECTIONS { . = '+hex(at)+'; .text : { *(.text.start) *(.text*) } .rodata : { *(.rodata*) } .data : { *(.data*) } . = ALIGN(4); __bss_start = .; .bss : { *(.bss*) *(COMMON) } . = ALIGN(4); __bss_end = .; /DISCARD/ : { *(.ARM.exidx*) *(.ARM.attributes) *(.comment) } }\n')
 elf=O/(tag+'.elf');run([lld,'-T',script,O/(tag+'-start.o'),O/(tag+'.o'),'-o',elf]);data=elf.read_bytes()
 phoff=struct.unpack_from('<I',data,28)[0];ents,num=struct.unpack_from('<HH',data,42);out=bytearray()
 for i in range(num):
  typ,off,va,pa,size,mem,flags,align=struct.unpack_from('<8I',data,phoff+i*ents)
  if typ==1 and size:
   end=pa-at+size
   if len(out)<end:out.extend(bytes(end-len(out)))
   out[pa-at:end]=data[off:off+size]
 return out
a9=build('arm946e-s',0x02000000,W/'three-d-probe.c',SRC/'start9.s','arm9');a7=build('arm7tdmi',0x03800000,SRC/'arm7.c',SRC/'start7.s','arm7')
o9=0x8000;o7=(o9+len(a9)+0xFFF)&~0xFFF;rom=bytearray(o7+len(a7));rom[:12]=b'RGDS IMPECC ';rom[12:16]=b'RGIM';rom[16:18]=b'00'
struct.pack_into('<4I',rom,0x20,o9,0x02000000,0x02000000,len(a9));struct.pack_into('<4I',rom,0x30,o7,0x03800000,0x03800000,len(a7));rom[o9:o9+len(a9)]=a9;rom[o7:o7+len(a7)]=a7;struct.pack_into('<2I',rom,0x80,len(rom),0x4000)
def crc(data):
 v=0xFFFF
 for b in data:
  v^=b
  for _ in range(8):v=(v>>1)^(0xA001 if v&1 else 0)
 return v
struct.pack_into('<H',rom,0x15C,crc(rom[0xC0:0x15C]));struct.pack_into('<H',rom,0x15E,crc(rom[:0x15E]));(O/'input3d.nds').write_bytes(rom);print('3D96-quad + native capture +16-voice homebrew ROM',len(rom),flush=True)
