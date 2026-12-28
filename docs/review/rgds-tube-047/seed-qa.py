import hashlib,importlib.util,json,tempfile,sys,os
from pathlib import Path
P=Path('/root/tube47-finish-20261229');b=sys.argv[1];root=P/('readback-'+b);p=root/'usr/libexec/banana/tube/runtime_seed.py'
spec=importlib.util.spec_from_file_location('runtime_seed',p);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
pin=json.loads((root/'etc/banana/tube-runtime-pin.json').read_text())
with tempfile.TemporaryDirectory(dir=P) as tmp:
 base=Path(tmp);(base/'updates').symlink_to(Path('/mnt/g/RGDS-Tube-AIO-0.8.0.47'))
 old=base/'tube-runtime-0.8.0.46';old.mkdir();(old/'preserve').write_bytes(b'old runtime untouched')
 module.provision(base,b,'0.8.0.47',pin)
 for k,e in [('image','squashfs'),('tree','verity')]:
  f=base/('tube-runtime-0.8.0.47/tube-rgds-runtime-candidate.'+e)
  with f.open('rb') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==pin[k]['sha256']
 module.provision(base,b,'0.8.0.47',pin)
 assert (old/'preserve').read_bytes()==b'old runtime untouched'
 try:module.provision(base,b,'0.8.0.46',pin)
 except ValueError:pass
 else:raise AssertionError('wrong version accepted')
 print('SEED_PASS',b)
