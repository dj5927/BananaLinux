// Run against an unstripped NP2kai ARM64 core in a disposable directory.
// The offset is nm(key_states) - nm(retro_run); key_states records guest scancodes.
#include "libretro.h"
#include <assert.h>
#include <dlfcn.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static const char *system_dir;
static const char *mode;
static char advertised[24];
static bool legacy;
static void remember_mode(const char *value) {
    assert(value);
    size_t len=strcspn(value, "|");
    assert(len && len < sizeof(advertised));
    memcpy(advertised, value, len);
    advertised[len]='\0';
}
static bool changed;
static bool keys[RETROK_LAST];
static bool pad[16];
static unsigned frames;
static bool env(unsigned cmd, void *value) {
    switch (cmd) {
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
        *(const char **)value = system_dir; return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
        return true;
    case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION:
        *(unsigned *)value = legacy ? 0 : 1; return true;
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_INTL: {
        const struct retro_core_options_intl *intl=value;
        for (const struct retro_core_option_definition *o=intl->us; o->key; ++o)
            if (!strcmp(o->key, "np2kai_joymode")) remember_mode(o->default_value);
        return true;
    }
    case RETRO_ENVIRONMENT_SET_VARIABLES:
        for (const struct retro_variable *v=value; v->key; ++v)
            if (!strcmp(v->key, "np2kai_joymode")) {
                const char *opts=strstr(v->value, "; ");
                assert(opts); remember_mode(opts+2);
            }
        return true;
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        struct retro_variable *v = value;
        if (!strcmp(v->key, "np2kai_joymode")) {
            v->value=mode ? mode : advertised; return true;
        }
        if (!strcmp(v->key, "np2kai_keyboard")) {
            v->value="Ja"; return true;
        }
        return false;
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE:
        *(bool *)value = changed; changed=false; return true;
    default: return false;
    }
}
static void video(const void *data, unsigned w, unsigned h, size_t pitch) {
    if (data && w && h && pitch) ++frames;
}
static void poll(void) {}
static int16_t input(unsigned port, unsigned dev, unsigned index, unsigned key) {
    (void)index;
    if (port) return 0;
    if (dev == RETRO_DEVICE_KEYBOARD && key < RETROK_LAST) return keys[key];
    if (dev == RETRO_DEVICE_JOYPAD && key < 16) return pad[key];
    return 0;
}
static void audio(int16_t a, int16_t b) {(void)a; (void)b;}
static size_t batch(const int16_t *samples, size_t n) {(void)samples; return n;}
int main(int argc, char **argv) {
    assert(argc == 5);
    system_dir = argv[2];
    legacy = getenv("NP2_QA_LEGACY") != NULL;
    void *handle = dlopen(argv[1], RTLD_NOW);
    if (!handle) { fprintf(stderr, "%s\n", dlerror()); return 1; }
#define SYM(ret,var,args) ret (*var) args = dlsym(handle, "retro_" #var); assert(var)
    SYM(void,set_environment,(retro_environment_t));
    SYM(void,set_video_refresh,(retro_video_refresh_t));
    SYM(void,set_input_poll,(retro_input_poll_t));
    SYM(void,set_input_state,(retro_input_state_t));
    SYM(void,set_audio_sample,(retro_audio_sample_t));
    SYM(void,set_audio_sample_batch,(retro_audio_sample_batch_t));
    SYM(void,init,(void));
    SYM(bool,load_game,(const struct retro_game_info *));
    SYM(void,run,(void));
    SYM(void,unload_game,(void));
    SYM(void,deinit,(void));
    set_environment(env); assert(!strcmp(advertised, "Arrows"));
    set_video_refresh(video); set_input_poll(poll);
    set_input_state(input); set_audio_sample(audio); set_audio_sample_batch(batch);
    init();
    struct retro_game_info game = {.path=argv[3]};
    assert(load_game(&game));
    const bool *guest = (const bool *)((uintptr_t)dlsym(handle,"retro_run")+strtoll(argv[4],NULL,0));
    enum { up=0x3a, enter=0x1c, kp8=0x43, akey=0x1d, xkey=0x2a };
    for (unsigned i=0;i<8;i++) run();
    assert(frames);
    pad[RETRO_DEVICE_ID_JOYPAD_UP]=true;
    keys[RETROK_RETURN]=true; run();
    assert(guest[up] && guest[enter]);
    changed=true; run(); assert(guest[up] && guest[enter]);
    keys[RETROK_UP]=true;
    run(); pad[RETRO_DEVICE_ID_JOYPAD_UP]=false;
    run(); assert(guest[up] && guest[enter]);
    pad[RETRO_DEVICE_ID_JOYPAD_UP]=true;
    run(); keys[RETROK_UP]=false;
    run(); assert(guest[up] && guest[enter]);
    pad[RETRO_DEVICE_ID_JOYPAD_UP]=false; keys[RETROK_RETURN]=false;
    run(); assert(!guest[up] && !guest[enter]);
    pad[RETRO_DEVICE_ID_JOYPAD_A]=true; keys[RETROK_a]=true;
    run(); assert(guest[xkey] && guest[akey]);
    pad[RETRO_DEVICE_ID_JOYPAD_A]=false; keys[RETROK_a]=false;
    run(); assert(!guest[xkey] && !guest[akey]);
    pad[RETRO_DEVICE_ID_JOYPAD_UP]=true;
    run(); assert(guest[up]);
    mode="Keypad"; changed=true; keys[RETROK_a]=true;
    run(); assert(!guest[up] && guest[kp8] && guest[akey]);
    mode="Atari Joypad"; changed=true; run();
    assert(!guest[kp8] && guest[akey]);
    mode="OFF"; changed=true; run();
    assert(!guest[kp8] && !guest[up] && guest[akey]);
    keys[RETROK_a]=false; run(); assert(!guest[akey]);
    unload_game(); deinit();
    puts("PASS: ARM64 NP2kai default Arrows, guest scancodes, simultaneous input, shared-key release, mode changes");
}
