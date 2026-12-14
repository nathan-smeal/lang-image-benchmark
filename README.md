# lang-image-benchmark

Cross-language benchmark suite for common image processing operations. Every
language runs the same task on the same image under the same rules, every
output image is checked against a reference, and one script produces a
combined report.

## Languages

| Language | Directory | Tasks | Variants |
|----------|-----------|-------|----------|
| Python | `python/` | all four | NumPy, OpenCV, Pillow, Numba; pure Python for invert (opt-in) |
| C# | `csharp/` | all four | EmguCV; manual `Span<byte>` loop for invert |
| Rust | `rust/` | all four | `image` crate built-ins, manual loops |
| C | `c/` | all four | manual loops (stb_image for I/O) |
| C++ | `cpp/` | all four | manual loops, `std::transform` for invert (stb_image for I/O) |
| Haskell | `haskell/` | all four | manual vector code; JuicyPixels `pixelMap` for invert |
| Elixir | `elixir/` | invert only | Nx tensor op, binary comprehension |

## Tasks

Every task works on an 8-bit RGB image and has one exact definition, so that
hand-written code in any language can be checked pixel for pixel.

| Task | Definition |
|------|------------|
| **invert** | `255 - value` on every channel. |
| **blur** | 5x5 Gaussian-like blur with the binomial kernel `[1,4,6,4,1]/16` on each axis, edges replicated, rounded to nearest. |
| **sharpen** | 3x3 kernel: 5 times the centre minus the four direct neighbours, edges replicated, clamped to 0..255. |
| **resize** | Halve width and height. Each output pixel is the rounded mean of a 2x2 block; an odd trailing row or column is dropped. |

The reference implementations are the `ref_*` functions in `tools/report.py`.

Libraries do not all compute these exact things, so the report gives each
variant one of three results:

- **PASS**: matches the definition (blur and resize allow a difference of 1
  for implementations that round at an intermediate step).
- **APPROX**: the library's own close flavour of the operation. Either it
  matches everywhere except within 2 pixels of the border (different edge
  handling, for example Pillow's and the `image` crate's kernel filters), or
  it differs by at most 1.0 per channel on average (for example a true
  Gaussian with sigma 1 instead of the binomial kernel).
- **FAIL**: anything else. A FAIL or a missing output fails the run.

Resize is deliberately the exact 2x case. Arbitrary-scale bilinear or Lanczos
resizing is not covered yet: libraries differ too much there for one shared
reference.

## Quick start

```bash
pip install -e python/                 # Python runner and the report tool
python tools/make_test_images.py       # optional: 1080p and 4K test images
./run_all.sh                           # build, run, verify, report
```

`run_all.sh` builds each language whose toolchain is installed, skips the
rest, and writes:

- `results/report.md`: ranked tables per image, with a pass/fail check per variant
- `results/results.json`: the same data for tooling
- `results/raw/<image>/<language>.jsonl`: raw per-iteration timings
- `results/logs/`: build and run logs
- `output/<image>/<variant>.png`: the image each variant produced

It exits non-zero if any variant's output differs from the reference.

Options:

```bash
./run_all.sh 31                              # iterations per variant (default 101)
LANGS="rust c cpp" ./run_all.sh              # only some languages
TASKS="blur,resize" ./run_all.sh             # only some tasks
IMAGES="images/lenna.png my.png" ./run_all.sh
NATIVE=1 ./run_all.sh                        # tune C, C++ and Rust for this CPU
PYTHON=/path/to/python ./run_all.sh          # pick the Python interpreter
```

## How to read the results

- **Default flags are portable.** C and C++ build with `-O3`, Rust with
  `--release` plus LTO. `NATIVE=1` adds `-march=native` /
  `-C target-cpu=native`. Flags matter a great deal: at `-O2` the C loop is
  about 10x slower, and Rust's `image-manual` is about 6x faster with
  `NATIVE=1` on the 220x220 image.
- **`mode` matters.** `in-place` variants overwrite their input; `allocating`
  variants return a new image and pay for the allocation inside the timer;
  `preallocated` variants write into a buffer that already exists. Each
  variant uses whichever is natural for its library, and the report labels it.
- **Hand-written loops are plain, not tuned.** The manual C, C++, Rust and
  Haskell variants are straightforward scalar code that relies on the
  compiler; OpenCV uses hand-optimised SIMD and may use several threads.
- **Small images flatter everyone.** `images/lenna.png` is 220x220 and fits in
  CPU cache. Generate the larger images for numbers that reflect memory
  bandwidth too.
- **JIT runtimes get only 3 warmup calls.** C# code that the JIT has not yet
  fully optimised is part of what gets measured in early iterations; the
  report uses the median to limit the effect.

## Example results

1920x1080 synthetic image, 101 iterations, default (portable) flags.

- CPU: Intel(R) Xeon(R) Processor (4 logical cores)
- Toolchains: python `Python 3.13.18`, gcc `gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0`, g++ `g++ (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0`, rustc `rustc 1.97.0 (2d8144b78 2026-07-07)`, dotnet `8.0.134`, ghc `9.4.7`, elixir `1.14.0`

#### blur

| # | language | variant | how | mode | median | min | p95 | MP/s | vs fastest | output |
|--:|---|---|---|---|--:|--:|--:|--:|--:|---|
| 1 | python | `cv2-blur` | cv2.GaussianBlur 5x5 | allocating | 1.01 ms | 873.75 µs | 1.33 ms | 2,060 | 1.0x | PASS |
| 2 | csharp | `emgucv-blur` | EmguCV CvInvoke.GaussianBlur 5x5 | allocating | 1.46 ms | 1.10 ms | 2.68 ms | 1,423 | 1.4x | PASS |
| 3 | c | `c-blur` | manual separable loops | preallocated | 2.74 ms | 2.65 ms | 2.79 ms | 756 | 2.7x | PASS |
| 4 | cpp | `cpp-blur` | manual separable loops | preallocated | 2.76 ms | 2.65 ms | 2.81 ms | 751 | 2.7x | PASS |
| 5 | rust | `rust-blur` | manual separable loops | preallocated | 4.22 ms | 4.17 ms | 4.43 ms | 491 | 4.2x | PASS |
| 6 | python | `numba-blur` | Numba JIT loops, separable | allocating | 19.26 ms | 19.05 ms | 19.75 ms | 108 | 19.1x | PASS |
| 7 | rust | `image-blur` | image crate imageops::blur(1.0) | allocating | 27.91 ms | 26.99 ms | 28.86 ms | 74 | 27.7x | APPROX |
| 8 | python | `numpy-blur` | NumPy slicing, separable | allocating | 34.07 ms | 32.72 ms | 35.57 ms | 61 | 33.8x | PASS |
| 9 | python | `pillow-blur` | PIL ImageFilter.GaussianBlur(1) | allocating | 42.68 ms | 41.74 ms | 43.55 ms | 49 | 42.4x | APPROX |
| 10 | python | `pillow-kernel-blur` | PIL ImageFilter.Kernel 5x5 | allocating | 63.70 ms | 63.52 ms | 64.09 ms | 33 | 63.3x | APPROX |
| 11 | haskell | `haskell-blur` | manual separable (Vector.generate) | allocating | 145.01 ms | 142.68 ms | 151.92 ms | 14 | 144.1x | PASS |

- `image-blur`: **APPROX**: differs from the reference: max 5, mean 0.08 per channel (exact match allows 1)
- `pillow-blur`: **APPROX**: differs from the reference: max 6, mean 0.45 per channel (exact match allows 1)
- `pillow-kernel-blur`: **APPROX**: matches the reference except within 2 pixels of the border, where it handles edges differently (max difference 30)

#### invert

| # | language | variant | how | mode | median | min | p95 | MP/s | vs fastest | output |
|--:|---|---|---|---|--:|--:|--:|--:|--:|---|
| 1 | python | `cv2-bitwise` | cv2.bitwise_not | allocating | 209.37 µs | 184.16 µs | 248.27 µs | 9,904 | 1.0x | PASS |
| 2 | python | `cv2-absdiff` | cv2.absdiff(img, 255) | allocating | 250.07 µs | 225.71 µs | 285.26 µs | 8,292 | 1.2x | PASS |
| 3 | rust | `rust-bytes` | manual byte loop | in-place | 254.10 µs | 250.94 µs | 311.59 µs | 8,161 | 1.2x | PASS |
| 4 | cpp | `cpp-transform` | std::transform | in-place | 255.04 µs | 246.37 µs | 309.37 µs | 8,130 | 1.2x | PASS |
| 5 | c | `c-invert` | manual byte loop | in-place | 255.76 µs | 245.77 µs | 307.23 µs | 8,108 | 1.2x | PASS |
| 6 | cpp | `cpp-manual` | manual byte loop | in-place | 256.07 µs | 251.77 µs | 308.26 µs | 8,098 | 1.2x | PASS |
| 7 | csharp | `emgucv-inplace` | EmguCV CvInvoke.BitwiseNot(img, img) | in-place | 412.89 µs | 253.29 µs | 546.01 µs | 5,022 | 2.0x | PASS |
| 8 | python | `numpy-invert` | numpy.invert (bitwise NOT) | allocating | 546.56 µs | 501.01 µs | 600.42 µs | 3,794 | 2.6x | PASS |
| 9 | python | `pillow-invert` | PIL ImageChops.invert | allocating | 688.25 µs | 636.08 µs | 811.48 µs | 3,013 | 3.3x | PASS |
| 10 | rust | `image-manual` | image crate pixels_mut loop | in-place | 731.18 µs | 666.78 µs | 783.12 µs | 2,836 | 3.5x | PASS |
| 11 | csharp | `emgucv-invert` | EmguCV Image.Not() | allocating | 1.87 ms | 1.08 ms | 2.30 ms | 1,111 | 8.9x | PASS |
| 12 | rust | `image-invert` | image crate imageops::invert | in-place | 1.88 ms | 1.74 ms | 1.97 ms | 1,105 | 9.0x | PASS |
| 13 | python | `numba-invert` | Numba JIT-compiled triple loop | in-place | 2.27 ms | 2.23 ms | 2.31 ms | 914 | 10.8x | PASS |
| 14 | csharp | `csharp-span` | manual Span<byte> loop | in-place | 4.12 ms | 2.73 ms | 4.49 ms | 503 | 19.7x | PASS |
| 15 | haskell | `haskell-manual` | manual byte loop (ST vector) | allocating | 6.31 ms | 3.92 ms | 6.60 ms | 329 | 30.1x | PASS |
| 16 | haskell | `juicypixels-invert` | JuicyPixels pixelMap | allocating | 27.57 ms | 25.57 ms | 28.46 ms | 75 | 131.7x | PASS |

#### resize

| # | language | variant | how | mode | median | min | p95 | MP/s | vs fastest | output |
|--:|---|---|---|---|--:|--:|--:|--:|--:|---|
| 1 | python | `cv2-resize` | cv2.resize INTER_AREA | allocating | 268.63 µs | 221.30 µs | 358.70 µs | 7,719 | 1.0x | PASS |
| 2 | csharp | `emgucv-resize` | EmguCV CvInvoke.Resize Inter.Area | allocating | 451.43 µs | 286.99 µs | 685.33 µs | 4,593 | 1.7x | PASS |
| 3 | c | `c-resize` | manual loops | preallocated | 778.46 µs | 734.44 µs | 832.84 µs | 2,664 | 2.9x | PASS |
| 4 | cpp | `cpp-resize` | manual loops | preallocated | 821.47 µs | 772.49 µs | 879.89 µs | 2,524 | 3.1x | PASS |
| 5 | rust | `rust-resize` | manual loops | preallocated | 1.08 ms | 1.07 ms | 1.14 ms | 1,924 | 4.0x | PASS |
| 6 | python | `pillow-reduce` | PIL Image.reduce(2) | allocating | 1.48 ms | 1.42 ms | 1.61 ms | 1,405 | 5.5x | PASS |
| 7 | python | `numba-resize` | Numba JIT loops | allocating | 2.04 ms | 1.99 ms | 2.09 ms | 1,018 | 7.6x | PASS |
| 8 | haskell | `haskell-resize` | manual (Vector.generate) | allocating | 8.69 ms | 8.64 ms | 8.75 ms | 238 | 32.4x | PASS |
| 9 | python | `numpy-resize` | NumPy strided slices | allocating | 9.47 ms | 9.30 ms | 9.61 ms | 219 | 35.2x | PASS |
| 10 | rust | `image-resize` | image crate imageops::thumbnail | allocating | 15.43 ms | 15.38 ms | 15.76 ms | 134 | 57.4x | PASS |

#### sharpen

| # | language | variant | how | mode | median | min | p95 | MP/s | vs fastest | output |
|--:|---|---|---|---|--:|--:|--:|--:|--:|---|
| 1 | rust | `rust-sharpen` | manual loops | preallocated | 985.24 µs | 929.82 µs | 1.10 ms | 2,105 | 1.0x | PASS |
| 2 | c | `c-sharpen` | manual loops | preallocated | 1.04 ms | 1.03 ms | 1.10 ms | 1,995 | 1.1x | PASS |
| 3 | cpp | `cpp-sharpen` | manual loops | preallocated | 1.05 ms | 1.04 ms | 1.11 ms | 1,973 | 1.1x | PASS |
| 4 | python | `cv2-sharpen` | cv2.filter2D 3x3 | allocating | 1.14 ms | 1.00 ms | 1.22 ms | 1,818 | 1.2x | PASS |
| 5 | csharp | `emgucv-sharpen` | EmguCV CvInvoke.Filter2D 3x3 | allocating | 3.74 ms | 3.54 ms | 4.99 ms | 554 | 3.8x | PASS |
| 6 | python | `numba-sharpen` | Numba JIT loops | allocating | 11.10 ms | 11.03 ms | 11.18 ms | 187 | 11.3x | PASS |
| 7 | python | `numpy-sharpen` | NumPy slicing | allocating | 11.55 ms | 11.14 ms | 12.02 ms | 180 | 11.7x | PASS |
| 8 | rust | `image-sharpen` | image crate imageops::filter3x3 | allocating | 26.52 ms | 26.34 ms | 26.92 ms | 78 | 26.9x | APPROX |
| 9 | python | `pillow-sharpen` | PIL ImageFilter.Kernel 3x3 | allocating | 27.20 ms | 27.09 ms | 27.52 ms | 76 | 27.6x | APPROX |
| 10 | haskell | `haskell-sharpen` | manual (Vector.generate) | allocating | 113.95 ms | 109.89 ms | 115.26 ms | 18 | 115.7x | PASS |

- `image-sharpen`: **APPROX**: matches the reference except within 2 pixels of the border, where it handles edges differently (max difference 255)
- `pillow-sharpen`: **APPROX**: matches the reference except within 2 pixels of the border, where it handles edges differently (max difference 28)

Haskell was built with `ghc -O2` directly for these tables rather than through
cabal. Elixir is not shown because its packages could not be downloaded on the
machine that produced them.

## Runner contract

Each language has one runner program:

```
<runner> <image> <iterations> <output_dir> [tasks]
```

`[tasks]` is an optional comma-separated subset of the task names; without it
the runner does every task it implements.

It must:

1. Load the image as 8-bit RGB (3 channels), dropping alpha if present.
2. For each variant, do 3 untimed warmup calls, then `<iterations>` timed calls.
3. Never let one call see another's result: give in-place variants a fresh
   copy of the image, made outside the timer.
4. Time only the operation, with a monotonic clock.
5. Save the last result as `<output_dir>/<slug>.png`.
6. Print one JSON object per variant, on one line, to stdout:

```json
{"language":"c","task":"invert","slug":"c-invert","library":"manual byte loop",
 "mode":"in-place","width":220,"height":220,"channels":3,
 "iterations":101,"warmup":3,"times_ns":[2301,2298]}
```

Statistics are computed in one place (`tools/report.py`), so they are identical
for every language. `width` and `height` are the input size. To add a
language, write a runner that follows this contract and add a build line and
a run line to `run_all.sh`. To add a task, add its reference to `REFERENCES`
in `tools/report.py` and implement it in the runners.

## Prerequisites

Only Python is required; other languages are skipped when their toolchain is
missing.

- Python 3.10+
- [.NET 8 SDK](https://dotnet.microsoft.com/en-us/download/dotnet/8.0). On
  Linux, EmguCV's native library also needs `libgeotiff5` and `libopengl0`
  (Ubuntu 24.04 package names).
- [Rust toolchain](https://rustup.rs/)
- `gcc`, `g++`, `make`, `curl`
- [GHC and cabal](https://www.haskell.org/ghcup/)
- [Elixir](https://elixir-lang.org/install.html) and OTP, with a C
  compiler for the `stb_image` NIF

## Running one language

```bash
python python/run.py -n 101                        # table; see python/README.md
make -C c && ./c/c_bench images/lenna.png 101 output/lenna
make -C cpp && ./cpp/cpp_bench images/lenna.png 101 output/lenna
cargo run --release --manifest-path rust/Cargo.toml -- images/lenna.png 101 output/lenna
dotnet run -c Release --project csharp/ -- images/lenna.png 101 output/lenna
(cd haskell && cabal run -v0 bench -- ../images/lenna.png 101 ../output/lenna)
(cd elixir && mix deps.get && mix run -e 'Bench.main(System.argv())' -- ../images/lenna.png 101 ../output/lenna)
```

All of these except the Python table print JSON lines.

## Project structure

```
├── run_all.sh                # Build, run, verify, report
├── tools/
│   ├── report.py             # Statistics, output verification, report
│   └── make_test_images.py   # Generates 1080p and 4K synthetic images
├── images/lenna.png          # Small tracked sample image
├── python/                   # run.py, benchmarks/, implementations/
├── csharp/                   # Program.cs
├── rust/                     # src/main.rs
├── c/                        # main.c
├── cpp/                      # main.cpp
├── haskell/                  # app/Main.hs
├── elixir/                   # lib/bench.ex
├── output/                   # Result images (gitignored)
└── results/                  # Reports and raw timings (gitignored)
```
