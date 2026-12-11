#!/usr/bin/env python3
"""Check normal PSP routing and both menu actions without real saves or NAND."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import fcntl

supervisor = Path(__file__).resolve().parent.parent / "rootfs/usr/libexec/banana/easyemu-supervisor.py"
with TemporaryDirectory() as td:
    data = Path(td)
    stage, runtime = data / "trial", data / "legacy"
    (stage / "psp").mkdir(parents=True)
    (stage / "psp/PPSSPPSDL").touch()
    (runtime / "psp").mkdir(parents=True)
    (runtime / "psp/controls.ini").write_text("[ControlMapping]\n")
    (data / "banana").mkdir()
    legacy_save = data / "banana/easyemu/userdata/psp/config/ppsspp/PSP/SAVEDATA/save"
    legacy_save.parent.mkdir(parents=True)
    legacy_save.write_bytes(b"leave it alone")
    checksum = hashlib.sha256(legacy_save.read_bytes()).digest()
    ns = {"__name__": "qa"}
    exec(compile(supervisor.read_text().replace("/usr/share/banana/easypsp-2.0", str(stage)),
                 str(supervisor), "exec"), ns)
    opts = {"resolution": "1", "frameskip": "0"}
    route = ns["psp_trial_launch"]
    assert route(data, runtime, opts, True) is None
    old = data / "banana/easypsp-trial.conf"
    for old_mode in ("on", "firmware", "xmb"):
        old.write_text(f"mode={old_mode}\n")
        assert route(data, runtime, opts, True)[-1] == "on"
    defaults = data / "banana/emulator-defaults.conf"
    defaults.write_text("psp.easypsp_trial = off\n")
    assert route(data, runtime, opts, True) is None
    assert ns["PSP_TOOLS"] == {"--xmb": "xmb"}
    for tool, arg in (("--xmb", "--vsh"),):
        mode = ns["PSP_TOOLS"][tool]
        env, args, cwd, user, selected = route(data, runtime, opts, True, mode)
        assert selected == mode and cwd == stage / "psp"
        assert args == [str(stage / "psp/PPSSPPSDL"), "--fullscreen", arg]
        assert env["XDG_CONFIG_HOME"] == str(user / "config")
        assert user.name == "psp-2.0-trial"
        assert route(data, runtime, opts, True, selected)[1] == args  # restart
        assert route(data, runtime, opts, True) is None  # tool never changes default
    defaults.write_text("psp.easypsp_trial=on\n")
    assert route(data, runtime, opts, True)[1] == [str(stage / "psp/PPSSPPSDL"), "--fullscreen"]
    # The menu's direct installer must not launch a graphics menu or point at the legacy NAND.
    exe = stage / "psp/PPSSPPSDL"
    exe.write_text('#!/bin/sh\nprintf "%s\\n" "$XDG_CONFIG_HOME" "$LD_LIBRARY_PATH" "$@"\nexit 21\n')
    exe.chmod(0o755)
    owns = ns["psp_launcher_owns_both_panels"]
    assert not owns(data, stage)
    (stage / ".banana-easypsp-004").touch()
    assert owns(data, stage)
    for leased in (False, True):
        env, args, cwd, user, mode = route(data, runtime, opts, leased)
        ini = user / "config/ppsspp/PSP/SYSTEM/ppsspp.ini"
        assert env["BANANA_EASYPSP20_SYSTEM"] == str(ini.parent)
        ns["ini_set"](ini, {"Graphics": {"EasypspScreen": "1"}})
        route(data, runtime, opts, leased)
        assert "EasypspScreen = 1" in ini.read_text()
    backlights = data / "backlight"
    bottom, top = [(backlights / name / "bl_power") for name in ("backlight0", "backlight1")]
    for panel in bottom, top:
        panel.parent.mkdir(parents=True)
        panel.write_text("0")
    saved = {}
    ns["prepare_psp_native_backlights"](user, saved, print, backlights)
    assert bottom.read_text() == "0" and top.read_text() == "4"
    ns["ini_set"](ini, {"Graphics": {"EasypspScreen": "0"}})
    ns["prepare_psp_native_backlights"](user, saved, print, backlights)
    assert bottom.read_text() == "4" and top.read_text() == "0"
    ns["restore_psp_native_backlights"](saved, print)
    assert bottom.read_text() == top.read_text() == "0"
    defaults.write_text("psp.easypsp_trial=off\n")
    assert not owns(data, stage)
    assert route(data, runtime, opts, False) is None
    assert route(data, runtime, opts, True, "xmb")[-1] == "xmb"
    install = ns["install_psp_firmware"]
    lock = data / "gpu.lock"
    assert install(data, stage, lock, lambda data, log: runtime) == 21
    result = (data / "banana/logs/easyemu/psp-firmware.log").read_text().splitlines()
    assert result == [str(data / ns["PSP_TRIAL_CONFIG"]), f"{stage / 'lib'}:{runtime / 'lib'}",
                      "--banana-install-firmware", str(data / "bios/psp/EBOOT.PBP")], result
    with lock.open("rb") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert install(data, stage, lock) == 23
    exe.unlink()
    assert install(data, stage, lock) == 26
    assert route(data, runtime, opts, True, "xmb") is None
    assert hashlib.sha256(legacy_save.read_bytes()).digest() == checksum
print("PASS EasyPSP direct play, firmware menu, XMB, restart and save isolation")
