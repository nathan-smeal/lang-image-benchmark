import os
import statistics
import time

import cv2
from PIL import Image

from implementations.base import Implementation
from .types import BenchmarkConfig, BenchmarkResult


def run_single(impl: Implementation, config: BenchmarkConfig) -> BenchmarkResult:
    """Run one variant under the shared runner contract.

    The image is loaded as 8-bit, 3-channel colour; ``config.warmup`` untimed
    runs come first; every timed run starts from a fresh copy made outside the
    timer.
    """
    if impl.backend == "numpy":
        # OpenCV loads 3-channel BGR. Channel order does not matter for the
        # timing, and cv2.imwrite converts back when saving.
        original = cv2.imread(config.image_path, cv2.IMREAD_COLOR)
        if original is None:
            raise FileNotFoundError(f"Could not load image: {config.image_path}")
        height, width = original.shape[:2]
    else:
        original = Image.open(config.image_path).convert("RGB")
        width, height = original.size

    for _ in range(config.warmup):
        impl.fn(original.copy())

    times_ns = []
    result_img = None
    for _ in range(config.iterations):
        img_copy = original.copy()
        start = time.perf_counter_ns()
        result_img = impl.fn(img_copy)
        times_ns.append(time.perf_counter_ns() - start)

    os.makedirs(config.output_dir, exist_ok=True)
    out_path = os.path.join(config.output_dir, f"{impl.slug}.png")
    if impl.backend == "numpy":
        if not cv2.imwrite(out_path, result_img):
            raise OSError(f"Could not write image: {out_path}")
    else:
        result_img.save(out_path)

    seconds = [t / 1e9 for t in times_ns]
    return BenchmarkResult(
        task=impl.task,
        slug=impl.slug,
        description=impl.description,
        mode=impl.mode,
        width=width,
        height=height,
        channels=3,
        iterations=config.iterations,
        warmup=config.warmup,
        times_ns=times_ns,
        total=sum(seconds),
        mean=statistics.mean(seconds),
        median=statistics.median(seconds),
        std_dev=statistics.stdev(seconds) if len(seconds) > 1 else 0.0,
        min=min(seconds),
        max=max(seconds),
    )
