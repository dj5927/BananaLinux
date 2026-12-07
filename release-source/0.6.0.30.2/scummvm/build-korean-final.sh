#!/bin/bash
set -euo pipefail
p=/mnt/d/GPT/BananaOS-refresh-sa
kor="$p/kor"
src=$(tr -d '\r\n' < "$kor/BUILD-DIR")
prefix=$(tr -d '\r\n' < "$kor/mad/PREFIX")
for i in $(seq 1 60); do
 [ ! -f "$prefix/lib/libmad.a" ] || break
 sleep 5
done
test -s "$prefix/lib/libmad.a"
cd "$src"
# Classic OpenGL is not available in the stock SDL/KMS image.
# TinyGL already calls the same virtual TTF/CP949 font renderer as classic GL.
if [ ! -s "$kor/006-banana-grim-korean-tinygl.patch" ]; then
cp engines/grim/grim.cpp "$kor/grim.cpp.before"
python3 - <<'PY'
from pathlib import Path
p=Path('engines/grim/grim.cpp')
s=p.read_text()
old='// For Grim Fandango, Korean fan translation can only use OpenGL renderer'
assert s.count(old)==1
s=s.replace(old,'// Korean TTF is supported by classic OpenGL and TinyGL, not the shader font atlas.')
old='\t\tavailableRendererTypes &= ~Graphics::kRendererTypeOpenGLShaders;\n\t\tavailableRendererTypes &= ~Graphics::kRendererTypeTinyGL;'
assert s.count(old)==1
s=s.replace(old,'\t\tavailableRendererTypes &= ~Graphics::kRendererTypeOpenGLShaders;\n\t\tif (availableRendererTypes & Graphics::kRendererTypeOpenGL)\n\t\t\tavailableRendererTypes &= ~Graphics::kRendererTypeTinyGL;')
p.write_text(s)
PY
diff -u --label a/engines/grim/grim.cpp --label b/engines/grim/grim.cpp "$kor/grim.cpp.before" engines/grim/grim.cpp > "$kor/006-banana-grim-korean-tinygl.patch" || [ "$?" = 1 ]
fi
host=/home/banana-builder/banana-v060-integration/output-config-check/rgds/host
sys="$host/aarch64-buildroot-linux-gnu/sysroot"
export PATH="$host/bin:$PATH" PKG_CONFIG="$host/bin/pkgconf" PKG_CONFIG_SYSROOT_DIR="$sys" PKG_CONFIG_LIBDIR="$sys/usr/lib/pkgconfig:$sys/usr/share/pkgconfig"
export CC="$host/bin/aarch64-linux-gcc" CXX="$host/bin/aarch64-linux-g++" AR="$host/bin/aarch64-linux-ar" RANLIB="$host/bin/aarch64-linux-ranlib"
export CFLAGS='-D_LARGEFILE_SOURCE -D_LARGEFILE64_SOURCE -D_FILE_OFFSET_BITS=64 -O2 -g0 -D_FORTIFY_SOURCE=1'
export CXXFLAGS="$CFLAGS"
export SDL_CONFIG=banana-sdl2-config
./configure --host=aarch64-buildroot-linux-gnu --backend=sdl --with-sdl-prefix="$src" --prefix=/usr --disable-debug --disable-opengl-game --opengl-mode=none --disable-detection-full --disable-sndio --disable-flac --with-mad-prefix="$prefix" --enable-engine=ags --disable-updates --disable-cloud --disable-sdlnet --disable-fluidsynth --disable-imgui > "$kor/FINAL-CONFIG.log" 2>&1
grep -q '^ENABLE_AGS = STATIC_PLUGIN' config.mk
grep -q '^USE_MAD = 1' config.mk
grep -q '^USE_TINYGL=1' config.mk
echo 'PASS: AGS, MAD, TinyGL enabled'
make -j5 > "$kor/FINAL-BUILD.log" 2>&1
echo 'READY: Korean ScummVM executable'