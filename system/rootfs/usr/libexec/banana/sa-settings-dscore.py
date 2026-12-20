#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pocket Native-style settings protocol for the separately installed DSCore 0.9.4.2."""
import argparse
import configparser
import fcntl
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

# Real settings are read in DSCore's frontend/sdl/main.cpp. The three
# presentation knobs read by the engine via its environment use banana.*.
BOOL = (("false", "Off", "끄기"), ("true", "On", "켜기"))
SCALES = tuple((str(n), f"{n}×", f"{n}배") for n in range(1, 6))
ROWS = (
    ("screen", "video.gpu3d", "3D renderer", "3D 렌더러", "Vulkan renders DS polygons on the GPU; if startup fails, BananaOS retries at native resolution.",
     "Vulkan은 3D를 GPU로 그립니다. 시작에 실패하면 기본 해상도로 다시 실행합니다.", "false",
     (("false", "Software", "소프트웨어"), ("true", "Vulkan", "Vulkan"))),
    ("screen", "banana.scale3d", "Internal 3D resolution", "3D 내부 해상도", "Vulkan only. Start at 2×; software uses 1×.",
     "Vulkan 전용입니다. 2배부터 시험하세요. 소프트웨어는 1배로 실행됩니다.", "1", SCALES),
    ("screen", "banana.filter2d", "2D filter", "2D 화면 필터", "Expands DS pixels for the panel without changing the game resolution.",
     "게임 내부 해상도는 그대로 두고 화면에 표시되는 2D 화질을 조절합니다.", "0",
     (("0", "Native", "기본"), ("1", "Sharp", "선명"), ("2", "Smooth", "부드럽게"),
      ("3", "Crisp", "크리스프"), ("4", "HD", "HD"), ("5", "HD Soft", "HD 부드럽게"))),
    ("screen", "banana.smooth3d", "Smooth 3D", "3D 부드럽게", "Smooths the enhanced 3D image before it is sent to the panel.",
     "고해상도 3D 화면을 패널에 보내기 전에 부드럽게 처리합니다.", "true", BOOL),
    ("screen", "video.adaptive", "Adaptive 3D resolution", "적응형 3D 해상도", "Temporarily lowers Vulkan 3D resolution when rendering falls behind.",
     "렌더링이 밀리면 Vulkan 3D 해상도를 잠시 낮춥니다.", "true", BOOL),
    ("screen", "video.aa", "Anti-aliasing", "계단 현상 완화", "Smooths polygon edges; Vulkan uses multisampling and may run slower.",
     "폴리곤 가장자리를 부드럽게 그립니다. Vulkan 멀티샘플링은 느려질 수 있습니다.", "false", BOOL),
    ("screen", "video.gpu_present", "Display scaler", "화면 확대 처리", "Auto tries RGA first, then Vulkan. Unsupported hardware paths use CPU scaling.",
     "자동은 RGA를 우선 사용합니다. 지원하지 않는 경로는 CPU로 확대합니다.", "true",
     (("true", "Auto", "자동"), ("rga", "RGA", "RGA"), ("vulkan", "Vulkan", "Vulkan"), ("false", "CPU", "CPU"))),
    ("screen", "video.fps", "FPS on startup", "시작할 때 FPS 표시", "Show the frame-rate counter when a game starts. F + L2 still toggles it.",
     "게임을 켤 때 프레임 수를 표시합니다. 실행 중에는 F + L2로 전환합니다.", "false", BOOL),
    ("audio", "audio.volume", "Game volume", "게임 소리 크기", "Affects this emulator's game audio only.",
     "이 에뮬레이터의 게임 소리에만 적용합니다.", "100",
     tuple((str(n), f"{n}%", f"{n}%") for n in range(0, 101, 5))),
    ("audio", "audio.mic", "Microphone", "마이크", "Allow the game to use the DS microphone.",
     "게임이 DS 마이크를 사용하도록 허용합니다.", "true", BOOL),
    ("run", "emu.frameskip", "Frame skip", "프레임 스킵", "Sets the maximum consecutive frames to skip. Zero preserves every frame.",
     "연속해서 건너뛸 수 있는 화면 수를 조절합니다. 0은 끄기입니다.", "0",
     (("0", "Off", "끄기"), ("1", "1", "1"), ("2", "2", "2"), ("3", "3", "3"))),
    ("run", "emu.frameskip_mode", "Frame skip mode", "프레임 스킵 방식", "Adaptive skips only when behind; Fixed always skips at the selected interval.",
     "적응형은 지연될 때만, 고정은 정해진 간격으로 건너뜁니다.", "adaptive",
     (("adaptive", "Adaptive", "적응형"), ("fixed", "Fixed", "고정"))),
    ("run", "emu.ff_speed", "Fast-forward speed floor", "빨리감기 최소 배속", "Set the minimum fast-forward speed. Unlimited has no cap.",
     "빨리감기의 최소 배속을 정합니다. 무제한은 제한 없이 실행합니다.", "0",
     (("0", "Unlimited", "무제한"),) + tuple((str(n), f"{n}×", f"{n}배") for n in range(1, 6))),
    ("run", "emu.timing", "CPU timing", "CPU 타이밍", "Exact timing can fix game compatibility but may run slower.",
     "정확 모드는 일부 게임의 호환성을 높이지만 느려질 수 있습니다.", "fast",
     (("fast", "Fast", "빠르게"), ("exact", "Exact", "정확하게"))),
)
SCHEMA = {row[1]: row for row in ROWS}


def profile_root(data):
    return data / "emulators" / "dscore-0942" / "profiles"


def profile_path(data, game):
    root = profile_root(data)
    if not game:
        return root / "global.json"
    if not os.path.isabs(game) or any(c in game for c in "\r\n\0"):
        raise ValueError("Invalid NDS game path")
    key = hashlib.sha256(os.fsencode(os.path.normpath(game))).hexdigest()
    return root / (key + ".json")


def valid_value(key, value):
    return isinstance(value, str) and (
        any(value == option[0] for option in SCHEMA[key][-1])
        or (key == "audio.volume" and value.isascii() and value.isdigit()
            and len(value) <= 3 and value == str(int(value)) and 0 <= int(value) <= 100))


def read_profile(path):
    try:
        with path.open(encoding="utf-8") as handle:
            doc = json.load(handle)
    except FileNotFoundError:
        return {}
    if not isinstance(doc, dict):
        raise ValueError("Invalid DSCore profile")
    return {key: value for key, value in doc.items()
            if key in SCHEMA and valid_value(key, value)}


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as handle:
        tmp = Path(handle.name)
        try:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def apply_edits(path, edits):
    if not isinstance(edits, dict) or set(edits) - {"reset", "values"}:
        raise ValueError("Invalid DSCore edit")
    reset, edits = edits.get("reset", False), edits.get("values", {})
    if not isinstance(reset, bool) or not isinstance(edits, dict):
        raise ValueError("Invalid DSCore edit")
    for key, value in edits.items():
        if key not in SCHEMA or (value is not None and not valid_value(key, value)):
            raise ValueError("Unknown DSCore option or value")
    path.parent.mkdir(parents=True, exist_ok=True)
    with (path.parent / ".settings.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        profile = {} if reset else read_profile(path)
        for key, value in edits.items():
            if value is None:
                profile.pop(key, None)
            else:
                profile[key] = value
        write_atomic(path, json.dumps(profile, ensure_ascii=False, sort_keys=True) + "\n")


def render(args, common, own):
    if not args.output or not args.env_output:
        raise ValueError("Missing launch output path")
    if args.output.resolve() == args.env_output.resolve():
        raise ValueError("Launch output paths must differ")
    # The wrapper seeds an isolated, per-launch INI with the necessary
    # video, save and input paths. ConfigParser rewrites that copy only.
    cfg = configparser.ConfigParser(interpolation=None, strict=False)
    if args.output.is_file():
        cfg.read(args.output, encoding="utf-8")
    current = {row[1]: row[6] for row in ROWS}
    current.update(common)
    current.update(own)
    for key, value in current.items():
        section, field = key.split(".", 1)
        if not cfg.has_section(section):
            cfg.add_section(section)
        cfg.set(section, field, value)
    # The external RGA/Vulkan scaler takes native frames and bypasses the
    # engine's 2D reconstruction. Override this launch copy only; the profile
    # retains its selected scaler for use when the filter is disabled.
    if current["banana.filter2d"] != "0":
        cfg.set("video", "gpu_present", "false")
    scale = current["banana.scale3d"] if current["video.gpu3d"] == "true" else "1"
    smooth = "1" if current["banana.smooth3d"] == "true" else "0"
    from io import StringIO
    buf = StringIO()
    cfg.write(buf)
    write_atomic(args.output, buf.getvalue())
    write_atomic(args.env_output,
                 f"RGDS_VK_SCALE={scale}\nRGDS_2D_FILTER={current['banana.filter2d']}\nRGDS_3D_SMOOTH={smooth}\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("view", "batch", "render", "catalog"))
    parser.add_argument("--system", choices=("nds",), default="nds")
    parser.add_argument("--data", type=Path, default=Path("/data/banana"))
    parser.add_argument("--game", default="")
    parser.add_argument("--language", default="en")
    parser.add_argument("--edits", default="{}")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--env-output", type=Path)
    args = parser.parse_args()
    if args.command == "catalog":
        groups = {"screen": "video", "audio": "audio", "run": "emu"}
        for order, (category,key,title_en,title_ko,help_en,help_ko,default,vals) in enumerate(ROWS):
            rule = "n:0:100:5" if key == "audio.volume" else "e:" + "|".join(v for v,_,_ in vals)
            print("\t".join((groups[category],str(order),key,title_ko,default,rule,help_ko)))
        return
    path = profile_path(args.data, args.game)
    if args.command == "batch":
        apply_edits(path, json.loads(args.edits))
    common = read_profile(profile_path(args.data, "")) if args.game else {}
    own = read_profile(path)
    if args.command == "render":
        render(args, common, own)
        return
    ko = args.language == "ko"
    result = []
    for category, key, title_en, title_ko, help_en, help_ko, default, vals in ROWS:
        base = common.get(key, default)
        if key == "audio.volume":
            vals = tuple(sorted(set(vals) | {(v,f"{v}%",f"{v}%") for v in (base,own.get(key,base))},
                                key=lambda v: int(v[0])))
        result.append(dict(key=key, category=category, label=title_ko if ko else title_en,
                           help=help_ko if ko else help_en, current=own.get(key, base), base=base,
                           own=key in own, values=[(v, kr if ko else en) for v, en, kr in vals]))
    print(json.dumps(dict(ok=True, system="nds", name="DSCore", frontend="standalone",
                          modified=len(own), options=result), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, UnicodeError, ValueError, configparser.Error) as error:
        print(json.dumps(dict(ok=False, error=str(error)), ensure_ascii=False))
        sys.exit(1)
