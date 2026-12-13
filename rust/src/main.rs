//! Rust image benchmark runner.
//!
//! Usage: rust_bench <image> <iterations> <output_dir>
//!
//! Follows the shared runner contract (see ../README.md): the image is loaded
//! as 8-bit RGB, each variant gets WARMUP untimed runs, every timed run starts
//! from a fresh copy made outside the timer, and one JSON line per variant is
//! written to stdout with the raw per-iteration times in nanoseconds.

use image::ImageReader;
use image::RgbImage;
use std::env;
use std::fs;
use std::hint::black_box;
use std::path::Path;
use std::process::ExitCode;
use std::time::Instant;

const WARMUP: usize = 3;

/// `image` crate built-in.
fn invert_builtin(img: &mut RgbImage) {
    image::imageops::colorops::invert(img);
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

struct Variant {
    slug: &'static str,
    library: &'static str,
    func: fn(&mut RgbImage),
}

fn run(variant: &Variant, original: &RgbImage, iterations: usize, output_dir: &Path) {
    for _ in 0..WARMUP {
        let mut img = original.clone();
        (variant.func)(black_box(&mut img));
    }

    let mut times: Vec<u128> = Vec::with_capacity(iterations);
    let mut result = original.clone();
    for _ in 0..iterations {
        let mut img = original.clone();
        let start = Instant::now();
        (variant.func)(black_box(&mut img));
        times.push(start.elapsed().as_nanos());
        result = img;
    }

    result
        .save(output_dir.join(format!("{}.png", variant.slug)))
        .expect("failed to save output image");

    let times_json: Vec<String> = times.iter().map(|t| t.to_string()).collect();
    println!(
        "{{\"language\":\"rust\",\"task\":\"invert\",\"slug\":\"{}\",\"library\":\"{}\",\
         \"mode\":\"in-place\",\"width\":{},\"height\":{},\"channels\":3,\
         \"iterations\":{},\"warmup\":{},\"times_ns\":[{}]}}",
        variant.slug,
        variant.library,
        original.width(),
        original.height(),
        iterations,
        WARMUP,
        times_json.join(",")
    );
}

fn main() -> ExitCode {
    let args: Vec<String> = env::args().collect();
    if args.len() < 4 {
        eprintln!("usage: {} <image> <iterations> <output_dir>", args[0]);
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

    let img = match ImageReader::open(image_path).map(|r| r.decode()) {
        Ok(Ok(img)) => img.into_rgb8(),
        _ => {
            eprintln!("Failed to load image: {}", image_path);
            return ExitCode::from(1);
        }
    };
    fs::create_dir_all(output_dir).expect("failed to create output directory");

    let variants = [
        Variant { slug: "image-invert", library: "image crate imageops::invert", func: invert_builtin },
        Variant { slug: "image-manual", library: "image crate pixels_mut loop", func: invert_pixels },
        Variant { slug: "rust-bytes", library: "manual byte loop", func: invert_bytes },
    ];
    for variant in &variants {
        run(variant, &img, iterations, output_dir);
    }
    ExitCode::SUCCESS
}
