#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
import configparser
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
helper = root / "rootfs/usr/libexec/banana/sa-settings-dscore.py"
catalog = root / "rootfs/usr/share/banana/dscore/settings-0942.tsv"


def run(*argv, ok=True):
    p = subprocess.run([sys.executable, str(helper), *map(str, argv)],
                       check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert (p.returncode == 0) == ok, p
    return p.stdout


with tempfile.TemporaryDirectory(prefix="dscore-settings-") as td:
    base = Path(td)
    original = base / "mnt1/roms/nds/같은 이름.nds"
    mirror = base / "mnt2/roms/nds/같은 이름.nds"
    legacy = base / "emulators/dscore/config/dsperate/dsperate.ini"
    legacy.parent.mkdir(parents=True)
    legacy.write_bytes(b"[video]\nrender_scale = 5\n")
    args = ["--data", base]
    game = [*args, "--game", original]
    other = [*args, "--game", mirror]
    get = lambda option, argv: next(x for x in json.loads(run("view", *argv))["options"] if x["key"] == option)
    def edits(opts, argv, reset=False, ok=True):
        return run("batch", *argv, "--edits", json.dumps(dict(values=opts, reset=reset)), ok=ok)
    assert run("catalog") == catalog.read_bytes()
    assert get("video.gpu3d", game)["current"] == "false"
    assert get("video.gpu3d", [*game, "--language", "ko"])["label"] == "3D 렌더러"
    edits({"video.gpu3d": "true", "banana.scale3d": "2"}, args)
    edits({"banana.scale3d": "3", "banana.filter2d": "3", "audio.volume": "83", "emu.ff_speed": "4"}, game)
    opts = get("banana.scale3d", game)
    assert opts["own"] and (opts["base"], opts["current"]) == ("2", "3")
    opts = get("banana.scale3d", other)
    assert not opts["own"] and (opts["base"], opts["current"]) == ("2", "2")
    cfg, env = base / "session/config/dsperate.ini", base / "session/env"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("[paths]\nsaves = /tmp/진짜 세이브\n[pad]\npause = none\n")
    run("render", *game, "--output", cfg, "--env-output", env)
    reader = configparser.ConfigParser()
    reader.read(cfg, encoding="utf-8")
    assert reader["paths"]["saves"] == "/tmp/진짜 세이브"
    assert reader["pad"]["pause"] == "none"
    assert reader["video"]["gpu3d"] == "true" and reader["audio"]["volume"] == "83"
    assert reader["banana"]["scale3d"] == "3" and reader["emu"]["ff_speed"] == "4"
    assert env.read_text().splitlines() == ["RGDS_VK_SCALE=3", "RGDS_2D_FILTER=3", "RGDS_3D_SMOOTH=1"]
    edits({"video.gpu3d": "false", "banana.scale3d": "13"}, game, ok=False)
    assert get("video.gpu3d", game)["current"] == "true"
    edits({"video.gpu3d": "false", "banana.scale3d": None}, game)
    run("render", *game, "--output", cfg, "--env-output", env)
    assert env.read_text().startswith("RGDS_VK_SCALE=1\n")
    assert get("banana.scale3d", game)["current"] == "2"
    edits({}, game, reset=True)
    assert get("banana.scale3d", game)["current"] == "2"
    assert get("video.gpu3d", game)["current"] == "true"
    assert legacy.read_bytes() == b"[video]\nrender_scale = 5\n"
    assert get("video.gpu3d", other)["current"] == "true"
    run("view", *args, "--game", "relative.nds", ok=False)
print("PASS DSCore generated catalog, game override/inherit/reset, same-title isolation, strict allowlist, old settings and launch INI")
