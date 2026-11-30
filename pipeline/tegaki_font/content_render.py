"""Render Japanese Shinjitai reference glyph images using Noto Sans JP."""

from __future__ import annotations

import urllib.request
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


NOTO_SANS_JP_URL = (
    "https://github.com/google/fonts/raw/main/ofl/notosansjp/NotoSansJP%5Bwght%5D.ttf"
)
FALLBACK_FONT_PATHS = [
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/truetype/noto/NotoSansJP-Regular.ttf"),
    Path("/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"),
]


def ensure_japanese_reference_font(cache_dir: Path) -> Path:
    """Ensure a Japanese Shinjitai Gothic reference font (Noto Sans JP) is available."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = cache_dir / "NotoSansJP-Regular.ttf"
    if cached.exists() and cached.stat().st_size > 1_000_000:
        return cached

    try:
        urllib.request.urlretrieve(NOTO_SANS_JP_URL, cached)
        if cached.exists() and cached.stat().st_size > 1_000_000:
            return cached
    except Exception:
        if cached.exists():
            cached.unlink()

    for candidate in FALLBACK_FONT_PATHS:
        if candidate.exists():
            return candidate

    raise RuntimeError(
        "Japanese reference font (Noto Sans JP) could not be downloaded and no local "
        "Japanese CJK font was found. Please pass --ref-font explicitly."
    )


def render_content_glyph(
    char: str,
    font_path: Path,
    size: int = 96,
    fill_ratio: float = 0.80,
) -> Image.Image:
    """Render a centered, high-contrast black-on-white Japanese reference glyph."""
    canvas = Image.new("L", (size, size), 255)
    draw = ImageDraw.Draw(canvas)
    font_size = max(12, int(size * fill_ratio))
    font = ImageFont.truetype(str(font_path), font_size)

    bbox = draw.textbbox((0, 0), char, font=font)
    w = max(1, bbox[2] - bbox[0])
    h = max(1, bbox[3] - bbox[1])

    # Fit tightly inside fill_ratio box if glyph exceeds it
    target_box = int(size * fill_ratio)
    if w > target_box or h > target_box:
        scale = target_box / max(w, h)
        font = ImageFont.truetype(str(font_path), max(10, int(font_size * scale)))
        bbox = draw.textbbox((0, 0), char, font=font)
        w = max(1, bbox[2] - bbox[0])
        h = max(1, bbox[3] - bbox[1])

    x = (size - w) / 2.0 - bbox[0]
    y = (size - h) / 2.0 - bbox[1]
    draw.text((x, y), char, fill=0, font=font)
    return canvas.convert("RGB")
