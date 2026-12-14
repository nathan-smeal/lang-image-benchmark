# Rust Image Benchmarks

## Variants

| Task | Slug | Mode | Description |
|------|------|------|-------------|
| invert | image-invert | in-place | `imageops::colorops::invert()` |
| invert | image-manual | in-place | `pixels_mut()` loop |
| invert | rust-bytes | in-place | Flat byte loop over the raw buffer |
| blur | rust-blur | preallocated | Manual separable loops |
| blur | image-blur | allocating | `imageops::blur(img, 1.0)`, a true Gaussian (APPROX) |
| sharpen | rust-sharpen | preallocated | Manual loops |
| sharpen | image-sharpen | allocating | `imageops::filter3x3`; leaves the border unfiltered (APPROX) |
| resize | rust-resize | preallocated | Manual 2x2 averaging loops |
| resize | image-resize | allocating | `imageops::thumbnail` |

## Setup

```bash
cargo build --release
RUSTFLAGS="-C target-cpu=native" cargo build --release   # also tune for this CPU
```

## Usage

```bash
cargo run --release -- <image> <iterations> <output_dir> [tasks]
cargo run --release -- ../images/lenna.png 101 ../output/lenna
```

Prints one JSON line per variant (raw timings in nanoseconds) and writes
`<output_dir>/<slug>.png`. See the runner contract in the top-level README;
`../run_all.sh` turns the JSON into a verified report.
