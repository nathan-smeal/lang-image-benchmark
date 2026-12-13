# C# Image Benchmarks

## Variants

| Slug | Mode | Description |
|------|------|-------------|
| emgucv-invert | allocating | EmguCV `Image.Not()` |
| emgucv-inplace | in-place | EmguCV `CvInvoke.BitwiseNot(img, img)` |
| csharp-span | in-place | Manual `Span<byte>` loop over the image buffer |

## Setup

```bash
dotnet build -c Release
```

## Usage

```bash
dotnet run -c Release -- <image> <iterations> <output_dir>
dotnet run -c Release -- ../images/lenna.png 101 ../output/lenna
```

Prints one JSON line per variant (raw timings in nanoseconds) and writes
`<output_dir>/<slug>.png`. See the runner contract in the top-level README;
`../run_all.sh` turns the JSON into a verified report.

On Linux, EmguCV's native library needs `libgeotiff5` and `libopengl0`
(Ubuntu 24.04 package names).
