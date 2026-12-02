from pathlib import Path
import subprocess,hashlib,json,shutil,tempfile
W=Path('/home/banana-builder/dscore-ff2');SRC=W/'source';O=Path('/mnt/d/GPT/3ds skull/BananaOS-DSCore-FF2');A=O/'release-assets'
base=json.loads((W/'baseline/BASELINE.json').read_text())['baseline_engine']
paths=subprocess.check_output(['git','-C',str(SRC),'diff','--name-only',base,'HEAD'],text=True).splitlines()
assert len(paths)==8 and all(n.endswith(('.cpp','.h')) for n in paths),paths
check=Path(tempfile.mkdtemp(prefix='source-patch-check-',dir=W))
base_files=set(subprocess.check_output(['git','-C',str(SRC),'ls-tree','-r','--name-only',base],text=True).splitlines())
for n in paths:
 if n not in base_files:continue
 p=check/n;p.parent.mkdir(parents=True,exist_ok=True)
 p.write_bytes(subprocess.check_output(['git','-C',str(SRC),'show',base+':'+n]))
for args in (['--check'],[]):subprocess.run(['git','apply',*args,str(A/'dscore-ff2.patch')],cwd=check,check=True)
for n in paths:assert (check/n).read_bytes()==(SRC/n).read_bytes(),n
for args in (['--check'],[]):subprocess.run(['git','apply',*args,str(A/'dscore-ff2-reverse.patch')],cwd=check,check=True)
for n in paths:
 if n in base_files:assert (check/n).read_bytes()==subprocess.check_output(['git','-C',str(SRC),'show',base+':'+n]),n
 else:assert not (check/n).exists(),n
result={'base':base,'engine':subprocess.check_output(['git','-C',str(SRC),'rev-parse','HEAD'],text=True).strip(),'paths':paths,'forward_bytes_exact':True,'reverse_bytes_exact':True}
(W/'qa/SOURCE-PATCH-PASSED.json').write_text(json.dumps(result,indent=2)+'\n')
shutil.copyfile(W/'qa/SOURCE-PATCH-PASSED.json',A/'SOURCE-PATCH-PASSED.json')
shutil.copyfile(W/'qa/STATE-COMPAT-PASSED.json',A/'STATE-COMPAT-PASSED.json')
print(json.dumps(result),flush=True)
