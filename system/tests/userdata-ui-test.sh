#!/bin/bash
set -euo pipefail
if [ "${1:-}" != --inside ]; then
 base=$(realpath "$1")
 interp=$(sed -n 's/^interpreter //p' /proc/sys/fs/binfmt_misc/qemu-aarch64)
 exec unshare --mount --pid --fork --mount-proc bash "$0" --inside "$base" "$interp"
fi
base=$2; interp=$3
t=$(mktemp -d /var/tmp/banana-userdata-ui.XXXXXX)
r="$t/root"
mount --make-rprivate /
trap 'umount -R "$r" >/dev/null 2>&1 || :; rm -rf "$t"' EXIT
mkdir -p "$r" "$t/upper" "$t/work"
mount -t overlay overlay -o "lowerdir=$base,upperdir=$t/upper,workdir=$t/work" "$r"
mkdir -p "$r$(dirname "$interp")"
cp -L "$interp" "$r$interp"
while read -r lib; do mkdir -p "$r$(dirname "$lib")"; cp -L "$lib" "$r$lib"; done < <(ldd "$interp" | awk '/=> \//{print $3} /^[[:space:]]*\/.*ld-linux/{print $1}')
# QEMU loads the host unwinder lazily when a worker thread exits (not listed by ldd).
hostgcc=/lib/x86_64-linux-gnu/libgcc_s.so.1
mkdir -p "$r$(dirname "$hostgcc")"; cp -L "$hostgcc" "$r$hostgcc"
mount -t tmpfs tmpfs "$r/data"
mount -t tmpfs tmpfs "$r/run"
mount -t proc proc "$r/proc"
mount --rbind /dev "$r/dev"; mount --make-rslave "$r/dev"
mkdir -p "$r/run/banana" "$r/data/banana" "$r/tmp/userdata-shots"
cp "$r/etc/banana/settings.conf" "$r/data/banana/settings.conf"
chroot "$r" /bin/sh -c 'for t in dd sfdisk partx mkfs.exfat mount umount mountpoint blockdev sync; do command -v "$t" || exit 1; done'
chroot "$r" /bin/sh -c 'mkdir -p /tmp/cp-a /tmp/cp-b; echo old > /tmp/cp-a/save; echo keep > /tmp/cp-b/save; cp -Rn /tmp/cp-a/. /tmp/cp-b/; test "$(cat /tmp/cp-b/save)" = keep'
cat > "$r/usr/libexec/banana/userdata-backup" <<'EOF'
#!/bin/sh
echo "$*" >> /run/banana/userdata-commands
case "$1" in
probe)
 if [ -e /run/banana/fail-probe ]; then echo 'failed: Insert a game SD.' > /run/banana/userdata-status
 else echo fixture-token > /run/banana/userdata-token; echo 'ready 2026-11-29 / 0.5.3.6.48' > /run/banana/userdata-status; fi;;
run)
 # An old ready reply during slow preflight must not unlock B or submit twice.
 echo 'ready stale-probe' > /run/banana/userdata-status
 sleep 2
 echo "done $2" > /run/banana/userdata-status;;
esac
EOF
chmod +x "$r/usr/libexec/banana/userdata-backup"
printf '#!/bin/sh\nexit 0\n' > "$r/usr/libexec/banana/sd2"
chmod +x "$r/usr/libexec/banana/sd2"

ui() {
 chroot "$r" /usr/bin/banana-ui --headless /tmp/userdata-shots/ --size "$1" --data /data/banana --roms /data/roms --systems /etc/banana/systems.conf --script "$2" 2> "$t/ui.log" || { cat "$t/ui.log"; exit 1; }
}
for size in 640x480 1024x768; do
 for action in backup restore; do
  extra='press up;'; [ "$action" != backup ] || extra='press up; press up;'
  nav="home 0; press start; press r; press r; press r; press r; press r; press a; press up; press up; $extra press a; sleep 700; upstate"
  : > "$r/run/banana/userdata-commands"
  ui "$size" "$nav; press a"
  test "$(grep -c '^run ' "$r/run/banana/userdata-commands" || :)" = 0
  : > "$r/run/banana/userdata-commands"
  ui "$size" "$nav; shot confirm-$action-$size; press right; press a; sleep 700; press b; press a; press a; sleep 1800; upstate; shot done-$action-$size; press b"
  test "$(grep -c "^run $action fixture-token$" "$r/run/banana/userdata-commands")" = 1
  grep -q "status \"done $action\"" "$t/ui.log"
  : > "$r/run/banana/userdata-commands"; touch "$r/run/banana/fail-probe"
  ui "$size" "$nav; press right; press a; press b"
  test "$(grep -c '^run ' "$r/run/banana/userdata-commands" || :)" = 0
  rm "$r/run/banana/fail-probe"
  echo "USERDATA_UI_DEFAULT_CANCEL_DELAYED_READY_SINGLE_SUBMISSION_COMPLETE_FAILURE_PASS $action $size"
 done
done
sleep 1
out=/mnt/e/BananaOS-Korean-0.5.3.6.48/logs/userdata-ui
mkdir -p "$out"; cp "$r/tmp/userdata-shots/"*.png "$out/"
