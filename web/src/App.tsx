import React, { useEffect, useState } from "react";
import { PenLine, Sparkles } from "lucide-react";
import { loadAllGlyphs, saveGlyph } from "./lib/storage";
import { StudioMode } from "./components/StudioMode";
import { ReviewMode } from "./components/ReviewMode";
import type { GlyphRecord } from "./types/glyph";

export const App: React.FC = () => {
  const [tab, setTab] = useState<"studio" | "review">("studio");
  const [glyphs, setGlyphs] = useState<Record<string, GlyphRecord>>({});

  useEffect(() => {
    loadAllGlyphs().then(setGlyphs).catch(console.error);
  }, []);

  const handleSaveGlyph = (record: GlyphRecord) => {
    setGlyphs((prev) => ({ ...prev, [record.char]: record }));
    saveGlyph(record).catch(console.error);
  };

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="brand">
          <span className="brand-dot" />
          <h1>TegakiAI Font Studio</h1>
          <span className="subtitle">日本語新字体対応 AI手書きフォント制作</span>
        </div>
        <nav className="mode-switch">
          <button
            type="button"
            className={`mode-btn ${tab === "studio" ? "active" : ""}`}
            onClick={() => setTab("studio")}
          >
            <PenLine size={16} />
            <span>1. 手書き入力</span>
          </button>
          <button
            type="button"
            className={`mode-btn ${tab === "review" ? "active" : ""}`}
            onClick={() => setTab("review")}
          >
            <Sparkles size={16} />
            <span>2. AI生成チェック &amp; 描き直し</span>
          </button>
        </nav>
      </header>

      <main className="app-main">
        {tab === "studio" ? (
          <StudioMode glyphs={glyphs} onSaveGlyph={handleSaveGlyph} />
        ) : (
          <ReviewMode />
        )}
      </main>
    </div>
  );
};
