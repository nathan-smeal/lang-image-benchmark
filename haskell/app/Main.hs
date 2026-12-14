{-# LANGUAGE BangPatterns #-}
-- Haskell image benchmark runner.
--
-- Usage: bench <image> <iterations> <output_dir> [tasks]
--
-- Follows the shared runner contract (see ../README.md): the image is loaded
-- as 8-bit RGB, each variant gets warmupRuns untimed runs, every timed run
-- starts from a fresh copy made outside the timer, and one JSON line per
-- variant is written to stdout with the raw per-iteration times in
-- nanoseconds. [tasks] is an optional comma-separated subset of:
-- invert,blur,sharpen,resize.
module Main where

import Codec.Picture
import Control.DeepSeq (force)
import Control.Exception (evaluate)
import Control.Monad (forM, forM_, replicateM_, when)
import Control.Monad.ST (runST)
import Data.List (intercalate)
import Data.Bits (shiftR)
import Data.Word (Word16, Word64, Word8)
import GHC.Clock (getMonotonicTimeNSec)
import System.Directory (createDirectoryIfMissing)
import System.Environment (getArgs)
import System.Exit (ExitCode (..), exitWith)
import System.FilePath ((</>))
import System.IO (hPutStrLn, stderr)
import Text.Read (readMaybe)
import qualified Data.Vector.Storable as V
import qualified Data.Vector.Storable.Mutable as MV

warmupRuns :: Int
warmupRuns = 3

-- Variant 1: pixelMap (idiomatic JuicyPixels)
invertPixelMap :: Image PixelRGB8 -> Image PixelRGB8
invertPixelMap = pixelMap (\(PixelRGB8 r g b) -> PixelRGB8 (255 - r) (255 - g) (255 - b))

-- Variant 2: byte loop over a mutable copy of the pixel vector
invertManual :: Image PixelRGB8 -> Image PixelRGB8
invertManual (Image w h dat) =
  let newDat = runST $ do
        mv <- V.thaw dat
        let len = MV.length mv
        let go i
              | i >= len  = return ()
              | otherwise = do
                  v <- MV.unsafeRead mv i
                  MV.unsafeWrite mv i (255 - v)
                  go (i + 1)
        go 0
        V.unsafeFreeze mv
  in Image w h newDat

-- Pixel byte at (x, y, channel), with coordinates clamped to the image so
-- edges are replicated.
at :: V.Vector Word8 -> Int -> Int -> Int -> Int -> Int -> Int
at dat w h x y c =
  let x' = max 0 (min (w - 1) x)
      y' = max 0 (min (h - 1) y)
  in fromIntegral (V.unsafeIndex dat ((y' * w + x') * 3 + c))
{-# INLINE at #-}

-- 5x5 binomial blur, weights [1,4,6,4,1]/16 per axis, edges replicated.
-- Separable: a horizontal pass into 16-bit sums, then a vertical pass.
blurManual :: Image PixelRGB8 -> Image PixelRGB8
blurManual (Image w h dat) =
  let rowLen = w * 3
      horiz :: V.Vector Word16
      horiz = V.generate (rowLen * h) $ \i ->
        let (y, r) = i `quotRem` rowLen
            (x, c) = r `quotRem` 3
            p dx = at dat w h (x + dx) y c
        in fromIntegral (p (-2) + 4 * p (-1) + 6 * p 0 + 4 * p 1 + p 2)
      out = V.generate (rowLen * h) $ \i ->
        let (y, r) = i `quotRem` rowLen
            t dy = fromIntegral (V.unsafeIndex horiz (max 0 (min (h - 1) (y + dy)) * rowLen + r)) :: Int
        in fromIntegral ((t (-2) + 4 * t (-1) + 6 * t 0 + 4 * t 1 + t 2 + 128) `shiftR` 8)
  in Image w h out

-- 3x3 sharpen: 5*centre minus the four direct neighbours, edges replicated,
-- clamped to 0..255.
sharpenManual :: Image PixelRGB8 -> Image PixelRGB8
sharpenManual (Image w h dat) =
  let rowLen = w * 3
      out = V.generate (rowLen * h) $ \i ->
        let (y, r) = i `quotRem` rowLen
            (x, c) = r `quotRem` 3
            p dx dy = at dat w h (x + dx) (y + dy) c
            v = 5 * p 0 0 - p 0 (-1) - p 0 1 - p (-1) 0 - p 1 0
        in fromIntegral (max 0 (min 255 v))
  in Image w h out

-- Halve width and height: rounded mean of each 2x2 block.
resizeManual :: Image PixelRGB8 -> Image PixelRGB8
resizeManual (Image w h dat) =
  let ow = w `div` 2
      oh = h `div` 2
      out = V.generate (ow * oh * 3) $ \i ->
        let (y, r) = i `quotRem` (ow * 3)
            (x, c) = r `quotRem` 3
            p dx dy = fromIntegral (V.unsafeIndex dat (((2 * y + dy) * w + 2 * x + dx) * 3 + c)) :: Int
        in fromIntegral ((p 0 0 + p 1 0 + p 0 1 + p 1 1 + 2) `shiftR` 2)
  in Image ow oh out

-- A fresh, fully evaluated copy of the image.
copyImage :: Image PixelRGB8 -> IO (Image PixelRGB8)
copyImage (Image w h dat) = do
  mv <- V.thaw dat
  copy <- V.unsafeFreeze mv
  evaluate (force (Image w h copy))

data Variant = Variant
  { vTask    :: String
  , vSlug    :: String
  , vLibrary :: String
  , vFn      :: Image PixelRGB8 -> Image PixelRGB8
  }

runVariant :: Image PixelRGB8 -> Int -> FilePath -> Variant -> IO ()
runVariant original iterations outputDir (Variant task slug library fn) = do
  replicateM_ warmupRuns $ do
    img <- copyImage original
    _ <- evaluate (force (fn img))
    return ()

  runs <- forM [1 .. iterations] $ \_ -> do
    img <- copyImage original
    start <- getMonotonicTimeNSec
    !result <- evaluate (force (fn img))
    end <- getMonotonicTimeNSec
    let !elapsed = end - start
    return (elapsed, result)

  savePngImage (outputDir </> (slug ++ ".png")) (ImageRGB8 (snd (last runs)))

  let times = map fst runs :: [Word64]
  putStrLn $ concat
    [ "{\"language\":\"haskell\",\"task\":\"", task, "\",\"slug\":\"", slug
    , "\",\"library\":\"", library
    , "\",\"mode\":\"allocating\",\"width\":", show (imageWidth original)
    , ",\"height\":", show (imageHeight original)
    , ",\"channels\":3,\"iterations\":", show iterations
    , ",\"warmup\":", show warmupRuns
    , ",\"times_ns\":[", intercalate "," (map show times), "]}"
    ]

usage :: IO a
usage = do
  hPutStrLn stderr "usage: bench <image> <iterations> <output_dir> [tasks]"
  exitWith (ExitFailure 2)

main :: IO ()
main = do
  args <- getArgs
  (imagePath, iterations, outputDir, tasks) <- case args of
    (p : n : o : rest) | Just i <- readMaybe n, i >= 1 ->
      return (p, i, o, case rest of
                         (t : _) -> Just (splitOn ',' t)
                         []      -> Nothing)
    _ -> usage

  loaded <- readImage imagePath
  case loaded of
    Left err -> do
      hPutStrLn stderr ("Failed to load image: " ++ err)
      exitWith (ExitFailure 1)
    Right dynImg -> do
      let img = convertRGB8 dynImg
          selected v = maybe True (vTask v `elem`) tasks
      when (imageWidth img < 2 || imageHeight img < 2) $ do
        hPutStrLn stderr "Image must be at least 2x2"
        exitWith (ExitFailure 1)
      createDirectoryIfMissing True outputDir
      forM_
        (filter selected
          [ Variant "invert" "juicypixels-invert" "JuicyPixels pixelMap" invertPixelMap
          , Variant "invert" "haskell-manual" "manual byte loop (ST vector)" invertManual
          , Variant "blur" "haskell-blur" "manual separable (Vector.generate)" blurManual
          , Variant "sharpen" "haskell-sharpen" "manual (Vector.generate)" sharpenManual
          , Variant "resize" "haskell-resize" "manual (Vector.generate)" resizeManual
          ])
        (runVariant img iterations outputDir)

splitOn :: Char -> String -> [String]
splitOn sep str = case break (== sep) str of
  (a, [])       -> [a]
  (a, _ : rest) -> a : splitOn sep rest
