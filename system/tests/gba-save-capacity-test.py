#!/usr/bin/env python3
"""Exercise both libretro GBA cores with a homebrew ROM and alternating raw saves."""
import ctypes as c
from pathlib import Path
import sys

class Game(c.Structure):
    _fields_ = [("path", c.c_char_p), ("data", c.c_void_p), ("size", c.c_size_t), ("meta", c.c_char_p)]

Env = c.CFUNCTYPE(c.c_bool, c.c_uint, c.c_void_p)
Video = c.CFUNCTYPE(None, c.c_void_p, c.c_uint, c.c_uint, c.c_size_t)
Audio = c.CFUNCTYPE(None, c.c_int16, c.c_int16)
Batch = c.CFUNCTYPE(c.c_size_t, c.c_void_p, c.c_size_t)
Poll = c.CFUNCTYPE(None)
Input = c.CFUNCTYPE(c.c_int16, c.c_uint, c.c_uint, c.c_uint, c.c_uint)
callbacks = (
    ("environment", Env(lambda cmd, p: cmd in (10, 18))),
    ("video_refresh", Video(lambda *_: None)),
    ("audio_sample", Audio(lambda *_: None)),
    ("audio_sample_batch", Batch(lambda _, n: n)),
    ("input_poll", Poll(lambda: None)),
    ("input_state", Input(lambda *_: 0)),
)

def run(path, cart, save):
    core = c.CDLL(str(path.resolve()))
    for name, cb in callbacks:
        setter = getattr(core, "retro_set_" + name)
        setter.argtypes = [type(cb)]
        setter(cb)
    core.retro_load_game.argtypes = [c.POINTER(Game)]
    core.retro_load_game.restype = c.c_bool
    core.retro_get_memory_data.argtypes = [c.c_uint]
    core.retro_get_memory_data.restype = c.c_void_p
    core.retro_get_memory_size.argtypes = [c.c_uint]
    core.retro_get_memory_size.restype = c.c_size_t
    core.retro_init()
    rom = c.create_string_buffer(cart.read_bytes())
    assert core.retro_load_game(c.byref(Game(b"gbastress-quick.gba", c.addressof(rom), len(rom)-1, None)))
    ptr = core.retro_get_memory_data(0)
    assert ptr and core.retro_get_memory_size(0) == 131072, path
    # A frontend imports short legacy files without reading beyond their last byte.
    c.memset(ptr, 255, 131072)
    c.memmove(ptr, save, len(save))
    for _ in range(4):
        core.retro_run()
    assert core.retro_get_memory_size(0) == 131072, path
    actual = c.string_at(ptr, 131072)
    core.retro_unload_game()
    core.retro_deinit()
    assert actual[:len(save)] == save, (path, len(save))
    assert actual[len(save):] == b"\xff" * (131072-len(save)), (path, len(save))
    return actual

def main(a, b):
    cart = Path(__file__).resolve().parents[2] / "tools/test-roms/gbastress-quick.gba"
    for size in (512, 8192, 32768, 65536, 131072):
        initial = bytes((x*29+(x>>11))&255 for x in range(size))
        assert run(Path(b), cart, run(Path(a), cart, initial))[:size] == initial
        assert run(Path(a), cart, run(Path(b), cart, initial))[:size] == initial
    print("PASS: five save sizes, BananaGBA <-> mGBA, 128 KiB output and no lost bytes")

if __name__ == "__main__":
    main(*sys.argv[1:])
