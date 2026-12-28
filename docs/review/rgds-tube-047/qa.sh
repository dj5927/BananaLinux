#!/bin/bash
set -e -o pipefail
p=/root/tube47-finish-20261229
q=/home/rgdsqa/tube47-ota
out=/mnt/g/RGDS-Tube-AIO-0.8.0.47
for b in rgds rgds-plus; do
 python3 -B "$p/seed-qa.py" "$b" | tee "$p/seed-$b.log"
 hash=$(cut -d' ' -f1 "$out/SHA256SUMS-512-$b.txt")
 runuser -u rgdsqa -- python3 -B "$q/ota-ab.py" "$q/update-$b" "$q/extlinux.conf.in" "$out/banana-$b-0.8.0.47.update.tar" "$b" "$hash" --slots both | tee "$p/ota-$b.log"
done
