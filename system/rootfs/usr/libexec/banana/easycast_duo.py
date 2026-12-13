#!/usr/bin/python3
"""BananaOS 0.7.13 integration for the optional EasyCast 0.3.2 Duo runtime."""
import configparser
import os
from pathlib import Path

RELEASE = "0.3.2-banana-r3"
SUBDIR = "banana/easycast-duo/runtime-" + RELEASE


REQUIRED = (
    "flycast", "mali_kbase.ko", "VERSION", "SHA256SUMS", "lib/libSDL2-2.0.so.0",
    "lib/libMaliVulkan.so.1", "lib/libmali.so.1", "lib/libmali-hook.so.1",
    "lib/libvulkan.so.1", "lib/libEGL.so.1", "lib/libGLESv2.so.2",
    "lib/libGLESv1_CM.so.1", "lib/libgbm.so.1", "lib/mali.json",
    "defaults/emu.cfg", "defaults/SDL_retrogame_joypad.cfg",
    "licenses/Flycast-GPL-2.0.txt", "licenses/Mali-EULA.txt", "licenses/SDL2-LICENSE.txt",
    "licenses/THIRD-PARTY.txt", "licenses/Vulkan-Loader-LICENSE.txt",
)


def installed(data, release=RELEASE):
    d = data / ("banana/easycast-duo/runtime-" + release)
    try:
        if (all((d / n).is_file() for n in REQUIRED) and
                (d / ".ready").read_text().strip() == release and os.access(d / "flycast", os.X_OK)):
            return d
    except (OSError, UnicodeError):
        pass
    return None


def root(data, env=None):
    env = os.environ if env is None else env
    if env.get("BANANA_EASYCAST_DUO_PANEL") not in ("auto", "on", "off"):
        return None
    if env.get("BANANA_DRM_LEASE_FD"):
        return installed(data) if env.get("BANANA_EASYCAST_VMU") else None
    return installed(data) or installed(data, "0.3.2-banana-r2") or installed(data, "0.3.2-banana-r1")


def display_options(ini):
    cfg = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        cfg.read(ini, encoding="utf-8-sig")
        return (cfg.get("config", "easycast.Screen", fallback="0").strip() == "1",
                cfg.getint("config", "easycast.Brightness", fallback=0))
    except (ValueError, OSError, configparser.Error):
        return False, 0


def prepare_env(env, d, user):
    ini = user / "config/flycast/emu.cfg"
    bottom, _ = display_options(ini)
    out = env.copy()
    if out.get("BANANA_DRM_LEASE_FD"):
        # Banana leases the top panel and owns the bottom UI. Do not let the
        # previous standalone screen swap select a connector outside the lease.
        bottom = False
        out["EASYCAST_SCREEN"] = "top"
        # The Duo SDL build queries KMS connector capabilities before Vulkan
        # creates its direct presenter. Give it the same lease, not card master.
        shim = "/usr/lib/banana/banana-leaseshim.so"
        out["LD_PRELOAD"] = " ".join([shim] + ([out["LD_PRELOAD"]] if out.get("LD_PRELOAD") else []))
    else:
        out.pop("EASYCAST_SCREEN", None)
    out.pop("EASYCAST_KEEP_OTHER_SCREEN", None)
    out.update(
        SDL_KMSDRM_FIRST="DSI-1" if bottom else "DSI-2",
        EASYCAST_FACTORY_PAD=str(d / "defaults/SDL_retrogame_joypad.cfg"),
        EASYCAST_VERSION="0.3.2",
        EASYCAST_BANANA_DATA=str(user.parents[2]),
        BANANA_EASYCAST_DUO_UI="1",
    )
    return out


class PanelState:
    """Save panel power and brightness; don't apply writes to missing or unknown backlights."""
    def __init__(self, ini, log, base=Path("/sys/class/backlight")):
        bottom, pct = display_options(ini)
        self.game = base / ("backlight0" if bottom else "backlight1")
        self.ini, self.log, self.base = ini, log, base
        self.controlled = 5 <= pct <= 100
        self.saved = {}
        for panel in ("backlight0", "backlight1"):
            for field in ("bl_power", "brightness"):
                p = base / panel / field
                try:
                    value = p.read_text().strip()
                    if value.isascii() and value.isdigit() and (field != "bl_power" or value in ("0","1","2","3","4")):
                        self.saved[p] = value
                except OSError:
                    pass
        if self.controlled and (self.game / "brightness") in self.saved:
            try:
                maximum=int((self.game / "max_brightness").read_text().strip())
                if maximum > 0:
                    (self.game / "brightness").write_text(str(max(1, maximum * pct // 100)))
            except (OSError, ValueError) as e:
                self.log("EasyCast brightness not applied: " + str(e))

    def restore(self):
        _, current = display_options(self.ini)
        for path, value in self.saved.items():
            if path == self.game / "brightness" and not self.controlled and not 5 <= current <= 100:
                continue  # A normal BananaOS brightness hotkey is not an EasyCast override.
            try:
                if path.read_text().strip() != value:
                    path.write_text(value)
            except OSError as e:
                self.log("EasyCast panel restore: " + str(e))
        self.saved.clear()
