/*
 * C image benchmark runner.
 *
 * Usage: c_bench <image> <iterations> <output_dir>
 *
 * Follows the shared runner contract (see ../README.md): the image is loaded
 * as 8-bit RGB, each variant gets WARMUP untimed runs, every timed run starts
 * from a fresh copy made outside the timer, and one JSON line per variant is
 * written to stdout with the raw per-iteration times in nanoseconds.
 */
#define _POSIX_C_SOURCE 200809L

#define STB_IMAGE_IMPLEMENTATION
#include "stb_image.h"
#define STB_IMAGE_WRITE_IMPLEMENTATION
#include "stb_image_write.h"

#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>

#define WARMUP 3
#define CHANNELS 3

static int64_t now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

/* mkdir -p without shelling out. */
static int mkdir_p(const char *path) {
    char buf[4096];
    size_t len = strlen(path);
    if (len == 0 || len >= sizeof(buf)) return -1;
    memcpy(buf, path, len + 1);
    for (char *p = buf + 1; *p; p++) {
        if (*p == '/') {
            *p = '\0';
            if (mkdir(buf, 0777) != 0 && errno != EEXIST) return -1;
            *p = '/';
        }
    }
    if (mkdir(buf, 0777) != 0 && errno != EEXIST) return -1;
    return 0;
}

static void invert_pixels(unsigned char *pixels, size_t size) {
    for (size_t i = 0; i < size; i++) {
        pixels[i] = 255 - pixels[i];
    }
}

static void emit_json(const char *slug, const char *library, const char *mode,
                      int width, int height, int iterations,
                      const int64_t *times) {
    printf("{\"language\":\"c\",\"task\":\"invert\",\"slug\":\"%s\","
           "\"library\":\"%s\",\"mode\":\"%s\",\"width\":%d,\"height\":%d,"
           "\"channels\":%d,\"iterations\":%d,\"warmup\":%d,\"times_ns\":[",
           slug, library, mode, width, height, CHANNELS, iterations, WARMUP);
    for (int i = 0; i < iterations; i++) {
        printf(i ? ",%lld" : "%lld", (long long)times[i]);
    }
    printf("]}\n");
}

int main(int argc, char *argv[]) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <image> <iterations> <output_dir>\n", argv[0]);
        return 2;
    }
    const char *image_path = argv[1];
    int iterations = atoi(argv[2]);
    const char *output_dir = argv[3];
    if (iterations < 1) {
        fprintf(stderr, "iterations must be >= 1\n");
        return 2;
    }

    int width, height, file_channels;
    unsigned char *original =
        stbi_load(image_path, &width, &height, &file_channels, CHANNELS);
    if (!original) {
        fprintf(stderr, "Failed to load image: %s\n", image_path);
        return 1;
    }
    size_t size = (size_t)width * height * CHANNELS;

    if (mkdir_p(output_dir) != 0) {
        fprintf(stderr, "Failed to create output directory: %s\n", output_dir);
        stbi_image_free(original);
        return 1;
    }

    unsigned char *working = malloc(size);
    int64_t *times = malloc((size_t)iterations * sizeof(int64_t));
    if (!working || !times) {
        fprintf(stderr, "Failed to allocate memory\n");
        return 1;
    }

    /* Variant: c-invert */
    for (int i = 0; i < WARMUP; i++) {
        memcpy(working, original, size);
        invert_pixels(working, size);
    }
    for (int i = 0; i < iterations; i++) {
        memcpy(working, original, size);
        int64_t start = now_ns();
        invert_pixels(working, size);
        times[i] = now_ns() - start;
    }

    char out_path[4200];
    snprintf(out_path, sizeof(out_path), "%s/c-invert.png", output_dir);
    if (!stbi_write_png(out_path, width, height, CHANNELS, working,
                        width * CHANNELS)) {
        fprintf(stderr, "Failed to write %s\n", out_path);
        return 1;
    }

    emit_json("c-invert", "manual byte loop", "in-place", width, height,
              iterations, times);

    free(times);
    free(working);
    stbi_image_free(original);
    return 0;
}
