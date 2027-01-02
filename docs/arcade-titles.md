# RG DS / RG DS Plus arcade display names

The FBNeo shelf uses a bundled, offline name-only lookup table at
`/usr/share/banana/arcade-titles.tsv`. The historical `arcade`, `neogeo`,
`cps1`, `cps2` and `cps3` shelves can use the same lookup. This does not
change the emulator, selection of a ROM, or file paths.

Name precedence for each game:

1. The name configured on the game page (`game-titles.tsv`).
2. A nonempty name in the card's `gamelist.xml`.
3. The bundled set-name lookup, for an exact ZIP/7z basename match ignoring case.
4. The existing filename-derived name. Unknown sets and renamed files still work.

Region, revision and clone descriptions are kept in the bundled names. A
gamelist entry with only artwork or other metadata can still get the default
name. No files are rewritten by scanning, including ROMs, gamelists, covers,
favorites, saves or statistics; SD2 paths stay distinct. This database is not
a list of all ROMs supported by FBNeo and does not create new game entries.

The supplied `arcaderoms.xml` (SHA-256
`1bdde6557711c47c3c0e08c49da245a9d5b53fa6e216438854f37fb268a1bf3c`)
contained 17,545 entries, including 61 unnamed BIOS entries. Only the
17,484 ID/title pairs were retained, with XML entities decoded and surrounding
whitespace trimmed. The table is 714,397 bytes, SHA-256
`b66eb9cbcdf321ebeddc065de2880a071ce7fa3ff669600f2d2ba58cb2aa6ce7`.
No ROM, cover art, BIOS or other game content is included.

To regenerate from the same XML:

```sh
python3 tools/arcade-titles-import.py arcaderoms.xml system/rootfs/usr/share/banana/arcade-titles.tsv
```

The table lives in the RG DS firmware branch, not the separate Duo firmware.
