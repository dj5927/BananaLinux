from pathlib import Path
import os,subprocess,json,hashlib,time
W=Path('/home/banana-builder/banana-v97-work');S=Path('/home/banana-builder/banana-3ds-v97-source')
B=Path('/home/banana-builder/banana-3ds-v97-build');Q=W/'qa/3ds';Q.mkdir(parents=True,exist_ok=True)
old=Path('/home/banana-builder/banana-3ds-opt1/source/tests/banana-opt1/configure-build.py').read_text()
old=old.replace("SRC=BASE/'source';BUILD=BASE/'build-arm64'", "SRC=Path("+repr(str(S))+");BUILD=Path("+repr(str(B))+")")
old=old.replace("OUT=Path('/mnt/d/GPT/3ds skull/BananaOS-3DS-v93-opt1')", "OUT=Path("+repr(str(Q))+")")
old=old.replace("'-j','6'", "'-j','4'")
script=Q/'configure-build.py';script.write_text(old)
with (Q/'build.log').open('w') as log:subprocess.run(['python3',str(script)],stdout=log,stderr=log,check=True)
binary=B/'bin/Release/skull-sa';out=Q/'azahar-v97';out.write_bytes(binary.read_bytes());out.chmod(0o755)
result={'size':out.stat().st_size,'sha256':hashlib.file_digest(out.open('rb'),'sha256').hexdigest(),'binary':str(out),'finished':time.time()}
(Q/'BUILD-PASSED.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
