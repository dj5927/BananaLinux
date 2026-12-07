#!/bin/bash
set -euo pipefail
p=/mnt/d/GPT/BananaOS-refresh-sa
orig=$(tr -d '\r\n' < "$p/SCUMM-BUILD-DIR")
work=$(mktemp -d /var/tmp/banana-scumm-korean.XXXXXX)
printf '%s\n' "$work" > "$p/kor/BUILD-DIR"
cp -a --reflink=auto "$orig"/. "$work"/
cd "$work"
for n in 001 002 004 005; do f=$(echo "$p"/kor/"$n"-*.patch); git apply --check "$f"; git apply "$f"; done
test "$(git hash-object dists/engine-data/ultima8.dat)" = 6bb282405611721f00b4bf58ca3788ffcafa06fa
f="$p/kor/003-sci-add-korean.patch"
git apply --include=engines/sci/detection.cpp --include=engines/sci/resource/resource.cpp "$f"
filter="$work/sci-table-only.patch"
sed -n '/^diff --git a\/engines\/sci\/detection_tables.h /,/^diff --git a\/engines\/sci\/resource\/resource.cpp /p' "$f" | head -n -1 > "$filter"
patch --batch -p1 < "$filter"
python3 - "$filter" <<'PY'
import sys,re,pathlib
patch=pathlib.Path(sys.argv[1]).read_text()
table=pathlib.Path('engines/sci/detection_tables.h').read_text()
for ln in patch.splitlines():
    if ln.startswith('+') and not ln.startswith('+++'):
        assert ln[1:] in table, repr(ln)
for sha in set(re.findall(r'"([0-9a-f]{32})"', '\n'.join(ln for ln in patch.splitlines() if ln.startswith('+')))):
    assert table.count(sha) >= 1, sha
print('PASS: SCI additions present after rebase; Ultima VIII data matches upstream patch hash')
PY
make -j5 > "$p/kor/BUILD.log" 2>&1