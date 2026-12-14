defmodule Bench do
  @moduledoc """
  Elixir image benchmark runner.

  Usage: mix run -e 'Bench.main(System.argv())' -- <image> <iterations> <output_dir> [tasks]

  Follows the shared runner contract (see ../README.md): the image is loaded
  as 8-bit RGB, each variant gets @warmup untimed runs, and one JSON line per
  variant is written to stdout with the raw per-iteration times in
  nanoseconds. Data is immutable on the BEAM, so every variant allocates its
  result and no per-iteration copy is needed.

  Only the invert task is implemented. [tasks] is an optional comma-separated
  task list; nothing runs unless it includes invert.
  """

  @warmup 3

  def main([_image, _iterations, _output_dir, tasks | _] = args) do
    if "invert" in String.split(tasks, ","), do: run(Enum.take(args, 3))
  end

  def main([_image, _iterations, _output_dir] = args), do: run(args)

  def main(_args) do
    fail("usage: Bench.main([image, iterations, output_dir, tasks (optional)])", 2)
  end

  defp run([image_path, iterations_arg, output_dir]) do
    iterations =
      case Integer.parse(iterations_arg) do
        {n, ""} when n >= 1 -> n
        _ -> fail("iterations must be an integer >= 1", 2)
      end

    img =
      case StbImage.read_file(image_path, channels: 3) do
        {:ok, img} -> img
        {:error, reason} -> fail("Failed to load image: #{inspect(reason)}", 1)
      end

    File.mkdir_p!(output_dir)
    {height, width, 3} = img.shape

    # Each variant gets its input in its natural representation, prepared
    # outside the timer: an Nx tensor or a raw binary.
    variants = [
      {"nx-invert", "Nx.subtract(255, tensor)", StbImage.to_nx(img), &invert_nx/1,
       &StbImage.from_nx/1},
      {"elixir-manual", "binary comprehension", img.data, &invert_binary/1,
       fn binary -> %{img | data: binary} end}
    ]

    Enum.each(variants, fn {slug, library, input, fun, to_image} ->
      for _ <- 1..@warmup, do: fun.(input)

      {times, result} = run_bench(fun, input, iterations)
      StbImage.write_file!(to_image.(result), Path.join(output_dir, "#{slug}.png"))

      IO.puts(
        ~s({"language":"elixir","task":"invert","slug":"#{slug}","library":"#{library}",) <>
          ~s("mode":"allocating","width":#{width},"height":#{height},"channels":3,) <>
          ~s("iterations":#{iterations},"warmup":#{@warmup},) <>
          ~s("times_ns":[#{Enum.join(times, ",")}]})
      )
    end)
  end

  defp fail(message, code) do
    IO.puts(:stderr, message)
    System.halt(code)
  end

  defp invert_nx(tensor) do
    Nx.subtract(255, tensor)
  end

  defp invert_binary(binary) do
    for <<byte <- binary>>, into: <<>>, do: <<255 - byte>>
  end

  defp run_bench(fun, input, iterations) do
    {times, result} =
      Enum.reduce(1..iterations, {[], nil}, fn _, {times, _} ->
        start = System.monotonic_time(:nanosecond)
        result = fun.(input)
        elapsed = System.monotonic_time(:nanosecond) - start
        {[elapsed | times], result}
      end)

    {Enum.reverse(times), result}
  end
end
