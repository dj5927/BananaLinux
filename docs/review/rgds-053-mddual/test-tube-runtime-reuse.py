from pathlib import Path
import tempfile,importlib.util,hashlib,tarfile,io
s=Path(__file__).with_name('runtime_seed.py')
spec=importlib.util.spec_from_file_location('seed',s);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
for board in ('rgds','rgds-plus'):
 for version in ('0.8.0.49','0.8.0.50','0.8.0.51','0.8.0.52','0.8.0.53'):
  with tempfile.TemporaryDirectory() as td:
   b=Path(td);(b/'updates').mkdir()
   stem=f'banana-{board}-{version}.update';pin={}
   with tarfile.open(b/'updates'/(stem+'.tar'),'w') as a:
    for k,ext in [('image','squashfs'),('tree','verity')]:
     data=b'test runtime '+ext.encode();name='tube-rgds-runtime-candidate.'+ext
     pin[k]={'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
     t=tarfile.TarInfo(stem+'/'+name);t.size=len(data);a.addfile(t,io.BytesIO(data))
   m.provision(b,board,version,pin)
   for k,ext in [('image','squashfs'),('tree','verity')]:
    f=b/'tube-runtime-0.8.0.49'/('tube-rgds-runtime-candidate.'+ext)
    assert hashlib.sha256(f.read_bytes()).hexdigest()==pin[k]['sha256']
   (b/'updates'/(stem+'.tar')).unlink()
   m.provision(b,board,version,pin)
   assert not (b/'tube-runtime-0.8.0.50').exists()
   print(board,version,'fresh + reuse PASS')
