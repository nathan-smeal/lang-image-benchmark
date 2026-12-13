// C++ image benchmark runner.
//
// Usage: cpp_bench <image> <iterations> <output_dir>
//
// Follows the shared runner contract (see ../README.md): the image is loaded
// as 8-bit RGB, each variant gets WARMUP untimed runs, every timed run starts
// from a fresh copy made outside the timer, and one JSON line per variant is
// written to stdout with the raw per-iteration times in nanoseconds.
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
#include <string>
#include <system_error>
#include <vector>

namespace {

constexpr int kWarmup = 3;
constexpr int kChannels = 3;

void invert_transform(unsigned char* pixels, std::size_t size) {
    std::transform(pixels, pixels + size, pixels,
                   [](unsigned char c) { return static_cast<unsigned char>(255 - c); });
}

void invert_manual(unsigned char* pixels, std::size_t size) {
    for (std::size_t i = 0; i < size; i++) {
        pixels[i] = 255 - pixels[i];
    }
}

struct Benchmark {
    const char* slug;
    const char* library;
    void (*fn)(unsigned char*, std::size_t);
};

}  // namespace

int main(int argc, char* argv[]) {
    if (argc < 4) {
        std::fprintf(stderr, "usage: %s <image> <iterations> <output_dir>\n", argv[0]);
        return 2;
    }
    const char* image_path = argv[1];
    int iterations = std::atoi(argv[2]);
    std::string output_dir = argv[3];
    if (iterations < 1) {
        std::fprintf(stderr, "iterations must be >= 1\n");
        return 2;
    }

    int width, height, file_channels;
    unsigned char* original =
        stbi_load(image_path, &width, &height, &file_channels, kChannels);
    if (!original) {
        std::fprintf(stderr, "Failed to load image: %s\n", image_path);
        return 1;
    }
    std::size_t size = static_cast<std::size_t>(width) * height * kChannels;

    std::error_code ec;
    std::filesystem::create_directories(output_dir, ec);
    if (ec) {
        std::fprintf(stderr, "Failed to create output directory: %s\n", output_dir.c_str());
        return 1;
    }

    const Benchmark benchmarks[] = {
        {"cpp-transform", "std::transform", invert_transform},
        {"cpp-manual", "manual byte loop", invert_manual},
    };

    std::vector<unsigned char> working(size);
    using clock = std::chrono::steady_clock;

    for (const auto& bench : benchmarks) {
        std::vector<std::int64_t> times;
        times.reserve(iterations);

        for (int i = 0; i < kWarmup; i++) {
            std::memcpy(working.data(), original, size);
            bench.fn(working.data(), size);
        }
        for (int i = 0; i < iterations; i++) {
            std::memcpy(working.data(), original, size);
            auto start = clock::now();
            bench.fn(working.data(), size);
            auto end = clock::now();
            times.push_back(
                std::chrono::duration_cast<std::chrono::nanoseconds>(end - start).count());
        }

        std::string out_path = output_dir + "/" + bench.slug + ".png";
        if (!stbi_write_png(out_path.c_str(), width, height, kChannels, working.data(),
                            width * kChannels)) {
            std::fprintf(stderr, "Failed to write %s\n", out_path.c_str());
            return 1;
        }

        std::printf("{\"language\":\"cpp\",\"task\":\"invert\",\"slug\":\"%s\","
                    "\"library\":\"%s\",\"mode\":\"in-place\",\"width\":%d,\"height\":%d,"
                    "\"channels\":%d,\"iterations\":%d,\"warmup\":%d,\"times_ns\":[",
                    bench.slug, bench.library, width, height, kChannels, iterations, kWarmup);
        for (std::size_t i = 0; i < times.size(); i++) {
            std::printf(i ? ",%lld" : "%lld", static_cast<long long>(times[i]));
        }
        std::printf("]}\n");
    }

    stbi_image_free(original);
    return 0;
}
