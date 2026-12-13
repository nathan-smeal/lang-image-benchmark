# Haskell Image Benchmarks

## Variants

| Slug | Mode | Description |
|------|------|-------------|
| juicypixels-invert | allocating | JuicyPixels `pixelMap` |
| haskell-manual | allocating | Byte loop over a mutable copy of the pixel vector |

## Setup

```bash
cabal build bench
```

## Usage

```bash
cabal run -v0 bench -- <image> <iterations> <output_dir>
cabal run -v0 bench -- ../images/lenna.png 101 ../output/lenna
```

Prints one JSON line per variant (raw timings in nanoseconds) and writes
`<output_dir>/<slug>.png`. See the runner contract in the top-level README;
`../run_all.sh` turns the JSON into a verified report.
