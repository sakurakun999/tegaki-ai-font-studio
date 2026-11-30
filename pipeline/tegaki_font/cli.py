"""Command-line interface for TegakiAI Font Studio pipeline."""

from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path
from PIL import Image

from .content_render import ensure_japanese_reference_font, render_content_glyph
from .font_builder import (
    FontMetadata,
    apply_patch_bundle,
    build_font_from_svgs,
    create_review_bundle,
)
from .quality_scorer import score_generated_glyph
from .vectorizer import estimate_morph_delta, raster_to_svg_string


def extract_dataset_zip(dataset_zip: Path, dest_dir: Path) -> tuple[dict[str, str], dict[str, Path]]:
    """Extract user handwritten SVGs and PNGs from dataset.zip."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    svgs: dict[str, str] = {}
    pngs: dict[str, Path] = {}
    with zipfile.ZipFile(dataset_zip, "r") as zf:
        zf.extractall(dest_dir)
    for svg_file in (dest_dir / "svgs").glob("U+*.svg") if (dest_dir / "svgs").exists() else []:
        ch = chr(int(svg_file.stem[2:], 16))
        svgs[ch] = svg_file.read_text(encoding="utf-8")
    for png_file in (dest_dir / "pngs").glob("U+*.png") if (dest_dir / "pngs").exists() else []:
        ch = chr(int(png_file.stem[2:], 16))
        pngs[ch] = png_file
    return svgs, pngs


def cmd_build(args: argparse.Namespace) -> None:
    dataset_dir = Path(args.work_dir) / "extracted_dataset"
    user_svgs, user_pngs = extract_dataset_zip(Path(args.dataset_zip), dataset_dir)
    ref_font = (
        Path(args.ref_font)
        if args.ref_font
        else ensure_japanese_reference_font(Path(args.work_dir) / "fonts")
    )

    gen_dir = Path(args.generated_dir)
    gen_pngs: dict[str, Path] = {}
    if gen_dir.exists():
        for p in gen_dir.glob("U+*.png"):
            ch = chr(int(p.stem[2:], 16))
            if ch not in user_svgs:
                gen_pngs[ch] = p

    # Calibrate AI stroke thickness against user handwriting
    hw_imgs = [Image.open(p) for p in list(user_pngs.values())[:40]]
    ai_imgs = [Image.open(p) for p in list(gen_pngs.values())[:40]]
    morph_delta = estimate_morph_delta(hw_imgs, ai_imgs)
    print(f"[TegakiAI] Stroke weight calibration morph_delta={morph_delta}")

    all_svgs: dict[str, str] = dict(user_svgs)
    sources: dict[str, str] = {c: "handwritten" for c in user_svgs}
    quality_reports: list[dict] = []

    for ch, png_path in gen_pngs.items():
        gen_img = Image.open(png_path)
        ref_img = render_content_glyph(ch, ref_font, size=96)
        report = score_generated_glyph(ch, gen_img, ref_img, size=96)
        quality_reports.append(report.to_dict())
        all_svgs[ch] = raster_to_svg_string(gen_img, morph_delta=morph_delta)
        sources[ch] = "ai_generated"

    meta = FontMetadata(
        family_name=args.family_name,
        family_name_ja=args.family_name_ja,
        proportional_padding=args.padding,
    )
    out_dir = Path(args.output_dir)
    ttf_path, woff2_path = build_font_from_svgs(
        glyph_svgs=all_svgs,
        output_dir=out_dir,
        meta=meta,
        stem=args.stem,
    )
    bundle_path = create_review_bundle(
        output_zip=out_dir / "review_bundle.zip",
        ttf_path=ttf_path,
        woff2_path=woff2_path,
        glyph_svgs=all_svgs,
        quality_reports=quality_reports,
        sources=sources,
        meta=meta,
    )
    print(f"[TegakiAI] Built TTF:    {ttf_path}")
    print(f"[TegakiAI] Built WOFF2:  {woff2_path}")
    print(f"[TegakiAI] Review ZIP:   {bundle_path}")


def cmd_patch(args: argparse.Namespace) -> None:
    ttf_path, woff2_path, patched = apply_patch_bundle(
        base_review_zip=Path(args.review_zip),
        patch_zip=Path(args.patch_zip),
        output_dir=Path(args.output_dir),
        stem=args.stem,
    )
    print(f"[TegakiAI] Patched {len(patched)} glyphs -> {ttf_path} & {woff2_path}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="tegaki-font")
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", help="Vectorize & build proportional TTF/WOFF2 + review_bundle.zip")
    p_build.add_argument("--dataset-zip", required=True)
    p_build.add_argument("--generated-dir", required=True)
    p_build.add_argument("--work-dir", default="./work")
    p_build.add_argument("--output-dir", default="./output")
    p_build.add_argument("--ref-font", default=None)
    p_build.add_argument("--family-name", default="TegakiAI Font")
    p_build.add_argument("--family-name-ja", default="手書きAIフォント")
    p_build.add_argument("--stem", default="MyHandwritingFont")
    p_build.add_argument("--padding", type=float, default=1.0)
    p_build.set_defaults(func=cmd_build)

    p_patch = sub.add_parser("patch", help="Apply redrawn patch_bundle.zip and rebuild TTF/WOFF2")
    p_patch.add_argument("--review-zip", required=True)
    p_patch.add_argument("--patch-zip", required=True)
    p_patch.add_argument("--output-dir", default="./output")
    p_patch.add_argument("--stem", default="MyHandwritingFont_final")
    p_patch.set_defaults(func=cmd_patch)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
