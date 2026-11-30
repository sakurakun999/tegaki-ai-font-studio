import { openDB, type IDBPDatabase } from "idb";
import type { GlyphRecord } from "../types/glyph";

const DB_NAME = "tegaki-ai-font-studio";
const DB_VERSION = 1;
const STORE_GLYPHS = "glyphs";

let dbPromise: Promise<IDBPDatabase> | null = null;

function getDb() {
  if (!dbPromise) {
    dbPromise = openDB(DB_NAME, DB_VERSION, {
      upgrade(db) {
        if (!db.objectStoreNames.contains(STORE_GLYPHS)) {
          db.createObjectStore(STORE_GLYPHS, { keyPath: "char" });
        }
      },
    });
  }
  return dbPromise;
}

export async function loadAllGlyphs(): Promise<Record<string, GlyphRecord>> {
  const db = await getDb();
  const rows = (await db.getAll(STORE_GLYPHS)) as GlyphRecord[];
  const map: Record<string, GlyphRecord> = {};
  for (const r of rows) {
    map[r.char] = r;
  }
  return map;
}

export async function saveGlyph(record: GlyphRecord): Promise<void> {
  const db = await getDb();
  await db.put(STORE_GLYPHS, record);
}

export async function deleteGlyph(char: string): Promise<void> {
  const db = await getDb();
  await db.delete(STORE_GLYPHS, char);
}

export async function clearAllGlyphs(): Promise<void> {
  const db = await getDb();
  await db.clear(STORE_GLYPHS);
}
