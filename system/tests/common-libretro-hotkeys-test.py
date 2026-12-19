#!/usr/bin/env python3
"""Check both RG DS joypad variants and compile the actual BananaFront dispatcher."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
cfg = (root / "buildroot/package/retroarch/retrogame_joypad.cfg").read_text()
for one_stick in (False, True):
    lines = [line for line in cfg.splitlines()
             if not one_stick or not line.startswith(("input_r_x_", "input_r_y_"))]
    m = dict(re.findall(r'^([a-z0-9_]+) = "([^"]+)"$', "\n".join(lines), re.M))
    for action, physical in (("load_state","l"), ("fps_toggle","l2"),
                             ("save_state","r"), ("toggle_fast_forward","r2")):
        button = m[f"input_{physical}_btn"]
        assert m[f"input_{action}_btn"] == button, (one_stick, action)
    assert (m["input_enable_hotkey_btn"], m["input_rewind_btn"]) == ("10", "nul")
    assert (m["input_l2_btn"],m["input_r2_btn"]) == ("6","7")
print("RetroArch: all four chords and ordinary shoulder binds match both controller profiles")

main = Path(sys.argv[1]).read_text()
dispatch = main[main.index("static void on_button("):main.index("static void load_jobs(")]
case = r'''
#include <assert.h>
#include <stdbool.h>
enum {
RETRO_DEVICE_ID_JOYPAD_START, RETRO_DEVICE_ID_JOYPAD_R, RETRO_DEVICE_ID_JOYPAD_L,
RETRO_DEVICE_ID_JOYPAD_R2, RETRO_DEVICE_ID_JOYPAD_X, RETRO_DEVICE_ID_JOYPAD_Y,
RETRO_DEVICE_ID_JOYPAD_L2, RETRO_DEVICE_ID_JOYPAD_SELECT, RETRO_DEVICE_ID_JOYPAD_UP,
RETRO_DEVICE_ID_JOYPAD_DOWN, BF_HK_ALONE, BF_EV_SLOT
};
static bool quit, hotkeys_on=true, ff, ff_hold;
static int slot=7, loads,saves,fps,jobs_called,menus;
static char jobs[16][32];
static void bf_state_load(int s){assert(s==7); loads++;}
static void bf_state_save(int s){assert(s==7); saves++;}
static void frontend_fps_toggle(void){fps++;}
static void frontend_menu(void){menus++;}
static void frontend_screenshot(void){}
static void frontend_event(int e,int s){(void)e;(void)s;}
static void job(const char* p){(void)p;jobs_called++;}
''' + dispatch + r'''
int main(void) {
    int l1=RETRO_DEVICE_ID_JOYPAD_L, l2=RETRO_DEVICE_ID_JOYPAD_L2;
    int r1=RETRO_DEVICE_ID_JOYPAD_R, r2=RETRO_DEVICE_ID_JOYPAD_R2;
    jobs[l2][0]='x'; jobs[r2][0]='x';
    on_button(l2,true,false); on_button(r2,true,false);
    assert(jobs_called==2 && !ff && !loads && !saves && !fps);
    on_button(l1,true,true); on_button(l2,true,true);
    on_button(r1,true,true); on_button(r2,true,true);
    on_button(l1,false,true); on_button(l2,false,true);
    on_button(r1,false,true); on_button(r2,false,true);
    assert(loads==1 && fps==1 && saves==1 && ff && jobs_called==2 && !menus);
    on_button(r2,true,true); assert(!ff);
    on_button(RETRO_DEVICE_ID_JOYPAD_Y,true,true); assert(fps==2);
}
'''
with tempfile.TemporaryDirectory() as d:
    src, binary = Path(d)/"hotkeys.c", Path(d)/"hotkeys"
    src.write_text(case)
    subprocess.run(["cc","-Wall","-Wextra","-Werror",str(src),"-o",str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
print("BananaFront: four chords, FPS alias, plain jobs, and releases passed")
