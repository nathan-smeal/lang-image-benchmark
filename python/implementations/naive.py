import numpy as np

from .base import Implementation


def invert_naive(img: np.ndarray) -> np.ndarray:
    for i in range(img.shape[0]):
        for j in range(img.shape[1]):
            for k in range(img.shape[2]):
                # int() avoids uint8 wrap-around in the subtraction.
                img[i, j, k] = 255 - int(img[i, j, k])
    return img


IMPLEMENTATIONS = [
    Implementation(
        task="invert",
        slug="naive-invert",
        description="Pure Python triple loop",
        fn=invert_naive,
        backend="numpy",
        mode="in-place",
        slow=True,
    ),
]
