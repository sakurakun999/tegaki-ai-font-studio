import React, { useEffect, useMemo, useState } from "react";
import { Upload, Download, AlertTriangle, CheckCircle2, X } from "lucide-react";
import {
  exportPatchBundleZip,
  importReviewBundleZip,
  triggerDownload,
} from "../lib/datasetZip";
import { strokesToSvg } from "../lib/strokeEngine";
import { DrawingCanvas } from "./DrawingCanvas";
import type { ReviewBundle, Stroke } from "../types/glyph";

export const ReviewMode: React.FC = () => {
  const [bundle, setBundle] = useState<ReviewBundle | null>(null);
  const [loadedFontName, setLoadedFontName] = useState<string | null>(null);
  const [sampleText, setSampleText] = useState(
    "吾輩は猫である。名前はまだ無い。日本語の手書きフォントで文章を試し打ちしてみましょう！2026年11月"
  );
  const [fontSize, setFontSize] = useState(32);
  const [filter, setFilter] = useState<"flagged" | "ai" | "patched" | "all">("flagged");
  const [search, setSearch] = useState("");
  const [editingChar, setEditingChar] = useState<string | null>(null);
  const [editStrokes, setEditStrokes] = useState<Stroke[]>([]);
  const [patchedSvgs, setPatchedSvgs] = useState<Record<string, string>>({});
  const [penSize, setPenSize] = useState(42);
  const [penOnly, setPenOnly] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!bundle) return;
    let active = true;
    const faceName = `TegakiPreview_${Date.now()}`;
    bundle.ttfBlob.arrayBuffer().then(async (buf) => {
      const face = new FontFace(faceName, buf);
      await face.load();
      if (active) {
        document.fonts.add(face);
        setLoadedFontName(faceName);
      }
    });
    return () => {
      active = false;
    };
  }, [bundle]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    try {
      const loaded = await importReviewBundleZip(file);
      setBundle(loaded);
      setPatchedSvgs({});
    } catch (err) {
      setError(err instanceof Error ? err.message : "読み込みに失敗しました");
    }
  };

  const reportMap = useMemo(() => {
    const m: Record<string, { score: number; reasons: string[] }> = {};
    if (!bundle) return m;
    for (const r of bundle.qualityReports) {
      m[r.char] = { score: r.anomaly_score, reasons: r.reasons };
    }
    return m;
  }, [bundle]);

  const displayChars = useMemo(() => {
    if (!bundle) return [];
    let chars = Object.keys(bundle.svgs);
    if (search.trim()) {
      const q = search.trim();
      chars = chars.filter((c) => q.includes(c));
    } else if (filter === "flagged") {
      chars = chars.filter((c) => (reportMap[c]?.score ?? 0) >= 0.25);
    } else if (filter === "ai") {
      chars = chars.filter((c) => bundle.sources[c] === "ai_generated");
    } else if (filter === "patched") {
      chars = chars.filter((c) => Boolean(patchedSvgs[c]));
    }
    return chars.sort((a, b) => (reportMap[b]?.score ?? 0) - (reportMap[a]?.score ?? 0));
  }, [bundle, filter, search, reportMap, patchedSvgs]);

  const handleSaveRedraw = () => {
    if (!editingChar) return;
    if (editStrokes.length > 0) {
      setPatchedSvgs((prev) => ({
        ...prev,
        [editingChar]: strokesToSvg(editStrokes),
      }));
    }
    setEditingChar(null);
    setEditStrokes([]);
  };

  const handleExportPatch = async () => {
    const blob = await exportPatchBundleZip(patchedSvgs);
    triggerDownload(blob, "patch_bundle.zip");
  };

  if (!bundle) {
    return (
      <div className="empty-review">
        <Upload size={44} />
        <h2>Colab で生成した <code>review_bundle.zip</code> を読み込む</h2>
        <p className="muted">
          AIが生成した常用漢字の品質スコアを確認し、実際のフォントで文章を試し打ちしながら、
          崩れた漢字だけをiPadで描き直せます。
        </p>
        <label className="btn primary upload-btn">
          <span>review_bundle.zip を選択</span>
          <input type="file" accept=".zip" onChange={handleUpload} hidden />
        </label>
        {error && <p className="error-text">{error}</p>}
      </div>
    );
  }

  return (
    <div className="review-layout">
      <div className="progress-banner">
        <div>
          <strong>{bundle.fontFamilyJa} ({bundle.fontFamily})</strong>
          <span className="muted"> — 全 {bundle.glyphCount} グリフ / 修正済み {Object.keys(patchedSvgs).length} 字</span>
        </div>
        <div className="progress-actions">
          <button
            type="button"
            className="btn primary"
            disabled={Object.keys(patchedSvgs).length === 0}
            onClick={handleExportPatch}
          >
            <Download size={16} />
            <span>patch_bundle.zip 書き出し ({Object.keys(patchedSvgs).length}字)</span>
          </button>
        </div>
      </div>

      <div className="panel-card">
        <div className="preview-header">
          <h3>実フォント試し打ちプレビュー</h3>
          <label className="slider-label">
            <span>サイズ {fontSize}px</span>
            <input
              type="range"
              min={18}
              max={64}
              value={fontSize}
              onChange={(e) => setFontSize(Number(e.target.value))}
            />
          </label>
        </div>
        <textarea
          className="font-test-area"
          rows={3}
          value={sampleText}
          onChange={(e) => setSampleText(e.target.value)}
          style={{
            fontFamily: loadedFontName ? `'${loadedFontName}', sans-serif` : "sans-serif",
            fontSize: `${fontSize}px`,
          }}
        />
      </div>

      <div className="review-controls">
        <div className="category-tabs">
          <button
            type="button"
            className={`cat-tab ${filter === "flagged" ? "active" : ""}`}
            onClick={() => setFilter("flagged")}
          >
            <AlertTriangle size={14} /> 要確認（異常スコア順）
          </button>
          <button
            type="button"
            className={`cat-tab ${filter === "ai" ? "active" : ""}`}
            onClick={() => setFilter("ai")}
          >
            AI生成すべて
          </button>
          <button
            type="button"
            className={`cat-tab ${filter === "patched" ? "active" : ""}`}
            onClick={() => setFilter("patched")}
          >
            <CheckCircle2 size={14} /> 描き直し済み ({Object.keys(patchedSvgs).length})
          </button>
          <button
            type="button"
            className={`cat-tab ${filter === "all" ? "active" : ""}`}
            onClick={() => setFilter("all")}
          >
            全グリフ
          </button>
        </div>
        <input
          type="text"
          className="search-input"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="文字で検索（例: 直骨海）"
        />
      </div>

      <div className="review-grid">
        {displayChars.slice(0, 180).map((ch) => {
          const info = reportMap[ch];
          const isPatched = Boolean(patchedSvgs[ch]);
          const svg = patchedSvgs[ch] || bundle.svgs[ch];
          return (
            <button
              key={ch}
              type="button"
              className={`review-card ${isPatched ? "patched" : ""}`}
              onClick={() => {
                setEditingChar(ch);
                setEditStrokes([]);
              }}
            >
              <div className="review-card-top">
                <span className="ref-char" title="Noto Sans JP お手本">
                  {ch}
                </span>
                {isPatched ? (
                  <span className="score-badge ok">修正済</span>
                ) : info && info.score >= 0.25 ? (
                  <span className="score-badge warn">{Math.round(info.score * 100)}%</span>
                ) : null}
              </div>
              <div
                className="review-glyph-svg"
                dangerouslySetInnerHTML={{ __html: svg }}
              />
            </button>
          );
        })}
      </div>

      {editingChar && (
        <div className="modal-backdrop">
          <div className="modal-box">
            <div className="modal-header">
              <h3>「{editingChar}」を描き直す（お手本: Noto Sans JP）</h3>
              <button
                type="button"
                className="icon-btn"
                onClick={() => setEditingChar(null)}
              >
                <X size={18} />
              </button>
            </div>
            <DrawingCanvas
              char={editingChar}
              guide="cjk"
              strokes={editStrokes}
              onChange={setEditStrokes}
              penSize={penSize}
              onPenSizeChange={setPenSize}
              penOnly={penOnly}
              onPenOnlyChange={setPenOnly}
            />
            <div className="modal-footer">
              <button
                type="button"
                className="btn secondary"
                onClick={() => setEditingChar(null)}
              >
                キャンセル
              </button>
              <button
                type="button"
                className="btn primary"
                disabled={!editStrokes.length}
                onClick={handleSaveRedraw}
              >
                この文字で差し替える
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
