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

| # | language | variant | how | mode | median | min | p95 | MP/s | vs fastest | output |
|--:|---|---|---|---|--:|--:|--:|--:|--:|---|
| 1 | python | `cv2-bitwise` | cv2.bitwise_not | allocating | 187.64 µs | 172.72 µs | 222.71 µs | 11,051 | 1.0x | PASS |
| 2 | c | `c-invert` | manual byte loop | in-place | 208.80 µs | 201.83 µs | 247.37 µs | 9,931 | 1.1x | PASS |
| 3 | python | `cv2-absdiff` | cv2.absdiff(img, 255) | allocating | 235.16 µs | 210.19 µs | 270.98 µs | 8,818 | 1.3x | PASS |
| 4 | csharp | `emgucv-inplace` | EmguCV CvInvoke.BitwiseNot(img, img) | in-place | 253.97 µs | 209.21 µs | 390.16 µs | 8,165 | 1.4x | PASS |
| 5 | cpp | `cpp-transform` | std::transform | in-place | 267.47 µs | 257.67 µs | 319.35 µs | 7,753 | 1.4x | PASS |
| 6 | cpp | `cpp-manual` | manual byte loop | in-place | 268.74 µs | 257.40 µs | 314.55 µs | 7,716 | 1.4x | PASS |
| 7 | rust | `rust-bytes` | manual byte loop | in-place | 281.74 µs | 275.86 µs | 328.49 µs | 7,360 | 1.5x | PASS |
| 8 | python | `numpy-invert` | numpy.invert (bitwise NOT) | allocating | 450.60 µs | 415.73 µs | 470.08 µs | 4,602 | 2.4x | PASS |
| 9 | python | `pillow-invert` | PIL ImageChops.invert | allocating | 601.07 µs | 556.54 µs | 668.19 µs | 3,450 | 3.2x | PASS |
| 10 | rust | `image-manual` | image crate pixels_mut loop | in-place | 767.46 µs | 709.86 µs | 814.51 µs | 2,702 | 4.1x | PASS |
| 11 | csharp | `emgucv-invert` | EmguCV Image.Not() | allocating | 1.11 ms | 716.57 µs | 1.98 ms | 1,872 | 5.9x | PASS |
| 12 | rust | `image-invert` | image crate imageops::invert | in-place | 1.97 ms | 1.81 ms | 2.05 ms | 1,054 | 10.5x | PASS |
| 13 | python | `numba-invert` | Numba JIT-compiled triple loop | in-place | 2.26 ms | 2.22 ms | 2.33 ms | 916 | 12.1x | PASS |
| 14 | csharp | `csharp-span` | manual Span<byte> loop | in-place | 3.09 ms | 2.68 ms | 4.03 ms | 671 | 16.5x | PASS |
| 15 | haskell | `haskell-manual` | manual byte loop (ST vector) | allocating | 5.86 ms | 3.85 ms | 6.12 ms | 354 | 31.2x | PASS |
| 16 | haskell | `juicypixels-invert` | JuicyPixels pixelMap | allocating | 23.85 ms | 22.36 ms | 25.25 ms | 87 | 127.1x | PASS |

Haskell was built with `ghc -O2` directly for this table rather than through
cabal. Elixir is not shown because its packages could not be downloaded on the
machine that produced it.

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
