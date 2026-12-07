set -euo pipefail
out=/mnt/d/GPT/BananaOS-refresh-sa
kor="$out/kor"
src=$(cat "$kor/BUILD-DIR")
cd "$src"
test -s "$kor/006-banana-grim-korean-tinygl.patch"
grep -Fq "READY: Korean ScummVM executable" "$kor/FINAL-PERSIST-OUT.log"
grep -Eq "^[[:space:]]*LINK[[:space:]]+scummvm" "$kor/FINAL-BUILD.log"
host=/home/banana-builder/banana-v060-integration/output-config-check/rgds/host
stg=$(mktemp -d /var/tmp/banana-sa-scumm-stage.XXXXXX)
test -x ./scummvm
make install DESTDIR="$stg" > "$kor/INSTALL.log" 2>&1
"$host/bin/aarch64-linux-strip" --strip-unneeded "$stg/usr/bin/scummvm"
qemu=$(command -v qemu-aarch64)
qa=$(mktemp -d /var/tmp/banana-sa-scumm-qa.XXXXXX)
game="$out/test-lure/lure"
test -d "$game"
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy HOME="$qa"
for root in /var/tmp/banana-perfect-rgds.94vXNO/root /var/tmp/banana-perfect-rgds-plus.2v0jbD/root; do
  board=$(cat "$root/etc/banana/board")
  g="$qa/$board"
  mkdir -p "$g/save"
  "$qemu" -L "$root" "$stg/usr/bin/scummvm" --version | tee "$g/version.log"
  grep -q 'ScummVM 2026.4.0' "$g/version.log"
  "$qemu" -L "$root" "$stg/usr/bin/scummvm" --list-engines > "$g/engines.log"
  grep -q "^lure" "$g/engines.log"
  for engine in scumm ags sci ultima lastexpress grim; do grep -E "^$engine[[:space:]]" "$g/engines.log"; done
  grep -iw "MP3" "$g/version.log"
  "$qemu" -L "$root" "$stg/usr/bin/scummvm" --config="$g/scummvm.ini" --savepath="$g/save" --path="$game" --detect > "$g/detect.log" 2>&1
  grep -iq 'lure' "$g/detect.log"
  # No display lease is present in user-mode QEMU. A dummy SDL run still covers
  # initialization, sound assets and the main loop without touching user saves.
  set +e
  timeout 12s "$qemu" -L "$root" "$stg/usr/bin/scummvm" --config="$g/scummvm.ini" --savepath="$g/save" --path="$game" --extrapath="$stg/usr/share/scummvm" --themepath="$stg/usr/share/scummvm" --auto-detect > "$g/runtime.log" 2>&1
  rc=$?
  set -e
  if ! [ "$rc" = 124 ]; then cat "$g/runtime.log"; exit 1; fi
  if grep -Ei 'cannot open|segmentation fault|error:|aborted' "$g/runtime.log"; then exit 1; fi
  printf 'PASS %s: version, available engines, legitimate game identification and continuous dummy playback\n' "$board"
done
cp -r "$qa" "$kor/QA"
tar -czf "$kor/ScummVM-2026.4.0-BananaOS-Korean-arm64-component.tar.gz" -C "$stg" usr
sha256sum "$kor/ScummVM-2026.4.0-BananaOS-Korean-arm64-component.tar.gz"
du -sh "$stg"
