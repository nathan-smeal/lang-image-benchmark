import numpy as np

from .base import Implementation

_BLUR_WEIGHTS = (1, 4, 6, 4, 1)


def numpy_blur(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    p = np.pad(img.astype(np.uint16), ((2, 2), (2, 2), (0, 0)), mode="edge")
    rows = sum(k * p[:, i:i + w] for i, k in enumerate(_BLUR_WEIGHTS))
    total = sum(k * rows[i:i + h] for i, k in enumerate(_BLUR_WEIGHTS))
    return ((total + 128) >> 8).astype(np.uint8)


def numpy_sharpen(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    p = np.pad(img.astype(np.int16), ((1, 1), (1, 1), (0, 0)), mode="edge")
    out = (5 * p[1:h + 1, 1:w + 1] - p[0:h, 1:w + 1] - p[2:h + 2, 1:w + 1]
           - p[1:h + 1, 0:w] - p[1:h + 1, 2:w + 2])
    return np.clip(out, 0, 255).astype(np.uint8)


def numpy_resize(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[0] // 2 * 2, img.shape[1] // 2 * 2
    s = img[:h, :w].astype(np.uint16)
    return ((s[0::2, 0::2] + s[0::2, 1::2] + s[1::2, 0::2] + s[1::2, 1::2] + 2) >> 2).astype(np.uint8)


IMPLEMENTATIONS = [
    Implementation(
        task="invert",
        slug="numpy-invert",
        description="numpy.invert (bitwise NOT)",
        fn=np.invert,
        backend="numpy",
    ),
    Implementation(
        task="blur",
        slug="numpy-blur",
        description="NumPy slicing, separable",
        fn=numpy_blur,
        backend="numpy",
    ),
    Implementation(
        task="sharpen",
        slug="numpy-sharpen",
        description="NumPy slicing",
        fn=numpy_sharpen,
        backend="numpy",
    ),
    Implementation(
        task="resize",
        slug="numpy-resize",
        description="NumPy strided slices",
        fn=numpy_resize,
        backend="numpy",
    ),
]
