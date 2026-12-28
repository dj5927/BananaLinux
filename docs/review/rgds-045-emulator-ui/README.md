# Compact emulator settings across RG DS and Plus

Base: RG DS 0.8.0.45 RPG/GBK checkpoint bf796d3219edf3183a2b312be66b532a930a4ffa.

Three presentation routes are covered:
* Native helper RASETTINGS pages: shared Kyuhachi compact geometry for all
  supported core and standalone routes; preserve the helper, active core,
  scope, direct BIOS/card picker, option categories and batch behavior.
* Global emulator Item pages (including original dedicated DS, GBA DS,
  performance and controller pages): tab-to-original-index mapping, existing
  change(), Item values, navigation returns and storage untouched.
* Library X GAME overview: tab-to-original-PgRow mapping; preserves core and
  engine selectors, original direct DS/GBA choices and helper links, and all
  name/sort/guide/cover/achievement/delete/reset actions in Management.
  EasyRPG and MKXP keep their previously tested direct editor.
  No general system/network/display-settings-page restyling is intended.

The compact native list uses the same 640x480 logical coordinates and scaling
as the existing compact helper editor.  Tab navigation and bottom-panel touch
select the original row indices.  Confirmation and persistence are delegated
to existing handlers. Save/delete confirmations and explicit deletion scope
arrows remain separate.

The expanded headless test ui/tests/fork-standalone-style.sh exercises all
32 default platform entry points (SATURN conditional on installation witness),
30 non-RPG library X entry points plus the two direct RPG editor paths,
one-to-one native row reachability, tab touch/scroll and wrapping, core and
standalone helper styles, global/per-game persistence scopes, Lizahar game
patches and the direct PCE-CD selector including a batch fixture. It uses
synthetic option metadata and installation-presence fixtures only; no game or
core binary is loaded. Run it with the binary and an optional QEMU runner.

Additional ARM64 captures and actual device testing are preparation/QA
artifacts, not published firmware. Physical inputs/emulator execution need
verification on the device. The design change does not claim changes to
the native emulator rendering or saved-game compatibility.
