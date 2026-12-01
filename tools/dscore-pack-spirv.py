#!/usr/bin/env python3
"""Generate Buildroot SPIR-V inputs after upstream glslang/spirv-val validation."""
import base64,hashlib,json,sys,zlib
from pathlib import Path
src,generated,out=map(Path,sys.argv[1:])
build=json.loads((generated/'build.json').read_text())
vk=Path('src/core/gpu/vk')
sdl=Path('src/frontend/sdl/shaders')
def sha(data):return hashlib.sha256(data).hexdigest()
inputs={str(vk/p):d for p,d in build['inputs'].items() if p!='recipe'}
inputs[str(sdl/'present.comp')]=sha((src/sdl/'present.comp').read_bytes())
files={}
for path,f in [(vk/'shaders'/n, generated/n) for n in build['files']]+[(sdl/'present.spv',src/sdl/'present.spv')]:
    data=f.read_bytes()
    if f.parent==generated:assert sha(data)==build['files'][f.name]
    files[str(path)]={'sha256':sha(data),'zlib':base64.b64encode(zlib.compress(data,9)).decode('ascii')}
out.write_text(json.dumps(dict(inputs=inputs,files=files,compiler=build['compiler']),indent=2)+'\n',encoding='ascii')
