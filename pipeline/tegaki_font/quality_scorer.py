"""Automatic quality & anomaly scoring for AI-generated kanji glyphs."""

from __future__ import annotations

from dataclasses import dataclass, asdict
import numpy as np
from PIL import Image
from scipy import ndimage


@dataclass
class GlyphQualityReport:
    char: str
    anomaly_score: float  # 0.0 (clean) -> 1.0 (severe issue)
    ink_ratio: float
    ref_ink_ratio: float
    structural_dice: float
    speckle_count: int
    edge_clipping: bool
    reasons: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def _to_binary_mask(img: Image.Image, size: int = 96, threshold: int = 160) -> np.ndarray:
    gray = img.convert("L").resize((size, size), Image.Resampling.BILINEAR)
    arr = np.asarray(gray, dtype=np.uint8)
    return arr < threshold


def _center_mask(mask: np.ndarray) -> np.ndarray:
    """Center a binary mask by its ink bounding box for translation-tolerant comparison."""
    ys, xs = np.nonzero(mask)
    if len(ys) == 0:
        return mask
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    crop = mask[y0:y1, x0:x1]
    h, w = mask.shape
    ch, cw = crop.shape
    out = np.zeros_like(mask)
    oy = max(0, (h - ch) // 2)
    ox = max(0, (w - cw) // 2)
    out[oy : oy + ch, ox : ox + cw] = crop
    return out


def score_generated_glyph(
    char: str,
    generated_img: Image.Image,
    reference_img: Image.Image,
    size: int = 96,
) -> GlyphQualityReport:
    """Compute an anomaly score (0.0=best, 1.0=worst) comparing generated glyph to Noto Sans JP."""
    gen_mask = _to_binary_mask(generated_img, size=size)
    ref_mask = _to_binary_mask(reference_img, size=size)

    ink_ratio = float(gen_mask.mean())
    ref_ink_ratio = float(ref_mask.mean())
    reasons: list[str] = []
    penalty = 0.0

    # 1. Blank / extremely faint or over-inked (blob) check
    if ink_ratio < 0.015:
        reasons.append("blank_or_missing")
        return GlyphQualityReport(
            char=char,
            anomaly_score=1.0,
            ink_ratio=round(ink_ratio, 4),
            ref_ink_ratio=round(ref_ink_ratio, 4),
            structural_dice=0.0,
            speckle_count=0,
            edge_clipping=False,
            reasons=reasons,
        )

    rel_ink = ink_ratio / max(ref_ink_ratio, 0.02)
    if rel_ink < 0.42:
        reasons.append("too_thin_or_missing_strokes")
        penalty += min(0.45, (0.42 - rel_ink) * 1.2)
    elif rel_ink > 2.05:
        reasons.append("too_thick_or_blobbed")
        penalty += min(0.45, (rel_ink - 2.05) * 0.45)

    # 2. Blurred structural Dice similarity against Japanese Shinjitai reference
    gen_c = _center_mask(gen_mask).astype(np.float32)
    ref_c = _center_mask(ref_mask).astype(np.float32)
    gen_blur = ndimage.gaussian_filter(gen_c, sigma=2.2)
    ref_blur = ndimage.gaussian_filter(ref_c, sigma=2.2)
    denom = float(gen_blur.sum() + ref_blur.sum()) + 1e-6
    structural_dice = float(2.0 * np.minimum(gen_blur, ref_blur).sum() / denom)

    if structural_dice < 0.52:
        reasons.append("structural_mismatch")
        penalty += min(0.55, (0.52 - structural_dice) * 1.5)

    # 3. Speckle / isolated noise component check
    labeled, num_features = ndimage.label(gen_mask)
    speckle_count = 0
    if num_features > 0:
        sizes = ndimage.sum(gen_mask, labeled, range(1, num_features + 1))
        speckle_count = int(np.sum(np.asarray(sizes) <= 6))
    if speckle_count >= 5:
        reasons.append("speckle_noise")
        penalty += min(0.25, (speckle_count - 4) * 0.04)

    # 4. Edge clipping check (ink touching image border)
    border_ink = (
        gen_mask[0, :].sum()
        + gen_mask[-1, :].sum()
        + gen_mask[:, 0].sum()
        + gen_mask[:, -1].sum()
    )
    edge_clipping = bool(border_ink > 6)
    if edge_clipping:
        reasons.append("edge_clipping")
        penalty += 0.20

    anomaly_score = float(np.clip(penalty, 0.0, 1.0))
    return GlyphQualityReport(
        char=char,
        anomaly_score=round(anomaly_score, 4),
        ink_ratio=round(ink_ratio, 4),
        ref_ink_ratio=round(ref_ink_ratio, 4),
        structural_dice=round(structural_dice, 4),
        speckle_count=speckle_count,
        edge_clipping=edge_clipping,
        reasons=reasons,
    )
