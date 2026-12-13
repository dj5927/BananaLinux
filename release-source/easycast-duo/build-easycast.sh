#!/bin/sh
# Run alongside the extracted official EasyCast 0.3.2 GPL source directory ("source").
set -eu
: "${TC:?AArch64 compiler prefix is required}" "${SDK:?AArch64 target SDK directory is required}"
flags="-mtune=cortex-a55 -I$SDK/include -I$SDK/include/libdrm -I$PWD/source/core/deps/SDL/src/video/khronos"
cmake -S source -B build -G Ninja -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 \
 -DCMAKE_C_COMPILER="$TC-gcc" -DCMAKE_CXX_COMPILER="$TC-g++" -DCMAKE_BUILD_TYPE=Release \
 -DCMAKE_POLICY_VERSION_MINIMUM=3.10 -DCMAKE_SKIP_RPATH=ON \
 -DUSE_OPENGL=ON -DUSE_GLES=ON -DUSE_VULKAN=ON -DUSE_HOST_SDL=ON -DSDL2_DIR="$SDK/cmake-sdl" \
 -DUSE_OPENMP=OFF -DUSE_ALSA=OFF -DUSE_PULSEAUDIO=OFF -DUSE_OSS=OFF -DUSE_LIBAO=OFF \
 -DLIBRETRO=OFF -DUSE_BREAKPAD=OFF -DLIBUSB_ENABLE_UDEV=OFF -DUSE_LUA=OFF -DUSE_HOST_LIBZIP=OFF \
 -DCURL_INCLUDE_DIR="$SDK/include" -DCURL_LIBRARY="$SDK/lib/libcurl.so" \
 -Dpkgcfg_lib_PC_CURL_curl="$SDK/lib/libcurl.so" \
 -DCMAKE_C_FLAGS="$flags" -DCMAKE_CXX_FLAGS="$flags" \
 -DCMAKE_EXE_LINKER_FLAGS="-L$SDK/lib -Wl,-rpath-link,$SDK/lib -Wl,--allow-shlib-undefined"
cmake --build build --parallel "${JOBS:-7}" --target flycast
