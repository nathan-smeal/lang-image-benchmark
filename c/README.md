# C Image Benchmarks

## Variants

| Task | Slug | Mode | Description |
|------|------|------|-------------|
| invert | c-invert | in-place | Manual byte loop |
| blur | c-blur | preallocated | Manual separable loops, 16-bit intermediate |
| sharpen | c-sharpen | preallocated | Manual loops |
| resize | c-resize | preallocated | Manual 2x2 averaging loops |

## Setup

```bash
make            # -O3; downloads stb headers at a pinned commit
make NATIVE=1   # also tune for this CPU
```

## Usage

```bash
./c_bench <image> <iterations> <output_dir> [tasks]
./c_bench ../images/lenna.png 101 ../output/lenna
```

Prints one JSON line per variant (raw timings in nanoseconds) and writes
`<output_dir>/<slug>.png`. See the runner contract in the top-level README;
`../run_all.sh` turns the JSON into a verified report.
