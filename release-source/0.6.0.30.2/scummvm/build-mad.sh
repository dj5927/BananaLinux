#!/bin/bash
set -euo pipefail
p=/mnt/d/GPT/BananaOS-refresh-sa
kor="$p/kor"
work=$(cat "$kor/BUILD-DIR")
# Leave the first patched build intact while it is compiling.
host=/home/banana-builder/banana-v060-integration/output-config-check/rgds/host
sys="$host/aarch64-buildroot-linux-gnu/sysroot"
export PATH="$host/bin:$PATH" PKG_CONFIG="$host/bin/pkgconf" PKG_CONFIG_SYSROOT_DIR="$sys" PKG_CONFIG_LIBDIR="$sys/usr/lib/pkgconfig:$sys/usr/share/pkgconfig"
export CC="$host/bin/aarch64-linux-gcc" CXX="$host/bin/aarch64-linux-g++" AR="$host/bin/aarch64-linux-ar" RANLIB="$host/bin/aarch64-linux-ranlib"
export CFLAGS='-D_LARGEFILE_SOURCE -D_LARGEFILE64_SOURCE -D_FILE_OFFSET_BITS=64 -O2 -g0 -D_FORTIFY_SOURCE=1'
export CXXFLAGS="$CFLAGS"
tmp=$(mktemp -d /var/tmp/banana-scumm-mad.XXXXXX)
prefix="$tmp/install"
printf '%s\n' "$prefix" > "$kor/mad/PREFIX"
tar -xzf "$kor/mad/libmad_0.15.1b.orig.tar.gz" -C "$tmp" --strip-components=1
cd "$tmp"
for f in "$kor"/mad/*.patch; do patch --batch -p1 < "$f"; done
autoreconf -fi
./configure --build="$(gcc -dumpmachine)" --host=aarch64-buildroot-linux-gnu --prefix="$prefix" --disable-shared --enable-static --disable-debugging
make -j2
make install
test -f "$prefix/lib/libmad.a"
printf 'READY static libmad\n'