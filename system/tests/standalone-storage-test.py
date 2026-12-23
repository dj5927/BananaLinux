#!/usr/bin/env python3
"""Launch the production adapters against a mock media card (no game assets)."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

USR = Path(__file__).resolve().parents[1] / "rootfs/usr"
LIBEXEC = USR / "libexec/banana"
SCHEMA = USR / "share/banana/duckstation-options.tsv"
DUCK = LIBEXEC / "duckstation-supervisor.py"
sys.path.insert(0, str(LIBEXEC))


def put(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload)
    return path


class NativeStorage(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.data = self.root / "media"
        self.data.mkdir()
        self.runtime = self.root / "runtime"
        self.capture = self.root / "launch.json"

    def fake(self, path, code):
        put(path, f"#!{sys.executable}\nfrom pathlib import Path\nimport json, os, sys\n" + code)
        path.chmod(0o700)
        return path

    def execute(self, args, ok=True, **env):
        self.capture.unlink(missing_ok=True)
        run = subprocess.run(args, text=True, capture_output=True, timeout=15,
                             env={**os.environ, "CAPTURE": str(self.capture), **env})
        if not ok:
            self.assertNotEqual(run.returncode, 0, run.stderr or run.stdout)
            self.assertFalse(self.capture.exists())
            return
        self.assertEqual(run.returncode, 0, (run.stdout, run.stderr))
        return json.loads(self.capture.read_text())

    def duck_launch(self, ok=True):
        engine = self.fake(self.runtime / "duckstation", """
import configparser
cfg=configparser.ConfigParser(strict=False)
cfg.read(sys.argv[sys.argv.index("-settings")+1])
paths=[cfg["MemoryCards"]["Directory"], cfg["Folders"]["SaveStates"]]
Path(os.environ["CAPTURE"]).write_text(json.dumps(paths))
for directory,name in zip(paths, ("fake-card.mcd", "fake-state.sav")):
    p=Path(directory)/name
    if not p.exists(): p.write_text("native write")
Path(os.environ["BANANA_DUCK_READY_FILE"]).touch()
import time
time.sleep(.3)
""")
        put(self.data / "banana/duckstation.conf", 'GPU.Renderer = "Software"\n')
        rom = put(self.data / "roms/psx/game.chd", "artifact-free test")
        run = self.root / "run"
        run.mkdir(exist_ok=True)
        return self.execute([sys.executable, __file__, "duck", str(DUCK), str(rom), str(self.data),
                             str(engine), str(SCHEMA), str(run)], ok)

    def test_duck_fresh_pins_engine_format_and_ignores_flat_retroarch(self):
        retro = put(self.data / "saves/fake-card.srm", "other core")
        places = [self.data / folder / "psx/duckstation" for folder in ("saves", "states")]
        self.assertEqual(self.duck_launch(), [str(p) for p in places])
        self.assertEqual(self.duck_launch(), [str(p) for p in places])
        self.assertEqual(retro.read_text(), "other core")
        self.assertEqual((places[0] / "fake-card.mcd").read_text(), "native write")
        self.assertEqual((places[1] / "fake-state.sav").read_text(), "native write")

    def test_duck_preserves_legacy_independently_and_does_not_merge(self):
        card = put(self.data / "banana/duckstation/memcards/fake-card.mcd", "old card")
        unused = put(self.data / "saves/psx/duckstation/fake-card.mcd", "second copy")
        got = self.duck_launch()
        self.assertEqual(got, [str(card.parent), str(self.data / "states/psx/duckstation")])
        self.assertEqual(card.read_text(), "old card")
        self.assertEqual(unused.read_text(), "second copy")

    def test_duck_does_not_write_via_bad_system_path(self):
        outside = self.root / "outside"
        outside.mkdir()
        (self.data / "saves").symlink_to(outside, target_is_directory=True)
        self.duck_launch(ok=False)
        self.assertEqual(list(outside.iterdir()), [])

    def test_duck_emmc_same_directory_proof(self):
        # Call the same directory selector with the same existing directory
        # inode, equivalent to the eMMC alias without CAP_SYS_ADMIN.
        from standalone_storage import save_dir
        base = self.data / "saves/psx"
        base.mkdir(parents=True)
        suffix = Path("saves/psx/duckstation")
        for _ in range(2):
            self.assertEqual(save_dir(self.data, base, suffix, print, base), self.data / suffix)
        old = put(base / "native.mcd", "legacy")
        self.assertEqual(save_dir(self.data, base, suffix, print, base), base)
        self.assertEqual(old.read_text(), "legacy")

    def kyuhachi_launch(self, disk, ok=True):
        put(self.runtime / "lib/libfluidsynth.so.3", "")
        self.fake(self.runtime / "kyuhachi-x", """
args=sys.argv[1:]
state=Path(args[args.index("--state")+1])
savedir=Path(args[args.index("--savedir")+1])
assert state.parent == savedir
if not state.exists(): state.write_text("quick state")
Path(os.environ["CAPTURE"]).write_text(json.dumps([str(state), state.read_text()]))
""")
        return self.execute([str(LIBEXEC / "run-kyuhachi"), str(disk)], ok,
                            BANANA_KYUHACHI_RUNTIME=str(self.runtime), BANANA_KYUHACHI_DATA=str(self.data),
                            SDL_VIDEODRIVER="dummy")

    def test_kyuhachi_preserves_disk_identity_and_excludes_kairo_states(self):
        first = put(self.data / "roms/pc98/첫 번째/같은 이름.hdi", "disk one")
        second = put(self.data / "roms/pc98/두 번째/같은 이름.hdi", "disk two")
        key = hashlib.sha256(os.fsencode(first)).hexdigest()
        reference = put(self.data / "states/pc98/kairo98/quick.g98s", "other emulator")
        self.assertEqual(self.kyuhachi_launch(first),
                         [str(self.data / "states/pc98/kyuhachi" / key / "quick.g98s"), "quick state"])
        self.assertNotEqual(self.kyuhachi_launch(second)[0], self.kyuhachi_launch(first)[0])
        self.assertEqual(reference.read_text(), "other emulator")
        self.assertEqual(first.read_text(), "disk one")

    def test_kyuhachi_retains_existing_native_slots(self):
        disk = put(self.data / "roms/pc98/keep.hdi", "disk")
        key = hashlib.sha256(os.fsencode(disk)).hexdigest()
        state = put(self.data / "banana/kyuhachix/games" / key / "saves/quick.g98s", "legacy")
        self.assertEqual(self.kyuhachi_launch(disk), [str(state), "legacy"])
        self.assertFalse((self.data / "states/pc98/kyuhachi").exists())

    def rpg_launch(self, entry, ok=True):
        self.fake(self.runtime / "easyrpg/easyrpg-player", """
args=sys.argv[1:]
project=Path(args[args.index("--project-path")+1])
savedir=Path(args[args.index("--save-path")+1])
if not (savedir/"Save01.lsd").exists(): (savedir/"Save01.lsd").write_text(project.name)
Path(os.environ["CAPTURE"]).write_text(json.dumps([str(project),str(savedir)]))
""")
        return self.execute([str(LIBEXEC / "run-rpg"), "easyrpg", str(entry)], ok, SDL_VIDEODRIVER="dummy",
                            BANANA_RPG_RUNTIME=str(self.runtime), BANANA_RPG_DATA=str(self.data),
                            BANANA_RPG_LOG="0")

    def test_rpg_archive_canonical_isolates_names_but_loose_projects_unchanged(self):
        a = put(self.data / "roms/easyrpg/폴더 A/게임.ZIP", "archive one")
        b = put(self.data / "roms/easyrpg/폴더 B/게임.ZIP", "archive two")
        c = put(self.data / "roms/easyrpg/폴더 A/다른 게임.easyrpg", "archive three")
        places = set()
        for entry in (a, b, c):
            project, where = self.rpg_launch(entry)
            self.assertEqual(project, str(entry))
            self.assertEqual(self.data / "saves/easyrpg", Path(where).parent)
            self.assertFalse(entry.with_name(entry.name + ".save").exists())
            self.assertEqual((Path(where) / "Save01.lsd").read_text(), entry.name)
            places.add(where)
        self.assertEqual(len(places), 3)
        loose = put(self.data / "roms/easyrpg/Loose/RPG_RT.ldb", "project")
        self.assertEqual(self.rpg_launch(loose), [str(loose.parent)] * 2)

    def test_rpg_preserves_nonstandard_save_sidecar_and_does_not_copy(self):
        archive = put(self.data / "roms/easyrpg/keep.zip", "game")
        state = put(archive.with_name(archive.name + ".save") / "Save.lgs", "legacy interpreter data")
        self.assertEqual(self.rpg_launch(archive), [str(archive), str(state.parent)])
        self.assertEqual(state.read_text(), "legacy interpreter data")
        self.assertFalse((self.data / "saves/easyrpg").exists())

    def test_rpg_refuses_to_replace_invalid_existing_sidecar(self):
        archive = put(self.data / "roms/easyrpg/odd.zip", "game")
        sidecar = put(archive.with_name(archive.name + ".save"), "user file")
        self.rpg_launch(archive, ok=False)
        self.assertEqual(sidecar.read_text(), "user file")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "duck":
        import importlib.util
        script, rom, root, exe, schema, run = sys.argv[2:]
        spec = importlib.util.spec_from_file_location("duck", script)
        duck = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(duck)
        sys.exit(duck.run(rom, Path(root), Path(exe), Path(schema), Path(run)))
    unittest.main()
