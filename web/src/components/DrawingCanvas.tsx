import React, { useRef, useState } from "react";
import { Undo2, Redo2, Trash2, PenTool, Eye, EyeOff } from "lucide-react";
import { strokeToPathData } from "../lib/strokeEngine";
import type { Stroke, StrokePoint } from "../types/glyph";

interface DrawingCanvasProps {
  char: string;
  guide: "cjk" | "latin" | "symbol";
  strokes: Stroke[];
  onChange: (strokes: Stroke[]) => void;
  penSize: number;
  onPenSizeChange: (size: number) => void;
  penOnly: boolean;
  onPenOnlyChange: (v: boolean) => void;
}

export const DrawingCanvas: React.FC<DrawingCanvasProps> = ({
  char,
  guide,
  strokes,
  onChange,
  penSize,
  onPenSizeChange,
  penOnly,
  onPenOnlyChange,
}) => {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [activeStroke, setActiveStroke] = useState<Stroke | null>(null);
  const [redoStack, setRedoStack] = useState<Stroke[]>([]);
  const [showGuide, setShowGuide] = useState(true);
  const activePointerId = useRef<number | null>(null);

  const getNormalizedPoint = (e: React.PointerEvent<SVGSVGElement>): StrokePoint => {
    const rect = svgRef.current!.getBoundingClientRect();
    const x = Math.max(0, Math.min(1000, ((e.clientX - rect.left) / rect.width) * 1000));
    const y = Math.max(0, Math.min(1000, ((e.clientY - rect.top) / rect.height) * 1000));
    return { x, y, pressure: e.pressure || 0.5 };
  };

  const handlePointerDown = (e: React.PointerEvent<SVGSVGElement>) => {
    if (penOnly && e.pointerType === "touch") return;
    if (activePointerId.current !== null) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    activePointerId.current = e.pointerId;
    const pt = getNormalizedPoint(e);
    setActiveStroke({ points: [pt], size: penSize });
    setRedoStack([]);
  };

  const handlePointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (activePointerId.current !== e.pointerId || !activeStroke) return;
    const pt = getNormalizedPoint(e);
    setActiveStroke((prev) =>
      prev ? { ...prev, points: [...prev.points, pt] } : null
    );
  };

  const finishStroke = (e: React.PointerEvent<SVGSVGElement>) => {
    if (activePointerId.current !== e.pointerId) return;
    activePointerId.current = null;
    if (activeStroke && activeStroke.points.length > 0) {
      onChange([...strokes, activeStroke]);
    }
    setActiveStroke(null);
  };

  const handleUndo = () => {
    if (!strokes.length) return;
    const last = strokes[strokes.length - 1];
    setRedoStack((r) => [last, ...r]);
    onChange(strokes.slice(0, -1));
  };

  const handleRedo = () => {
    if (!redoStack.length) return;
    const [next, ...rest] = redoStack;
    setRedoStack(rest);
    onChange([...strokes, next]);
  };

  const handleClear = () => {
    if (!strokes.length) return;
    setRedoStack([]);
    onChange([]);
  };

  const allStrokes = activeStroke ? [...strokes, activeStroke] : strokes;

  return (
    <div className="canvas-wrapper">
      <div className="canvas-toolbar">
        <div className="toolbar-group">
          <button
            type="button"
            className="icon-btn"
            onClick={handleUndo}
            disabled={!strokes.length}
            title="1画戻す"
          >
            <Undo2 size={18} />
            <span>戻す</span>
          </button>
          <button
            type="button"
            className="icon-btn"
            onClick={handleRedo}
            disabled={!redoStack.length}
            title="やり直す"
          >
            <Redo2 size={18} />
          </button>
          <button
            type="button"
            className="icon-btn danger"
            onClick={handleClear}
            disabled={!strokes.length}
            title="全消去"
          >
            <Trash2 size={18} />
            <span>消去</span>
          </button>
        </div>

        <div className="toolbar-group">
          <label className="slider-label">
            <span>太さ</span>
            <input
              type="range"
              min={20}
              max={76}
              value={penSize}
              onChange={(e) => onPenSizeChange(Number(e.target.value))}
            />
          </label>
          <button
            type="button"
            className={`toggle-btn ${showGuide ? "active" : ""}`}
            onClick={() => setShowGuide((v) => !v)}
            title="日本語新字体お手本ガイドの表示切替"
          >
            {showGuide ? <Eye size={16} /> : <EyeOff size={16} />}
            <span>お手本</span>
          </button>
          <button
            type="button"
            className={`toggle-btn ${penOnly ? "active" : ""}`}
            onClick={() => onPenOnlyChange(!penOnly)}
            title="Apple Pencilのみ描画（指の誤タッチ防止）"
          >
            <PenTool size={16} />
            <span>Pencilのみ</span>
          </button>
        </div>
      </div>

      <div className="canvas-stage">
        <svg
          ref={svgRef}
          viewBox="0 0 1000 1000"
          className="drawing-svg"
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={finishStroke}
          onPointerCancel={finishStroke}
        >
          {/* Outer margin box */}
          <rect
            x="90"
            y="90"
            width="820"
            height="820"
            fill="none"
            stroke="#e2e8f0"
            strokeWidth="3"
            strokeDasharray="14 10"
          />
          {/* Center crosshairs */}
          <line x1="500" y1="0" x2="500" y2="1000" stroke="#e2e8f0" strokeWidth="2" />
          <line x1="0" y1="500" x2="1000" y2="500" stroke="#e2e8f0" strokeWidth="2" />
          {/* Latin baseline & x-height guides */}
          {guide === "latin" && (
            <>
              <line x1="0" y1="360" x2="1000" y2="360" stroke="#c7d2fe" strokeWidth="2" strokeDasharray="8 8" />
              <line x1="0" y1="780" x2="1000" y2="780" stroke="#818cf8" strokeWidth="3" strokeDasharray="10 6" />
            </>
          )}
          {/* Noto Sans JP Shinjitai template watermark */}
          {showGuide && (
            <text
              x="500"
              y="525"
              textAnchor="middle"
              dominantBaseline="central"
              fontFamily="'Noto Sans JP', sans-serif"
              fontSize="740"
              fill="#cbd5e1"
              opacity="0.38"
              style={{ userSelect: "none", pointerEvents: "none" }}
            >
              {char}
            </text>
          )}
          {/* User strokes */}
          {allStrokes.map((s, idx) => (
            <path key={idx} d={strokeToPathData(s)} fill="#0f172a" />
          ))}
        </svg>
      </div>
    </div>
  );
};
