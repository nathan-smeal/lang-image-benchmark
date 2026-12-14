//! Rust image benchmark runner.
//!
//! Usage: rust_bench <image> <iterations> <output_dir> [tasks]
//!
//! Follows the shared runner contract (see ../README.md): the image is loaded
//! as 8-bit RGB, each variant gets WARMUP untimed runs, only the operation is
//! timed, and one JSON line per variant is written to stdout with the raw
//! per-iteration times in nanoseconds. [tasks] is an optional comma-separated
//! subset of: invert,blur,sharpen,resize.

use image::imageops;
use image::ImageReader;
use image::RgbImage;
use std::env;
use std::fs;
use std::hint::black_box;
use std::path::Path;
use std::process::ExitCode;
use std::time::Instant;

const WARMUP: usize = 3;
const CH: usize = 3;

// ---- invert ----------------------------------------------------------------

/// `image` crate built-in.
fn invert_builtin(img: &mut RgbImage) {
    imageops::colorops::invert(img);
}

/// Per-pixel loop through the `image` crate's pixel iterator.
fn invert_pixels(img: &mut RgbImage) {
    for pixel in img.pixels_mut() {
        pixel.0[0] = 255 - pixel.0[0];
        pixel.0[1] = 255 - pixel.0[1];
        pixel.0[2] = 255 - pixel.0[2];
    }
}

/// Flat byte loop over the raw buffer (same shape as the C variant).
fn invert_bytes(img: &mut RgbImage) {
    for b in img.iter_mut() {
        *b = 255 - *b;
    }
}

// ---- blur ------------------------------------------------------------------

/// 5x5 binomial blur, weights [1,4,6,4,1]/16 per axis, edges replicated.
/// Separable: a horizontal pass into 16-bit sums, then a vertical pass.
fn blur_manual(src: &[u8], dst: &mut [u8], tmp: &mut [u16], w: usize, h: usize) {
    let row = w * CH;
    for (s, t) in src.chunks_exact(row).zip(tmp.chunks_exact_mut(row)) {
        for x in 0..w {
            if x >= 2 && x + 2 < w {
                continue; // interior handled below
            }
            let x0 = x.saturating_sub(2) * CH;
            let x1 = x.saturating_sub(1) * CH;
            let x3 = (x + 1).min(w - 1) * CH;
            let x4 = (x + 2).min(w - 1) * CH;
            for c in 0..CH {
                t[x * CH + c] = s[x0 + c] as u16
                    + 4 * s[x1 + c] as u16
                    + 6 * s[x * CH + c] as u16
                    + 4 * s[x3 + c] as u16
                    + s[x4 + c] as u16;
            }
        }
        if row > 4 * CH {
            let n = row - 4 * CH;
            let (a, b, c, d, e) = (
                &s[..n],
                &s[CH..CH + n],
                &s[2 * CH..2 * CH + n],
                &s[3 * CH..3 * CH + n],
                &s[4 * CH..4 * CH + n],
            );
            let out = &mut t[2 * CH..2 * CH + n];
            for i in 0..n {
                out[i] = a[i] as u16 + 4 * b[i] as u16 + 6 * c[i] as u16 + 4 * d[i] as u16 + e[i] as u16;
            }
        }
    }
    let tmp = &*tmp;
    let line = |y: usize| &tmp[y * row..(y + 1) * row];
    for (y, d) in dst.chunks_exact_mut(row).enumerate() {
        let r0 = line(y.saturating_sub(2));
        let r1 = line(y.saturating_sub(1));
        let r2 = line(y);
        let r3 = line((y + 1).min(h - 1));
        let r4 = line((y + 2).min(h - 1));
        for i in 0..row {
            // Fits in 16 bits: the weights sum to 256 and inputs are <= 255.
            let sum = r0[i] + 4 * r1[i] + 6 * r2[i] + 4 * r3[i] + r4[i];
            d[i] = ((sum + 128) >> 8) as u8;
        }
    }
}

/// `image` crate Gaussian blur. A true Gaussian with sigma 1, so it is close
/// to, but not the same as, the binomial kernel the task defines.
fn blur_builtin(img: &RgbImage) -> RgbImage {
    imageops::blur(img, 1.0)
}

// ---- sharpen ---------------------------------------------------------------

/// 3x3 sharpen: 5*centre minus the four direct neighbours, edges replicated,
/// clamped to 0..255.
fn sharpen_manual(src: &[u8], dst: &mut [u8], _tmp: &mut [u16], w: usize, h: usize) {
    let row = w * CH;
    let line = |y: usize| &src[y * row..(y + 1) * row];
    let px = |v: i16| v.clamp(0, 255) as u8;
    for (y, d) in dst.chunks_exact_mut(row).enumerate() {
        let up = line(y.saturating_sub(1));
        let mid = line(y);
        let down = line((y + 1).min(h - 1));
        // First and last pixel of the row have a replicated neighbour.
        for c in 0..CH {
            let (l, r) = (c, row - CH + c);
            d[l] = px(5 * mid[l] as i16 - up[l] as i16 - down[l] as i16 - mid[l] as i16 - mid[l + CH] as i16);
            d[r] = px(5 * mid[r] as i16 - up[r] as i16 - down[r] as i16 - mid[r - CH] as i16 - mid[r] as i16);
        }
        let n = row - 2 * CH;
        let (left, centre, right) = (&mid[..n], &mid[CH..CH + n], &mid[2 * CH..2 * CH + n]);
        let (up, down) = (&up[CH..CH + n], &down[CH..CH + n]);
        let out = &mut d[CH..CH + n];
        for i in 0..n {
            out[i] = px(5 * centre[i] as i16 - up[i] as i16 - down[i] as i16 - left[i] as i16 - right[i] as i16);
        }
    }
}

/// `image` crate 3x3 convolution.
fn sharpen_builtin(img: &RgbImage) -> RgbImage {
    imageops::filter3x3(img, &[0.0, -1.0, 0.0, -1.0, 5.0, -1.0, 0.0, -1.0, 0.0])
}

// ---- resize ----------------------------------------------------------------

/// Halve width and height: rounded mean of each 2x2 block.
fn resize_manual(src: &[u8], dst: &mut [u8], _tmp: &mut [u16], w: usize, h: usize) {
    let (ow, oh, row) = (w / 2, h / 2, w * CH);
    for (y, d) in dst.chunks_exact_mut(ow * CH).take(oh).enumerate() {
        let a = &src[2 * y * row..(2 * y + 1) * row];
        let b = &src[(2 * y + 1) * row..(2 * y + 2) * row];
        for (x, out) in d.chunks_exact_mut(CH).enumerate() {
            for c in 0..CH {
                let i = 2 * x * CH + c;
                out[c] = ((a[i] as u16 + a[i + CH] as u16 + b[i] as u16 + b[i + CH] as u16 + 2) >> 2) as u8;
            }
        }
    }
}

/// `image` crate box-sampling downscale.
fn resize_builtin(img: &RgbImage) -> RgbImage {
    let (w, h) = img.dimensions();
    let even = imageops::crop_imm(img, 0, 0, w / 2 * 2, h / 2 * 2);
    imageops::thumbnail(&*even, w / 2, h / 2)
}

// ---- Harness ---------------------------------------------------------------

enum Op {
    /// Overwrites a fresh copy of the image (copy made outside the timer).
    InPlace(fn(&mut RgbImage)),
    /// Returns a newly allocated image.
    Alloc(fn(&RgbImage) -> RgbImage),
    /// Writes into a buffer allocated beforehand: (src, dst, scratch, w, h).
    Prealloc(fn(&[u8], &mut [u8], &mut [u16], usize, usize), fn(u32, u32) -> (u32, u32)),
}

struct Variant {
    task: &'static str,
    slug: &'static str,
    library: &'static str,
    op: Op,
}

fn same_size(w: u32, h: u32) -> (u32, u32) {
    (w, h)
}

fn half_size(w: u32, h: u32) -> (u32, u32) {
    (w / 2, h / 2)
}

fn run(variant: &Variant, original: &RgbImage, iterations: usize, output_dir: &Path) {
    let (w, h) = original.dimensions();
    let mut times: Vec<u128> = Vec::with_capacity(iterations);
    let total = WARMUP + iterations;

    let (result, mode) = match variant.op {
        Op::InPlace(func) => {
            let mut result = original.clone();
            for i in 0..total {
                let mut img = original.clone();
                let start = Instant::now();
                func(black_box(&mut img));
                let elapsed = start.elapsed().as_nanos();
                if i >= WARMUP {
                    times.push(elapsed);
                }
                result = img;
            }
            (result, "in-place")
        }
        Op::Alloc(func) => {
            let mut result = None;
            for i in 0..total {
                let start = Instant::now();
                let out = func(black_box(original));
                let elapsed = start.elapsed().as_nanos();
                if i >= WARMUP {
                    times.push(elapsed);
                }
                result = Some(out);
            }
            (result.expect("at least one iteration"), "allocating")
        }
        Op::Prealloc(func, out_size) => {
            let (ow, oh) = out_size(w, h);
            let mut dst = vec![0u8; ow as usize * oh as usize * CH];
            let mut tmp = vec![0u16; w as usize * h as usize * CH];
            for i in 0..total {
                let start = Instant::now();
                func(black_box(original.as_raw()), &mut dst, &mut tmp, w as usize, h as usize);
                let elapsed = start.elapsed().as_nanos();
                if i >= WARMUP {
                    times.push(elapsed);
                }
            }
            (RgbImage::from_raw(ow, oh, dst).expect("buffer matches size"), "preallocated")
        }
    };

    result
        .save(output_dir.join(format!("{}.png", variant.slug)))
        .expect("failed to save output image");

    let times_json: Vec<String> = times.iter().map(|t| t.to_string()).collect();
    println!(
        "{{\"language\":\"rust\",\"task\":\"{}\",\"slug\":\"{}\",\"library\":\"{}\",\
         \"mode\":\"{}\",\"width\":{},\"height\":{},\"channels\":3,\
         \"iterations\":{},\"warmup\":{},\"times_ns\":[{}]}}",
        variant.task,
        variant.slug,
        variant.library,
        mode,
        w,
        h,
        iterations,
        WARMUP,
        times_json.join(",")
    );
}

fn main() -> ExitCode {
    let args: Vec<String> = env::args().collect();
    if args.len() < 4 {
        eprintln!("usage: {} <image> <iterations> <output_dir> [tasks]", args[0]);
        return ExitCode::from(2);
    }
    let image_path = &args[1];
    let iterations: usize = match args[2].parse() {
        Ok(n) if n >= 1 => n,
        _ => {
            eprintln!("iterations must be an integer >= 1");
            return ExitCode::from(2);
        }
    };
    let output_dir = Path::new(&args[3]);
    let tasks: Option<Vec<&str>> = args.get(4).map(|t| t.split(',').collect());

    let img = match ImageReader::open(image_path).map(|r| r.decode()) {
        Ok(Ok(img)) => img.into_rgb8(),
        _ => {
            eprintln!("Failed to load image: {}", image_path);
            return ExitCode::from(1);
        }
    };
    if img.width() < 2 || img.height() < 2 {
        eprintln!("Image must be at least 2x2");
        return ExitCode::from(1);
    }
    fs::create_dir_all(output_dir).expect("failed to create output directory");

    let variants = [
        Variant { task: "invert", slug: "image-invert", library: "image crate imageops::invert", op: Op::InPlace(invert_builtin) },
        Variant { task: "invert", slug: "image-manual", library: "image crate pixels_mut loop", op: Op::InPlace(invert_pixels) },
        Variant { task: "invert", slug: "rust-bytes", library: "manual byte loop", op: Op::InPlace(invert_bytes) },
        Variant { task: "blur", slug: "rust-blur", library: "manual separable loops", op: Op::Prealloc(blur_manual, same_size) },
        Variant { task: "blur", slug: "image-blur", library: "image crate imageops::blur(1.0)", op: Op::Alloc(blur_builtin) },
        Variant { task: "sharpen", slug: "rust-sharpen", library: "manual loops", op: Op::Prealloc(sharpen_manual, same_size) },
        Variant { task: "sharpen", slug: "image-sharpen", library: "image crate imageops::filter3x3", op: Op::Alloc(sharpen_builtin) },
        Variant { task: "resize", slug: "rust-resize", library: "manual loops", op: Op::Prealloc(resize_manual, half_size) },
        Variant { task: "resize", slug: "image-resize", library: "image crate imageops::thumbnail", op: Op::Alloc(resize_builtin) },
    ];
    for variant in &variants {
        if tasks.as_ref().map_or(true, |t| t.contains(&variant.task)) {
            run(variant, &img, iterations, output_dir);
        }
    }
    ExitCode::SUCCESS
}
