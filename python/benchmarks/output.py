import csv
import io
import json
from typing import List

from .types import BenchmarkResult


def to_jsonl(results: List[BenchmarkResult]) -> str:
    """One JSON object per line: the cross-language runner contract."""
    lines = []
    for r in results:
        lines.append(json.dumps({
            "language": "python",
            "task": r.task,
            "slug": r.slug,
            "library": r.description,
            "mode": r.mode,
            "width": r.width,
            "height": r.height,
            "channels": r.channels,
            "iterations": r.iterations,
            "warmup": r.warmup,
            "times_ns": r.times_ns,
        }, separators=(",", ":")))
    return "\n".join(lines)


def to_csv(results: List[BenchmarkResult]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["task", "slug", "description", "mode", "width", "height",
                     "iterations", "mean_s", "median_s", "std_dev_s", "min_s",
                     "max_s", "total_s"])
    for r in results:
        writer.writerow([r.task, r.slug, r.description, r.mode, r.width,
                         r.height, r.iterations, r.mean, r.median, r.std_dev,
                         r.min, r.max, r.total])
    return buf.getvalue()


def to_table(results: List[BenchmarkResult]) -> str:
    """Human-readable table, times in microseconds."""
    header = (f"{'slug':<16} {'mode':<10} {'median_us':>12} {'mean_us':>12} "
              f"{'std_dev_us':>12} {'min_us':>12} {'max_us':>12}")
    lines = [header, "-" * len(header)]
    for r in results:
        lines.append(
            f"{r.slug:<16} {r.mode:<10} {r.median * 1e6:>12.2f} {r.mean * 1e6:>12.2f} "
            f"{r.std_dev * 1e6:>12.2f} {r.min * 1e6:>12.2f} {r.max * 1e6:>12.2f}"
        )
    return "\n".join(lines)
