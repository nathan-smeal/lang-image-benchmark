# C Image Benchmarks

## Variants

| Slug | Mode | Description |
|------|------|-------------|
| c-invert | in-place | Manual byte loop `255 - pixels[i]` |

## Setup

```bash
make            # -O3; downloads stb headers at a pinned commit
make NATIVE=1   # also tune for this CPU
```

## Usage

```bash
./c_bench <image> <iterations> <output_dir>
./c_bench ../images/lenna.png 101 ../output/lenna
```

Prints one JSON line per variant (raw timings in nanoseconds) and writes
`<output_dir>/<slug>.png`. See the runner contract in the top-level README;
`../run_all.sh` turns the JSON into a verified report.
