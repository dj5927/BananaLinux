#!/bin/sh
# Run the real launcher with an isolated temporary filesystem and a recording RA stub.
set -eu
root=$(CDPATH='' cd "$(dirname "$0")/../.." && pwd)
t=$(mktemp -d)
trap 'rm -rf -- "$t"' EXIT HUP INT TERM
lib=$root/system/rootfs/usr/libexec/banana
mkdir -p "$t/data/banana" "$t/data/roms/nes" "$t/etc/banana" "$t/run/banana" "$t/bin" "$t/lib" "$t/cores"
cp "$root/system/rootfs/etc/banana/retroarch.cfg" "$t/etc/banana/retroarch.cfg"
printf 'ra_frontend = retroarch\n' > "$t/data/banana/settings.conf"
printf 'nes.ra_audio_latency = 128\n' > "$t/data/banana/emulator-defaults.conf"
# All absolute data and executable paths reached by the real scripts are rewritten; test does not write the host /data.
for name in run-ra-menu run-retroarch emulator-defaults; do
    sed -e "s|/data/|$t/data/|g" -e "s|HOME=/data|HOME=$t/data|g" \
        -e "s|/etc/banana/|$t/etc/banana/|g" -e "s|/run/banana/|$t/run/banana/|g" \
        -e "s|/usr/libexec/banana/|$t/lib/|g" -e "s|/usr/lib/libretro/|$t/cores/|g" \
        "$lib/$name" > "$t/lib/$name"
    chmod +x "$t/lib/$name"
done
for name in ra-secrets one-panel shader-look; do
    printf '#!/bin/sh\none_panel_dark() { :; }\none_panel_restore() { :; }\n' > "$t/lib/$name"
    chmod +x "$t/lib/$name"
done
printf '#!/bin/sh\nprintf "%%s\\n" "$TEST_BOARD"\n' > "$t/lib/board"
cat > "$t/lib/ra-settings-launch" <<'SH'
ra_profile_prepare() {
    printf '%s\n' "$*" >> "$TEST_CALL/prepare"
    return 0
}
ra_profile_override() { [ "$1" != ra_audio_latency ] || printf '%s\n' 64; }
SH
cat > "$t/bin/retroarch" <<'SH'
#!/bin/sh
printf 'HOME=%s\nXDG_CONFIG_HOME=%s\n' "$HOME" "$XDG_CONFIG_HOME" > "$TEST_CALL/env"
printf '%s\n' "$@" > "$TEST_CALL/args"
SH
printf '#!/bin/sh\nexit 0\n' > "$t/bin/sync"
chmod +x "$t/bin/"* "$t/lib/board"
export PATH="$t/bin:$PATH" TEST_CALL=$t
for TEST_BOARD in rgds rgds-plus; do
    export TEST_BOARD
    env BANANA_SYSTEM=nes BANANA_ROM=stale BANANA_GAME_CORE=nestopia BANANA_DRM_LEASE_FD=99 BANANA_RA_PROFILE_APPEND=/stale.cfg \
       "$t/lib/run-ra-menu" /usr/share/banana/apps/retroarch/RetroArch.app
    grep -Fx -- --menu "$t/args"
    grep -Fx "HOME=$t/data/retroarch" "$t/env"
    grep -Fx "XDG_CONFIG_HOME=$t/data/retroarch" "$t/env"
    ! grep -Eq -- '^-L$|stale|RetroArch\.app' "$t/args"
    [ ! -e "$t/prepare" ]
    case "$TEST_BOARD" in rgds-plus) p=autoconfig-one-stick ;; *) p=autoconfig ;; esac
    grep -Fx "joypad_autoconfig_dir = \"/usr/share/libretro/$p\"" "$t/data/retroarch/retroarch.cfg"
done
rom="$t/data/roms/nes/Example Game.nes"
touch "$rom" "$t/cores/nestopia_libretro.so"
BANANA_SYSTEM=nes "$t/lib/run-retroarch" nestopia "$rom"
grep -Fx -- -L "$t/args"
grep -Fx "$t/cores/nestopia_libretro.so" "$t/args"
grep -Fx "$rom" "$t/args"
! grep -Fx -- --menu "$t/args"
grep -Fx "retroarch nestopia $rom" "$t/prepare"
echo 'PASS RetroArch menu on both profiles, no ROM/core or game flags, shared home, and unchanged normal-game route'
