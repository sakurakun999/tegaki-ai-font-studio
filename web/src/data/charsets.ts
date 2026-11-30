import coreData from "@shared/charset/core_chars.json";
import sampleKanjiData from "@shared/charset/sample_kanji_90.json";
import type { CharEntry, CharGroup } from "../types/glyph";

export const CORE_GROUPS: CharGroup[] = [
  ...(coreData.groups as CharGroup[]),
  {
    id: "sample_kanji",
    label: "代表漢字 (90字)",
    count: sampleKanjiData.count,
    chars: sampleKanjiData.chars as CharEntry[],
  },
];

export const ALL_STUDIO_CHARS: CharEntry[] = CORE_GROUPS.flatMap((g) => g.chars);

export function charToCodepointHex(char: string): string {
  return char.codePointAt(0)!.toString(16).toUpperCase().padStart(4, "0");
}
