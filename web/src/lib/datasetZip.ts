import JSZip from "jszip";
import { charToCodepointHex } from "../data/charsets";
import { strokesToPngBlob } from "./strokeEngine";
import type { GlyphRecord, QualityReport, ReviewBundle } from "../types/glyph";

export async function exportDatasetZip(
  glyphs: Record<string, GlyphRecord>,
  fontName: string
): Promise<Blob> {
  const zip = new JSZip();
  const entries = Object.values(glyphs).filter((g) => g.strokes.length > 0);

  const manifest = {
    version: "1.0",
    fontName,
    createdAt: new Date().toISOString(),
    count: entries.length,
    chars: entries.map((e) => e.char),
  };
  zip.file("manifest.json", JSON.stringify(manifest, null, 2));

  const svgFolder = zip.folder("svgs")!;
  const pngFolder = zip.folder("pngs")!;

  for (const rec of entries) {
    const hex = charToCodepointHex(rec.char);
    svgFolder.file(`U+${hex}.svg`, rec.svg);
    const pngBlob = await strokesToPngBlob(rec.strokes, 256);
    pngFolder.file(`U+${hex}.png`, pngBlob);
  }

  return zip.generateAsync({ type: "blob" });
}

export async function importReviewBundleZip(file: File | Blob): Promise<ReviewBundle> {
  const zip = await JSZip.loadAsync(file);
  const manifestFile = zip.file("manifest.json");
  if (!manifestFile) {
    throw new Error("review_bundle.zip に manifest.json が見つかりません");
  }
  const manifest = JSON.parse(await manifestFile.async("string"));

  const ttfEntry = zip.file(manifest.ttfFile);
  if (!ttfEntry) {
    throw new Error(`TTFファイル (${manifest.ttfFile}) が見つかりません`);
  }
  const ttfBlob = await ttfEntry.async("blob");
  const woff2Entry = manifest.woff2File ? zip.file(manifest.woff2File) : null;
  const woff2Blob = woff2Entry ? await woff2Entry.async("blob") : null;

  const svgs: Record<string, string> = {};
  const svgPaths = Object.keys(zip.files).filter(
    (p) => p.startsWith("svgs/U+") && p.endsWith(".svg")
  );
  for (const path of svgPaths) {
    const hex = path.slice("svgs/U+".length, -".svg".length);
    const ch = String.fromCodePoint(parseInt(hex, 16));
    svgs[ch] = await zip.files[path].async("string");
  }

  return {
    fontFamily: manifest.fontFamily || "MyTegakiFont",
    fontFamilyJa: manifest.fontFamilyJa || "マイ手書きフォント",
    ttfBlob,
    woff2Blob,
    glyphCount: manifest.glyphCount || Object.keys(svgs).length,
    sources: manifest.sources || {},
    qualityReports: (manifest.qualityReports || []) as QualityReport[],
    svgs,
  };
}

export async function exportPatchBundleZip(
  redrawnSvgs: Record<string, string>
): Promise<Blob> {
  const zip = new JSZip();
  const chars = Object.keys(redrawnSvgs);
  zip.file(
    "patch_manifest.json",
    JSON.stringify(
      {
        version: "1.0",
        patchedAt: new Date().toISOString(),
        count: chars.length,
        chars,
      },
      null,
      2
    )
  );
  const svgFolder = zip.folder("svgs")!;
  for (const [ch, svg] of Object.entries(redrawnSvgs)) {
    svgFolder.file(`U+${charToCodepointHex(ch)}.svg`, svg);
  }
  return zip.generateAsync({ type: "blob" });
}

export function triggerDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
