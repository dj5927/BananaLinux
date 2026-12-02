from pathlib import Path
import shutil,subprocess,hashlib,json
W=Path('/home/banana-builder/dscore-ff2');p=W/'baseline/previous-build-stripped';shutil.copy2(W/'baseline/previous_build',p)
subprocess.run(['aarch64-linux-gnu-strip','--strip-unneeded',str(p)],check=True)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
result={'published95':sha(W/'baseline/published95'),'previous_build_stripped':sha(p),'same':p.read_bytes()==(W/'baseline/published95').read_bytes()}
assert result['same'],result
(W/'baseline/BUILD-BASELINE.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
