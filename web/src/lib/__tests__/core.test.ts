import { describe, expect, it } from "vitest";
import { ALL_STUDIO_CHARS, CORE_GROUPS, charToCodepointHex } from "../../data/charsets";
import { strokesToSvg, strokeToPathData } from "../strokeEngine";
import { exportPatchBundleZip } from "../datasetZip";

describe("TegakiAI Web Studio core", () => {
  it("loads core chars + 90 sample kanji without duplicates", () => {
    expect(CORE_GROUPS.length).toBeGreaterThanOrEqual(6);
    expect(ALL_STUDIO_CHARS.length).toBeGreaterThanOrEqual(350);
    const unique = new Set(ALL_STUDIO_CHARS.map((c) => c.char));
    expect(unique.size).toBe(ALL_STUDIO_CHARS.length);
  });

  it("generates closed SVG path from pressure-sensitive stroke", () => {
    const d = strokeToPathData({
      size: 42,
      points: [
        { x: 200, y: 200, pressure: 0.4 },
        { x: 500, y: 220, pressure: 0.7 },
        { x: 800, y: 210, pressure: 0.5 },
      ],
    });
    expect(d.startsWith("M ")).toBe(true);
    expect(d.endsWith("Z")).toBe(true);

    const svg = strokesToSvg([
      {
        size: 42,
        points: [
          { x: 200, y: 200, pressure: 0.5 },
          { x: 800, y: 800, pressure: 0.6 },
        ],
      },
    ]);
    expect(svg).toContain('viewBox="0 0 1000 1000"');
    expect(svg).toContain("<path ");
  });

  it("formats Unicode codepoint hex and exports patch_bundle.zip", async () => {
    expect(charToCodepointHex("永")).toBe("6C38");
    const blob = await exportPatchBundleZip({
      永: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000"></svg>',
    });
    expect(blob.size).toBeGreaterThan(50);
  });
});
