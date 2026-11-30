"""Proportional TrueType (TTF) & WOFF2 font builder and patch rebuilder using fontTools."""

from __future__ import annotations

import io
import json
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping
from xml.etree import ElementTree as ET

from fontTools.fontBuilder import FontBuilder
from fontTools.misc.transform import Transform
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import SVGPath
from fontTools.ttLib import TTFont
from fontTools.ttLib.removeOverlaps import removeOverlaps


UPM = 1000
ASCENT = 880
DESCENT = -120


@dataclass
class FontMetadata:
    family_name: str = "TegakiAI Font"
    family_name_ja: str = "手書きAIフォント"
    style_name: str = "Regular"
    version: str = "Version 1.000"
    designer: str = "TegakiAI Font Studio"
    proportional_padding: float = 1.0  # Multiplier for proportional sidebearings


def _parse_svg_viewbox(svg_text: str) -> tuple[float, float, float, float]:
    """Extract (min_x, min_y, width, height) from SVG viewBox or width/height attributes."""
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError:
        return (0.0, 0.0, 1000.0, 1000.0)
    vb = root.attrib.get("viewBox")
    if vb:
        parts = [float(p) for p in re.split(r"[\s,]+", vb.strip()) if p]
        if len(parts) == 4 and parts[2] > 0 and parts[3] > 0:
            return (parts[0], parts[1], parts[2], parts[3])
    w_str = re.sub(r"[^0-9.]", "", root.attrib.get("width", "1000"))
    h_str = re.sub(r"[^0-9.]", "", root.attrib.get("height", "1000"))
    w = float(w_str) if w_str else 1000.0
    h = float(h_str) if h_str else 1000.0
    return (0.0, 0.0, max(w, 1.0), max(h, 1.0))


def _svg_to_tt_glyph(svg_text: str) -> tuple[object, tuple[int, int, int, int] | None]:
    """Parse an SVG string into a TrueType glyph (quadratic curves) and its (xMin, yMin, xMax, yMax)."""
    min_x, min_y, vb_w, vb_h = _parse_svg_viewbox(svg_text)
    scale_x = UPM / vb_w
    scale_y = UPM / vb_h

    # Flip SVG Y-down (0..vb_h) -> Font Y-up (ASCENT..DESCENT)
    # y_font = ASCENT - (y_svg - min_y) * scale_y
    matrix = Transform(
        scale_x,
        0,
        0,
        -scale_y,
        -min_x * scale_x,
        ASCENT + min_y * scale_y,
    )

    rec_pen = RecordingPen()
    t_pen = TransformPen(rec_pen, matrix)
    svg_path = SVGPath.fromstring(svg_text.encode("utf-8"))
    svg_path.draw(t_pen)

    tt_pen = TTGlyphPen(None)
    cu2qu_pen = Cu2QuPen(tt_pen, max_err=1.5, reverse_direction=True)
    rec_pen.replay(cu2qu_pen)
    glyph = tt_pen.glyph()
    glyph.recalcBounds(None)
    if glyph.numberOfContours == 0:
        return glyph, None
    return glyph, (glyph.xMin, glyph.yMin, glyph.xMax, glyph.yMax)


def _classify_char_padding(char: str, padding_scale: float = 1.0) -> tuple[int, int, int]:
    """Return (left_sb, right_sb, min_advance) in UPM units for proportional spacing."""
    code = ord(char)
    if char == " ":
        return (0, 0, 320)
    if char == "\u3000":  # Full-width ideographic space
        return (0, 0, 920)
    if code < 0x007F:  # ASCII latin / digits / symbols
        sb = int(52 * padding_scale)
        return (sb, sb, 280)
    if 0x3040 <= code <= 0x30FF:  # Hiragana & Katakana
        sb = int(62 * padding_scale)
        return (sb, sb, 520)
    if unicodedata.category(char).startswith("P"):  # Japanese punctuation
        sb = int(55 * padding_scale)
        return (sb, sb, 360)
    # Kanji / CJK ideographs
    sb = int(55 * padding_scale)
    return (sb, sb, 680)


def _shift_glyph_x(glyph, dx: int) -> None:
    if dx == 0 or glyph.numberOfContours == 0:
        return
    glyph.coordinates.translate((dx, 0))
    glyph.recalcBounds(None)


def build_font_from_svgs(
    glyph_svgs: Mapping[str, str],
    output_dir: Path,
    meta: FontMetadata | None = None,
    stem: str = "MyHandwritingFont",
    remove_overlaps: bool = True,
) -> tuple[Path, Path]:
    """Compile a dictionary of {char: svg_string} into proportional TTF and WOFF2 files."""
    meta = meta or FontMetadata()
    output_dir.mkdir(parents=True, exist_ok=True)

    glyph_order = [".notdef", "space", "ideographicSpace"]
    cmap: dict[int, str] = {0x0020: "space", 0x3000: "ideographicSpace"}

    empty_pen = TTGlyphPen(None)
    notdef_glyph = empty_pen.glyph()
    glyf_table: dict[str, object] = {
        ".notdef": notdef_glyph,
        "space": TTGlyphPen(None).glyph(),
        "ideographicSpace": TTGlyphPen(None).glyph(),
    }
    hmtx_table: dict[str, tuple[int, int]] = {
        ".notdef": (600, 0),
        "space": (320, 0),
        "ideographicSpace": (920, 0),
    }

    for char in sorted(glyph_svgs.keys(), key=ord):
        code = ord(char)
        if code in (0x0020, 0x3000):
            continue
        gname = f"uni{code:04X}"
        svg_text = glyph_svgs[char]
        glyph, bounds = _svg_to_tt_glyph(svg_text)
        lsb_target, rsb_target, min_adv = _classify_char_padding(
            char, padding_scale=meta.proportional_padding
        )
        if bounds is None:
            adv = min_adv
            lsb = 0
        else:
            x_min, _, x_max, _ = bounds
            # Shift glyph so its left sidebearing equals lsb_target
            dx = lsb_target - x_min
            _shift_glyph_x(glyph, dx)
            ink_w = max(1, x_max - x_min)
            adv = max(min_adv, lsb_target + ink_w + rsb_target)
            lsb = lsb_target

        glyph_order.append(gname)
        cmap[code] = gname
        glyf_table[gname] = glyph
        hmtx_table[gname] = (int(adv), int(lsb))

    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(glyph_order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyf_table)
    fb.setupHorizontalMetrics(hmtx_table)
    fb.setupHorizontalHeader(ascent=ASCENT, descent=DESCENT)
    fb.setupNameTable(
        {
            "familyName": {"en": meta.family_name, "ja": meta.family_name_ja},
            "styleName": {"en": meta.style_name, "ja": meta.style_name},
            "uniqueFontIdentifier": f"{meta.family_name}-{meta.style_name}",
            "fullName": f"{meta.family_name} {meta.style_name}",
            "version": meta.version,
            "psName": re.sub(r"[^A-Za-z0-9-]", "", f"{meta.family_name}-{meta.style_name}") or "TegakiAIFont-Regular",
            "designer": meta.designer,
        }
    )
    fb.setupOS2(
        sTypoAscender=ASCENT,
        sTypoDescender=DESCENT,
        usWinAscent=ASCENT,
        usWinDescent=abs(DESCENT),
    )
    fb.setupPost()

    ttf_path = output_dir / f"{stem}.ttf"
    woff2_path = output_dir / f"{stem}.woff2"

    font: TTFont = fb.font
    if remove_overlaps:
        try:
            removeOverlaps(font)
        except Exception:
            # Keep build resilient even if a single exotic contour fails pathops
            pass

    font.save(str(ttf_path))

    # Save WOFF2 compressed webfont
    woff2_font = TTFont(str(ttf_path))
    woff2_font.flavor = "woff2"
    woff2_font.save(str(woff2_path))

    return ttf_path, woff2_path


def create_review_bundle(
    output_zip: Path,
    ttf_path: Path,
    woff2_path: Path,
    glyph_svgs: Mapping[str, str],
    quality_reports: list[dict],
    sources: Mapping[str, str],
    meta: FontMetadata | None = None,
) -> Path:
    """Package TTF, WOFF2, quality scores, and glyph SVGs for the iPad browser Review UI."""
    meta = meta or FontMetadata()
    output_zip.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "version": "1.0",
        "fontFamily": meta.family_name,
        "fontFamilyJa": meta.family_name_ja,
        "ttfFile": ttf_path.name,
        "woff2File": woff2_path.name,
        "glyphCount": len(glyph_svgs),
        "sources": dict(sources),
        "qualityReports": sorted(
            quality_reports, key=lambda r: -float(r.get("anomaly_score", 0.0))
        ),
    }
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        zf.write(ttf_path, arcname=ttf_path.name)
        zf.write(woff2_path, arcname=woff2_path.name)
        for char, svg_text in glyph_svgs.items():
            zf.writestr(f"svgs/U+{ord(char):04X}.svg", svg_text)
    return output_zip


def apply_patch_bundle(
    base_review_zip: Path,
    patch_zip: Path,
    output_dir: Path,
    stem: str = "MyHandwritingFont_patched",
) -> tuple[Path, Path, list[str]]:
    """Apply user-redrawn SVGs from patch_bundle.zip onto an existing review_bundle.zip and rebuild."""
    glyph_svgs: dict[str, str] = {}
    meta = FontMetadata()

    with zipfile.ZipFile(base_review_zip, "r") as zf:
        if "manifest.json" in zf.namelist():
            m = json.loads(zf.read("manifest.json").decode("utf-8"))
            meta.family_name = m.get("fontFamily", meta.family_name)
            meta.family_name_ja = m.get("fontFamilyJa", meta.family_name_ja)
        for name in zf.namelist():
            if name.startswith("svgs/U+") and name.endswith(".svg"):
                hex_code = name[len("svgs/U+") : -len(".svg")]
                glyph_svgs[chr(int(hex_code, 16))] = zf.read(name).decode("utf-8")

    patched_chars: list[str] = []
    with zipfile.ZipFile(patch_zip, "r") as zf:
        for name in zf.namelist():
            if name.startswith("svgs/U+") and name.endswith(".svg"):
                hex_code = name[len("svgs/U+") : -len(".svg")]
                ch = chr(int(hex_code, 16))
                glyph_svgs[ch] = zf.read(name).decode("utf-8")
                patched_chars.append(ch)

    ttf_path, woff2_path = build_font_from_svgs(
        glyph_svgs=glyph_svgs,
        output_dir=output_dir,
        meta=meta,
        stem=stem,
    )
    return ttf_path, woff2_path, patched_chars
