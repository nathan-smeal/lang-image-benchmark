#!/usr/bin/env bash
# Build and run every language's benchmarks, then verify the outputs and write
# one combined report (results/report.md and results/results.json).
#
# Usage: ./run_all.sh [iterations]
#
# Environment:
#   IMAGES   space-separated image paths (default: images/lenna.png plus any
#            images/synthetic_*.png made by tools/make_test_images.py)
#   LANGS    space-separated subset of: python csharp rust c cpp haskell elixir
#   TASKS    comma-separated subset of: invert,blur,sharpen,resize (default: all)
#   NATIVE   set to 1 to tune C, C++ and Rust for this machine's CPU
#   PYTHON   Python interpreter to use (default: python3)
set -u
cd "$(dirname "$0")"
ROOT="$PWD"

# Add toolchain paths if installed
[ -d "$HOME/.ghcup/bin" ] && export PATH="$HOME/.ghcup/bin:$PATH"
[ -d "$HOME/.cargo/bin" ] && export PATH="$HOME/.cargo/bin:$PATH"
[ -f "$HOME/.asdf/asdf.sh" ] && source "$HOME/.asdf/asdf.sh"

ITERATIONS="${1:-101}"
case "$ITERATIONS" in
    ''|*[!0-9]*|0) echo "iterations must be a positive integer" >&2; exit 2 ;;
esac
LANGS="${LANGS:-python csharp rust c cpp haskell elixir}"
export NATIVE="${NATIVE:-0}"
PYTHON="${PYTHON:-python3}"
TASKS="${TASKS:-invert,blur,sharpen,resize}"

if [ -z "${IMAGES:-}" ]; then
    IMAGES="images/lenna.png"
    for f in images/synthetic_*.png; do
        [ -f "$f" ] && IMAGES="$IMAGES $f"
    done
fi

RESULTS="$ROOT/results"
OUTPUT="$ROOT/output"
LOGS="$RESULTS/logs"
rm -rf "$RESULTS/raw" "$LOGS"
mkdir -p "$RESULTS/raw" "$LOGS"

echo "Iterations: $ITERATIONS   Native CPU tuning: $NATIVE"
echo "Tasks:      $TASKS"
echo "Images:     $IMAGES"
echo

# --- Build step: sets <lang>_READY=1 when the runner can be used -------------
build() {  # build <lang> <command...>
    local lang="$1"; shift
    if "$@" </dev/null >"$LOGS/$lang-build.log" 2>&1; then
        eval "${lang}_READY=1"
    else
        echo "  $lang: BUILD FAILED (see results/logs/$lang-build.log)"
    fi
}

want() { case " $LANGS " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }

MAKE_NATIVE=""
[ "$NATIVE" = "1" ] && MAKE_NATIVE="NATIVE=1"
[ "$NATIVE" = "1" ] && export RUSTFLAGS="${RUSTFLAGS:-} -C target-cpu=native"

echo "Building..."
for lang in $LANGS; do
    case "$lang" in
        python)
            build python "$PYTHON" -c "import numpy, cv2, PIL, numba" ;;
        csharp)
            command -v dotnet >/dev/null && build csharp dotnet build csharp/ -c Release \
                || echo "  csharp: SKIPPED (dotnet not found)" ;;
        rust)
            command -v cargo >/dev/null && build rust cargo build --release --manifest-path rust/Cargo.toml \
                || echo "  rust: SKIPPED (cargo not found)" ;;
        c)
            # -B so a change of NATIVE always takes effect
            command -v gcc >/dev/null && build c make -B -C c $MAKE_NATIVE \
                || echo "  c: SKIPPED (gcc not found)" ;;
        cpp)
            command -v g++ >/dev/null && build cpp make -B -C cpp $MAKE_NATIVE \
                || echo "  cpp: SKIPPED (g++ not found)" ;;
        haskell)
            command -v cabal >/dev/null && build haskell sh -c "cd haskell && cabal build bench" \
                || echo "  haskell: SKIPPED (cabal not found)" ;;
        elixir)
            command -v mix >/dev/null && build elixir sh -c "cd elixir && mix deps.get && mix compile" \
                || echo "  elixir: SKIPPED (mix not found)" ;;
        *)
            echo "  $lang: unknown language" ;;
    esac
done
echo

# --- Run step ----------------------------------------------------------------
run() {  # run <lang> <stem> <command...>
    local lang="$1" stem="$2"; shift 2
    local out="$RESULTS/raw/$stem/$lang.jsonl"
    if "$@" </dev/null >"$out" 2>"$LOGS/$lang-$stem.log"; then
        echo "  $lang: ok"
    else
        echo "  $lang: RUN FAILED (see results/logs/$lang-$stem.log)"
        rm -f "$out"
    fi
}

ready() { eval "[ \"\${${1}_READY:-0}\" = 1 ]"; }

for image in $IMAGES; do
    if [ ! -f "$image" ]; then
        echo "Image not found: $image" >&2
        continue
    fi
    abs_image="$(cd "$(dirname "$image")" && pwd)/$(basename "$image")"
    stem="$(basename "${image%.*}")"
    out_dir="$OUTPUT/$stem"
    rm -rf "$out_dir"
    mkdir -p "$RESULTS/raw/$stem" "$out_dir"
    printf '{"image": "%s"}\n' "$abs_image" >"$RESULTS/raw/$stem/meta.json"

    echo "Running on $image"
    ready python && want python && run python "$stem" \
        "$PYTHON" python/run.py --image "$abs_image" -n "$ITERATIONS" \
        --output-dir "$out_dir" --format jsonl --task "$TASKS"
    ready csharp && want csharp && run csharp "$stem" \
        dotnet csharp/bin/Release/net8.0/csharp_bench.dll "$abs_image" "$ITERATIONS" "$out_dir" "$TASKS"
    ready rust && want rust && run rust "$stem" \
        rust/target/release/rust_bench "$abs_image" "$ITERATIONS" "$out_dir" "$TASKS"
    ready c && want c && run c "$stem" \
        c/c_bench "$abs_image" "$ITERATIONS" "$out_dir" "$TASKS"
    ready cpp && want cpp && run cpp "$stem" \
        cpp/cpp_bench "$abs_image" "$ITERATIONS" "$out_dir" "$TASKS"
    ready haskell && want haskell && run haskell "$stem" \
        sh -c 'cd haskell && "$(cabal list-bin bench)" "$@"' sh "$abs_image" "$ITERATIONS" "$out_dir" "$TASKS"
    ready elixir && want elixir && run elixir "$stem" \
        sh -c 'cd elixir && mix run --no-deps-check -e "Bench.main(System.argv())" -- "$@"' \
        sh "$abs_image" "$ITERATIONS" "$out_dir" "$TASKS"
    echo
done

# --- Verify and report -------------------------------------------------------
"$PYTHON" tools/report.py --results "$RESULTS" --output "$OUTPUT"
