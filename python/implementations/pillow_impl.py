from PIL import Image, ImageChops, ImageFilter

from .base import Implementation

_BLUR_WEIGHTS = (1, 4, 6, 4, 1)
_BLUR_KERNEL = ImageFilter.Kernel(
    (5, 5), [a * b for a in _BLUR_WEIGHTS for b in _BLUR_WEIGHTS], scale=256)
_SHARPEN_KERNEL = ImageFilter.Kernel((3, 3), [0, -1, 0, -1, 5, -1, 0, -1, 0], scale=1)
_GAUSSIAN = ImageFilter.GaussianBlur(radius=1)


def pillow_blur_kernel(img: Image.Image) -> Image.Image:
    return img.filter(_BLUR_KERNEL)


def pillow_blur_gaussian(img: Image.Image) -> Image.Image:
    return img.filter(_GAUSSIAN)


def pillow_sharpen(img: Image.Image) -> Image.Image:
    return img.filter(_SHARPEN_KERNEL)


def pillow_reduce(img: Image.Image) -> Image.Image:
    w, h = img.size
    return img.reduce(2, box=(0, 0, w // 2 * 2, h // 2 * 2))


IMPLEMENTATIONS = [
    Implementation(
        task="invert",
        slug="pillow-invert",
        description="PIL ImageChops.invert",
        fn=ImageChops.invert,
        backend="pillow",
    ),
    Implementation(
        task="blur",
        slug="pillow-blur",
        description="PIL ImageFilter.GaussianBlur(1)",
        fn=pillow_blur_gaussian,
        backend="pillow",
    ),
    Implementation(
        task="blur",
        slug="pillow-kernel-blur",
        description="PIL ImageFilter.Kernel 5x5",
        fn=pillow_blur_kernel,
        backend="pillow",
    ),
    Implementation(
        task="sharpen",
        slug="pillow-sharpen",
        description="PIL ImageFilter.Kernel 3x3",
        fn=pillow_sharpen,
        backend="pillow",
    ),
    Implementation(
        task="resize",
        slug="pillow-reduce",
        description="PIL Image.reduce(2)",
        fn=pillow_reduce,
        backend="pillow",
    ),
]
