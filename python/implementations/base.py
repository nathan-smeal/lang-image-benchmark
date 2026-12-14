from dataclasses import dataclass
from typing import Callable, Literal


@dataclass(frozen=True)
class Implementation:
    """One benchmark variant.

    ``fn`` receives a fresh copy of the image (a NumPy array or a Pillow
    image, depending on ``backend``) and returns the processed image.
    ``mode`` records whether it modifies that copy ("in-place") or returns a
    newly allocated image ("allocating"), so reports can show the difference.

    Task definitions (kernels, edge handling, rounding) are documented in the
    top-level README and implemented as references in tools/report.py.
    """

    task: str
    slug: str
    description: str
    fn: Callable
    backend: Literal["numpy", "pillow"]
    mode: Literal["in-place", "allocating"] = "allocating"
    slow: bool = False
