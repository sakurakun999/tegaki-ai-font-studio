"""Charset loading and radical/stroke-based style reference matching."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


def default_charset_dir() -> Path:
    """Resolve the shared/charset directory relative to the repo root."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "shared" / "charset"
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError("Could not locate shared/charset directory")


@dataclass(frozen=True)
class KanjiInfo:
    char: str
    codepoint: str
    strokes: int
    grade: int
    freq: int
    radicals: tuple[str, ...]


def load_core_chars(charset_dir: Path | None = None) -> list[dict]:
    base = charset_dir or default_charset_dir()
    data = json.loads((base / "core_chars.json").read_text(encoding="utf-8"))
    return data["chars"]


def load_sample_kanji(charset_dir: Path | None = None) -> list[dict]:
    base = charset_dir or default_charset_dir()
    data = json.loads((base / "sample_kanji_90.json").read_text(encoding="utf-8"))
    return data["chars"]


def load_joyo_kanji(charset_dir: Path | None = None) -> list[KanjiInfo]:
    base = charset_dir or default_charset_dir()
    data = json.loads((base / "joyo_kanji_2136.json").read_text(encoding="utf-8"))
    return [
        KanjiInfo(
            char=item["char"],
            codepoint=item["codepoint"],
            strokes=int(item["strokes"]),
            grade=int(item["grade"]),
            freq=int(item["freq"]),
            radicals=tuple(item.get("radicals") or ()),
        )
        for item in data["chars"]
    ]


class StyleReferenceMatcher:
    """Selects the best user-handwritten kanji references for a target kanji.

    Uses Jaccard similarity on shared radicals/components plus stroke-count proximity
    so complex kanji borrow stroke style from similarly structured handwritten kanji.
    """

    def __init__(self, joyo_list: Iterable[KanjiInfo], available_refs: Iterable[str]):
        self._info: dict[str, KanjiInfo] = {k.char: k for k in joyo_list}
        self._refs: list[str] = [c for c in available_refs if c in self._info]
        if not self._refs:
            self._refs = list(available_refs)

    def match(self, target_char: str, top_k: int = 3) -> list[str]:
        if not self._refs:
            return []
        target = self._info.get(target_char)
        if target is None:
            return self._refs[:top_k]

        target_rads = set(target.radicals)
        scored: list[tuple[float, str]] = []
        for ref_char in self._refs:
            if ref_char == target_char:
                continue
            ref = self._info.get(ref_char)
            if ref is None:
                scored.append((0.0, ref_char))
                continue
            ref_rads = set(ref.radicals)
            if target_rads and ref_rads:
                inter = len(target_rads & ref_rads)
                union = len(target_rads | ref_rads)
                rad_sim = inter / union
            else:
                rad_sim = 0.0
            stroke_sim = 1.0 / (1.0 + abs(target.strokes - ref.strokes) / 4.0)
            score = 0.65 * rad_sim + 0.35 * stroke_sim
            scored.append((score, ref_char))

        scored.sort(key=lambda x: (-x[0], x[1]))
        return [c for _, c in scored[:top_k]]
