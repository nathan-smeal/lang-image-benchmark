# Elixir Image Benchmarks

## Variants

| Slug | Mode | Description |
|------|------|-------------|
| nx-invert | allocating | `Nx.subtract(255, tensor)` |
| elixir-manual | allocating | `for <<byte <- binary>>` binary comprehension |

## Setup

```bash
mix deps.get
```

## Usage

```bash
mix run -e 'Bench.main(System.argv())' -- <image> <iterations> <output_dir> [tasks]
mix run -e 'Bench.main(System.argv())' -- ../images/lenna.png 101 ../output/lenna
```

Prints one JSON line per variant (raw timings in nanoseconds) and writes
`<output_dir>/<slug>.png`. See the runner contract in the top-level README;
`../run_all.sh` turns the JSON into a verified report.

Only the invert task is implemented in Elixir so far.

Nx runs on its default pure-Elixir backend here; no native backend (EXLA,
Torchx) is configured.
