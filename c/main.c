/*
 * C image benchmark runner.
 *
 * Usage: c_bench <image> <iterations> <output_dir> [tasks]
 *
 * Follows the shared runner contract (see ../README.md): the image is loaded
 * as 8-bit RGB, each variant gets WARMUP untimed runs, only the operation is
 * timed, and one JSON line per variant is written to stdout with the raw
 * per-iteration times in nanoseconds. [tasks] is an optional comma-separated
 * subset of: invert,blur,sharpen,resize.
 *
 * invert works in place on a fresh copy made outside the timer. The other
 * tasks read the source and write into a buffer allocated beforehand.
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
#define CH 3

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

static int clampi(int v, int lo, int hi) { return v < lo ? lo : (v > hi ? hi : v); }

/* ---- Tasks ------------------------------------------------------------- */

static void invert_pixels(unsigned char *pixels, size_t size) {
    for (size_t i = 0; i < size; i++) {
        pixels[i] = 255 - pixels[i];
    }
}

/* 5x5 binomial blur, weights [1,4,6,4,1]/16 per axis, edges replicated.
 * Separable: a horizontal pass into 16-bit sums, then a vertical pass. */
static void blur(const unsigned char *src, unsigned char *dst, uint16_t *tmp,
                 int w, int h) {
    const int row = w * CH;
    for (int y = 0; y < h; y++) {
        const unsigned char *s = src + (size_t)y * row;
        uint16_t *t = tmp + (size_t)y * row;
        for (int x = 0; x < w; x++) {
            if (x >= 2 && x < w - 2) continue; /* interior handled below */
            const int x0 = clampi(x - 2, 0, w - 1) * CH, x1 = clampi(x - 1, 0, w - 1) * CH;
            const int x3 = clampi(x + 1, 0, w - 1) * CH, x4 = clampi(x + 2, 0, w - 1) * CH;
            for (int c = 0; c < CH; c++) {
                t[x * CH + c] = (uint16_t)(s[x0 + c] + 4 * s[x1 + c] + 6 * s[x * CH + c] +
                                           4 * s[x3 + c] + s[x4 + c]);
            }
        }
        for (int i = 2 * CH; i < row - 2 * CH; i++) {
            t[i] = (uint16_t)(s[i - 2 * CH] + 4 * s[i - CH] + 6 * s[i] + 4 * s[i + CH] +
                              s[i + 2 * CH]);
        }
    }
    for (int y = 0; y < h; y++) {
        const uint16_t *r0 = tmp + (size_t)clampi(y - 2, 0, h - 1) * row;
        const uint16_t *r1 = tmp + (size_t)clampi(y - 1, 0, h - 1) * row;
        const uint16_t *r2 = tmp + (size_t)y * row;
        const uint16_t *r3 = tmp + (size_t)clampi(y + 1, 0, h - 1) * row;
        const uint16_t *r4 = tmp + (size_t)clampi(y + 2, 0, h - 1) * row;
        unsigned char *d = dst + (size_t)y * row;
        for (int i = 0; i < row; i++) {
            d[i] = (unsigned char)((r0[i] + 4 * r1[i] + 6 * r2[i] + 4 * r3[i] + r4[i] + 128) >> 8);
        }
    }
}

/* 3x3 sharpen: 5*centre minus the four direct neighbours, edges replicated,
 * clamped to 0..255. */
static void sharpen(const unsigned char *src, unsigned char *dst, int w, int h) {
    const int row = w * CH;
    for (int y = 0; y < h; y++) {
        const unsigned char *up = src + (size_t)clampi(y - 1, 0, h - 1) * row;
        const unsigned char *mid = src + (size_t)y * row;
        const unsigned char *down = src + (size_t)clampi(y + 1, 0, h - 1) * row;
        unsigned char *d = dst + (size_t)y * row;
        /* First and last pixel of the row have a replicated neighbour. */
        for (int c = 0; c < CH; c++) {
            const int l = c, r = row - CH + c;
            d[l] = (unsigned char)clampi(5 * mid[l] - up[l] - down[l] - mid[l] - mid[l + CH], 0, 255);
            d[r] = (unsigned char)clampi(5 * mid[r] - up[r] - down[r] - mid[r - CH] - mid[r], 0, 255);
        }
        for (int i = CH; i < row - CH; i++) {
            const int v = 5 * mid[i] - up[i] - down[i] - mid[i - CH] - mid[i + CH];
            d[i] = (unsigned char)clampi(v, 0, 255);
        }
    }
}

/* Halve width and height: rounded mean of each 2x2 block. */
static void resize_half(const unsigned char *src, unsigned char *dst, int w, int h) {
    const int ow = w / 2, oh = h / 2, row = w * CH;
    for (int y = 0; y < oh; y++) {
        const unsigned char *a = src + (size_t)(2 * y) * row;
        const unsigned char *b = a + row;
        unsigned char *d = dst + (size_t)y * ow * CH;
        for (int x = 0; x < ow; x++) {
            for (int c = 0; c < CH; c++) {
                const int i = 2 * x * CH + c;
                d[x * CH + c] = (unsigned char)((a[i] + a[i + CH] + b[i] + b[i + CH] + 2) >> 2);
            }
        }
    }
}

/* ---- Harness ----------------------------------------------------------- */

static int task_selected(const char *tasks, const char *task) {
    if (!tasks) return 1;
    size_t len = strlen(task);
    for (const char *p = tasks; (p = strstr(p, task)) != NULL; p += len) {
        int starts = (p == tasks || p[-1] == ',');
        int ends = (p[len] == '\0' || p[len] == ',');
        if (starts && ends) return 1;
    }
    return 0;
}

static int finish(const char *output_dir, const char *task, const char *slug,
                  const char *library, const char *mode, int width, int height,
                  const unsigned char *result, int out_w, int out_h,
                  int iterations, const int64_t *times) {
    char out_path[4200];
    snprintf(out_path, sizeof(out_path), "%s/%s.png", output_dir, slug);
    if (!stbi_write_png(out_path, out_w, out_h, CH, result, out_w * CH)) {
        fprintf(stderr, "Failed to write %s\n", out_path);
        return 1;
    }
    printf("{\"language\":\"c\",\"task\":\"%s\",\"slug\":\"%s\","
           "\"library\":\"%s\",\"mode\":\"%s\",\"width\":%d,\"height\":%d,"
           "\"channels\":%d,\"iterations\":%d,\"warmup\":%d,\"times_ns\":[",
           task, slug, library, mode, width, height, CH, iterations, WARMUP);
    for (int i = 0; i < iterations; i++) {
        printf(i ? ",%lld" : "%lld", (long long)times[i]);
    }
    printf("]}\n");
    return 0;
}

int main(int argc, char *argv[]) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <image> <iterations> <output_dir> [tasks]\n", argv[0]);
        return 2;
    }
    const char *image_path = argv[1];
    int iterations = atoi(argv[2]);
    const char *output_dir = argv[3];
    const char *tasks = argc > 4 ? argv[4] : NULL;
    if (iterations < 1) {
        fprintf(stderr, "iterations must be >= 1\n");
        return 2;
    }

    int width, height, file_channels;
    unsigned char *original = stbi_load(image_path, &width, &height, &file_channels, CH);
    if (!original) {
        fprintf(stderr, "Failed to load image: %s\n", image_path);
        return 1;
    }
    if (width < 2 || height < 2) {
        fprintf(stderr, "Image must be at least 2x2\n");
        return 1;
    }
    size_t size = (size_t)width * height * CH;

    if (mkdir_p(output_dir) != 0) {
        fprintf(stderr, "Failed to create output directory: %s\n", output_dir);
        return 1;
    }

    unsigned char *working = malloc(size);
    uint16_t *tmp = malloc(size * sizeof(uint16_t));
    int64_t *times = malloc((size_t)iterations * sizeof(int64_t));
    if (!working || !tmp || !times) {
        fprintf(stderr, "Failed to allocate memory\n");
        return 1;
    }
    int rc = 0;

    if (task_selected(tasks, "invert")) {
        for (int i = -WARMUP; i < iterations; i++) {
            memcpy(working, original, size);
            int64_t start = now_ns();
            invert_pixels(working, size);
            int64_t elapsed = now_ns() - start;
            if (i >= 0) times[i] = elapsed;
        }
        rc |= finish(output_dir, "invert", "c-invert", "manual byte loop", "in-place",
                     width, height, working, width, height, iterations, times);
    }
    if (task_selected(tasks, "blur")) {
        for (int i = -WARMUP; i < iterations; i++) {
            int64_t start = now_ns();
            blur(original, working, tmp, width, height);
            int64_t elapsed = now_ns() - start;
            if (i >= 0) times[i] = elapsed;
        }
        rc |= finish(output_dir, "blur", "c-blur", "manual separable loops", "preallocated",
                     width, height, working, width, height, iterations, times);
    }
    if (task_selected(tasks, "sharpen")) {
        for (int i = -WARMUP; i < iterations; i++) {
            int64_t start = now_ns();
            sharpen(original, working, width, height);
            int64_t elapsed = now_ns() - start;
            if (i >= 0) times[i] = elapsed;
        }
        rc |= finish(output_dir, "sharpen", "c-sharpen", "manual loops", "preallocated",
                     width, height, working, width, height, iterations, times);
    }
    if (task_selected(tasks, "resize")) {
        for (int i = -WARMUP; i < iterations; i++) {
            int64_t start = now_ns();
            resize_half(original, working, width, height);
            int64_t elapsed = now_ns() - start;
            if (i >= 0) times[i] = elapsed;
        }
        rc |= finish(output_dir, "resize", "c-resize", "manual loops", "preallocated",
                     width, height, working, width / 2, height / 2, iterations, times);
    }

    free(times);
    free(tmp);
    free(working);
    stbi_image_free(original);
    return rc;
}
