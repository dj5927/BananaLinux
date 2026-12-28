# RG DS / Plus 0.8.0.45 RPG compatibility

This narrow change is based on the published 0.8.0.44 source commit
45a57a1d904cfa1ad616844005d9defe014f9183. It adds optional CP936/GBK to
EasyRPG text and filename encoding only, retaining the existing automatic
settings, previous values and MKXP choices. Ordinary UTF-8 names stay intact.

Reference review: xboo1985/easyrpg-banana v0.8.0 (1d94e86);
liblcf 0.8.2 reader_util.cpp maps numeric 936 to windows-936. The shipped
ICU 74 converter recognizes GBK for CP936 filename decoding, but did not
accept the bare alias 936. The launcher therefore sends numeric
--encoding 936 to EasyRPG, and GBK to its filename helper. The selection is
stored as 936 in both configuration keys so inheritance works consistently.

Verification:
- python3 ui/tests/easyrpg-gbk-launcher.py creates a temporary isolated data
  directory, synthetic engine script and supervisor stub; checks fourteen
  launcher cases including explicit Auto, inheritance, per-game override and
  rejection of CP936 for MKXP. No firmware or existing game configuration is
  edited.
- The ARM64 UI headless fork-standalone-style-check exercises actual global
  choices, per-game X changes/save and in-game F reload for both keys, and
  checks Korean translation and the MKXP exclusion. Direct F/X and menu
  management regressions also cover both native RPGs and both panel sizes.
- The unchanged 0.8.0.44 ARM64 EasyRPG executable was run under QEMU with an
  independently generated minimal game database and INI title bytes
  D6 D0 CE C4 (CP936). SDL reported the expected UTF-8 title. An independently
  generated raw-GBK filename for a synthetic title PNG was opened, verified
  via the process trace. The actual bundled ICU conversion was separately
  exercised. No proprietary game assets were used.

Physical-game testing on RG DS and RG DS Plus remains outstanding; this is
not a claim that all Chinese games are compatible.
