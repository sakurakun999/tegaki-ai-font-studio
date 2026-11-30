"""Raster preprocessing, VTracer vectorization, and stroke calibration."""

from __future__ import annotations

import tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage
import vtracer


def clean_raster_for_vectorization(
    img: Image.Image,
    target_size: int = 384,
    threshold: int = 148,
    min_component_px: int = 12,
    morph_delta: int = 0,
) -> Image.Image:
    """Upscale, smooth, binarize, and despeckle an AI-generated glyph PNG.

    morph_delta > 0 slightly thickens strokes (dilation);
    morph_delta < 0 slightly thins strokes (erosion) for matching user handwriting weight.
    """
    gray = img.convert("L").resize((target_size, target_size), Image.Resampling.BICUBIC)
    smoothed = gray.filter(ImageFilter.GaussianBlur(radius=1.4))
    arr = np.asarray(smoothed, dtype=np.uint8)
    mask = arr < threshold

    if morph_delta > 0:
        mask = ndimage.binary_dilation(mask, iterations=min(morph_delta, 3))
    elif morph_delta < 0:
        mask = ndimage.binary_erosion(mask, iterations=min(abs(morph_delta), 3))

    # Remove tiny isolated speckle components
    labeled, num_features = ndimage.label(mask)
    if num_features > 0:
        sizes = ndimage.sum(mask, labeled, range(1, num_features + 1))
        keep = np.zeros(num_features + 1, dtype=bool)
        for idx, sz in enumerate(sizes, start=1):
            if sz >= min_component_px:
                keep[idx] = True
        mask = keep[labeled]

    out_arr = np.where(mask, 0, 255).astype(np.uint8)
    return Image.fromarray(out_arr, mode="L").convert("RGB")


def estimate_morph_delta(
    handwritten_imgs: list[Image.Image],
    generated_imgs: list[Image.Image],
) -> int:
    """Estimate morphological thickness adjustment (-2..+2) to align AI weight with handwriting."""
    if not handwritten_imgs or not generated_imgs:
        return 0

    def mean_ink(imgs: list[Image.Image]) -> float:
        vals = []
        for im in imgs[:40]:
            arr = np.asarray(im.convert("L").resize((128, 128)), dtype=np.uint8)
            vals.append(float((arr < 160).mean()))
        return float(np.mean(vals)) if vals else 0.15

    hw_ink = mean_ink(handwritten_imgs)
    gen_ink = mean_ink(generated_imgs)
    ratio = hw_ink / max(gen_ink, 0.02)
    if ratio > 1.25:
        return 1
    if ratio < 0.78:
        return -1
    return 0


def raster_to_svg_string(
    img: Image.Image,
    target_size: int = 384,
    morph_delta: int = 0,
) -> str:
    """Convert a raster glyph image into a clean spline SVG string via VTracer."""
    cleaned = clean_raster_for_vectorization(
        img, target_size=target_size, morph_delta=morph_delta
    )
    with tempfile.TemporaryDirectory() as tmp:
        in_png = Path(tmp) / "glyph.png"
        out_svg = Path(tmp) / "glyph.svg"
        cleaned.save(in_png, format="PNG")
        if hasattr(vtracer, "Config") and hasattr(vtracer, "convert_file"):
            cfg = vtracer.Config.bw()
            cfg.mode = "spline"
            cfg.filter_speckle = 6
            cfg.corner_threshold = 55
            cfg.length_threshold = 4.0
            cfg.max_iterations = 10
            cfg.splice_threshold = 45
            cfg.path_precision = 3
            vtracer.convert_file(str(in_png), str(out_svg), config=cfg)
        else:
            vtracer.convert_image_to_svg_py(
                str(in_png),
                str(out_svg),
                colormode="binary",
                mode="spline",
                filter_speckle=6,
                corner_threshold=55,
                length_threshold=4.0,
                max_iterations=10,
                splice_threshold=45,
                path_precision=3,
            )
        return out_svg.read_text(encoding="utf-8")
