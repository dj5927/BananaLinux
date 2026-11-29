from pathlib import Path
import hashlib,json,struct,sys
o=Path(sys.argv[1]).resolve()
report={}
for mode in ('old','canonical'):
 p=o/(mode+'.vhd')
 before=json.loads((p.parent/(mode+'-before.json')).read_text())
 with p.open('rb') as f:
  f.seek(512);h=f.read(512)
  fields={k:struct.unpack_from('<Q',h,offset)[0] for k,offset in [('first_usable',40),('array_lba',72),('backup_lba',32)]}
  f.seek(32768);digest=hashlib.sha256(f.read(16777216-32768)).hexdigest()
 fields['loader_unchanged']=digest==before['loader_sha256']
 report[mode]=fields
print(json.dumps(report,indent=2))
(o/'results.json').write_text(json.dumps(report,indent=2))
assert report['canonical']['first_usable']==34 and report['canonical']['array_lba']==2 and report['canonical']['loader_unchanged']
