# Python Image Benchmarks

## Tasks

- **invert** -- bitwise image inversion

## Implementations

| Slug | Library | Mode | Description |
|------|---------|------|-------------|
| numpy-invert | NumPy | allocating | `numpy.invert` (bitwise NOT) |
| cv2-bitwise | OpenCV | allocating | `cv2.bitwise_not` |
| cv2-absdiff | OpenCV | allocating | `cv2.absdiff(img, 255)` |
| pillow-invert | Pillow | allocating | `ImageChops.invert` |
| numba-invert | Numba | in-place | JIT-compiled triple loop |
| naive-invert | Pure Python | in-place | Triple loop (very slow, opt-in) |

## Setup

```bash
pip install -e .
```

## Usage

```bash
# Table (times in microseconds), 101 iterations
python run.py

# JSON lines, the format ../run_all.sh consumes
python run.py --format jsonl -n 5

# Include the slow pure-Python variant
python run.py --include-slow -n 3

# Run one variant on another image
python run.py --impl numba-invert --image ../images/synthetic_1920x1080.png
```

Result images go to `../output/` unless `--output-dir` is given. Run
`../run_all.sh` for a report that also verifies them.
