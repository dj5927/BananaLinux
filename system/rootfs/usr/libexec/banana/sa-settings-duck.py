#!/usr/bin/python3
"""Categorized BananaOS DuckStation SA settings and path-scoped overrides."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

SCHEMA = Path("/usr/share/banana/duckstation-options.tsv")
LIMIT = 1024 * 1024
NATIVE = "native"
# Physical names refer to the RG DS printed layout (SDL uses positions).
PAD_BINDINGS = {
    "a": ("오른쪽 A", "Circle", "A"), "b": ("아래 B", "Cross", "B"),
    "x": ("위 X", "Triangle", "X"), "y": ("왼쪽 Y", "Square", "Y"),
    "up": ("위", "Up", "DPadUp"), "down": ("아래", "Down", "DPadDown"),
    "left": ("왼쪽", "Left", "DPadLeft"), "right": ("오른쪽", "Right", "DPadRight"),
    "select": ("SELECT", "Select", "Back"), "start": ("START", "Start", "Start"),
    "l1": ("L1", "L1", "LeftShoulder"), "r1": ("R1", "R1", "RightShoulder"),
    "l2": ("L2", "L2", "+LeftTrigger"), "r2": ("R2", "R2", "+RightTrigger"),
    "l3": ("L3", "L3", "LeftStick"), "r3": ("R3", "R3", "RightStick"),
}
PAD_KEY_PREFIX = "banana_pad_"
PAD_NATIVE_OPTIONS = {
    "Pad1.Type": ("패드 타입", "게임에 연결할 플레이스테이션 패드를 고릅니다.",
                  (("DigitalController", "일반 디지털 패드"), ("AnalogController", "듀얼쇼크"))),
    "Pad1.ForceAnalogOnReset": ("아날로그 모드 자동 시작",
                  "듀얼쇼크 사용 시 게임 시작 또는 재시작에서 아날로그 모드를 요청합니다. 게임 호환성 설정이 우선할 수 있습니다.",
                  (("true", "켜짐"), ("false", "꺼짐"))),
    "Pad1.AnalogDPadInDigitalMode": ("디지털 모드에서 스틱을 방향키로",
                  "듀얼쇼크가 디지털 모드일 때 왼쪽 스틱을 게임 방향키로 사용합니다.",
                  (("true", "켜짐"), ("false", "꺼짐"))),
}


def pad_rows():
    rows = {}
    for key, (label, help_text, choices) in PAD_NATIVE_OPTIONS.items():
        rows[key] = dict(key=key, label=label, help=help_text, category="input",
                         default=NATIVE, values=[(NATIVE, "기존 값"), *choices])
    targets = [(native, native) for _, native, _ in PAD_BINDINGS.values()]
    for name, (label, _, _) in PAD_BINDINGS.items():
        key = PAD_KEY_PREFIX + name
        rows[key] = dict(key=key, label=label + " 버튼", category="input",
                         help="게임에 전달할 버튼입니다. 바나나 메뉴와 F 핫키는 바뀌지 않습니다.",
                         default=NATIVE, values=[(NATIVE, "기존 값"), ("none", "사용 안 함"), *targets])
    return rows



def game_profile(data, game):
    if not game or not os.path.isabs(game) or any(c in game for c in "\r\n\0"):
        raise ValueError("Invalid PlayStation game path")
    key = hashlib.sha256(os.fsencode(os.path.normpath(game))).hexdigest()
    return data / "duckstation-games" / (key + ".conf")


def category(key):
    if key.startswith("Audio."):
        return "audio"
    if key in ("Main.RewindEnable", "Main.RunaheadFrameCount", "Main.SaveStateOnExit"):
        return "run"
    if key.startswith(("BIOS.", "CDROM.", "Main.")):
        return "system"
    if (key.startswith(("CPU.", "GPU.PGXP")) or key in
            ("GPU.UseThread", "GPU.ThreadedPresentation", "GPU.UseSoftwareRendererForReadbacks")):
        return "advanced"
    return "screen"


def schema_rows(schema):
    rows = {}
    for line in schema.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        key, default, label, help_, allowed, names = line.split("\t")
        allowed, names = allowed.split("|"), names.split("|")
        if not key or key in rows or default not in allowed or len(allowed) != len(names):
            raise ValueError("Invalid DuckStation settings table")
        rows[key] = {
            "key": key, "default": default, "label": label, "help": help_,
            "category": category(key), "values": list(zip(allowed, names)),
        }
    if not rows:
        raise ValueError("Empty DuckStation settings table")
    rows.update(pad_rows())
    return rows


def read_bytes(path):
    if path.parent.is_symlink():
        raise ValueError("Invalid DuckStation settings directory")
    try:
        info = path.lstat()
    except FileNotFoundError:
        return b""
    if not stat.S_ISREG(info.st_mode) or info.st_size > LIMIT:
        raise ValueError("Invalid DuckStation settings file")
    with path.open("rb") as f:
        content = f.read(LIMIT + 1)
    if len(content) > LIMIT:
        raise ValueError("Invalid DuckStation settings file")
    return content


def decode(content):
    return content.decode("utf-8-sig", errors="surrogateescape")


def assignment(line):
    line = line.strip()
    if not line or line[0] in "#;" or "=" not in line:
        return None
    key, value = line.split("=", 1)
    return key.strip(), value.strip().strip('"')


def read_conf(path):
    out = {}
    for line in decode(read_bytes(path)).splitlines():
        pair = assignment(line)
        if pair:
            out[pair[0]] = pair[1]
    return out


def allowed(row, value):
    return isinstance(value, str) and any(value == opt[0] for opt in row["values"])


def typed(values, rows):
    return {key: value for key, value in values.items()
            if key in rows and allowed(rows[key], value)}


def global_file(data):
    return data / "duckstation.conf"


def game_overrides(data, game, rows):
    return typed(read_conf(game_profile(data, game)), rows)


def write_atomic(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix="." + path.name + ".", dir=path.parent, delete=False) as fp:
        tmp = Path(fp.name)
        try:
            fp.write(content)
            fp.flush()
            os.fsync(fp.fileno())
            fp.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def patch_conf(path, changes):
    if not changes:
        return
    original = read_bytes(path)
    source = decode(original)
    kept = [line for line in source.splitlines(keepends=True)
            if (assignment(line) or ("", ""))[0] not in changes]
    suffix = [(k, v) for k, v in changes.items() if v is not None]
    if suffix:
        eol = "\r\n" if "\r\n" in source else "\n"
        if kept and not kept[-1].endswith(("\n", "\r")):
            kept.append(eol)
        kept.extend(k + " = " + v + eol for k, v in suffix)
    new = "".join(kept).encode("utf-8", errors="surrogateescape")
    if original.startswith(b"\xef\xbb\xbf"):
        new = b"\xef\xbb\xbf" + new
    if new != original:
        write_atomic(path, new)


class Settings:
    def __init__(self, data, game="", schema=SCHEMA):
        self.data, self.game = data, game
        self.rows = schema_rows(schema)
        self.scope = game_profile(data, game) if game else global_file(data)

    def state(self):
        base = {k: row["default"] for k, row in self.rows.items()}
        default_overrides = typed(read_conf(global_file(self.data)), self.rows)
        if self.game:
            return {**base, **default_overrides}, game_overrides(self.data, self.game, self.rows)
        return base, default_overrides

    def view(self):
        base, own = self.state()
        return {"ok": True, "system": "psx", "core": "duckstation_sa",
                "frontend": "duckstation_sa", "name": "DuckStation SA", "core_name": "DuckStation SA",
                "modified": len(own), "options": [
                    {**row, "base": base[k], "current": own.get(k, base[k]), "own": k in own}
                    for k, row in self.rows.items()
                    if not (k in ("Pad1.ForceAnalogOnReset", "Pad1.AnalogDPadInDigitalMode")
                            and own.get("Pad1.Type", base["Pad1.Type"]) == "DigitalController")]}

    def edit(self, edits):
        if not isinstance(edits, dict) or set(edits) - {"reset", "values"}:
            raise ValueError("Invalid settings batch")
        reset, changes = edits.get("reset", False), edits.get("values", {})
        if not isinstance(reset, bool) or not isinstance(changes, dict):
            raise ValueError("Invalid settings batch")
        for key, value in changes.items():
            if key not in self.rows or (value is not None and not allowed(self.rows[key], value)):
                raise ValueError("Invalid DuckStation setting or value")
        if reset:
            changes = {**dict.fromkeys(self.rows), **changes}
        if changes:
            self.data.mkdir(parents=True, exist_ok=True)
            with (self.data / ".duckstation-settings.lock").open("a+b") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                patch_conf(self.scope, changes)
        return self.view()


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("view", "batch", "get"))
    parser.add_argument("--data", type=Path, default=Path("/data/banana"))
    parser.add_argument("--system", choices=("psx",), default="psx")
    parser.add_argument("--game", default="")
    parser.add_argument("--edits", default="{}")
    parser.add_argument("--key", default="")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--schema", type=Path, default=Path(os.environ.get("BANANA_DUCK_OPTIONS",str(SCHEMA))))
    # These generic launcher flags aren't needed for the pinned native backend.
    parser.add_argument("--core", default="")
    parser.add_argument("--language", default="")
    parser.add_argument("--systems", default="")
    args = parser.parse_args(argv)
    try:
        s = Settings(args.data, args.game, args.schema)
        if args.command == "get":
            base, own = s.state()
            if args.key not in base:
                raise ValueError("Unknown DuckStation setting")
            print(own.get(args.key, base[args.key]))
            return 0
        result = s.edit(json.loads(args.edits)) if args.command == "batch" else s.view()
    except (OSError, ValueError) as e:
        result = {"ok": False, "error": str(e)}
    output = json.dumps(result, ensure_ascii=False)
    if args.output:
        write_atomic(args.output, (output + "\n").encode("utf-8"))
    else:
        print(output)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
