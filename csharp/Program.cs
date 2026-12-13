// C# image benchmark runner.
//
// Usage: csharp_bench <image> <iterations> <output_dir>
//
// Follows the shared runner contract (see ../README.md): the image is loaded
// as 8-bit RGB, each variant gets Warmup untimed runs, every timed run starts
// from a fresh copy made outside the timer, and one JSON line per variant is
// written to stdout with the raw per-iteration times in nanoseconds.
using System.Diagnostics;
using Emgu.CV;
using Emgu.CV.Structure;

const int Warmup = 3;

if (args.Length < 3)
{
    Console.Error.WriteLine("usage: csharp_bench <image> <iterations> <output_dir>");
    return 2;
}

string imagePath = args[0];
if (!int.TryParse(args[1], out int iterations) || iterations < 1)
{
    Console.Error.WriteLine("iterations must be an integer >= 1");
    return 2;
}
string outputDir = args[2];

if (!File.Exists(imagePath))
{
    Console.Error.WriteLine($"Image not found: {imagePath}");
    return 1;
}

using Image<Rgb, byte> original = new(imagePath);
Directory.CreateDirectory(outputDir);

var variants = new (string Slug, string Library, string Mode, Func<Image<Rgb, byte>, Image<Rgb, byte>> Fn)[]
{
    ("emgucv-invert", "EmguCV Image.Not()", "allocating", img => img.Not()),
    ("emgucv-inplace", "EmguCV CvInvoke.BitwiseNot(img, img)", "in-place", img =>
    {
        CvInvoke.BitwiseNot(img, img);
        return img;
    }),
    ("csharp-span", "manual Span<byte> loop", "in-place", img =>
    {
        InvertSpan(img);
        return img;
    }),
};

foreach (var v in variants)
{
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
        $"{{\"language\":\"csharp\",\"task\":\"invert\",\"slug\":\"{v.Slug}\"," +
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
