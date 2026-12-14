import cv2
import numpy as np

from .base import Implementation

_SHARPEN_KERNEL = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]], dtype=np.float32)


def invert_cv2_absdiff(img: np.ndarray) -> np.ndarray:
    return cv2.absdiff(img, 255)


def cv2_blur(img: np.ndarray) -> np.ndarray:
    # With a 5x5 kernel and sigma 0, OpenCV uses the binomial [1,4,6,4,1]/16.
    return cv2.GaussianBlur(img, (5, 5), 0, borderType=cv2.BORDER_REPLICATE)


def cv2_sharpen(img: np.ndarray) -> np.ndarray:
    return cv2.filter2D(img, -1, _SHARPEN_KERNEL, borderType=cv2.BORDER_REPLICATE)


def cv2_resize(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    return cv2.resize(img[:h // 2 * 2, :w // 2 * 2], (w // 2, h // 2),
                      interpolation=cv2.INTER_AREA)


IMPLEMENTATIONS = [
    Implementation(
        task="invert",
        slug="cv2-bitwise",
        description="cv2.bitwise_not",
        fn=cv2.bitwise_not,
        backend="numpy",
    ),
    Implementation(
        task="invert",
        slug="cv2-absdiff",
        description="cv2.absdiff(img, 255)",
        fn=invert_cv2_absdiff,
        backend="numpy",
    ),
    Implementation(
        task="blur",
        slug="cv2-blur",
        description="cv2.GaussianBlur 5x5",
        fn=cv2_blur,
        backend="numpy",
    ),
    Implementation(
        task="sharpen",
        slug="cv2-sharpen",
        description="cv2.filter2D 3x3",
        fn=cv2_sharpen,
        backend="numpy",
    ),
    Implementation(
        task="resize",
        slug="cv2-resize",
        description="cv2.resize INTER_AREA",
        fn=cv2_resize,
        backend="numpy",
    ),
]
