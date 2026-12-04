"""Check opt-in by exact original game, with no real game data in the test."""
import hashlib
import json
import runpy
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
m = runpy.run_path(str(ROOT/"system/rootfs/usr/libexec/banana/mkxp-supervisor.py"))
prepare = m["prepare_infinity_midi"]
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp); game=root/"game"; game.mkdir(); cfg=root/"state"; cfg.mkdir()
    (game/"Korean").mkdir()
    archive=game/"Korean/Scripts.rxdata"; archive.write_bytes(b"test for exact script")
    (game/"Game.ini").write_bytes(b"[Game]\r\nScripts=Korean\\Scripts.rxdata\r\n")
    game_conf=game/"mkxp.json"
    original=b'{\n    // a comment\n    "midiSoundFont": "soundfont.sf2",\n}\n'
    game_conf.write_bytes(original)
    font=root/"default.sf2"; font.write_bytes(b"test bank")
    env={"MKXP_PORTABLE_SOUNDFONT":str(font),"XDG_DATA_HOME":str(cfg)}
    user=cfg/"Pok\u00e9mon Infinity"/"mkxp.json"
    prepare(game,cfg,env)
    assert not user.exists(), "other archive accidentally matched"
    with patch.dict(prepare.__globals__,{"INFINITY334_SCRIPT_SHA":hashlib.sha256(archive.read_bytes()).hexdigest()}):
        existing=game/"SoundFont.SF2"; existing.touch()
        prepare(game,cfg,env)
        assert not user.exists(), "overrode a case-variant local sound bank"
        existing.unlink()
        prepare(game,cfg,env)
        assert json.loads(user.read_bytes()) == {"midiSoundFont":str(font)}
        user.write_bytes(b'{"midiSoundFont":"custom.sf2","keep":true}')
        prepare(game,cfg,env)
        assert json.loads(user.read_bytes()) == {"midiSoundFont":"custom.sf2","keep":True}
        assert game_conf.read_bytes()==original
print("PASS original-only MIDI fallback preserves game data and custom user settings")
