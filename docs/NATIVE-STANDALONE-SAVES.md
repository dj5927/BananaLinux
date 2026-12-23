# RG DS standalone save folders

These paths are inside the selected media's `/data`. In-game data and emulator
snapshots are not assumed to be interchangeable. The launchers never move or
copy a nonempty old directory. They keep using it, so an update does not
silently choose another save or fork the profile when a newer-looking file
exists in the media tree.

| Launcher | Fresh profile | Existing populated native path |
| --- | --- | --- |
| DuckStation standalone memory cards | `saves/psx/duckstation` | `banana/duckstation/memcards` |
| DuckStation standalone snapshots | `states/psx/duckstation` | `banana/duckstation/savestates` |
| Kyuhachi standalone snapshots | `states/pc98/kyuhachi/<disk-id>` | `banana/kyuhachix/games/<disk-id>/saves` |
| EasyRPG standalone ZIP/EASYRPG archives | `saves/easyrpg/<archive-id>` | The archive's adjacent `<filename>.save` |

DuckStation memory-card names and contents are unchanged. They are not shared
with the libretro PS1 cores. On the eMMC+SD configuration the old DuckStation
path can be a bind of the system folder; legacy files at its top level remain
authoritative, but the canonical `duckstation` subfolder alone does not count as
legacy. Kyuhachi does not change the user-supplied disks or touch Kairo98 states.
EasyRPG archives retain distinct writable paths, even if two archives have the
same filename in different directories. Any existing nonempty sidecar, even if
it has no `.lsd` file, is left in use: the pinned engine uses its save filesystem
for interpreter/plugin data as well (`Save.lgs`, DynRPG, etc.).

Not changed by these adapters:

- RetroArch/BananaFront use their existing core and Home Server/RomM save routes.
  The flat save contract needs coordinated migration and collision proof before
  a general change. Core-dependent snapshots must not be shared by extension.
- EasyPSP old and 2.0 continue using their existing common native memory-stick
  tree. Native Flycast/EasyCast use their existing native data and card layout;
  no VMU sharing with unverified libretro formats/filenames is enabled.
- Saturn's two native engines and ScummVM already use system save folders.
  Distinct backup formats and states remain separate. Kairo98 and NP2kai retain
  existing disk and state behavior.
- Existing EasyRPG loose projects and MKXP games keep their own save IO. MKXP
  game scripts may choose absolute/relative/custom paths. For loose EasyRPG,
  game assets and game-specific save outputs are not safe to infer globally.
- NDS, GBA/DS and 3DS native save routing, including Peel and Azahar game data,
  are not changed by these adapters.
