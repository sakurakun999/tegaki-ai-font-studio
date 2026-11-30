import React, { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, Download, SkipForward } from "lucide-react";
import { ALL_STUDIO_CHARS, CORE_GROUPS } from "../data/charsets";
import { strokesToSvg } from "../lib/strokeEngine";
import { exportDatasetZip, triggerDownload } from "../lib/datasetZip";
import { DrawingCanvas } from "./DrawingCanvas";
import type { GlyphRecord, Stroke } from "../types/glyph";

interface StudioModeProps {
  glyphs: Record<string, GlyphRecord>;
  onSaveGlyph: (record: GlyphRecord) => void;
}

export const StudioMode: React.FC<StudioModeProps> = ({ glyphs, onSaveGlyph }) => {
  const [activeGroupId, setActiveGroupId] = useState(CORE_GROUPS[0].id);
  const [selectedChar, setSelectedChar] = useState(CORE_GROUPS[0].chars[0].char);
  const [penSize, setPenSize] = useState(42);
  const [penOnly, setPenOnly] = useState(false);
  const [fontName, setFontName] = useState("MyTegakiFont");
  const [previewText, setPreviewText] = useState("あいうえお、日本語の手書きフォント！永海直骨");
  const [exporting, setExporting] = useState(false);

  const activeGroup = useMemo(
    () => CORE_GROUPS.find((g) => g.id === activeGroupId) || CORE_GROUPS[0],
    [activeGroupId]
  );

  const currentEntry = useMemo(
    () =>
      ALL_STUDIO_CHARS.find((c) => c.char === selectedChar) ||
      activeGroup.chars[0],
    [selectedChar, activeGroup]
  );

  const currentIndex = activeGroup.chars.findIndex((c) => c.char === currentEntry.char);
  const completedCount = useMemo(
    () =>
      ALL_STUDIO_CHARS.filter((c) => (glyphs[c.char]?.strokes.length ?? 0) > 0).length,
    [glyphs]
  );

  const handleStrokesChange = (strokes: Stroke[]) => {
    onSaveGlyph({
      char: currentEntry.char,
      strokes,
      svg: strokesToSvg(strokes),
      updatedAt: Date.now(),
    });
  };

  const goOffset = (delta: number) => {
    const nextIdx = currentIndex + delta;
    if (nextIdx >= 0 && nextIdx < activeGroup.chars.length) {
      setSelectedChar(activeGroup.chars[nextIdx].char);
    }
  };

  const jumpToNextUndrawn = () => {
    const next = ALL_STUDIO_CHARS.find((c) => !(glyphs[c.char]?.strokes.length));
    if (next) {
      setActiveGroupId(next.category);
      setSelectedChar(next.char);
    }
  };

  const handleExport = async () => {
    setExporting(true);
    try {
      const blob = await exportDatasetZip(glyphs, fontName);
      triggerDownload(blob, "dataset.zip");
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="studio-layout">
      <div className="progress-banner">
        <div>
          <strong>進捗: {completedCount} / {ALL_STUDIO_CHARS.length} 文字</strong>
          <span className="muted">（IndexedDBへ自動保存中）</span>
        </div>
        <div className="progress-actions">
          <button type="button" className="btn secondary" onClick={jumpToNextUndrawn}>
            <SkipForward size={16} />
            <span>次の未入力へ</span>
          </button>
          <input
            type="text"
            className="font-name-input"
            value={fontName}
            onChange={(e) => setFontName(e.target.value)}
            placeholder="フォント名 (英数字)"
          />
          <button
            type="button"
            className="btn primary"
            onClick={handleExport}
            disabled={exporting || completedCount === 0}
          >
            <Download size={16} />
            <span>{exporting ? "書き出し中..." : "dataset.zip 書き出し"}</span>
          </button>
        </div>
      </div>

      <div className="category-tabs">
        {CORE_GROUPS.map((g) => {
          const done = g.chars.filter((c) => (glyphs[c.char]?.strokes.length ?? 0) > 0).length;
          return (
            <button
              key={g.id}
              type="button"
              className={`cat-tab ${g.id === activeGroup.id ? "active" : ""}`}
              onClick={() => {
                setActiveGroupId(g.id);
                setSelectedChar(g.chars[0].char);
              }}
            >
              <span>{g.label}</span>
              <span className="badge">
                {done}/{g.count}
              </span>
            </button>
          );
        })}
      </div>

      <div className="studio-main">
        <div className="studio-left">
          <div className="char-header">
            <div className="char-title">
              <span className="big-char">{currentEntry.char}</span>
              <div>
                <div className="codepoint">{currentEntry.codepoint}</div>
                {currentEntry.tag && <div className="tag-pill">{currentEntry.tag}</div>}
              </div>
            </div>
            <div className="nav-buttons">
              <button
                type="button"
                className="btn secondary"
                onClick={() => goOffset(-1)}
                disabled={currentIndex <= 0}
              >
                <ChevronLeft size={18} />
                <span>前へ</span>
              </button>
              <button
                type="button"
                className="btn primary"
                onClick={() => goOffset(1)}
                disabled={currentIndex >= activeGroup.chars.length - 1}
              >
                <span>次へ</span>
                <ChevronRight size={18} />
              </button>
            </div>
          </div>

          <DrawingCanvas
            char={currentEntry.char}
            guide={currentEntry.guide}
            strokes={glyphs[currentEntry.char]?.strokes || []}
            onChange={handleStrokesChange}
            penSize={penSize}
            onPenSizeChange={setPenSize}
            penOnly={penOnly}
            onPenOnlyChange={setPenOnly}
          />
        </div>

        <div className="studio-right">
          <div className="panel-card">
            <h3>文字一覧（タップで切替）</h3>
            <div className="char-grid">
              {activeGroup.chars.map((c) => {
                const rec = glyphs[c.char];
                const drawn = (rec?.strokes.length ?? 0) > 0;
                return (
                  <button
                    key={c.char}
                    type="button"
                    className={`char-cell ${c.char === currentEntry.char ? "selected" : ""} ${
                      drawn ? "done" : ""
                    }`}
                    onClick={() => setSelectedChar(c.char)}
                  >
                    {drawn && rec?.svg ? (
                      <span
                        className="mini-svg"
                        dangerouslySetInnerHTML={{ __html: rec.svg }}
                      />
                    ) : (
                      <span>{c.char}</span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="panel-card">
            <h3>手書きリアルタイム試し打ち</h3>
            <input
              type="text"
              className="preview-input"
              value={previewText}
              onChange={(e) => setPreviewText(e.target.value)}
            />
            <div className="inline-svg-preview">
              {Array.from(previewText).map((ch, i) => {
                const rec = glyphs[ch];
                if (rec && rec.strokes.length > 0) {
                  return (
                    <span
                      key={i}
                      className="preview-glyph-svg"
                      dangerouslySetInnerHTML={{ __html: rec.svg }}
                    />
                  );
                }
                return (
                  <span key={i} className="preview-glyph-fallback">
                    {ch}
                  </span>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
