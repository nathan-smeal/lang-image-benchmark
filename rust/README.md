# Rust Image Benchmarks

## Variants

| Slug | Mode | Description |
|------|------|-------------|
| image-invert | in-place | `image::imageops::colorops::invert()` built-in |
| image-manual | in-place | `pixels_mut()` loop, `255 - channel` per pixel |
| rust-bytes | in-place | Flat byte loop over the raw buffer |

## Setup

```bash
cargo build --release
RUSTFLAGS="-C target-cpu=native" cargo build --release   # also tune for this CPU
```

## Usage

```bash
cargo run --release -- <image> <iterations> <output_dir>
cargo run --release -- ../images/lenna.png 101 ../output/lenna
```

Prints one JSON line per variant (raw timings in nanoseconds) and writes
`<output_dir>/<slug>.png`. See the runner contract in the top-level README;
`../run_all.sh` turns the JSON into a verified report.
