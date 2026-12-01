#!/bin/bash
set -euo pipefail
if [ "${1:-}" != --inside ]; then
 base=$(realpath "$1")
 interp=$(sed -n 's/^interpreter //p' /proc/sys/fs/binfmt_misc/qemu-aarch64)
 exec unshare --mount --pid --fork --mount-proc bash "$0" --inside "$base" "$interp"
fi
base=$2; interp=$3
t=$(mktemp -d /var/tmp/banana-emmc-reinstall-ui.XXXXXX)
r="$t/root"
mount --make-rprivate /
trap 'umount -l -R "$r" >/dev/null 2>&1 || :; rm -rf "$t"' EXIT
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
mkdir -p "$r/run/banana" "$r/data/banana" "$r/tmp/emmc-reinstall-shots"
cp "$r/etc/banana/settings.conf" "$r/data/banana/settings.conf"
chroot "$r" /bin/sh -c 'for t in dd sfdisk partx mkfs.exfat mount umount mountpoint blockdev sync; do command -v "$t" || exit 1; done'
chroot "$r" /bin/sh -c 'mkdir -p /tmp/cp-a /tmp/cp-b; echo old > /tmp/cp-a/save; echo keep > /tmp/cp-b/save; cp -Rn /tmp/cp-a/. /tmp/cp-b/; test "$(cat /tmp/cp-b/save)" = keep'
cat > "$r/usr/libexec/banana/emmc-reinstall" <<'EOF'
#!/bin/sh
echo "$*" >> /run/banana/emmc-reinstall-commands
case "$1" in
probe)
 if [ -e /run/banana/fail-probe ]; then echo 'failed: Insert a game SD.' > /run/banana/emmc-reinstall-status
 else echo fixture-token > /run/banana/emmc-reinstall-token; echo 'ready 2026-11-29 / 0.5.3.6.49' > /run/banana/emmc-reinstall-status; fi;;
run)
 # An old ready reply during slow preflight must not unlock B or submit twice.
 echo 'ready stale-probe' > /run/banana/emmc-reinstall-status
 sleep 2
 echo "done $2" > /run/banana/emmc-reinstall-status;;
esac
EOF
chmod +x "$r/usr/libexec/banana/emmc-reinstall"
printf '#!/bin/sh\nexit 0\n' > "$r/usr/libexec/banana/sd2"
chmod +x "$r/usr/libexec/banana/sd2"

cat > "$r/usr/libexec/banana/emmc-install" <<'EOF'
#!/bin/sh
echo 'internal /dev/mmcblk0 current system' > /run/banana/emmc-status
EOF
chmod +x "$r/usr/libexec/banana/emmc-install"

ui() {
 chroot "$r" /usr/bin/banana-ui --headless /tmp/emmc-reinstall-shots/ --size "$1" --data /data/banana --roms /data/roms --systems /etc/banana/systems.conf --script "$2" 2> "$t/ui.log" || { cat "$t/ui.log"; exit 1; }
}
for size in 640x480 1024x768; do
 nav='home 0; press start; press r; press r; press r; press r; press r; press a; press up; press a; sleep 700; press x; sleep 700; upstate'
 for flow in 'press b' 'press a' 'press right; press a; press a' 'press right; press a; press right; press b'; do
  : > "$r/run/banana/emmc-reinstall-commands"
  ui "$size" "$nav; $flow"
  test "$(grep -c '^run ' "$r/run/banana/emmc-reinstall-commands" || :)" = 0
 done
 : > "$r/run/banana/emmc-reinstall-commands"
 ui "$size" "$nav; shot warning-$size; press right; press a; shot consent-$size; press right; press a; sleep 700; press b; press a; press a; sleep 1800; upstate; shot done-$size; press b"
 test "$(grep -c '^run REINSTALL-EMMC-OS fixture-token$' "$r/run/banana/emmc-reinstall-commands")" = 1
 grep -q 'status "done REINSTALL-EMMC-OS"' "$t/ui.log"
 : > "$r/run/banana/emmc-reinstall-commands"; touch "$r/run/banana/fail-probe"
 ui "$size" "$nav; press right; press a; press b"
 test "$(grep -c '^run ' "$r/run/banana/emmc-reinstall-commands" || :)" = 0
 rm "$r/run/banana/fail-probe"
 echo "EMMC_REINSTALL_UI_TWO_CONSENTS_DEFAULT_CANCEL_DELAYED_READY_SINGLE_DISPATCH_COMPLETE_FAILURE_PASS $size"
done
for size in 640x480 1024x768; do
 : > "$r/run/banana/emmc-reinstall-commands"
 ui "$size" 'home 0; press start; press r; press r; press r; press r; press r; press a; press up; press a; sleep 700; press x; sleep 700; upstate; press b'
 test "$(grep -c '^probe$' "$r/run/banana/emmc-reinstall-commands")" = 1
 test "$(grep -c '^run ' "$r/run/banana/emmc-reinstall-commands" || :)" = 0
 echo "EMMC_ALREADY_INSTALLED_X_OPENS_SAFE_OS_REINSTALL_PASS $size"
done
sleep 1
if [ -n "${BANANA_UI_TEST_SHOTS:-}" ]; then
 mkdir -p "$BANANA_UI_TEST_SHOTS"; cp "$r/tmp/emmc-reinstall-shots/"*.png "$BANANA_UI_TEST_SHOTS/"
fi
