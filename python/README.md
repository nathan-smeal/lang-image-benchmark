# Python Image Benchmarks

## Variants

Tasks are defined in the top-level README.

| Task | Slug | Mode | Description |
|------|------|------|-------------|
| invert | numpy-invert | allocating | `numpy.invert` |
| invert | cv2-bitwise | allocating | `cv2.bitwise_not` |
| invert | cv2-absdiff | allocating | `cv2.absdiff(img, 255)` |
| invert | pillow-invert | allocating | `ImageChops.invert` |
| invert | numba-invert | in-place | JIT-compiled triple loop |
| invert | naive-invert | in-place | Pure Python triple loop (very slow, opt-in) |
| blur | cv2-blur | allocating | `cv2.GaussianBlur`, 5x5 |
| blur | pillow-blur | allocating | `ImageFilter.GaussianBlur(1)`, a different Gaussian approximation (APPROX) |
| blur | pillow-kernel-blur | allocating | `ImageFilter.Kernel` 5x5; leaves the border unfiltered (APPROX) |
| blur | numpy-blur | allocating | Separable, NumPy slicing |
| blur | numba-blur | allocating | Separable JIT loops |
| sharpen | cv2-sharpen | allocating | `cv2.filter2D`, 3x3 |
| sharpen | pillow-sharpen | allocating | `ImageFilter.Kernel` 3x3; leaves the border unfiltered (APPROX) |
| sharpen | numpy-sharpen | allocating | NumPy slicing |
| sharpen | numba-sharpen | allocating | JIT loops |
| resize | cv2-resize | allocating | `cv2.resize`, `INTER_AREA` |
| resize | pillow-reduce | allocating | `Image.reduce(2)` |
| resize | numpy-resize | allocating | NumPy strided slices |
| resize | numba-resize | allocating | JIT loops |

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

# Only some tasks
python run.py --task blur,resize

# Run one variant on another image
python run.py --impl numba-invert --image ../images/synthetic_1920x1080.png
```

Result images go to `../output/` unless `--output-dir` is given. Run
`../run_all.sh` for a report that also verifies them.
