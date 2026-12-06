#!/usr/bin/env python3
import importlib.util
import struct
import tempfile
from pathlib import Path

helper=Path(__file__).resolve().parents[1]/"rootfs/usr/libexec/banana/mkxp-gamepad.py"
spec=importlib.util.spec_from_file_location("gamepad",helper)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def profile(masks):
    return "v1"+",".join(f"{masks.get(i,0):05x}" for i in range(24)).join((",",""))

def check(data,version,records):
    assert struct.unpack_from("<3I",data)==(3,version,len(records))
    assert list(struct.iter_unpack("<4I",data[12:]))==records

for ver in (1,2,3):
    sample=profile({0:1<<3,4:(1<<6)|(1<<12),10:1<<9,23:1<<1})
    check(m.encode(sample,"nintendo",ver),ver,
          [(2,11,0,8),(2,0,0,13),(2,0,0,21),(3,4,1,16),(3,2,1,4)])
    check(m.encode(sample,"xbox",ver),ver,
          [(2,11,0,8),(2,1,0,13),(2,1,0,21),(3,4,1,16),(3,2,1,4)])
    check(m.encode(profile({}),"individual",ver),ver,[(0,0,0,0)])
for bad in ("", "v1,"+"z"*5*24, profile({})+"0", profile({}).replace("00000","abc",1)):
    try:m.encode(bad,"nintendo",1)
    except ValueError:pass
    else:raise AssertionError("accepted malformed profile")
with tempfile.TemporaryDirectory() as d:
    m.write(d,sample,"nintendo")
    assert {p.name for p in Path(d).iterdir()}=={f"{k}keybindings.mkxp{i}" for k in ("","hold-") for i in (1,2,3)}
    m.write(d,sample+":"+profile({13:1<<19}),"nintendo")
    for mode in (1,2,3):
        assert (Path(d)/f"keybindings.mkxp{mode}").read_bytes()==m.encode(sample,"nintendo",mode)
        check((Path(d)/f"hold-keybindings.mkxp{mode}").read_bytes(),mode,[(2,8,0,29)])
print("PASS RGSS XP/VX/Ace byte layout, multi-bind, d-pad, both sticks, triggers, face modes and invalid input")
