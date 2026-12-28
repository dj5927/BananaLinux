set -eu
cd /root/tube46
Q=/home/rgdsqa/tube46-ota
D=/mnt/g/RGDS-Tube-AIO-0.8.0.46
mkdir -p "$Q"
cp /home/rgdsqa/easyrpg-045-ota-qa-20261229/extlinux.conf.in "$Q/"
sed s/0.8.0.44/0.8.0.45/g /home/rgdsqa/easyrpg-045-ota-qa-20261229/ota-ab.py >"$Q/ota-ab.py"
b=$1
cp /root/rgds0445-easyrpg-20261229/readback-$b/usr/libexec/banana/update "$Q/update-$b"
chown rgdsqa: "$Q"
while ! test -f pack-$b.status;do sleep 4;done
test "$(cat pack-$b.status)" = 0
cp banana-$b-0.8.0.46.update.tar "$Q/"
python3 - "$b" <<'PY'
import json,sys,os,tempfile,hashlib
from pathlib import Path
from runtime_seed import provision
b=sys.argv[1]
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    (base/'updates').symlink_to(Path.cwd())
    pin=json.loads(Path('readback-'+b+'/etc/banana/tube-runtime-pin.json').read_text())
    provision(base,b,'0.8.0.46',pin)
    provision(base,b,'0.8.0.46',pin)
    for kind,ext in [('image','squashfs'),('tree','verity')]:
        with (base/('tube-runtime-0.8.0.46/tube-rgds-runtime-candidate.'+ext)).open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==pin[kind]['sha256']
    print('RUNTIME OK',b)
PY
cd "$Q"
runuser -u rgdsqa -- python3 ota-ab.py update-$b extlinux.conf.in "$Q/banana-$b-0.8.0.46.update.tar" $b "$(cut -d' ' -f1 "$D/SHA256SUMS-512-$b.txt")"
