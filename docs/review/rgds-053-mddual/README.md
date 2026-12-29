# RG DS / RG DS Plus 0.8.0.53: MD Companion dual-screen badge

The existing MD Companion 0.71 Korean runtime remains byte-for-byte unchanged.
The launcher displays the same DUAL badge as GBA for Mega Drive titles only
when the separate native probe finds a recognized cartridge with supported
companion pages. The probe uses the same v0.71 classifier and also checks the
page layout predicates implemented for Micro Machines, Speedball 2 and The New
Zealand Story. Unknown and incompatible patched cartridges
receive no badge. This is an eligibility check, not a gameplay compatibility guarantee.

The visible games are checked at low priority, one process at a time;
results are cached against file identity, size, mtime and ctime, and invalidated
on rescan. The helper receives a literal path, has an eight-second deadline,
and is cancelled before starting a game. Existing GBA handling is unchanged.
The Korean badge is displayed using the existing localized label.

The accompanying GPL-3.0-only MD Companion corresponding-source archive includes
the upstream source, changes, dependencies and instructions for building
the separate mdprobe executable. No ROM files are distributed.
