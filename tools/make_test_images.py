#!/usr/bin/env python3
"""Generate deterministic synthetic test images at realistic sizes.

The tracked sample image is tiny (220x220), so whole runs fit in CPU cache and
finish in a few microseconds. These larger images exercise memory bandwidth as
well. They are reproducible from this script and therefore not committed.

Usage: python tools/make_test_images.py [WIDTHxHEIGHT ...]
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

DEFAULT_SIZES = ["1920x1080", "3840x2160"]
IMAGES_DIR = Path(__file__).resolve().parent.parent / "images"


def synthesize(width: int, height: int) -> np.ndarray:
    """Smooth gradients plus flat rectangles and a little seeded noise."""
    rng = np.random.default_rng(seed=width * 100003 + height)
    y, x = np.mgrid[0:height, 0:width].astype(np.float32)
    img = np.empty((height, width, 3), dtype=np.float32)
    img[..., 0] = 255 * x / max(width - 1, 1)
    img[..., 1] = 255 * y / max(height - 1, 1)
    img[..., 2] = 127.5 * (1 + np.sin(x / 37.0) * np.cos(y / 53.0))

    for _ in range(40):
        w, h = rng.integers(width // 20, width // 4), rng.integers(height // 20, height // 4)
        left, top = rng.integers(0, width - w), rng.integers(0, height - h)
        img[top:top + h, left:left + w] = rng.integers(0, 256, size=3)

    img += rng.normal(0, 2.0, size=img.shape)
    return np.clip(img, 0, 255).astype(np.uint8)


def main() -> int:
    sizes = sys.argv[1:] or DEFAULT_SIZES
    for size in sizes:
        try:
            width, height = (int(v) for v in size.lower().split("x"))
            if width < 40 or height < 40:
                raise ValueError
        except ValueError:
            print(f"Bad size {size!r}: expected WIDTHxHEIGHT, at least 40x40", file=sys.stderr)
            return 2
        path = IMAGES_DIR / f"synthetic_{width}x{height}.png"
        Image.fromarray(synthesize(width, height), "RGB").save(path, compress_level=1)
        print(f"wrote {path} ({path.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
