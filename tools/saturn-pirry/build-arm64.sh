#!/usr/bin/env bash
# Run with the Ubuntu 24.04 arm64 multiarch development packages installed.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
dest=$(realpath -m "${1:?absolute output directory required}")
mkdir -p "$dest"
src="$dest/pirry"
if [[ ! -d "$src/.git" ]]; then
  git clone --depth 1 --branch v1.6.4 https://github.com/pirrypirrypirry/yabasanshiro-pirry.git "$src"
fi
[[ "$(git -C "$src" rev-parse HEAD)" == 4b7b7721ad9de6039281390762372f364a1f30a6 ]]
git -C "$src" submodule update --init --recursive
if git -C "$src" apply --check "$here/banana-port.patch"; then
  git -C "$src" apply "$here/banana-port.patch"
else
  git -C "$src" apply --reverse --check "$here/banana-port.patch"
fi
export PKG_CONFIG_LIBDIR=/usr/lib/aarch64-linux-gnu/pkgconfig:/usr/share/pkgconfig
cmake -S "$src/yabause" -B "$dest/build" \
 -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 \
 -DCMAKE_C_COMPILER=aarch64-linux-gnu-gcc -DCMAKE_CXX_COMPILER=aarch64-linux-gnu-g++ \
 -DCMAKE_BUILD_TYPE=Release -DYAB_PORTS=retro_arena -DYAB_WANT_DYNAREC_DEVMIYAX=ON \
 -DYAB_WANT_VULKAN=OFF -DUSE_EGL=ON \
 -DPNG_LIBRARY=/usr/lib/aarch64-linux-gnu/libpng16.so -DPNG_PNG_INCLUDE_DIR=/usr/include \
 '-DCMAKE_C_FLAGS=-O3 -mcpu=cortex-a55 -fno-strict-aliasing -D_GNU_SOURCE -Wno-implicit-function-declaration -Wno-incompatible-pointer-types -Wno-int-conversion' \
 '-DCMAKE_CXX_FLAGS=-O3 -mcpu=cortex-a55 -fno-strict-aliasing -D_GNU_SOURCE' \
 '-DCMAKE_EXE_LINKER_FLAGS=-Wl,--allow-multiple-definition'
cmake --build "$dest/build" -j "${JOBS:-5}"
aarch64-linux-gnu-strip -o "$dest/yabasanshiro" "$dest/build/src/retro_arena/yabasanshiro"
