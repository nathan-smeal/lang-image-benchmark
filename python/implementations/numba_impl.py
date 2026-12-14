import numba
import numpy as np

from .base import Implementation


@numba.njit
def numba_invert(img: np.ndarray) -> np.ndarray:
    for i in range(img.shape[0]):
        for j in range(img.shape[1]):
            for k in range(img.shape[2]):
                img[i, j, k] = 255 - img[i, j, k]
    return img


@numba.njit
def numba_blur(img: np.ndarray) -> np.ndarray:
    h, w, ch = img.shape
    weights = (1, 4, 6, 4, 1)
    rows = np.empty((h, w, ch), dtype=np.int32)
    for y in range(h):
        for x in range(w):
            for c in range(ch):
                acc = 0
                for i in range(5):
                    xx = min(max(x + i - 2, 0), w - 1)
                    acc += weights[i] * img[y, xx, c]
                rows[y, x, c] = acc
    out = np.empty((h, w, ch), dtype=np.uint8)
    for y in range(h):
        for x in range(w):
            for c in range(ch):
                acc = 0
                for i in range(5):
                    yy = min(max(y + i - 2, 0), h - 1)
                    acc += weights[i] * rows[yy, x, c]
                out[y, x, c] = (acc + 128) >> 8
    return out


@numba.njit
def numba_sharpen(img: np.ndarray) -> np.ndarray:
    h, w, ch = img.shape
    out = np.empty((h, w, ch), dtype=np.uint8)
    for y in range(h):
        up, down = max(y - 1, 0), min(y + 1, h - 1)
        for x in range(w):
            left, right = max(x - 1, 0), min(x + 1, w - 1)
            for c in range(ch):
                v = (5 * np.int32(img[y, x, c]) - img[up, x, c] - img[down, x, c]
                     - img[y, left, c] - img[y, right, c])
                out[y, x, c] = min(max(v, 0), 255)
    return out


@numba.njit
def numba_resize(img: np.ndarray) -> np.ndarray:
    h, w, ch = img.shape[0] // 2, img.shape[1] // 2, img.shape[2]
    out = np.empty((h, w, ch), dtype=np.uint8)
    for y in range(h):
        for x in range(w):
            for c in range(ch):
                total = (np.int32(img[2 * y, 2 * x, c]) + img[2 * y, 2 * x + 1, c]
                         + img[2 * y + 1, 2 * x, c] + img[2 * y + 1, 2 * x + 1, c])
                out[y, x, c] = (total + 2) >> 2
    return out


IMPLEMENTATIONS = [
    Implementation(
        task="invert",
        slug="numba-invert",
        description="Numba JIT-compiled triple loop",
        fn=numba_invert,
        backend="numpy",
        mode="in-place",
    ),
    Implementation(
        task="blur",
        slug="numba-blur",
        description="Numba JIT loops, separable",
        fn=numba_blur,
        backend="numpy",
    ),
    Implementation(
        task="sharpen",
        slug="numba-sharpen",
        description="Numba JIT loops",
        fn=numba_sharpen,
        backend="numpy",
    ),
    Implementation(
        task="resize",
        slug="numba-resize",
        description="Numba JIT loops",
        fn=numba_resize,
        backend="numpy",
    ),
]
