export interface StrokePoint {
  x: number; // 0..1000 normalized canvas space
  y: number; // 0..1000 normalized canvas space
  pressure: number; // 0..1
}

export interface Stroke {
  points: StrokePoint[];
  size: number; // Base pen size in 1000-unit canvas space (default ~42)
}

export interface GlyphRecord {
  char: string;
  strokes: Stroke[];
  svg: string;
  updatedAt: number;
}

export interface CharEntry {
  char: string;
  codepoint: string;
  category: string;
  guide: "cjk" | "latin" | "symbol";
  tag?: string;
}

export interface CharGroup {
  id: string;
  label: string;
  count: number;
  chars: CharEntry[];
}

export interface QualityReport {
  char: string;
  anomaly_score: number;
  ink_ratio?: number;
  ref_ink_ratio?: number;
  structural_dice?: number;
  speckle_count?: number;
  edge_clipping?: boolean;
  reasons: string[];
}

export interface ReviewBundle {
  fontFamily: string;
  fontFamilyJa: string;
  ttfBlob: Blob;
  woff2Blob: Blob | null;
  glyphCount: number;
  sources: Record<string, string>;
  qualityReports: QualityReport[];
  svgs: Record<string, string>;
}
