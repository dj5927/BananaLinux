# BananaOS ROM 3D banner preview

Optional Nintendo 3DS home-menu preview for the built-in Pixel and Carts themes.
Use Settings → Display & sound → Menu look → 3DS game banner.
Banana banner is the default and fallback. A readable preview fills the upper screen below its status bar without game titles or stats. Lower-panel lists and artwork are unchanged.

The preview reads the common CBMD/CGFX model from unencrypted ExeFS on 3DS/CCI
or raw NCCH images, following the existing library's format detection. No ROM
data or banner images are shipped. Local overlays, encrypted ExeFS, banner
audio, stereo 3D, and general-purpose layout themes are not supported.
It starts after 350 ms on the selected title, displays up to 15 fps for eight
seconds, and stops immediately on navigation, settings, or game launch.
The optional helper uses the pinned offline Azahar PanVK driver. It never
switches kernel drivers or does a network download. Absence of the helper or
runtime, unknown scene data, and presentation failure leave normal artwork.

## Build and package

Rust 1.100.1 and the locked dependency versions were tested. From this directory:
```sh
CARGO_TARGET_AARCH64_UNKNOWN_LINUX_GNU_LINKER=/path/to/banana-sdk/bin/aarch64-linux-gcc \
  cargo build --locked --release --target aarch64-unknown-linux-gnu
```
Install the resulting binary as `/usr/libexec/banana/banana-ctr-banner-render`
(mode 0755) alongside the rootfs launcher in `system/rootfs`. Build and install
banana-ui and ko.tsv from the same revision. A rootfs build without the
optional renderer remains usable with normal artwork.

CGFX parser/renderer 0.1.0 sources are vendored to handle planar vertex streams
present in actual banners. CGFX WGPU 0.1.0 and wgpu are resolved by Cargo.
See the dependency license expressions in Cargo metadata and the top-level
third-party notice. Skull's Android code and binaries are not included.
