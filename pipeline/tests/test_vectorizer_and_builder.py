import zipfile
from pathlib import Path
from PIL import Image, ImageDraw
from fontTools.ttLib import TTFont

from tegaki_font.font_builder import (
    FontMetadata,
    apply_patch_bundle,
    build_font_from_svgs,
    create_review_bundle,
)
from tegaki_font.vectorizer import raster_to_svg_string


def _sample_handwritten_svg(x0: int = 200, x1: int = 760) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000">'
        f'<path d="M {x0} 200 L {x1} 200 L {x1} 320 L {x0} 320 Z '
        f'M 420 200 L 540 200 L 540 820 L 420 820 Z" fill="#000000"/>'
        f"</svg>"
    )


def _sample_ai_raster_png() -> Image.Image:
    img = Image.new("RGB", (96, 96), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([18, 18, 78, 30], fill=(0, 0, 0))
    draw.rectangle([42, 18, 54, 78], fill=(0, 0, 0))
    draw.rectangle([18, 66, 78, 78], fill=(0, 0, 0))
    return img


def test_end_to_end_vectorize_build_and_patch(tmp_path: Path):
    # 1. Vectorize synthetic AI raster kanji
    ai_svg = raster_to_svg_string(_sample_ai_raster_png(), target_size=256)
    assert "<svg" in ai_svg and "<path" in ai_svg

    # 2. Combine handwritten SVGs (narrow latin 'i' vs wide kanji '永') + AI kanji '工'
    glyph_svgs = {
        "i": _sample_handwritten_svg(440, 560),
        "あ": _sample_handwritten_svg(180, 820),
        "永": _sample_handwritten_svg(160, 840),
        "工": ai_svg,
    }
    meta = FontMetadata(family_name="TestTegaki", family_name_ja="テスト手書き")
    out_dir = tmp_path / "out"
    ttf_path, woff2_path = build_font_from_svgs(
        glyph_svgs=glyph_svgs, output_dir=out_dir, meta=meta, stem="TestTegaki"
    )
    assert ttf_path.exists() and ttf_path.stat().st_size > 1000
    assert woff2_path.exists() and woff2_path.stat().st_size > 500

    # 3. Verify TTF tables and proportional horizontal metrics
    font = TTFont(str(ttf_path))
    cmap = font.getBestCmap()
    for ch in glyph_svgs:
        assert ord(ch) in cmap

    hmtx = font["hmtx"]
    adv_i = hmtx[cmap[ord("i")]][0]
    adv_kanji = hmtx[cmap[ord("永")]][0]
    assert adv_i < adv_kanji, f"Expected proportional width: i({adv_i}) < 永({adv_kanji})"

    # 4. Package review_bundle.zip and apply a redrawn patch_bundle.zip
    review_zip = create_review_bundle(
        output_zip=out_dir / "review_bundle.zip",
        ttf_path=ttf_path,
        woff2_path=woff2_path,
        glyph_svgs=glyph_svgs,
        quality_reports=[{"char": "工", "anomaly_score": 0.42, "reasons": ["structural_mismatch"]}],
        sources={"i": "handwritten", "あ": "handwritten", "永": "handwritten", "工": "ai_generated"},
        meta=meta,
    )
    assert review_zip.exists()

    patch_zip = tmp_path / "patch_bundle.zip"
    with zipfile.ZipFile(patch_zip, "w") as zf:
        zf.writestr(f"svgs/U+{ord('工'):04X}.svg", _sample_handwritten_svg(200, 800))

    patched_ttf, patched_woff2, patched_chars = apply_patch_bundle(
        base_review_zip=review_zip,
        patch_zip=patch_zip,
        output_dir=tmp_path / "patched",
        stem="TestTegaki_final",
    )
    assert patched_ttf.exists() and patched_woff2.exists()
    assert patched_chars == ["工"]
