#!/usr/bin/env python3
"""Share the native PSP, Dreamcast and ScummVM settings between BananaOS menus."""
import argparse
import configparser
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

import psp_native_profile as native_psp


SYSTEM_NAMES = {"yabadabadoo": "Yabadabadoo", "saturn": "Yaba Sanshiro (Pirry)", "psp": "EasyPSP (PPSSPP)", "dreamcast": "EasyCast (Flycast)", "scummvm": "ScummVM (SA)"}
AUTO = ("auto", "Auto")
ON_OFF = (AUTO, ("on", "On"), ("off", "Off"))
PANEL = (AUTO, ("on", "Game panel"), ("off", "Off"))
PSP_KEYS = {
    "b": 190, "y": 188, "select": 196, "start": 197,
    "up": 19, "down": 20, "left": 21, "right": 22,
    "a": 189, "x": 191, "l": 193, "r": 192,
    "l2": 4034, "r2": 4036, "l3": 106, "r3": 107,
}
PSP_ACTIONS = {
    "Circle": "Circle", "Cross": "Cross", "Square": "Square", "Triangle": "Triangle",
    "Up": "Up", "Down": "Down", "Left": "Left", "Right": "Right",
    "Start": "Start", "Select": "Select", "L": "L", "R": "R",
    "An.Up": "Analog up", "An.Down": "Analog down", "An.Left": "Analog left", "An.Right": "Analog right",
}
# Native Flycast mappings consume SDL_JOYBUTTON raw button numbers for the
# built-in RG DS controller, not SDL_GameController logical button IDs.
DC_KEYS = {
    "a": 1, "b": 0, "x": 2, "y": 3, "l": 4, "r": 5, "l2": 6, "r2": 7,
    "select": 8, "start": 9, "l3": 11, "r3": 12,
    "up": 13, "down": 14, "left": 15, "right": 16,
}
DC_ACTIONS = {
    "btn_a": "A", "btn_b": "B", "btn_x": "X", "btn_y": "Y",
    "btn_start": "Start", "btn_dpad1_up": "Up", "btn_dpad1_down": "Down",
    "btn_dpad1_left": "Left", "btn_dpad1_right": "Right",
    "btn_trigger_left": "Left trigger", "btn_trigger_right": "Right trigger",
    "axis_up": "Analog up", "axis_down": "Analog down", "axis_left": "Analog left", "axis_right": "Analog right",
}
PAD_HELP = "Change this gameplay button only. Banana menu and F shortcuts do not change. Applies next launch."
NEXT_HELP = "Changes apply the next time this game is started."


def rows_for(system):
    if system == "yabadabadoo":
        toggle = (("disabled","Off"), ("enabled","On"))
        enabled = (("enabled","On"), ("disabled","Off"))
        return [
            ("frameskip", "Frame skipping", "run", "disabled",
             (("disabled","Off"), (AUTO), ("auto_threshold","Auto (Threshold)"), ("fixed_interval","Fixed")), NEXT_HELP),
            ("frameskip_threshold", "Frameskip Threshold (%)", "run", "33",
             tuple((str(x),str(x)+"%") for x in range(15,61,3)), "Used by Auto (Threshold)."),
            ("frameskip_interval", "Frameskip Interval", "run", "3",
             tuple((str(x),str(x)) for x in range(1,6)), "Fixed skip count, or the maximum consecutive skips in Auto."),
            ("frameskip_sprites", "Skip VDP1 drawing", "run", "disabled", toggle, "Only on skipped frames; FMV and polygons may stutter."),
            ("vdp1_draw_timing", "VDP1 Draw Timing", "screen", "frame_change",
             (("frame_change","After Frame Change"), ("every_frame","Every Frame")), NEXT_HELP),
            ("video_standard", "Video Standard", "screen", "auto",
             (AUTO, ("ntsc","NTSC (60 Hz)"), ("pal","PAL (50 Hz)")), NEXT_HELP),
            ("rotation_line_color", "Per-pixel rotation colors", "screen", "enabled", enabled, NEXT_HELP),
            ("m68k_idle_skip", "Sound CPU Idle Skipping", "audio", "enabled", enabled, NEXT_HELP),
            ("sound_thread", "Sound CPU on Second Core", "audio", "enabled", enabled, NEXT_HELP),
            ("accurate_dsp", "Saturn Sound DSP (Experimental)", "audio", "disabled", toggle, "Some games need DSP for voices or effects. May run slower. Applies next launch."),
            ("multitap_port1", "Port 1 Multitap", "input", "disabled", toggle, NEXT_HELP),
            ("multitap_port2", "Port 2 Multitap", "input", "disabled", toggle, NEXT_HELP),
            ("addon_cartridge", "Add-on Cartridge", "advanced", "4M_ram",
             (("none","Off"), ("1M_ram","1 MB RAM"), ("4M_ram","4 MB RAM")), NEXT_HELP),
            ("bios", "Saturn BIOS", "advanced", "auto", (AUTO, ("japan","Japan"), ("usa_europe","USA / Europe")), NEXT_HELP),
            ("numthreads", "Render worker count", "run", "4", tuple((str(x),str(x)) for x in (1,2,4,8,16,32)), NEXT_HELP),
            ("worker_priority", "Render worker priority", "run", "low", (("low","Low"), ("normal","Normal")), NEXT_HELP),
        ]
    if system == "saturn":
        b = (("off", "Off"), ("on", "On"))
        volume = tuple((str(x), f"{x}%") for x in range(0,151,25))
        return [
            ("resolution", "Internal resolution", "screen", "3", (("3", "Original"), ("2", "2x"), ("1", "4x")), NEXT_HELP),
            ("aspect", "Aspect ratio", "screen", "0", (("0", "Original"), ("1", "4:3"), ("2", "16:9")), NEXT_HELP),
            ("interlace", "Half-height interlaced backgrounds", "screen", "off", b, NEXT_HELP),
            ("frameskip", "Frame skipping", "run", "off", b, NEXT_HELP),
            ("compute", "Use compute shader", "run", "on", b, NEXT_HELP),
            ("dsp", "Sound DSP", "audio", "off", b, NEXT_HELP),
            ("cdda", "CD Music", "audio", "100", volume, NEXT_HELP),
            ("effects", "Sound Effects", "audio", "100", volume, NEXT_HELP),
            ("bios", "Saturn BIOS", "advanced", "auto", (AUTO, ("hle", "Emulated BIOS"), ("real", "BIOS file")), NEXT_HELP),
        ]
    if system == "scummvm":
        return [
            ("computer_panel", "Bottom screen at startup", "screen", "menu",
             (("menu", "Game panel"), ("mouse", "Touch mouse"), ("keyboard", "Touch keyboard")), NEXT_HELP),
            ("aspect", "Aspect ratio", "screen", "auto", ON_OFF, NEXT_HELP),
            ("filtering", "Texture filtering", "screen", "auto", ON_OFF, NEXT_HELP),
            ("subtitles", "Subtitles", "run", "auto", ON_OFF, NEXT_HELP),
        ]
    rows = [
        ("panel", "Second screen", "screen", "auto", PANEL, NEXT_HELP),
        ("resolution", "Internal resolution", "screen", "auto", (AUTO, ("1", "1x"), ("2", "2x"), ("3", "3x")), NEXT_HELP),
        ("frameskip", "Frame skipping", "run", "auto", (AUTO, ("0", "Off"), ("1", "1"), ("2", "2")), NEXT_HELP),
        ("vsync", "VSync", "screen", "auto", ON_OFF, NEXT_HELP),
        ("filter", "Texture filtering", "screen", "auto", (AUTO, ("nearest", "Nearest"), ("linear", "Linear")), NEXT_HELP),
    ]
    if system == "psp":
        rows.append(("sound", "Game audio", "audio", "auto", ON_OFF, NEXT_HELP))
    else:
        rows += [
            ("fps", "Show FPS", "screen", "auto", ON_OFF, NEXT_HELP),
            ("pad_type", "Gamepad type", "input", "native",
             (("native", "Native mapping"), ("0", "Dreamcast controller"),
              ("4", "Arcade stick"), ("8", "Twin stick")), NEXT_HELP),
            ("fast_loading", "GD-ROM Fast Loading", "advanced", "auto",
             (AUTO, ("off", "Off"), ("on", "On")), "Off is safest; some games may fail when enabled."),
        ]
    buttons, actions = (PSP_KEYS, PSP_ACTIONS) if system == "psp" else (DC_KEYS, DC_ACTIONS)
    values = (("native", "Native mapping"), *actions.items(), ("disabled", "Disabled"))
    for button in buttons:
        rows.append(("pad_" + button, button.upper() + " button", "input", "native", values, PAD_HELP))
    return rows


def read_conf(path):
    try:
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines(keepends=True)
    except FileNotFoundError:
        lines = []
    values = {}
    for line in lines:
        if "=" in line and not line.lstrip().startswith(("#", ";")):
            k, v = line.split("=", 1)
            values[k.strip()] = v.strip()
    return lines, values


def atomic(path, lines, changes):
    result = []
    for line in lines:
        key = line.split("=", 1)[0].strip()
        if "=" not in line or key not in changes or line.lstrip().startswith(("#", ";")):
            result.append(line)
    if result and not result[-1].endswith("\n"):
        result[-1] += "\n"
    result.extend(f"{k} = {v}\n" for k, v in changes.items() if v is not None)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", prefix=".sa-controllers-", dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            if path.is_file():
                os.fchmod(out.fileno(), path.stat().st_mode & 0o777)
            out.writelines(result)
            out.flush()
            os.fsync(out.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def game_key(system, game, provided=""):
    if provided:
        if not provided.startswith(system + "/") or "\n" in provided or "\r" in provided:
            raise ValueError("Invalid game profile key")
        return provided
    path = Path(game)
    parts = path.parts
    if system in parts:
        idx = len(parts) - 1 - list(reversed(parts)).index(system)
        if idx + 1 < len(parts):
            return "/".join(parts[idx:])
    return system + "/" + path.name


def game_prefix(key):
    return key.encode("utf-8", "surrogateescape").hex() + "."


def scopes(data, system, key, psp_engine=""):
    base = data / "emulator-defaults.conf"
    _, defaults = read_conf(base)
    _, legacy = read_conf(data / "easypsp-trial.conf")
    psp20 = system == "psp" and defaults.get("psp.easypsp_trial", "on" if legacy.get("mode") in ("on", "firmware", "xmb") else "off") == "on"
    if system == "psp" and psp_engine in ("easypsp_old", "easypsp_20"):
        psp20 = psp_engine == "easypsp_20"
    platform = "psp20" if psp20 else system
    if not key:
        return base, platform + ".", base, platform + "."
    return data / "rpg-per-game.conf", game_prefix(key) + ("psp20." if psp20 else "yabadabadoo." if system=="yabadabadoo" else ""), base, platform + "."


def decide(value, fallback, choices):
    value = value if value in choices else {"inherit": "auto", "": "auto"}.get(value)
    return value if value in choices else fallback


def _native_psp_path(data, system, key, disc, default_prefix):
    if system != "psp" or not key or not disc:
        return None
    return native_psp.location(data, default_prefix == "psp20.", disc)


def view(data, system, key="", disc="", psp_engine=""):
    ownpath, prefix, defaultpath, defaultprefix = scopes(data, system, key, psp_engine)
    _, own = read_conf(ownpath)
    _, platform = read_conf(defaultpath)
    profile = _native_psp_path(data, system, key, disc, defaultprefix)
    shared = native_psp.read_native(profile) if profile else {}
    options = []
    for k, label, category, default, choices, help_text in rows_for(system):
        native = bool(profile and k in native_psp.FIELDS)
        if native:
            choices = native_psp.menu_choices(k, choices)
            if k in shared and shared[k] not in dict(choices):
                choices = (*choices, (shared[k], "Native custom setting"))
        allowed = dict(choices)
        base = decide(platform.get(defaultprefix+k), default, allowed) if key else default
        current = shared[k] if k in shared else decide(own.get(prefix+k), base, allowed)
        options.append(dict(key=k, label=label, category=category, default=default, base=base,
                            current=current, own=k in shared or prefix+k in own, locked=False, values=list(choices), help=help_text))
    return {"ok": True, "system": system, "core": system, "name": SYSTEM_NAMES[system], "frontend": "standalone",
            "scope": str(ownpath), "categories": {}, "options": options, "modified": sum(x["own"] for x in options)}


def batch(data, system, key, edits, disc="", defer=False, psp_engine=""):
    if not isinstance(edits, dict) or set(edits)-{"values", "reset"}:
        raise ValueError("Invalid settings batch")
    values, reset = edits.get("values", {}), edits.get("reset", False)
    if not isinstance(values, dict) or not isinstance(reset, bool):
        raise ValueError("Invalid settings batch")
    path, prefix, _, defaultprefix = scopes(data, system, key, psp_engine)
    native = _native_psp_path(data, system, key, disc, defaultprefix)
    allowed = {k: dict(native_psp.menu_choices(k, choices) if native and k in native_psp.FIELDS else choices)
               for k, _, _, _, choices, _ in rows_for(system)}
    for k, v in values.items():
        if k not in allowed or v is not None and (not isinstance(v, str) or v not in allowed[k]):
            raise ValueError("Unsupported option or value")
    edits = {k: None for k in allowed} if reset else {}
    edits.update(values)
    if edits:
        data.mkdir(parents=True, exist_ok=True)
        with (data / ".sa-controllers.lock").open("ab") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            shared = {k: None if v in (None, "inherit") else v for k,v in edits.items()
                      if native and k in native_psp.FIELDS}
            if shared:
                native_psp.update_many(native, shared, defer)
            lines, _ = read_conf(path)
            atomic(path, lines, {prefix+k:None if k in shared else v for k,v in edits.items()})
    return view(data, system, key, disc, psp_engine)


def resolved(data, system, key, psp_engine=""):
    return {row["key"]: row["current"] for row in view(data, system, key, psp_engine=psp_engine)["options"]}


def launch_options(data, system, key, psp_engine=""):
    values = resolved(data, system, key, psp_engine)
    mapping = {k[4:]:v for k,v in values.items() if k.startswith("pad_") and k != "pad_type" and v != "native"}
    extra = []
    if system == "dreamcast" and values["pad_type"] in ("0", "4", "8"):
        # Verified transient option in Flycast; never saved to the native emu.cfg.
        extra = ["-config", "input:device1=" + values["pad_type"]]
    return mapping, extra


def psp_mapping(path, mapping, ini_set, only_existing=False):
    cfg = configparser.ConfigParser(interpolation=None, strict=False)
    cfg.optionxform = str
    cfg.read(path, encoding="utf-8-sig")
    if only_existing and not cfg.has_section("ControlMapping"):
        return
    translated = {f"10-{PSP_KEYS[k]}": v for k,v in mapping.items() if k in PSP_KEYS and (v in PSP_ACTIONS or v == "disabled")}
    if not translated:
        return
    edits = {}
    for action in PSP_ACTIONS:
        previous = [v.strip() for v in cfg.get("ControlMapping", action, fallback="").split(",") if v.strip()]
        # A PPSSPP binding can be a chord. When its customized physical button
        # occurs on a game input, remove that game binding, not any hotkey.
        kept = [v for v in previous if not set(v.split(":")) & translated.keys()]
        kept.extend(source for source, target in translated.items() if target == action and source not in kept)
        if kept != previous:
            edits[action] = ",".join(kept)
    if edits:
        ini_set(path, {"ControlMapping": edits})


def dc_mapping(path, mapping):
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    section_rx = re.compile(r"^\s*\[([^\]]+)\]\s*(?:[;#].*)?$")
    plain = re.compile(r"^\s*bind(\d+)\s*=\s*(\d+):([^;#\s]+)(.*)$")
    dig = next((i for i, line in enumerate(lines) if line.strip() == "[digital]"), None)
    if dig is None:
        return
    end = next((i for i in range(dig+1,len(lines)) if section_rx.match(lines[i])),len(lines))
    overrides = {DC_KEYS[k]:v for k,v in mapping.items() if k in DC_KEYS and (v in DC_ACTIONS or v == "disabled")}
    claims, retained, comments = set(), [], []
    for line in lines[dig+1:end]:
        match = plain.match(line)
        if not match:
            # Preserve unknown native syntax; don't rewrite a potentially
            # different mapping format when it contains an unrecognized bind.
            if re.match(r"\s*bind\d+\s*=", line):
                return
            comments.append(line)
            continue
        source, target = int(match[2]), match[3]
        if target not in DC_ACTIONS:
            claims.add(source)
        retained.append((source,target,match[4]))
    for source in claims:
        overrides.pop(source,None)  # a native shortcut always wins over gameplay
    adjusted = [(source,target,comment) for source,target,comment in retained if source not in overrides or target not in DC_ACTIONS]
    adjusted.extend((source,target,"") for source,target in overrides.items() if target != "disabled")
    if adjusted != retained:
        lines[dig+1:end] = [f"bind{i} = {source}:{target}{comment}" for i,(source,target,comment) in enumerate(adjusted)] + comments
        path.write_text("\n".join(lines)+"\n", encoding="utf-8")


def shadow(source, target, copied, excluded=()):
    target.mkdir(parents=True, exist_ok=True)
    for child in source.iterdir():
        if child.name in excluded:
            continue
        dst = target / child.name
        if child.is_file() and copied(child):
            shutil.copyfile(child, dst)
        else:
            dst.symlink_to(child.absolute(), target_is_directory=child.is_dir())


def stage_easy_pad(user, system, mapping, session, ini_set, shared_psp=None):
    """Use temporary controller files, never the player's native originals."""
    config = user / "config"
    target = session / "config"
    if system == "psp":
        persistent = config / "ppsspp/PSP"
        # These paths may be absent on a clean installation; create them on
        # the original storage before constructing the overlay, not under /run.
        if shared_psp is None:
            for name in ("SAVEDATA", "PPSSPP_STATE", "SCREENSHOT", "Cheats", "TEXTURES", "GAME"):
                (persistent/name).mkdir(parents=True, exist_ok=True)
        shadow(config, target, lambda p: False, ("ppsspp",))
        shadow(config/"ppsspp", target/"ppsspp", lambda p: False, ("PSP",))
        backing = shared_psp if shared_psp is not None else persistent
        shadow(backing, target/"ppsspp/PSP", lambda p: False, tuple(p.name for p in backing.iterdir() if p.name.casefold() == "system"))
        ctrl = target/"ppsspp/PSP/SYSTEM"
        if not mapping and shared_psp is not None:
            # Individual mode with no override uses the native SYSTEM directly.
            ctrl.symlink_to((persistent/"SYSTEM").absolute(), target_is_directory=True)
            return target
        shadow(persistent/"SYSTEM", ctrl, lambda p: p.name == "controls.ini" or p.name.endswith("_ppsspp.ini"))
        psp_mapping(ctrl/"controls.ini", mapping, ini_set)
        for p in ctrl.glob("*_ppsspp.ini"):
            psp_mapping(p, mapping, ini_set, only_existing=True)
    else:
        flycast = config/"flycast"
        shadow(config, target, lambda p: False, ("flycast",))
        out = target/"flycast"
        shadow(flycast, out, lambda p: False, ("mappings",))
        native = flycast/"mappings"
        shadow(native, out/"mappings", lambda p: p.match("SDL_retrogame_joypad*.cfg"))
        for p in (out/"mappings").glob("SDL_retrogame_joypad*.cfg"):
            dc_mapping(p,mapping)
    return target


# PPSSPP saves game settings beside controls.ini. With a controller shadow,
# persist only changed native profiles after an orderly exit.
_PSP_PROFILE = re.compile(r"[A-Za-z0-9_-]{1,128}_ppsspp\.ini")
_PSP_CONTROL_SECTION = re.compile(r"(?m)^\s*\[ControlMapping\][^\n]*\n(?:(?![ \t]*\[)[^\n]*\n)*")

def psp_profile_snapshot(directory):
    return {p.name: p.read_bytes() for p in directory.iterdir()
            if _PSP_PROFILE.fullmatch(p.name) and not p.is_symlink() and p.is_file()}

def _psp_profile_without_overlay(blob, native, masked):
    parsed = configparser.ConfigParser(interpolation=None, strict=False)
    parsed.optionxform = str
    def load(data):
        cfg = type(parsed)(interpolation=None, strict=False)
        cfg.optionxform = str
        cfg.read_string(data.decode("utf-8-sig"))
        return dict(cfg.items("ControlMapping")) if cfg.has_section("ControlMapping") else {}
    current, original = load(blob), load(native)
    if not current:
        return blob
    for action in PSP_ACTIONS:
        if action not in current and action not in original:
            continue
        def chords(settings):
            return [v.strip() for v in settings.get(action, "").split(",") if v.strip()]
        def forced(chord):
            return bool(masked.intersection(chord.split(":")))
        kept = [v for v in chords(current) if not forced(v)]
        for chord in chords(original):
            if forced(chord) and chord not in kept:
                kept.append(chord)
        current[action] = ",".join(kept)
    original_text = blob.decode("utf-8-sig")
    if not original_text.endswith("\n"):
        original_text += "\n"
    controls = "[ControlMapping]\n" + "".join(f"{k} = {v}\n" for k, v in current.items())
    result, count = _PSP_CONTROL_SECTION.subn(lambda _: "\n" + controls, original_text, count=1)
    if count != 1:
        raise ValueError("could not isolate PPSSPP ControlMapping")
    return result.encode("utf-8-sig")

def persist_psp_profiles(persistent, live, before, originals, mapping, log):
    if live.is_symlink():  # no controller overrides: PPSSPP uses native files directly
        return
    masked = {f"10-{PSP_KEYS[k]}" for k, v in mapping.items()
              if k in PSP_KEYS and (v in PSP_ACTIONS or v == "disabled")}
    after = psp_profile_snapshot(live)
    for name in sorted(before.keys() | after.keys()):
        initial, final = before.get(name), after.get(name)
        if initial == final:
            continue
        path = persistent / name
        try:
            if path.is_symlink() or (path.read_bytes() if path.is_file() else None) != originals.get(name):
                log("PPSSPP profile changed outside session; kept existing: " + name)
                continue
            if final is None:
                if initial is not None and name in originals:
                    path.unlink(missing_ok=True)
                continue
            native = originals[name] if name in originals else (persistent / "controls.ini").read_bytes()
            merged = _psp_profile_without_overlay(final, native, masked)
            with tempfile.NamedTemporaryFile(dir=persistent, prefix=".psp-profile-", delete=False) as out:
                tmp = Path(out.name)
                try:
                    out.write(merged)
                    out.close()
                    os.replace(tmp, path)
                finally:
                    tmp.unlink(missing_ok=True)
        except (OSError, ValueError, configparser.Error) as error:
            log("Failed to persist PPSSPP profile " + name + ": " + str(error))


YAB_KO = {
    "Frame skipping":"프레임 건너뛰기", "Auto (Threshold)":"자동 (기준치)",
    "Frameskip Threshold (%)":"프레임 건너뛰기 기준치",
    "Frameskip Interval":"프레임 건너뛰기 간격", "Fixed":"고정",
    "Skip VDP1 drawing":"VDP1 그리기 생략", "VDP1 Draw Timing":"VDP1 그리기 타이밍",
    "After Frame Change":"프레임 전환 후", "Every Frame":"매 프레임",
    "Video Standard":"영상 규격", "Per-pixel rotation colors":"회전 배경 색상 정밀도",
    "Sound CPU Idle Skipping":"사운드 CPU 대기 주기 생략",
    "Saturn Sound DSP (Experimental)":"새턴 사운드 DSP (실험용)",
    "Some games need DSP for voices or effects. May run slower. Applies next launch.":"일부 게임의 음성과 효과음을 복원합니다. 느려질 수 있으며 게임을 다시 실행해야 적용됩니다.",
    "Sound CPU on Second Core":"사운드 CPU 별도 스레드",
    "Port 1 Multitap":"1P 포트 멀티탭", "Port 2 Multitap":"2P 포트 멀티탭",
    "Add-on Cartridge":"확장 카트리지", "Saturn BIOS":"새턴 BIOS",
    "Render worker count":"렌더링 스레드 수", "Render worker priority":"렌더링 스레드 우선순위",
    "Off":"끄기", "On":"켜기", "Auto":"자동", "Low":"낮음", "Normal":"보통", "Japan":"일본", "USA / Europe":"미국 / 유럽",
    "Changes apply the next time this game is started.":"게임을 다시 시작하면 적용됩니다.",
    "Used by Auto (Threshold).":"자동 (기준치) 방식에서 사용합니다. 게임을 다시 시작하면 적용됩니다.",
    "Fixed skip count, or the maximum consecutive skips in Auto.":"고정 간격 또는 자동 방식의 최대 연속 생략 수입니다. 재시작 시 적용됩니다.",
    "Only on skipped frames; FMV and polygons may stutter.":"건너뛴 프레임에만 적용됩니다. 영상과 폴리곤이 끊겨 보일 수 있습니다. 재시작 시 적용됩니다.",
}


def yab_localize(document):
    for row in document.get("options", []):
        for k in ("label", "help"):
            row[k] = YAB_KO.get(row[k], row[k])
        row["values"] = [(v, YAB_KO.get(label,label)) for v,label in row["values"]]



def main(system, platform=None):
    platform = platform or system
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("view", "batch", "get"))
    parser.add_argument("--system", default=platform)
    parser.add_argument("--data", default="/data/banana")
    parser.add_argument("--game", default="")
    parser.add_argument("--profile-key", default="")
    parser.add_argument("--disc-id", default="")
    parser.add_argument("--psp-engine", choices=("easypsp_old", "easypsp_20"), default="")
    parser.add_argument("--defer", action="store_true")
    parser.add_argument("--key", default="")
    parser.add_argument("--edits", default="{}")
    parser.add_argument("--output", default="")
    parser.add_argument("--language", default="ko")
    args = parser.parse_args()
    try:
        if args.system != platform:
            raise ValueError("Incorrect emulator platform")
        data = Path(args.data)
        key = game_key(platform,args.game,args.profile_key) if args.game or args.profile_key else ""
        if args.command == "get":
            value = resolved(data,system,key,args.psp_engine).get(args.key)
            if value is not None:
                print(value)
                return 0
            return 1
        result = batch(data,system,key,json.loads(args.edits),args.disc_id,args.defer,args.psp_engine) if args.command == "batch" else view(data,system,key,args.disc_id,args.psp_engine)
    except (OSError, ValueError) as exc:
        result = {"ok": False, "error": str(exc)}
    if system == "yabadabadoo" and args.language == "ko":
        yab_localize(result)
    payload = json.dumps(result,ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(payload,encoding="utf-8")
    else:
        print(payload)
    return 0 if result["ok"] else 1
