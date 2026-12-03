/* Decode a real GIF with BananaOS's SDL_image into a private caller directory. */
#define _FILE_OFFSET_BITS 64
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <SDL2/SDL.h>
#include <SDL2/SDL_image.h>

static unsigned le16(const unsigned char *p)
{
    return (unsigned)p[0] | ((unsigned)p[1] << 8);
}

static int skip_blocks(FILE *in)
{
    int n;
    while ((n = fgetc(in)) > 0) {
        if (fseek(in, n, SEEK_CUR))
            return 0;
    }
    return n == 0;
}

/* Bound SDL_image's total decoded canvas allocation before loading the GIF. */
static unsigned check_gif(FILE *in)
{
    enum { MAX_GIF_BYTES = 32 * 1024 * 1024, MAX_CANVAS_PIXELS = 24 * 1024 * 1024,
           MAX_DIMENSION = 2048, MAX_FRAMES = 4096 };
    unsigned char h[13], d[9];
    unsigned frames = 0;
    long size;
    int marker;
    if (fseek(in, 0, SEEK_END) || (size = ftell(in)) < 14 || size > MAX_GIF_BYTES ||
        fseek(in, 0, SEEK_SET) || fread(h, 1, sizeof(h), in) != sizeof(h) ||
        (memcmp(h, "GIF87a", 6) && memcmp(h, "GIF89a", 6)))
        return 0;
    unsigned w = le16(h + 6), ht = le16(h + 8);
    if (!w || !ht || w > MAX_DIMENSION || ht > MAX_DIMENSION)
        return 0;
    if ((h[10] & 128) && fseek(in, 3L << (1 + (h[10] & 7)), SEEK_CUR))
        return 0;
    while ((marker = fgetc(in)) != EOF) {
        if (marker == ';')
            return frames;
        if (marker == '!') {
            if (fgetc(in) == EOF || !skip_blocks(in))
                return 0;
            continue;
        }
        if (marker != ',' || fread(d, 1, sizeof(d), in) != sizeof(d))
            return 0;
        unsigned left = le16(d), top = le16(d + 2), dw = le16(d + 4), dh = le16(d + 6);
        if (!dw || !dh || left + dw > w || top + dh > ht ||
            ++frames > MAX_FRAMES || (uint64_t)w * ht * frames > MAX_CANVAS_PIXELS)
            return 0;
        if ((d[8] & 128) && fseek(in, 3L << (1 + (d[8] & 7)), SEEK_CUR))
            return 0;
        int code_size = fgetc(in);
        if (code_size < 2 || code_size > 8 || !skip_blocks(in))
            return 0;
    }
    return 0;
}

int main(int argc, char **argv)
{
    FILE *in;
    SDL_RWops *rw;
    IMG_Animation *animation;
    unsigned frames;
    int status = 1;
    if (argc != 2 && argc != 3) {
        fprintf(stderr, "usage: banana-mkxp-gif input.gif [private-output-directory]\n");
        return 2;
    }
    in = fopen(argv[1], "rb");
    if (!in) {
        perror("banana-mkxp-gif fopen");
        return 1;
    }
    frames = check_gif(in);
    if (!frames || fseek(in, 0, SEEK_SET)) {
        fputs("banana-mkxp-gif: unsupported, oversized or truncated GIF\n", stderr);
        fclose(in);
        return 1;
    }
    rw = SDL_RWFromFP(in, SDL_TRUE);
    if (!rw) {
        fprintf(stderr, "banana-mkxp-gif: %s\n", SDL_GetError());
        fclose(in);
        return 1;
    }
    animation = IMG_LoadAnimationTyped_RW(rw, SDL_TRUE, "GIF");
    if (!animation) {
        fprintf(stderr, "banana-mkxp-gif: %s\n", IMG_GetError());
        return 1;
    }
    if (animation->count != (int)frames) {
        fputs("banana-mkxp-gif: decoder stopped early\n", stderr);
        goto done;
    }
    if (argc == 3 && chdir(argv[2])) {
        perror("banana-mkxp-gif output directory");
        goto done;
    }
    for (unsigned i = 0; i < frames; ++i) {
        char path[32];
        snprintf(path, sizeof(path), "%05u.png", i);
        if (IMG_SavePNG(animation->frames[i], path) != 0) {
            fprintf(stderr, "banana-mkxp-gif: %s\n", IMG_GetError());
            goto done;
        }
    }
    FILE *manifest = fopen("frames.tsv", "w");
    if (!manifest) {
        perror("banana-mkxp-gif manifest");
        goto done;
    }
    for (unsigned i = 0; i < frames; ++i)
        fprintf(manifest, "%05u.png\t%d\n", i, animation->delays[i]);
    int bad = ferror(manifest);
    if (fclose(manifest) == EOF || bad) {
        fputs("banana-mkxp-gif: failed writing manifest\n", stderr);
        goto done;
    }
    status = 0;
done:
    IMG_FreeAnimation(animation);
    return status;
}
