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


IMPLEMENTATIONS = [
    Implementation(
        task="invert",
        slug="numba-invert",
        description="Numba JIT-compiled triple loop",
        fn=numba_invert,
        backend="numpy",
        mode="in-place",
    ),
]
