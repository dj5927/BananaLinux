"""Exercise PSP profile creation, reverse sync, restart and storage isolation."""
import importlib.util
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

rootfs = Path(__file__).resolve().parents[1] / "rootfs/usr/libexec/banana"
sys.path.insert(0, str(rootfs))
import psp_native_profile as profile
import sa_controller_profiles as menus
spec = importlib.util.spec_from_file_location("easyemu", rootfs / "easyemu-supervisor.py")
easy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(easy)

def cli(*args):
    return subprocess.check_output([sys.executable, str(rootfs/"psp-native-profile.py"), *map(str,args)], text=True)

with TemporaryDirectory() as tmp:
    data = Path(tmp)
    banana = data / "banana"
    banana.mkdir()
    key = "psp/fixture.iso"
    new = profile.location(banana, True, "ULUS12345")
    old = profile.location(banana, False, "ULUS12345")
    new.parent.mkdir(parents=True)
    (new.parent/"controls.ini").write_text("[ControlMapping]\nPause = 1-111\n")
    (banana/"emulator-defaults.conf").write_text("psp20.vsync=off\npsp20.resolution=2\npsp20.frameskip=1\n")
    assert easy.settings(data,"psp",key,psp20=True,disc="ULUS12345")["resolution"] == "2"
    cli("set",banana,"new","ULUS12345","resolution","4")
    assert not old.exists()
    assert "Pause = 1-111" in new.read_text(encoding="utf-8-sig")
    assert cli("view",banana,"new","ULUS12345") == "resolution=4\n"
    cfg = easy.settings(data,"psp",key,psp20=True,disc="ULUS12345")
    assert cfg["resolution"] == "auto" and cfg["vsync"] == "off"
    assert easy.settings(data,"psp",key,psp20=False,disc="ULUS12345")["resolution"] == "auto"
    # Simulate native PPSSPP saving another option and unfamiliar sections.
    with new.open("a", encoding="utf-8") as f:
        f.write("\n[Graphics]\nVerticalSync = True\nFrameSkip = 1\nAutoFrameSkip = True\n")
        f.write("[Sound]\nEnable = False\n[General]\nEnableCheats = True\n")
    assert "frameskip=native-auto" in cli("view",banana,"new","ULUS12345")
    assert "sound=off" in cli("view",banana,"new","ULUS12345")
    cfg = easy.settings(data,"psp",key,psp20=True,disc="ULUS12345")
    assert cfg["frameskip"] == cfg["vsync"] == "auto"
    # A Banana quick-menu change survives a later native save during gameplay.
    cli("set",banana,"new","ULUS12345","resolution","5","--defer")
    assert profile.read_native(new,pending=False)["resolution"] == "4"
    with new.open("a", encoding="utf-8") as f:
        f.write("\n[Graphics]\nInternalResolution = 6\n")
    profile.apply_pending(new)
    assert profile.read_native(new) == {"resolution":"5","frameskip":"native-auto","vsync":"on","sound":"off"}
    assert "EnableCheats = True" in new.read_text(encoding="utf-8-sig")
    assert "Pause = 1-111" in new.read_text(encoding="utf-8-sig")
    cli("set",banana,"new","ULUS12345","resolution","")
    assert "resolution=" not in cli("view",banana,"new","ULUS12345")
    assert easy.settings(data,"psp",key,psp20=True,disc="ULUS12345")["resolution"] == "2"
    cli("set",banana,"old","ULUS12345","resolution","3")
    assert profile.read_native(old)["resolution"] == "3"
    assert "resolution" not in profile.read_native(new)
    (banana/"emulator-defaults.conf").write_text("psp.easypsp_trial=on\n")
    status = menus.batch(banana,"psp",key,{"values":{"filter":"auto-max","panel":"off"}},disc="ULUS12345")
    assert next(row for row in status["options"] if row["key"]=="filter")["current"] == "auto-max"
    assert profile.read_native(new)["filter"] == "auto-max"
    assert next(row for row in status["options"] if row["key"]=="panel")["current"] == "off"
    assert "panel" not in profile.read_native(new)
    status = menus.batch(banana,"psp",key,{"values":{"filter":"inherit"}},disc="ULUS12345")
    assert "filter" not in profile.read_native(new)
    # A game running on Old while the global selector is New uses Old's native game profile.
    other = Path(profile.location(banana,False,"ULUS67890"))
    menus.batch(banana,"psp","psp/Override.iso",{"values":{"resolution":"3","pad_l":"Circle"}},disc="ULUS67890",psp_engine="easypsp_old")
    assert profile.read_native(other)["resolution"]=="3"
    assert menus.resolved(banana,"psp","psp/Override.iso","easypsp_20")["pad_l"]!="Circle"
    assert menus.launch_options(banana,"psp","psp/Override.iso","easypsp_old")[0]["l"]=="Circle"
    assert not profile.location(banana,True,"ULUS67890").exists()
    try:
        profile.location(banana,True,"../ULUS12345")
    except ValueError:
        pass
    else:
        raise AssertionError("metadata escape accepted")
print("PASS PSP profile creation, native edits, deferred writes, selective reset, and version isolation")
