# 053615 MKXP reference review (2026-11-27)

Reviewed immutable GitHub tree revisions:
- https://github.com/Orochimarufan/Kawariki/tree/bb5ea9a79d5ca358c6f6bb8b3c31524beb29c7b4/mkxp
- https://github.com/bakustarver/rpgmakermlinux-cicpoffs/tree/5af2721de47ce874073e8fa719dba6c1acd88bed/Kawariki-patches

Inspected Kawariki README, runtime.py, preload.rb, patches.rb, Win32API.rb, ruby18.rb, XP_TilemapOverrideLib.rb, CRDJ_Input.rb; cicpoffs README, patches.rb, AppImage/mkxpz/AppRun, editscripts.sh. cicpoffs extends Kawariki's patch catalogue; these are not independent engine optimizations.

Adopted narrow in-memory MOG visible boolean, Galv font shadow boolean, CAO frozen string copy, independently adapted with literal signature/line checks, diagnostics, and opt-out. Opt-in font effects reduction uses native Font setters; no performance claim without physical benchmark. Existing four Ruby runtimes, filesystem and Win32 layer remain. Native MKXP controller remapper is present in all four builds (keybindings.cpp); per-action mappings exposed as global and per-game choices, launch passes a per-game text file. Supported physical controls are A/B/X/Y/L1/R1/L3/R3; directional keys, keyboard, F shortcuts retained. Shared assignments allowed; no full keyboard/trigger remapper. Existing engine-specific native saved bindings can affect remap results. No direct game file edits. Raw Win32 key handling (e.g. Senia) remains separate.

Not adopted wholesale: Zeus fullscreen ports (KMS lease must stay owned by BananaOS), CRDJ/Glitchfinder/custom mouse scripts (plugin signatures, physical controller semantics, license and individual game verification needed), XP large tileset workaround (explicitly incurs extra work, only older Pokemon Essentials custom tilemaps; validate GL limits), broad Ruby method-list wrappers (actual legacy runtimes already present; modern wrappers may change behavior), INI read/write emulation (needs byte semantics and save path tests), wide script removal, Steam or subscription bypass, Windows native DLL stubs, PC AppImage/X11/NW.js tools. Further candidate-specific testing rather than generic blanket patches.

Do not infer FPS gains from PC-side tests. Actual handheld input and performance need device verification.

## Kawariki upstream execution compatibility audit (after 0.6.0.26)

Reference: Kawariki's MKXP original, tree bb5ea9a79d5ca358c6f6bb8b3c31524beb29c7b4. RPG-Maker-Player is not the upstream baseline. The scope is getting projects to boot or to progress correctly, not FPS. The published BananaOS 0.6.0.26 runtime remains the comparison base.

| Upstream rule or component | BananaOS disposition |
| --- | --- |
| Hime Event Trigger Labels | Adapted the exact original Windows keyboard buffer in memory. Leaves all event commands and original source files intact; it uses the existing MKXP keyboard and gameplay pad mapping rather than a raw address. |
| Win32 INI profile APIs | String reads/enumeration, integer reads and scoped scalar writes have native implementations. Writes are limited to regular non-linked project INI files, preserve unrelated entries, and replace atomically; unsupported deletion and outside-project paths return failure. |
| MOG Anti-Lag and Galv Event Pop-Ups | Existing targeted boolean adaptations retained. |
| Glitchfinder Key Input | Original String-buffer input calls use the Banana Win32 adapter, which now also maps digits, navigation, keypad, modifiers and OEM physical keys. Do not replace its key mappings or inject extra Input.update calls. Other revisions need a fixture. |
| Auto Font Install | Keep BananaOS' guarded bypass only when required bundled fonts are available. |
| Extended Music v3.5 | Do not erase the plugin or lie about unsupported codecs. Requires a matching fixture with usable assets before adapting its playback. |
| Hime Simple Audio Encryption | Do not replace existing audio code for encoded resources. Unpacked asset detection from the upstream port needs a matching project and licensing review. |
| Zeus fullscreen and XP CustomResolution | Do not override BananaOS DRM lease ownership, upper/lower panel layout, scaling, or hotkeys. A project can still use supported native Graphics APIs. |
| CRDJ Input and Super Simple Mouse | Require signature-specific fixtures that prove behaviour alongside touch and pad; do not replace global Input/Scene_Map implementations blindly. |
| Moonpearl Scene_Base redefinition | No blanket class removal: it can destroy definitions used by other plugins. Needs an exact conflicting superclass pair. |
| Ruby 1.8 compatibility | Native older Ruby runtimes already cover legacy behaviour; skip global Object API rewrites. |
| XP TilemapOverrideLib | Older custom tilemap workaround, not a general FPS optimization. Only introduce once a real oversized tileset is reproduced. |
| Optional all-font-effects and Steam/X11 runtime hooks | Keep existing BananaOS policy; this change is not about appearance or performance. |

No Kawariki port script is redistributed. Rules are scoped to known source or API shapes and do not use game names. Unknown scripts are unchanged.

The shared compatibility preload avoids a legacy Ruby 1.8 parser error: a captured left boundary replaces the negative lookbehind in the language loader, preserving the receiver exclusion and suffix match.
