#!/bin/sh
# BananaOS 메뉴에서 3DS 게임 실행: /data/lizahar3dsen/run-3ds.sh <게임파일>
# (카드의 banana/systems.conf 의 [3ds] 섹션 run 항목에서 호출)
[ "$#" -ge 1 ] || exit 2
A=$BANANA_LIZAHAR_APP
export BANANA_SYSTEM=3ds
. /usr/libexec/banana/emulator-defaults
# 내장 패드: 버튼에 인쇄된 닌텐도 배치 (A 오른쪽, B 아래), 10번 버튼은 단축키
layout=$(face_layout)
[ "$layout" = individual ] && layout=nintendo
face_sdl_mapping "$layout"
/usr/bin/banana-perf performance
# 싱글 패널 배치면 사용하지 않는 패널을 끔 (a3ds.ini 의 [display] layout)
. /usr/libexec/banana/one-panel
lay=$(awk -F= '/^\[display\]/{s=1;next} /^\[/{s=0} s && $1 ~ /^[[:space:]]*layout[[:space:]]*$/ {v=$2; gsub(/[[:space:]]|;.*/,"",v); print v}' $A/a3ds.ini 2>/dev/null | tail -n 1)
case "$lay" in
  stacked|side|large|hybrid|single_top|top|single_bottom|bottom)
    [ -z "${BANANA_DRM_LEASE_FD:-}" ] && one_panel_dark top ;;
esac
export BANANA_PORT_DARK_BACKLIGHT="$ONE_PANEL_BL"
exec /usr/bin/python3 "$BANANA_LIZAHAR_ASSETS/run-3ds.py" "$1"
