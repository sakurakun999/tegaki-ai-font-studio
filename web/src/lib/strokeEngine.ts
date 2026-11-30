import getStroke from "perfect-freehand";
import type { Stroke } from "../types/glyph";

export const BALLPOINT_PRESET = {
  thinning: 0.35,
  smoothing: 0.65,
  streamline: 0.55,
  easing: (t: number) => t,
  start: { taper: 0, cap: true },
  end: { taper: 0, cap: true },
  simulatePressure: false,
};

function getSvgPathFromPolygon(points: number[][]): string {
  if (!points.length) return "";
  const d: string[] = [];
  const [first, ...rest] = points;
  d.push(`M ${first[0].toFixed(1)} ${first[1].toFixed(1)}`);
  for (let i = 0; i < rest.length; i++) {
    const p0 = i === 0 ? first : rest[i - 1];
    const p1 = rest[i];
    const mx = ((p0[0] + p1[0]) / 2).toFixed(1);
    const my = ((p0[1] + p1[1]) / 2).toFixed(1);
    d.push(`Q ${p0[0].toFixed(1)} ${p0[1].toFixed(1)} ${mx} ${my}`);
  }
  d.push("Z");
  return d.join(" ");
}

export function strokeToPathData(stroke: Stroke): string {
  if (!stroke.points.length) return "";
  const hasRealPressure = stroke.points.some(
    (p) => p.pressure > 0 && p.pressure !== 0.5
  );
  const input = stroke.points.map((p) => [p.x, p.y, p.pressure || 0.5]);
  const outline = getStroke(input, {
    ...BALLPOINT_PRESET,
    size: stroke.size,
    simulatePressure: !hasRealPressure,
  });
  return getSvgPathFromPolygon(outline);
}

export function strokesToSvg(strokes: Stroke[]): string {
  const paths = strokes
    .map((s) => strokeToPathData(s))
    .filter(Boolean)
    .map((d) => `<path d="${d}" fill="#000000"/>`)
    .join("");
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000">${paths}</svg>`;
}

export async function strokesToPngBlob(
  strokes: Stroke[],
  size = 256
): Promise<Blob> {
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, size, size);

  const scale = size / 1000;
  ctx.save();
  ctx.scale(scale, scale);
  ctx.fillStyle = "#000000";
  for (const stroke of strokes) {
    const d = strokeToPathData(stroke);
    if (d) {
      ctx.fill(new Path2D(d));
    }
  }
  ctx.restore();

  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error("Failed to encode PNG blob"));
    }, "image/png");
  });
}
