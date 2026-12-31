/** 打包時設備圖的描述依廠牌分檔：分開載入後，每個型號找到的要與整份一起時是同一行。 */
import { afterEach, describe, expect, it, vi } from "vitest";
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

describe("loading makers one after another, as the built site does", () => {
  afterEach(() => { vi.doUnmock("../plateLines"); vi.doUnmock("../catalog"); vi.resetModules(); });
  it("indexes only the maker that arrives, keeps the pictures already drawn, and finds the same lines", async () => {
    const { common, words, files } = splitPlates(raw), sizes: number[] = [];
    vi.resetModules();
    vi.doMock("../plateLines", () => ({ COMMON: common, WORDS: words, FILES: Object.fromEntries(Object.entries(files).map(([k, v]) => [k, () => Promise.resolve({ default: v })])) }));
    vi.doMock("../catalog", async (org) => { const c = await org<typeof import("../catalog")>(); return { ...c, finder: (e: Parameters<typeof c.finder>[0]) => { sizes.push(e.length); return c.finder(e); } }; });
    const f = await import("../index"), lib = loadLibrary(), pick = (maker: string) => lib.filter((m) => m.manufacturer === maker && m.u_height >= 1).slice(0, 40);
    const cisco = pick("Cisco");
    expect(f.platesReady("Cisco")).toBe(false);
    expect(cisco.some((m) => f.isDrawn(m))).toBe(false);                                         // 還沒載入時問過，載入後也要找得到
    await f.loadPlates("Cisco");
    expect(f.platesReady("Cisco")).toBe(true);
    const before = cisco.map((m) => f.plateOf(m, "front", "real"));
    sizes.length = 0;
    for (const maker of ["HPE", "Dell", "Synology"]) await f.loadPlates(maker);
    const own = ["HPE", "Dell", "Synology"].reduce((a, k) => a + parseCatalog(files[words[wordOf(k)]]).length, 0), shared = parseCatalog(common).length;
    expect(sizes.reduce((a, n) => a + n, 0)).toBeLessThanOrEqual(own + 6 * shared);
    cisco.forEach((m, i) => expect(f.plateOf(m, "front", "real"), m.model).toBe(before[i]));
    const { finder: find } = await vi.importActual<typeof import("../catalog")>("../catalog"), whole = parseCatalog(raw), sized = find(whole.filter((e) => e.size)), faces = find(whole.filter((e) => !e.size));
    for (const maker of ["Cisco", "HPE", "Dell", "Synology"]) for (const m of pick(maker)) { const n = `${m.manufacturer} ${m.model}`; if (!sized(n) || !/^\d+U$/.test(sized(n)!.size)) expect(f.isDrawn(m), n).toBe(!!sized(n) || !!faces(n)); }
  });
});
