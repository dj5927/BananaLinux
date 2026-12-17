# Peel 3DS v0.2.4 (BananaOS 0.8.0.8 trial)

- Official unchanged Peel 3DS package and corresponding source: https://github.com/ievy3/Peel-3DS/releases/tag/v0.2.4.
- AArch64 ZIP SHA-256: `8dd28f5955dff612809b21a6d49ae2e592d78595a9aee999f06f5bf4a1578b17`.
- Source SHA-256: `52c9d3b4d0b2c3f031ca66f17379e933419ce305db4480534ba8962e7a780040`.
- Stage with `tools/stage-peel-offline.py ROOTFS ZIP`. The rootfs contains only the new archive; files under /data are not removed. Both variants use the stock r31 cores and r29 Mesa. BananaOS patches only the foreground launcher during verified extraction.
- Keep the shared NAND/SDMC bind mounts, per-game UX/BX launch override and previous config/cache/state files. Direct execution remains available from the BananaOS game list. Plugin selection and save-manager features use the separate Peel library tile; no plugins are supplied or enabled.
