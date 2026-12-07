#!/bin/sh
# Optional user-installed Perfect Overlays artwork. Called only when borders are enabled.
# Print a fixed viewport and a whitelisted basename, never shell or RetroArch settings.
perfect_border() {
    pb_output=${4:-}
    if [ "$#" -ge 5 ]; then pb_style=$5
    else pb_style=$(cat "$3/$2.style" 2>/dev/null) || pb_style=; fi
    case "$1:$2" in
        640x480:gb|640x480:gbc) set -- "$1" "$2" "$3" 80 24 480 432 ;;
        640x480:gba) set -- "$1" "$2" "$3" 80 80 480 320 ;;
        1024x768:gb|1024x768:gbc) set -- "$1" "$2" "$3" 112 24 800 720 ;;
        1024x768:gba) set -- "$1" "$2" "$3" 32 64 960 640 ;;
        *) return 1 ;;
    esac
    pb_name=$2
    case "$2:$pb_style" in
        gb:pocket) pb_name=gbp ;;
        gba:sp) pb_name=gba-sp ;;
        *:original) return 1 ;;
    esac
    pb_root=$3
    pb_dir=$pb_root/$1
    if ! { [ -s "$pb_dir/$pb_name.png" ] && [ -s "$pb_dir/$pb_name.cfg" ]; }; then
        # Keep manual art first and prefer corrected managed art only after a complete install.
        pb_root=$3/downloaded-46eaa5ffc38b-pixel-grid-v2
        pb_dir=$pb_root/$1
        if ! { [ "$(cat "$pb_root/.revision" 2>/dev/null)" = 46eaa5ffc38bb7bcd4372b0c976a5430f5287825:pixel-grid-v2 ] &&
            [ -s "$pb_dir/$pb_name.png" ] && [ -s "$pb_dir/$pb_name.cfg" ]; }; then
            pb_root=$3/downloaded-46eaa5ffc38b
            [ "$(cat "$pb_root/.revision" 2>/dev/null)" = 46eaa5ffc38bb7bcd4372b0c976a5430f5287825 ] || return 1
            pb_dir=$pb_root/$1
            [ -s "$pb_dir/$pb_name.png" ] && [ -s "$pb_dir/$pb_name.cfg" ] || return 1
        fi
    fi
    if [ "$pb_output" = path ]; then
        printf '%s %s %s %s %s %s\n' "$4" "$5" "$6" "$7" "$pb_name" "$pb_root"
    else
        printf '%s %s %s %s %s\n' "$4" "$5" "$6" "$7" "$pb_name"
    fi
}
