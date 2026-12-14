// C++ image benchmark runner.
//
// Usage: cpp_bench <image> <iterations> <output_dir> [tasks]
//
// Follows the shared runner contract (see ../README.md): the image is loaded
// as 8-bit RGB, each variant gets kWarmup untimed runs, only the operation is
// timed, and one JSON line per variant is written to stdout with the raw
// per-iteration times in nanoseconds. [tasks] is an optional comma-separated
// subset of: invert,blur,sharpen,resize.
//
// invert works in place on a fresh copy made outside the timer. The other
// tasks read the source and write into a buffer allocated beforehand.
#define STB_IMAGE_IMPLEMENTATION
#include "stb_image.h"
#define STB_IMAGE_WRITE_IMPLEMENTATION
#include "stb_image_write.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <functional>
#include <string>
#include <system_error>
#include <vector>

namespace {

constexpr int kWarmup = 3;
constexpr int CH = 3;

inline int clampi(int v, int lo, int hi) { return std::clamp(v, lo, hi); }

// ---- Tasks -----------------------------------------------------------------

void invert_transform(unsigned char *pixels, std::size_t size) {
    std::transform(pixels, pixels + size, pixels,
                   [](unsigned char c) { return static_cast<unsigned char>(255 - c); });
}

void invert_manual(unsigned char *pixels, std::size_t size) {
    for (std::size_t i = 0; i < size; i++) {
        pixels[i] = 255 - pixels[i];
    }
}

/* 5x5 binomial blur, weights [1,4,6,4,1]/16 per axis, edges replicated.
 * Separable: a horizontal pass into 16-bit sums, then a vertical pass. */
void blur(const unsigned char *src, unsigned char *dst, std::uint16_t *tmp,
                 int w, int h) {
    const int row = w * CH;
    for (int y = 0; y < h; y++) {
        const unsigned char *s = src + (std::size_t)y * row;
        std::uint16_t *t = tmp + (std::size_t)y * row;
        for (int x = 0; x < w; x++) {
            if (x >= 2 && x < w - 2) continue; /* interior handled below */
            const int x0 = clampi(x - 2, 0, w - 1) * CH, x1 = clampi(x - 1, 0, w - 1) * CH;
            const int x3 = clampi(x + 1, 0, w - 1) * CH, x4 = clampi(x + 2, 0, w - 1) * CH;
            for (int c = 0; c < CH; c++) {
                t[x * CH + c] = (std::uint16_t)(s[x0 + c] + 4 * s[x1 + c] + 6 * s[x * CH + c] +
                                           4 * s[x3 + c] + s[x4 + c]);
            }
        }
        for (int i = 2 * CH; i < row - 2 * CH; i++) {
            t[i] = (std::uint16_t)(s[i - 2 * CH] + 4 * s[i - CH] + 6 * s[i] + 4 * s[i + CH] +
                              s[i + 2 * CH]);
        }
    }
    for (int y = 0; y < h; y++) {
        const std::uint16_t *r0 = tmp + (std::size_t)clampi(y - 2, 0, h - 1) * row;
        const std::uint16_t *r1 = tmp + (std::size_t)clampi(y - 1, 0, h - 1) * row;
        const std::uint16_t *r2 = tmp + (std::size_t)y * row;
        const std::uint16_t *r3 = tmp + (std::size_t)clampi(y + 1, 0, h - 1) * row;
        const std::uint16_t *r4 = tmp + (std::size_t)clampi(y + 2, 0, h - 1) * row;
        unsigned char *d = dst + (std::size_t)y * row;
        for (int i = 0; i < row; i++) {
            d[i] = (unsigned char)((r0[i] + 4 * r1[i] + 6 * r2[i] + 4 * r3[i] + r4[i] + 128) >> 8);
        }
    }
}

/* 3x3 sharpen: 5*centre minus the four direct neighbours, edges replicated,
 * clamped to 0..255. */
void sharpen(const unsigned char *src, unsigned char *dst, int w, int h) {
    const int row = w * CH;
    for (int y = 0; y < h; y++) {
        const unsigned char *up = src + (std::size_t)clampi(y - 1, 0, h - 1) * row;
        const unsigned char *mid = src + (std::size_t)y * row;
        const unsigned char *down = src + (std::size_t)clampi(y + 1, 0, h - 1) * row;
        unsigned char *d = dst + (std::size_t)y * row;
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
void resize_half(const unsigned char *src, unsigned char *dst, int w, int h) {
    const int ow = w / 2, oh = h / 2, row = w * CH;
    for (int y = 0; y < oh; y++) {
        const unsigned char *a = src + (std::size_t)(2 * y) * row;
        const unsigned char *b = a + row;
        unsigned char *d = dst + (std::size_t)y * ow * CH;
        for (int x = 0; x < ow; x++) {
            for (int c = 0; c < CH; c++) {
                const int i = 2 * x * CH + c;
                d[x * CH + c] = (unsigned char)((a[i] + a[i + CH] + b[i] + b[i + CH] + 2) >> 2);
            }
        }
    }
}

// ---- Harness ---------------------------------------------------------------

bool task_selected(const std::string& tasks, const std::string& task) {
    if (tasks.empty()) return true;
    return ("," + tasks + ",").find("," + task + ",") != std::string::npos;
}

struct Variant {
    const char* task;
    const char* slug;
    const char* library;
    const char* mode;
    int out_w, out_h;
    // Called before each run, outside the timer.
    std::function<void()> prepare;
    std::function<void()> run;
};

}  // namespace

int main(int argc, char* argv[]) {
    if (argc < 4) {
        std::fprintf(stderr, "usage: %s <image> <iterations> <output_dir> [tasks]\n", argv[0]);
        return 2;
    }
    const char* image_path = argv[1];
    int iterations = std::atoi(argv[2]);
    std::string output_dir = argv[3];
    std::string tasks = argc > 4 ? argv[4] : "";
    if (iterations < 1) {
        std::fprintf(stderr, "iterations must be >= 1\n");
        return 2;
    }

    int width, height, file_channels;
    unsigned char* original = stbi_load(image_path, &width, &height, &file_channels, CH);
    if (!original) {
        std::fprintf(stderr, "Failed to load image: %s\n", image_path);
        return 1;
    }
    if (width < 2 || height < 2) {
        std::fprintf(stderr, "Image must be at least 2x2\n");
        return 1;
    }
    std::size_t size = static_cast<std::size_t>(width) * height * CH;

    std::error_code ec;
    std::filesystem::create_directories(output_dir, ec);
    if (ec) {
        std::fprintf(stderr, "Failed to create output directory: %s\n", output_dir.c_str());
        return 1;
    }

    std::vector<unsigned char> working(size);
    std::vector<std::uint16_t> tmp(size);
    unsigned char* out = working.data();

    auto copy_in = [&] { std::memcpy(out, original, size); };
    auto nothing = [] {};

    const Variant variants[] = {
        {"invert", "cpp-transform", "std::transform", "in-place", width, height, copy_in,
         [&] { invert_transform(out, size); }},
        {"invert", "cpp-manual", "manual byte loop", "in-place", width, height, copy_in,
         [&] { invert_manual(out, size); }},
        {"blur", "cpp-blur", "manual separable loops", "preallocated", width, height, nothing,
         [&] { blur(original, out, tmp.data(), width, height); }},
        {"sharpen", "cpp-sharpen", "manual loops", "preallocated", width, height, nothing,
         [&] { sharpen(original, out, width, height); }},
        {"resize", "cpp-resize", "manual loops", "preallocated", width / 2, height / 2, nothing,
         [&] { resize_half(original, out, width, height); }},
    };

    using clock = std::chrono::steady_clock;

    for (const auto& v : variants) {
        if (!task_selected(tasks, v.task)) continue;

        std::vector<std::int64_t> times;
        times.reserve(iterations);
        for (int i = -kWarmup; i < iterations; i++) {
            v.prepare();
            auto start = clock::now();
            v.run();
            auto end = clock::now();
            if (i >= 0) {
                times.push_back(
                    std::chrono::duration_cast<std::chrono::nanoseconds>(end - start).count());
            }
        }

        std::string out_path = output_dir + "/" + v.slug + ".png";
        if (!stbi_write_png(out_path.c_str(), v.out_w, v.out_h, CH, out, v.out_w * CH)) {
            std::fprintf(stderr, "Failed to write %s\n", out_path.c_str());
            return 1;
        }

        std::printf("{\"language\":\"cpp\",\"task\":\"%s\",\"slug\":\"%s\","
                    "\"library\":\"%s\",\"mode\":\"%s\",\"width\":%d,\"height\":%d,"
                    "\"channels\":%d,\"iterations\":%d,\"warmup\":%d,\"times_ns\":[",
                    v.task, v.slug, v.library, v.mode, width, height, CH, iterations, kWarmup);
        for (std::size_t i = 0; i < times.size(); i++) {
            std::printf(i ? ",%lld" : "%lld", static_cast<long long>(times[i]));
        }
        std::printf("]}\n");
    }

    stbi_image_free(original);
    return 0;
}
