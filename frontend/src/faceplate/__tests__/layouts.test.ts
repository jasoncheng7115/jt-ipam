import { describe, expect, it } from "vitest";
import raw from "../layouts.txt?raw";
import { layoutLabel, layoutOptions } from "@/composables/layoutLabel";
import { keyOf } from "../catalog";
import { ENTRIES, layoutsOf, plateOf, type PlateModel } from "../index";
import { locateDrives } from "../locate";

const none = { ports: [], power: [], outlets: [], bays: [] } as unknown as PlateModel["components"];
const LINES = raw.split("\n").filter((l) => l.trim() && !/^[#@]/.test(l)).map((l) => l.split(" ; ").map((x) => x.trim()));
/** 名稱裡的 {甲,乙} 展開 */
const names = (s: string): string[] => { const g = /\{([^}]*)\}/.exec(s); return g ? g[1].split(",").flatMap((x) => names(s.slice(0, g.index) + x + s.slice(g.index + g[0].length))) : [s]; };
const t = (k: string, a?: Record<string, unknown>) => (k.endsWith("layout_drives") ? `${a!.n} × ${a!.s}"` : `${k}${a ? ` ${Object.values(a)}` : ""}`);

describe("硬碟配置", () => {
  it("每一行寫得完整，代號存得進裝置，同一個型號同一面不重複", () => {
    const seen = new Set<string>();
    for (const l of LINES) {
      expect(l, l.join(" ; ")).toHaveLength(4);
      expect(["front", "rear"]).toContain(l[1]);
      expect(l[2]).toMatch(/^[A-Za-z0-9][A-Za-z0-9.+: -]{0,39}$/);
      for (const n of names(l[0])) { const k = `${n}|${l[1]}|${l[2]}`.toLowerCase(); expect(seen.has(k), k).toBe(false); seen.add(k); }
    }
  });
  it("畫出來的硬碟槽數量等於代號寫的數量", () => {
    const wrong: string[] = [];
    for (const l of LINES) for (const name of names(l[0]).filter((n) => !n.includes("*"))) {
      const cut = name.startsWith("Hewlett") ? 26 : name.indexOf(" "), m = { manufacturer: name.slice(0, cut), model: name.slice(cut + 1), components: none };
      // `=` 是 models.txt 畫的那一種：只看真的有畫的高度，別的高度會退回自動排圖，數量可能湊巧相符（R760 標 24 顆只畫了 16 顆）
      const size = l[3] === "=" ? /^(\d+)U/.exec(ENTRIES.find((e) => !e.match && keyOf(e.name) === keyOf(name))?.size ?? "") : null, us = size ? [+size[1]] : [1, 2, 3, 4, 5];
      for (const u of us) {
        const p = { ...m, u_height: u, layout: { [l[1]]: l[2] } };
        if (!plateOf({ ...p, layout: undefined }, "front", "line").bays.length && l[3] === "=") continue;
        const n = l[2].split("+").reduce((a, x) => a + (/^\d+x/.test(x) ? parseInt(x) : 0), 0), got = locateDrives(p).filter((d) => d.side === l[1] && !d.external).length;
        if (got === n) break;
        if (u === us[us.length - 1]) wrong.push(`${name} ${l[1]} ${l[2]}: ${got}`);
      }
    }
    expect(wrong).toEqual([]);
  }, 120_000);
  it("第一種是預設；選了別種圖就跟著換，選了沒有的代號照預設", () => {
    const m: PlateModel = { manufacturer: "Dell", model: "PowerEdge R750", u_height: 2, components: none };
    expect(layoutsOf(m, "front")[0].key).toBe("24x2.5");
    const count = (front?: string) => locateDrives({ ...m, layout: { front } }).filter((d) => d.side === "front").map((d) => d.size);
    expect(count()).toHaveLength(24);
    expect(count("12x3.5")).toEqual(Array(12).fill("3.5"));
    expect(count("99x1")).toHaveLength(24);
    expect(layoutsOf({ manufacturer: "Dell", model: "nothing like this" }, "front")).toEqual([]);
  });
  it("代號的顯示文字與選單", () => {
    expect(layoutLabel("4x3.5+2x2.5:NVMe", t)).toBe('4 × 3.5" + 2 × 2.5" NVMe');
    expect(layoutLabel("16xE3.S", t)).toBe("16 × E3.S");
    expect(layoutOptions([{ key: "8x2.5" }], t)).toEqual([]);
    expect(layoutOptions([{ key: "8x2.5" }, { key: "4x3.5" }], t).map((o) => o.value)).toEqual(["", "4x3.5"]);
  });
});
