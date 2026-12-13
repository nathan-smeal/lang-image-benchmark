{-# LANGUAGE BangPatterns #-}
-- Haskell image benchmark runner.
--
-- Usage: bench <image> <iterations> <output_dir>
--
-- Follows the shared runner contract (see ../README.md): the image is loaded
-- as 8-bit RGB, each variant gets warmupRuns untimed runs, every timed run
-- starts from a fresh copy made outside the timer, and one JSON line per
-- variant is written to stdout with the raw per-iteration times in
-- nanoseconds.
module Main where

import Codec.Picture
import Control.DeepSeq (force)
import Control.Exception (evaluate)
import Control.Monad (forM, forM_, replicateM_)
import Control.Monad.ST (runST)
import Data.List (intercalate)
import Data.Word (Word64)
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

-- A fresh, fully evaluated copy of the image.
copyImage :: Image PixelRGB8 -> IO (Image PixelRGB8)
copyImage (Image w h dat) = do
  mv <- V.thaw dat
  copy <- V.unsafeFreeze mv
  evaluate (force (Image w h copy))

data Variant = Variant
  { vSlug    :: String
  , vLibrary :: String
  , vFn      :: Image PixelRGB8 -> Image PixelRGB8
  }

runVariant :: Image PixelRGB8 -> Int -> FilePath -> Variant -> IO ()
runVariant original iterations outputDir (Variant slug library fn) = do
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
    [ "{\"language\":\"haskell\",\"task\":\"invert\",\"slug\":\"", slug
    , "\",\"library\":\"", library
    , "\",\"mode\":\"allocating\",\"width\":", show (imageWidth original)
    , ",\"height\":", show (imageHeight original)
    , ",\"channels\":3,\"iterations\":", show iterations
    , ",\"warmup\":", show warmupRuns
    , ",\"times_ns\":[", intercalate "," (map show times), "]}"
    ]

usage :: IO a
usage = do
  hPutStrLn stderr "usage: bench <image> <iterations> <output_dir>"
  exitWith (ExitFailure 2)

main :: IO ()
main = do
  args <- getArgs
  (imagePath, iterations, outputDir) <- case args of
    (p : n : o : _) | Just i <- readMaybe n, i >= 1 -> return (p, i, o)
    _ -> usage

  loaded <- readImage imagePath
  case loaded of
    Left err -> do
      hPutStrLn stderr ("Failed to load image: " ++ err)
      exitWith (ExitFailure 1)
    Right dynImg -> do
      let img = convertRGB8 dynImg
      createDirectoryIfMissing True outputDir
      forM_
        [ Variant "juicypixels-invert" "JuicyPixels pixelMap" invertPixelMap
        , Variant "haskell-manual" "manual byte loop (ST vector)" invertManual
        ]
        (runVariant img iterations outputDir)
