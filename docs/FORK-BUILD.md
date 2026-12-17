# Building both Korean-fork images
`make both` runs the RG DS and RG DS Plus builds with their own board configuration,
device trees, post-build scripts and output directories. For example:

```sh
make BANANA_BUILD_ROOT=/mnt/build/banana both
```

Buildroot and its downloads/cache go under the optional build root. The two
board outputs are under `out/rgds` and `out/rgds-plus`. Do not copy the Plus
target filesystem over the RG DS target: the Plus build deliberately removes
the RG DS eMMC install/reinstall tools. The fork also composes board-specific
runtime archives and uses its own 512 MiB SD and PARTUUID image scripts. This
keeps the faster shared download/cache model without assuming interchangeable
board root filesystems. `BUILDROOT_DIR`, `OUT`, `BR2_DL_DIR`, and
`BR2_CCACHE_DIR` can also be supplied explicitly.
