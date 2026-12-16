#!/bin/sh
set -eu
repo=$(CDPATH='' cd "$(dirname "$0")/../.." && pwd)
t=$(mktemp -d)
trap 'rm -rf -- "$t"' EXIT HUP INT TERM
mkdir -p "$t/bin" "$t/run" "$t/dt" "$t/iio/iio:device7" "$t/iio/iio:device19"
sed -e "s|/sys/firmware/devicetree/base/i2c@fe5b0000/imu@68|$t/dt|" \
    -e "s|/sys/bus/iio/devices|$t/iio|" -e "s|/run/banana|$t/run|" \
    "$repo/system/rootfs/usr/libexec/banana/rgds-imu" > "$t/loader.sh"
cat > "$t/bin/modprobe" <<'SH'
#!/bin/sh
printf '%s\n' "$*" >> "$IMO_CALL"
exit "$IMO_EXIT"
SH
chmod +x "$t/bin/modprobe"
PATH="$t/bin:$PATH"; export PATH
export IMO_CALL="$t/calls" IMO_EXIT=0
run() { sh "$t/loader.sh"; }
run
[ ! -e "$IMO_CALL" ] && [ ! -e "$t/run/imu-status" ]
printf '%s\000' invensense,other > "$t/dt/compatible"
run
[ ! -e "$IMO_CALL" ] && [ ! -e "$t/run/imu-status" ]
printf '%s\000%s\000' invensense,icm42607p invensense,icm42607 > "$t/dt/compatible"
IMO_EXIT=1 run
grep -Fx 'driver unavailable' "$t/run/imu-status"
run
grep -Fx 'driver loaded; sensors not confirmed' "$t/run/imu-status"
echo icm42607p-accel > "$t/iio/iio:device7/name"
run
grep -Fx 'driver loaded; sensors not confirmed' "$t/run/imu-status"
echo icm42607p-gyro > "$t/iio/iio:device19/name"
run
grep -Fx 'accelerometer and gyroscope ready' "$t/run/imu-status"
[ "$(sort -u "$IMO_CALL")" = inv_icm42607_i2c ]
echo 'PASS optional RG DS IMU loader skipped absent/unknown hardware, kept boot failure non-fatal, distinguished driver load from both sensors'
