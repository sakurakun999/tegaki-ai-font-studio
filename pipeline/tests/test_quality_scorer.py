import numpy as np
from PIL import Image, ImageDraw

from tegaki_font.quality_scorer import score_generated_glyph


def _make_cross_glyph(size: int = 96, width: int = 10) -> Image.Image:
    img = Image.new("RGB", (size, size), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    c = size // 2
    draw.line([(20, c), (size - 20, c)], fill=(0, 0, 0), width=width)
    draw.line([(c, 20), (c, size - 20)], fill=(0, 0, 0), width=width)
    return img


def test_clean_glyph_scores_low_anomaly():
    ref = _make_cross_glyph(96, width=10)
    gen = _make_cross_glyph(96, width=11)
    report = score_generated_glyph("十", gen, ref)
    assert report.anomaly_score < 0.15
    assert report.structural_dice > 0.85
    assert report.reasons == []


def test_blank_glyph_detected():
    ref = _make_cross_glyph(96)
    blank = Image.new("RGB", (96, 96), (255, 255, 255))
    report = score_generated_glyph("十", blank, ref)
    assert report.anomaly_score == 1.0
    assert "blank_or_missing" in report.reasons


def test_blob_and_edge_clipping_detected():
    ref = _make_cross_glyph(96)
    blob = Image.new("RGB", (96, 96), (0, 0, 0))
    report = score_generated_glyph("十", blob, ref)
    assert report.anomaly_score >= 0.5
    assert "too_thick_or_blobbed" in report.reasons
    assert report.edge_clipping is True
