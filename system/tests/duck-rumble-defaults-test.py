#!/usr/bin/env python3
"""Test the real launch-profile writer without a device."""
import importlib.util
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1] / "rootfs"
path = root / "usr/libexec/banana/duckstation-supervisor.py"
sys.path.insert(0, str(path.parent))
spec = importlib.util.spec_from_file_location("duck_rumble", path)
duck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(duck)
schema = root / "usr/share/banana/duckstation-options.tsv"
keep = "Pad1."
def check(contents, expected):
    with TemporaryDirectory() as d:
        data = Path(d)
        ini = data / "banana/duckstation/settings.ini"
        if contents is not None:
            ini.parent.mkdir(parents=True)
            ini.write_text(contents, encoding="utf-8")
        for _ in range(2):
            duck.prepare(data, schema)
            values = duck.read_values(ini, ini=True)
            for k, value in expected.items():
                assert values.get(keep+k) == value, (contents, k, values.get(keep+k))
check(None, {"Type":"AnalogController","LargeMotor":"SDL-0/LargeMotor","SmallMotor":"SDL-0/SmallMotor"})
check("[Pad1]\nType=AnalogController\nUp=SDL-0/DPadUp\n", {"LargeMotor":"SDL-0/LargeMotor","SmallMotor":"SDL-0/SmallMotor"})
check("[Pad1]\nType=DigitalController\nUp=SDL-0/DPadUp\nLargeMotor=\nSmallMotor=SDL-1/Haptic\n", {"Type":"DigitalController","LargeMotor":"","SmallMotor":"SDL-1/Haptic"})
check("[Pad1]\nType=AnalogController\nUp=SDL-1/DPadUp\n", {"LargeMotor":None,"SmallMotor":None})
print("PASS fresh, upgrade, custom/empty bindings, external controller and repeated launch")
