# DSCore fast-forward follow-up (v96 test OTA)

User reports all games and all fast-forward caps, including unlimited, have abnormal sound and delayed controls; there is no exposed mute option. v95 contains v92 DSCore unchanged. Preserved binary306a714e... matches the stripped original build exactly.

Confirmed baseline defects: unlimited audio discards whole PCM frames; capped audio keeps a stale500-ms estimate and a slow per-frame slew; unlimited bypasses pacer RT relief, while the default main thread is RR/5. Hardware causality of the reported input delay is not directly measured. An early suspected begin_frame wait was excluded because normal GPU/RGA output returns before sync.

Changes: only during FF, demote the main thread to SCHED_OTHER and restore the saved policy on exit; keep worker priorities. Suspend obsolete RT-relief accounting while demoted and retain an unlimited-mode fallback guard if demotion fails. Use continuous PCM for capped and unlimited FF with a fixed16-frame cadence window. Fade unavoidable FF underrun edges. No core, GPU, renderer/filter, input binding, settings path or save format changes.

Validation: actual audio.cpp, normal12-second PCM byte-identical; stable2x, jittered2x,1.35x under2x cap and unlimited3x pass. Unlimited old1434 dropped blocks vs new0; sample jump23843 vs3103. Variable0.8x/1.9x under2x: zero fraction2.619% vs0.213%, jump17983 vs1977, drops19 vs0. These are synthetic waveform metrics, not recordings from the handheld. Host/ARM64 policy-transition and failure mocks, unlimited fallback protection, paired-present and SPSC queue regressions, ASan/UBSan pass. Full ARM64 program under QEMU on both v95 userspaces:2x/3x/unlimited, press/release during260-ms stalled audio callback, FF-off policy restoration, recorded input, autosave and shutdown pass. Policy mocks validate wiring, not real kernel scheduling latency. Physical gameplay/audio confirmation remains required.

Delivery scope: v95 UI, native RetroArch settings,3DS/DLC/DSCore config and user saves retained. Build v96 packages from exact public v95 assets; only DSCore and two firmware-version files change. No /data files in OTA. Both-board v95 updater apply/switch, userdata and public-download checks are recorded separately.

Rollback: baseline v95 binary and full v95 OTA/source remain. Reverse engine patch provided. A later forward rollback OTA can restore only /usr/bin/banana-dscore using the baseline while retaining v95/v96 settings and all other features. Reboot alone does not reverse an installed OTA.

Work tree: /home/banana-builder/dscore-ff2. Full engine archive includes generated SPIR-V. Firmware archive includes all prior patches, new0018, pinned upstream revision and the existing install_spirv.py manifest hook. Original engine tree is unchanged.
