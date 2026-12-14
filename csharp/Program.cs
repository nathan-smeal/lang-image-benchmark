// C# image benchmark runner.
//
// Usage: csharp_bench <image> <iterations> <output_dir> [tasks]
//
// Follows the shared runner contract (see ../README.md): the image is loaded
// as 8-bit RGB, each variant gets Warmup untimed runs, every timed run starts
// from a fresh copy made outside the timer, and one JSON line per variant is
// written to stdout with the raw per-iteration times in nanoseconds. [tasks]
// is an optional comma-separated subset of: invert,blur,sharpen,resize.
using System.Diagnostics;
using System.Drawing;
using Emgu.CV.CvEnum;
using Emgu.CV;
using Emgu.CV.Structure;

const int Warmup = 3;

if (args.Length < 3)
{
    Console.Error.WriteLine("usage: csharp_bench <image> <iterations> <output_dir> [tasks]");
    return 2;
}

string imagePath = args[0];
if (!int.TryParse(args[1], out int iterations) || iterations < 1)
{
    Console.Error.WriteLine("iterations must be an integer >= 1");
    return 2;
}
string outputDir = args[2];
string[]? tasks = args.Length > 3 ? args[3].Split(',') : null;

if (!File.Exists(imagePath))
{
    Console.Error.WriteLine($"Image not found: {imagePath}");
    return 1;
}

using Image<Rgb, byte> original = new(imagePath);
if (original.Width < 2 || original.Height < 2)
{
    Console.Error.WriteLine("Image must be at least 2x2");
    return 1;
}
Directory.CreateDirectory(outputDir);

// 3x3 sharpen: 5*centre minus the four direct neighbours.
using var sharpenKernel = new Matrix<float>(new float[,] { { 0, -1, 0 }, { -1, 5, -1 }, { 0, -1, 0 } });
var halfSize = new Size(original.Width / 2, original.Height / 2);
var evenRect = new Rectangle(0, 0, halfSize.Width * 2, halfSize.Height * 2);

var variants = new (string Task, string Slug, string Library, string Mode, Func<Image<Rgb, byte>, Image<Rgb, byte>> Fn)[]
{
    ("invert", "emgucv-invert", "EmguCV Image.Not()", "allocating", img => img.Not()),
    ("invert", "emgucv-inplace", "EmguCV CvInvoke.BitwiseNot(img, img)", "in-place", img =>
    {
        CvInvoke.BitwiseNot(img, img);
        return img;
    }),
    ("invert", "csharp-span", "manual Span<byte> loop", "in-place", img =>
    {
        InvertSpan(img);
        return img;
    }),
    // With a 5x5 kernel and sigma 0, OpenCV uses the binomial [1,4,6,4,1]/16.
    ("blur", "emgucv-blur", "EmguCV CvInvoke.GaussianBlur 5x5", "allocating", img =>
    {
        var dst = new Image<Rgb, byte>(img.Size);
        CvInvoke.GaussianBlur(img, dst, new Size(5, 5), 0, 0, BorderType.Replicate);
        return dst;
    }),
    ("sharpen", "emgucv-sharpen", "EmguCV CvInvoke.Filter2D 3x3", "allocating", img =>
    {
        var dst = new Image<Rgb, byte>(img.Size);
        CvInvoke.Filter2D(img, dst, sharpenKernel, new Point(-1, -1), 0, BorderType.Replicate);
        return dst;
    }),
    ("resize", "emgucv-resize", "EmguCV CvInvoke.Resize Inter.Area", "allocating", img =>
    {
        var dst = new Image<Rgb, byte>(halfSize);
        using var even = img.GetSubRect(evenRect);
        CvInvoke.Resize(even, dst, halfSize, 0, 0, Inter.Area);
        return dst;
    }),
};

foreach (var v in variants)
{
    if (tasks != null && !tasks.Contains(v.Task)) continue;

    for (int i = 0; i < Warmup; i++)
    {
        using var img = original.Copy();
        var warm = v.Fn(img);
        if (!ReferenceEquals(warm, img)) warm.Dispose();
    }

    var timesNs = new long[iterations];
    Image<Rgb, byte>? result = null;
    for (int i = 0; i < iterations; i++)
    {
        var img = original.Copy();
        long start = Stopwatch.GetTimestamp();
        var output = v.Fn(img);
        long end = Stopwatch.GetTimestamp();
        timesNs[i] = (long)((end - start) * (1e9 / Stopwatch.Frequency));

        if (!ReferenceEquals(output, img)) img.Dispose();
        result?.Dispose();
        result = output;
    }

    result!.Save(Path.Combine(outputDir, $"{v.Slug}.png"));
    result.Dispose();

    Console.WriteLine(
        $"{{\"language\":\"csharp\",\"task\":\"{v.Task}\",\"slug\":\"{v.Slug}\"," +
        $"\"library\":\"{v.Library}\",\"mode\":\"{v.Mode}\"," +
        $"\"width\":{original.Width},\"height\":{original.Height},\"channels\":3," +
        $"\"iterations\":{iterations},\"warmup\":{Warmup}," +
        $"\"times_ns\":[{string.Join(",", timesNs)}]}}");
}

return 0;

// Walks the image row by row so any row padding in the native buffer is skipped.
static unsafe void InvertSpan(Image<Rgb, byte> img)
{
    var mat = img.Mat;
    int rowBytes = img.Width * 3;
    int step = mat.Step;
    byte* data = (byte*)mat.DataPointer;
    for (int y = 0; y < img.Height; y++)
    {
        var row = new Span<byte>(data + (long)y * step, rowBytes);
        for (int x = 0; x < row.Length; x++)
        {
            row[x] = (byte)(255 - row[x]);
        }
    }
}
