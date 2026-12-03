#!/bin/bash
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"
if [ "${1:-}" != --inside ]; then
 base="$(realpath "$1")"
 interp=$(sed -n 's/^interpreter //p' /proc/sys/fs/binfmt_misc/qemu-aarch64)
 test -n "$interp"
 exec unshare --mount --pid --fork --mount-proc bash "$0" --inside "$base" "$interp"
fi
base=$2; interp=$3
t=$(mktemp -d /var/tmp/banana-ra-defaults.XXXXXX)
r="$t/root"
mount --make-rprivate /
trap 'umount -R "$r" >/dev/null 2>&1 || :; rm -rf "$t"' EXIT
mkdir -p "$r" "$t/upper" "$t/work"
mount -t overlay overlay -o "lowerdir=$base,upperdir=$t/upper,workdir=$t/work" "$r"
mkdir -p "$r$(dirname "$interp")"
cp -L "$interp" "$r$interp"
while read -r lib; do mkdir -p "$r$(dirname "$lib")"; cp -L "$lib" "$r$lib"; done < <(ldd "$interp" | awk '/=> \//{print $3} /^[[:space:]]*\/.*ld-linux/{print $1}')
mount -t tmpfs tmpfs "$r/data"
mount -t tmpfs tmpfs "$r/run"
mount -t proc proc "$r/proc"
mount --rbind /dev "$r/dev"; mount --make-rslave "$r/dev"
L="$repo/system/rootfs/usr/libexec/banana"
for f in emulator-defaults ra-settings.py ra-settings-launch run-retroarch run-bananafront run-gw run-pico8; do install -m755 "$L/$f" "$r/usr/libexec/banana/$f"; done
mkdir -p "$r/data/banana" "$r/data/retroarch" "$r/run/banana" "$r/data/roms/"{gba,gbc,pico-8,gameandwatch}
touch "$r/data/roms/gba/test.gba" "$r/data/roms/gbc/test.gbc" "$r/data/roms/pico-8/test.p8" "$r/data/roms/gameandwatch/test.zip"
cp "$r/etc/banana/retroarch.cfg" "$r/data/retroarch/retroarch.cfg"
cat > "$r/data/banana/settings.conf" <<'EOF'
ra_frontend = retroarch
ra_shader = off
ra_border = off
ra_audio_latency = 64
ra_vsync = on
language = ko
EOF
cat > "$r/data/banana/emulator-defaults.conf" <<'EOF'
gba.ra_frontend = retroarch
gba.video_monitor_index = 1
gba.video_scale_integer = true
gba.savestate_auto_save = true
gba.ra_audio_latency = 128
gba.ra_vsync = off
gbc.ra_frontend = bananafront
gbc.ra_audio_latency = 32
gbc.ra_shader = lcd
gbc.video_scale_integer = true
gbc.savestate_auto_save = true
gbc.video_monitor_index = 2
pico-8.pico_engine = fake08
pico-8.ra_frontend = retroarch
gameandwatch.audio = off
gameandwatch.artwork = plain
EOF
# Stubs only at the final executable and hardware boundary. Exercise the real launchers.
cat > "$r/usr/libexec/banana/one-panel" <<'EOF'
one_panel_dark() { printf '%s\n' "$1" > /data/panel-test; }
one_panel_restore() { :; }
EOF
cat > "$r/usr/bin/retroarch" <<'EOF'
#!/bin/sh
printf '%s\n' "$@" > /data/ra-args
while [ "$#" -gt 0 ]; do
 if [ "$1" = --appendconfig ]; then
  shift
  oldIFS=$IFS; IFS='|'
  for f in $1; do [ ! -f "$f" ] || cat "$f"; done > /data/ra-append
  IFS=$oldIFS
 fi
 shift
done
# Emulate RetroArch saving runtime override values into its global cfg.
if [ -f /run/banana/retroarch-system.cfg ]; then
 cat /run/banana/retroarch-system.cfg >> /data/retroarch/retroarch.cfg
fi
EOF
cat > "$r/usr/bin/bananafront" <<'EOF'
#!/bin/sh
printf '%s\n' "$@" > /data/bf-args
printf '%s\n' "$BANANA_FACE_LAYOUT" > /data/bf-layout
EOF
cat > "$r/data/roms/pico-8/pico8_64" <<'EOF'
#!/bin/sh
echo official > /data/pico-official
EOF
cat > "$r/usr/bin/mame-gnw" <<'EOF'
#!/bin/sh
case " $* " in *" -listxml "*) echo '<display tag="screen" />' ;; *) printf '%s\n' "$@" > /data/gw-args ;; esac
EOF
printf '#!/bin/sh\nexit 0\n' > "$r/usr/libexec/banana/gw-hotkeys"
chmod 755 "$r/usr/bin/"{retroarch,bananafront,mame-gnw} "$r/data/roms/pico-8/pico8_64" "$r/usr/libexec/banana/gw-hotkeys"
CFG="$r/data/retroarch/retroarch.cfg"
# Set a known global baseline.
sed -i -E '/^(video_monitor_index|video_scale_integer|savestate_auto_save|savestate_auto_load) = /d' "$CFG"
printf 'video_monitor_index = "2"\nvideo_scale_integer = "false"\nsavestate_auto_save = "false"\nsavestate_auto_load = "false"\n' >> "$CFG"
BANANA_SYSTEM=gba chroot "$r" /usr/libexec/banana/run-retroarch gpsp /data/roms/gba/test.gba
grep -Fx 'video_monitor_index = "1"' "$r/data/ra-append"
grep -Fx 'video_scale_integer = "true"' "$r/data/ra-append"
grep -Fx 'savestate_auto_save = "true"' "$r/data/ra-append"
grep -Fx 'savestate_auto_load = "true"' "$r/data/ra-append"
grep -Fx 'bottom' "$r/data/panel-test"
grep -Fx 'video_monitor_index = "2"' "$CFG"
grep -Fx 'video_scale_integer = "false"' "$CFG"
grep -Fx 'savestate_auto_save = "false"' "$CFG"
grep -Fx 'savestate_auto_load = "false"' "$CFG"
! grep -q '^savestate_auto_save = "true"' "$CFG"
echo 'PASS actual RetroArch launcher scoped options and restoration'
BANANA_SYSTEM=gbc chroot "$r" /usr/libexec/banana/run-retroarch gambatte /data/roms/gbc/test.gbc
for v in --resume-save --resume-load --audio-latency 32 --scale integer --shader zfast-lcd; do grep -Fx -- "$v" "$r/data/bf-args"; done
grep -Fx 'top' "$r/data/panel-test"
echo 'PASS actual BananaFront launcher consumes per-system defaults'
BANANA_SYSTEM=pico-8 chroot "$r" /usr/libexec/banana/run-pico8 /data/roms/pico-8/test.p8
test ! -f "$r/data/pico-official"
grep -F fake08_libretro.so "$r/data/ra-args"
echo 'PASS PICO-8 forced Fake-08'
BANANA_SYSTEM=gameandwatch chroot "$r" /usr/libexec/banana/run-gw /data/roms/gameandwatch/test.zip
grep -A1 -Fx -- '-sound' "$r/data/gw-args" | grep -Fx none
grep -A1 -Fx -- '-view' "$r/data/gw-args" | grep -Fx auto
echo 'PASS Game & Watch audio/view defaults'
printf 'ra_swap_ab.gba = on\nface_layout = nintendo\n' >> "$r/data/banana/settings.conf"
BANANA_SYSTEM=gba chroot "$r" /usr/libexec/banana/run-retroarch gpsp /data/roms/gba/test.gba
for pair in a:1 b:0 x:2 y:3; do grep -Fx "input_player1_${pair%:*}_btn = \"${pair#*:}\"" "$r/data/ra-append"; done
printf 'ra_swap_ab.gba = off\nface_layout = xbox\n' >> "$r/data/banana/settings.conf"
BANANA_SYSTEM=gba chroot "$r" /usr/libexec/banana/run-retroarch gpsp /data/roms/gba/test.gba
for pair in a:0 b:1 x:3 y:2; do grep -Fx "input_player1_${pair%:*}_btn = \"${pair#*:}\"" "$r/data/ra-append"; done
BANANA_SYSTEM=gbc chroot "$r" /usr/libexec/banana/run-retroarch gambatte /data/roms/gbc/test.gbc
grep -Fx xbox "$r/data/bf-layout"
printf 'face_layout = individual\n' >> "$r/data/banana/settings.conf"
BANANA_SYSTEM=gbc chroot "$r" /usr/libexec/banana/run-retroarch gambatte /data/roms/gbc/test.gbc
grep -Fx individual "$r/data/bf-layout"
echo 'PASS forced Nintendo/Xbox A/B and X/Y override and individual fallback'

# Native profile consumer checks use the real ARM64 Python/helper and real launchers.
cat >> "$r/usr/bin/bananafront" <<'EOF'
printf '%s\n' "$BANANAFRONT_DATA" > /data/bf-data
printf '%s\n' "${ra_btn_r2:-}" > /data/bf-r2
printf '%s\n' "${BANANA_RA_GAMEPAD_MAP:-}" > /data/bf-map
EOF
chroot "$r" /usr/bin/python3 - <<'PY'
import importlib.util,types,json
from pathlib import Path
p='/usr/libexec/banana/ra-settings.py'
spec=importlib.util.spec_from_file_location('native',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def settings(system,core,game=''):
 return m.Settings(types.SimpleNamespace(data='/data/banana',system=system,core=core,game=game,systems='/run/banana/systems.conf',language='ko'))
d=settings('gba','gpsp')
choice=next(o for o in d.options() if o['origin']=='core' and len(o['values'])>1)
key=choice['key'];a,b=choice['values'][0][0],choice['values'][1][0]
d.edit(key,a)
g=settings('gba','gpsp','/data/roms/gba/test.gba')
g.edit(key,b)
for k,v in [('ra.audio_latency','64'),('ra.video_scale_integer','false'),('ra.savestate_auto_save','false'),('ra.savestate_auto_load','false'),('ra.ra_shader','sharp'),('map.input_player1_btn_b','8'),('job.ra_btn_r2','save')]:
 g.edit(k,v)
Path('/data/native-expected.json').write_text(json.dumps({'name':g.name,'key':key[5:],'value':b}))
other=settings('gba','gpsp','/data/roms/gba/other.gba')
assert next(o for o in other.view()['options'] if o['key']==key)['current']==a
bf=settings('gbc','gambatte','/data/roms/gbc/test.gbc')
for k,v in [('ra.audio_latency','64'),('ra.video_scale_integer','false'),('ra.savestate_auto_save','false'),('ra.savestate_auto_load','true'),('ra.ra_shader','sharp'),('job.ra_btn_r2','save'),('map.input_player1_btn_a','0'),('map.input_player1_btn_b','8'),('map.input_player1_btn_up','7')]:
 bf.edit(k,v)
# Snapshot native files after legacy migrations; profile editing must not change them.
import hashlib
files={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in Path('/data/retroarch').rglob('*') if p.is_file()}
Path('/data/native-before.json').write_text(json.dumps(files))
Path('/data/native-cfg-before.json').write_text(json.dumps(m.read_cfg(Path('/data/retroarch/retroarch.cfg'))))
PY
BANANA_SYSTEM=gba chroot "$r" /usr/libexec/banana/run-retroarch gpsp /data/roms/gba/test.gba
chroot "$r" /usr/bin/python3 - <<'PY'
from pathlib import Path
import json,importlib.util
sp=importlib.util.spec_from_file_location('native','/usr/libexec/banana/ra-settings.py');m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
front=m.read_cfg(Path('/data/ra-append'))
assert front['audio_latency']=='64',front
assert front['video_scale_integer']=='false'
assert front['savestate_auto_save']=='false'
assert front['savestate_auto_load']=='false'
assert front['config_save_on_exit']=='false'
e=json.loads(Path('/data/native-expected.json').read_text())
c=Path(front['rgui_config_directory'])/e['name']
assert m.read_cfg(c/'test.opt')[e['key']]==e['value']
assert m.read_cfg(c/'test.cfg')['audio_latency']=='64'
r=Path(front['input_remapping_directory'])/e['name']/'test.rmp'
assert m.read_cfg(r)['input_player1_btn_b']=='8'
print('PASS native RA profile: core/game precedence, audio, scaling, states, remap and no global save')
PY
BANANA_SYSTEM=gbc chroot "$r" /usr/libexec/banana/run-retroarch gambatte /data/roms/gbc/test.gbc
chroot "$r" /usr/bin/python3 - <<'PY'
from pathlib import Path
import importlib.util
sp=importlib.util.spec_from_file_location('native','/usr/libexec/banana/ra-settings.py');m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
a=Path('/data/bf-args').read_text().splitlines()
assert a[a.index('--audio-latency')+1]=='64',a
assert '--resume-load' in a and '--resume-save' not in a,a
assert '--scale' not in a,a
assert a[a.index('--shader')+1]=='sharp-bilinear',a
assert '/run/banana/ra-profile-' in a[a.index('--config')+1],a
d=Path(Path('/data/bf-data').read_text().strip())
assert m.read_cfg(d/'picture.conf')['scale.gbc']=='fit'
assert Path('/data/bf-r2').read_text().strip()=='save'
assert Path('/data/bf-map').read_text().strip()=='8,1,2,3,7,5,6,7,0,9,10,11,12,13,14,15'
print('PASS native BananaFront profile: scoped .opt, independent save/load, audio, shader, scale and button action')
PY
# Wake from timed sleep must resume even when ordinary auto-load is disabled.
printf '%s\n' /data/roms/gba/test.gba > "$r/run/banana/resume-once"
BANANA_SYSTEM=gba chroot "$r" /usr/libexec/banana/run-retroarch gpsp /data/roms/gba/test.gba
chroot "$r" /usr/bin/python3 - <<'PY'
from pathlib import Path
import json,hashlib,importlib.util
sp=importlib.util.spec_from_file_location('native','/usr/libexec/banana/ra-settings.py');m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
f=m.read_cfg(Path('/data/ra-append'));e=json.loads(Path('/data/native-expected.json').read_text())
assert f['savestate_auto_load']=='true'
assert m.read_cfg(Path(f['rgui_config_directory'])/e['name']/'test.cfg')['savestate_auto_load']=='true'
assert not Path('/run/banana/resume-once').exists()
for file,sha in json.loads(Path('/data/native-before.json').read_text()).items():
 if file=='/data/retroarch/retroarch.cfg':
  before=json.loads(Path('/data/native-cfg-before.json').read_text());after=m.read_cfg(Path(file))
  changes={k:[before.get(k),after.get(k)] for k in set(before)|set(after) if before.get(k)!=after.get(k)}
  print('global cfg value changes:',changes)
  assert not changes,changes
 else: assert hashlib.sha256(Path(file).read_bytes()).hexdigest()==sha,file
print('PASS resume-once, all global cfg values and byte-for-byte core cfg/opt/rmp preservation')
PY
