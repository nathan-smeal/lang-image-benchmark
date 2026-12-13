# C++ Image Benchmarks

## Variants

| Slug | Mode | Description |
|------|------|-------------|
| cpp-transform | in-place | `std::transform` with a lambda |
| cpp-manual | in-place | Manual byte loop |

## Setup

```bash
make            # -O3, C++17; downloads stb headers at a pinned commit
make NATIVE=1   # also tune for this CPU
```

## Usage

```bash
./cpp_bench <image> <iterations> <output_dir>
./cpp_bench ../images/lenna.png 101 ../output/lenna
```

Prints one JSON line per variant (raw timings in nanoseconds) and writes
`<output_dir>/<slug>.png`. See the runner contract in the top-level README;
`../run_all.sh` turns the JSON into a verified report.
