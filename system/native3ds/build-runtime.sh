#!/bin/bash
# Rebuild the included Pocket Native fork with an ARM64 GNU/Linux SDK.
set -euo pipefail
src=${1:?usage: build-runtime.sh source-dir cross-gcc output-dir}
cc=${2:?cross compiler required}
out=${3:?output directory required}
export RUSTUP_TOOLCHAIN=${RUSTUP_TOOLCHAIN:-1.95.0}
export CARGO_TARGET_AARCH64_UNKNOWN_LINUX_GNU_LINKER="$cc"
export CC_aarch64_unknown_linux_gnu="$cc"
export CARGO_TARGET_AARCH64_UNKNOWN_LINUX_GNU_RUSTFLAGS='-C target-cpu=cortex-a55 -C link-arg=-Wl,--export-dynamic'
rustup target add aarch64-unknown-linux-gnu
cargo build --manifest-path "$src/Cargo.toml" --locked --release --target aarch64-unknown-linux-gnu -p pocket-native
mkdir -p "$out/usr/lib/banana/3ds-native"
target=${CARGO_TARGET_DIR:-$src/target}
cp "$target/aarch64-unknown-linux-gnu/release/pocket-native" "$out/usr/lib/banana/3ds-native/"
"${cc%gcc}strip" "$out/usr/lib/banana/3ds-native/pocket-native"
