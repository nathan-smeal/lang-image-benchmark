#!/usr/bin/env python3
"""Aggregate runner output into one verified cross-language report.

Reads the JSON lines each language runner wrote under ``results/raw/<image>/``,
computes the same statistics for every variant, checks every output image
against a reference computed here, and writes:

  results/report.md      human-readable report
  results/results.json   machine-readable summary

Exits non-zero if any variant produced a wrong or missing output image, so it
can gate CI.

Task definitions live in the ref_* functions below.

Usage: python tools/report.py [--results DIR] [--output DIR]
"""
import argparse
import datetime
import json
import math
import os
import platform
import statistics
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_FIELDS = ("language", "task", "slug", "library", "mode", "width",
                   "height", "channels", "iterations", "warmup", "times_ns")

def _pad_edge(src, n):
    return np.pad(src.astype(np.int32), ((n, n), (n, n), (0, 0)), mode="edge")


def ref_invert(src):
    return 255 - src


def ref_blur(src):
    """5x5 binomial (Gaussian-like) blur, weights [1,4,6,4,1]/16 per axis,
    edges replicated, rounded to nearest."""
    h, w = src.shape[:2]
    k = (1, 4, 6, 4, 1)
    p = _pad_edge(src, 2)
    rows = sum(k[i] * p[:, i:i + w] for i in range(5))
    total = sum(k[i] * rows[i:i + h] for i in range(5))
    return ((total + 128) >> 8).astype(np.uint8)


def ref_sharpen(src):
    """3x3 sharpen: 5*centre minus the four direct neighbours, edges
    replicated, clamped to 0..255."""
    h, w = src.shape[:2]
    p = _pad_edge(src, 1)
    out = (5 * p[1:h + 1, 1:w + 1] - p[0:h, 1:w + 1] - p[2:h + 2, 1:w + 1]
           - p[1:h + 1, 0:w] - p[1:h + 1, 2:w + 2])
    return np.clip(out, 0, 255).astype(np.uint8)


def ref_resize(src):
    """Halve width and height: each output pixel is the rounded mean of a 2x2
    block. An odd trailing row or column is dropped."""
    h, w = src.shape[0] // 2 * 2, src.shape[1] // 2 * 2
    s = src[:h, :w].astype(np.int32)
    return ((s[0::2, 0::2] + s[0::2, 1::2] + s[1::2, 0::2] + s[1::2, 1::2] + 2) >> 2).astype(np.uint8)


# Per task: (reference, largest per-channel difference that still counts as
# an exact match). Blur and resize allow 1 for implementations that round at
# an intermediate step.
REFERENCES = {
    "invert": (ref_invert, 0),
    "blur": (ref_blur, 1),
    "sharpen": (ref_sharpen, 0),
    "resize": (ref_resize, 1),
}

# A variant that misses the exact tolerance is reported as APPROX rather than
# FAIL when it is a library computing its own flavour of the operation:
# either it only disagrees near the border (different edge handling), or it
# stays this close on average (for example a true Gaussian instead of the
# binomial kernel). Anything further off is a FAIL.
EDGE_MARGIN = 2
APPROX_MEAN_ABS_DIFF = 1.0

OK_STATUSES = ("PASS", "APPROX")

TOOLCHAINS = [
    ("python", [sys.executable, "--version"]),
    ("gcc", ["gcc", "--version"]),
    ("g++", ["g++", "--version"]),
    ("rustc", ["rustc", "--version"]),
    ("dotnet", ["dotnet", "--version"]),
    ("ghc", ["ghc", "--numeric-version"]),
    ("elixir", ["elixir", "--short-version"]),
]


def percentile(sorted_values, fraction):
    """Linear-interpolated percentile of an already sorted list."""
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    pos = fraction * (len(sorted_values) - 1)
    lo = math.floor(pos)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def fmt_time(ns):
    if ns < 1e3:
        return f"{ns:.0f} ns"
    if ns < 1e6:
        return f"{ns / 1e3:.2f} µs"
    if ns < 1e9:
        return f"{ns / 1e6:.2f} ms"
    return f"{ns / 1e9:.2f} s"


def verify(record, source_rgb, output_dir):
    """Return (status, detail) for a variant's output image."""
    if record["task"] not in REFERENCES:
        return "NO-REFERENCE", f"no reference for task {record['task']!r}"
    reference_fn, tolerance = REFERENCES[record["task"]]
    path = output_dir / f"{record['slug']}.png"
    if not path.exists():
        return "MISSING", f"{path} not written"
    try:
        actual = np.asarray(Image.open(path).convert("RGB"))
    except Exception as exc:  # unreadable or corrupt image
        return "FAIL", f"cannot read {path}: {exc}"
    expected = reference_fn(source_rgb)
    if actual.shape != expected.shape:
        return "FAIL", (f"size {actual.shape[1]}x{actual.shape[0]} != expected "
                        f"{expected.shape[1]}x{expected.shape[0]}")
    diff = np.abs(actual.astype(np.int16) - expected.astype(np.int16))
    max_diff, mean_diff = int(diff.max()), float(diff.mean())
    if max_diff <= tolerance:
        return "PASS", ""
    m = EDGE_MARGIN
    interior = diff[m:-m, m:-m] if min(diff.shape[:2]) > 2 * m else diff
    if interior.size and int(interior.max()) <= tolerance:
        return "APPROX", (f"matches the reference except within {m} pixels of the "
                          f"border, where it handles edges differently (max difference {max_diff})")
    detail = (f"differs from the reference: max {max_diff}, mean {mean_diff:.2f} "
              f"per channel (exact match allows {tolerance})")
    if mean_diff <= APPROX_MEAN_ABS_DIFF:
        return "APPROX", detail
    return "FAIL", detail


def load_records(image_dir):
    """Parse every *.jsonl file in a raw-results directory."""
    records, problems = [], []
    for path in sorted(image_dir.glob("*.jsonl")):
        for line_no, line in enumerate(path.read_text().splitlines(), 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                problems.append(f"{path}:{line_no}: invalid JSON ({exc})")
                continue
            missing = [f for f in REQUIRED_FIELDS if f not in record]
            if missing:
                problems.append(f"{path}:{line_no}: missing fields {missing}")
                continue
            if not record["times_ns"]:
                problems.append(f"{path}:{line_no}: no timings")
                continue
            records.append(record)
    return records, problems


def summarise(record, status, detail):
    times = sorted(record["times_ns"])
    median = statistics.median(times)
    pixels = record["width"] * record["height"]
    return {
        "language": record["language"],
        "task": record["task"],
        "slug": record["slug"],
        "library": record["library"],
        "mode": record["mode"],
        "width": record["width"],
        "height": record["height"],
        "iterations": len(times),
        "warmup": record["warmup"],
        "median_ns": median,
        "mean_ns": statistics.fmean(times),
        "std_dev_ns": statistics.stdev(times) if len(times) > 1 else 0.0,
        "min_ns": times[0],
        "p95_ns": percentile(times, 0.95),
        "max_ns": times[-1],
        # A zero median means the clock could not resolve the run.
        "megapixels_per_s": (pixels / 1e6) / (median / 1e9) if median > 0 else None,
        "ns_per_pixel": median / pixels,
        "output": status,
        "output_detail": detail,
    }


def environment():
    cpu = platform.processor() or platform.machine()
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    toolchains = {}
    for name, cmd in TOOLCHAINS:
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            text = (out.stdout or out.stderr).strip()
            if out.returncode == 0 and text:
                toolchains[name] = text.splitlines()[0]
        except (OSError, subprocess.TimeoutExpired):
            pass
    return {
        "date_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "os": platform.platform(),
        "cpu": cpu,
        "logical_cores": os.cpu_count(),
        "native_cpu_flags": os.environ.get("NATIVE", "0") == "1",
        "toolchains": toolchains,
    }


def render_markdown(env, images, problems):
    out = ["# Image benchmark report", ""]
    out += [
        f"- Date (UTC): {env['date_utc']}",
        f"- CPU: {env['cpu']} ({env['logical_cores']} logical cores)",
        f"- OS: {env['os']}",
        f"- Native CPU tuning (`NATIVE=1`): {'on' if env['native_cpu_flags'] else 'off'}",
        "- Toolchains: " + ", ".join(f"{k} `{v}`" for k, v in env["toolchains"].items()),
        "",
        "Times are per call on one image, measured after warmup, with the input "
        "copy made outside the timer. `mode` says whether a variant overwrites "
        "its input (`in-place`) or returns a new image (`allocating`); allocating "
        "variants pay for the allocation inside the timer; `preallocated` variants "
        "write into a buffer allocated beforehand. `output` compares the saved "
        "image with a reference: `PASS` matches the task's exact definition, "
        "`APPROX` is a library's own close flavour of the operation (details "
        "below each table), `FAIL` is wrong. MP/s counts input pixels.",
        "",
    ]
    for image in images:
        rows = image["results"]
        out.append(f"## {image['name']} ({image['width']}x{image['height']})")
        out.append("")
        if not rows:
            out += ["No results.", ""]
            continue
        for task in sorted({r["task"] for r in rows}):
            task_rows = sorted((r for r in rows if r["task"] == task),
                               key=lambda r: r["median_ns"])
            passing = [r["median_ns"] for r in task_rows if r["output"] in OK_STATUSES]
            fastest = min(passing) if passing else task_rows[0]["median_ns"]
            out.append(f"### Task: {task}")
            out.append("")
            out.append("| # | language | variant | how | mode | median | min | p95 | MP/s | vs fastest | output |")
            out.append("|--:|---|---|---|---|--:|--:|--:|--:|--:|---|")
            for rank, r in enumerate(task_rows, 1):
                mps = r["megapixels_per_s"]
                ratio = f"{r['median_ns'] / fastest:.1f}x" if fastest > 0 else "n/a"
                out.append(
                    f"| {rank} | {r['language']} | `{r['slug']}` | {r['library']} | {r['mode']} "
                    f"| {fmt_time(r['median_ns'])} | {fmt_time(r['min_ns'])} "
                    f"| {fmt_time(r['p95_ns'])} "
                    f"| {f'{mps:,.0f}' if mps is not None else 'n/a'} | {ratio} "
                    f"| {r['output']} |")
            out.append("")
            notes = [r for r in task_rows if r["output"] != "PASS"]
            for r in notes:
                out.append(f"- `{r['slug']}`: **{r['output']}**: {r['output_detail']}")
            if notes:
                out.append("")
    if problems:
        out += ["## Problems", ""] + [f"- {p}" for p in problems] + [""]
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--results", default=str(ROOT / "results"),
                        help="Results directory (contains raw/<image>/*.jsonl)")
    parser.add_argument("--output", default=str(ROOT / "output"),
                        help="Directory holding <image>/<slug>.png output images")
    args = parser.parse_args()

    results_dir, output_root = Path(args.results), Path(args.output)
    raw_dir = results_dir / "raw"
    image_dirs = sorted(p for p in raw_dir.glob("*") if p.is_dir()) if raw_dir.is_dir() else []
    if not image_dirs:
        print(f"No raw results under {raw_dir}. Run ./run_all.sh first.", file=sys.stderr)
        return 2

    images, problems = [], []
    for image_dir in image_dirs:
        meta_path = image_dir / "meta.json"
        try:
            source_path = Path(json.loads(meta_path.read_text())["image"])
            source_rgb = np.asarray(Image.open(source_path).convert("RGB"))
        except Exception as exc:
            problems.append(f"{image_dir.name}: cannot load source image ({exc})")
            continue
        records, record_problems = load_records(image_dir)
        problems += record_problems
        results = []
        for record in records:
            if (record["height"], record["width"]) != source_rgb.shape[:2]:
                status, detail = "FAIL", (
                    f"runner saw {record['width']}x{record['height']}, source is "
                    f"{source_rgb.shape[1]}x{source_rgb.shape[0]}")
            else:
                status, detail = verify(record, source_rgb, output_root / image_dir.name)
            results.append(summarise(record, status, detail))
        images.append({
            "name": image_dir.name,
            "source": str(source_path),
            "width": int(source_rgb.shape[1]),
            "height": int(source_rgb.shape[0]),
            "results": results,
        })

    env = environment()
    markdown = render_markdown(env, images, problems)
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "report.md").write_text(markdown + "\n")
    (results_dir / "results.json").write_text(
        json.dumps({"environment": env, "images": images, "problems": problems}, indent=2) + "\n")

    print(markdown)
    print(f"Wrote {results_dir / 'report.md'} and {results_dir / 'results.json'}", file=sys.stderr)

    bad = [r for image in images for r in image["results"] if r["output"] not in OK_STATUSES]
    if bad or problems:
        print(f"FAILED: {len(bad)} variant(s) with bad output, {len(problems)} problem(s)",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
