/** 打包時設備圖的描述依廠牌分檔：分開載入後，每個型號找到的要與整份一起時是同一行。 */
import { describe, expect, it } from "vitest";
import { finder, parseCatalog } from "../catalog";
import { loadPlates, platesReady } from "../index";
import raw from "../models.txt?raw";
import { splitPlates, wordOf } from "../shards";
import { loadLibrary } from "./library";

describe("drawing data per maker", () => {
  const s = splitPlates(raw), parts = s.common.split("\n").filter((l) => l.startsWith("@")).join("\n");
  it("finds the same line for every model as the whole file does", () => {
    const ALL = parseCatalog(raw), common = parseCatalog(s.common);
    for (const sized of [true, false]) {
      const has = (e: { size: string }) => !!e.size === sized, whole = finder(ALL.filter(has)), own = new Map<string, ReturnType<typeof finder>>(), none = finder(common.filter(has));
      const of = (word: string) => {
        const id = s.words[word];
        if (!id) return none;
        if (!own.has(id)) own.set(id, finder([...common, ...parseCatalog(`${parts}\n${s.files[id]}`)].filter(has)));
        return own.get(id)!;
      };
      const odd = loadLibrary().map((m) => `${m.manufacturer} ${m.model}`).filter((n) => { const a = whole(n), b = of(wordOf(n))(n); return a?.size !== b?.size || a?.look !== b?.look || a?.front !== b?.front || a?.rear !== b?.rear; });
      expect(odd).toEqual([]);
    }
  });
  it("keeps the file every page needs small, and no line gets lost", () => {
    expect(s.common.length).toBeLessThan(200_000);
    expect(Object.keys(s.files).length).toBeLessThan(120);
    const lines = (t: string) => t.split("\n").filter((l) => l.trim() && !l.startsWith("#")).flatMap((l) => { const m = /^\{([^}]*)\}(\s.*)$/.exec(l); return m ? m[1].split(",").map((x) => x + m[2]) : [l]; });
    expect([...lines(s.common), ...Object.values(s.files).flatMap(lines)].sort()).toEqual(lines(raw).sort());
    for (const k of Object.keys(s.files)) expect(k).toMatch(/^[a-z0-9-]+$/);
  });
  it("needs no loading when the whole file is there", async () => {
    expect(platesReady("Cisco")).toBe(true); await expect(loadPlates("Cisco")).resolves.toBeUndefined();
  });
});
