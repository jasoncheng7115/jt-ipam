import { describe, expect, it } from "vitest";
import { alarmColour, BAG_SIZE, bagPaths, isCutout, pressPrint, type BagKind, type Pixels } from "../bag";
import { bagOf, faceSizes, isDrawn, plateOf } from "..";

const model = (name: string) => ({ manufacturer: "Generic", model: name, u_height: 0, components: { ports: [], power: [], outlets: [], shape: "desk" } });
const solid = (w: number, h: number, rgba: number[]): Pixels => ({ width: w, height: h, data: new Uint8ClampedArray(Array.from({ length: w * h }, () => rgba).flat()) });
/** 橢圓形的袋子輪廓，免得測試要用到畫布 */
function mask(kind: BagKind): Pixels {
  const [w, h] = BAG_SIZE[kind], p = solid(w, h, [0, 0, 0, 0]);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (((x - w / 2) / (w / 2)) ** 4 + ((y - h / 2) / (h / 2)) ** 4 < 0.98) p.data[(y * w + x) * 4 + 3] = 255;
  return p;
}

describe("零食包", () => {
  it.each([["Green Snack Bag 40g", 137, 188], ["Green Snack Bag 52g", 150, 205], ["Green Snack Bag 80g", 173, 237], ["Green Snack Bag 40g (Lying Flat)", 174, 39], ["Green Snack Bag 52g (Lying Flat)", 190, 43], ["Green Snack Bag 80g (Lying Flat)", 210, 44]])("%s 有自己的圖，正反面一樣大，而且沒有任何文字", (name, w, h) => {
    const m = model(name), kind = bagOf(m)!;
    expect(isDrawn(m)).toBe(true);
    expect(w / h).toBeCloseTo(BAG_SIZE[kind][0] / BAG_SIZE[kind][1], kind === "snack" ? 1 : 0);      // 印圖用同一份形狀，比例要一致
    expect(faceSizes(m)).toEqual({ w, h });
    for (const side of ["front", "rear"] as const) {
      const p = plateOf(m, side, "real");
      expect([p.w, p.h]).toEqual([w, h]);
      expect(p.name).toBeFalsy();
    }
  });
  it("別的型號不是零食包", () => { expect(bagOf({ manufacturer: "Synology", model: "DS923+" })).toBeNull(); });

  it.each(["snack", "snack-flat"] as const)("%s：上傳的圖印上去之後有亮暗，袋子外面保持透明", (kind) => {
    const bag = mask(kind), out = pressPrint(solid(60, 80, [40, 160, 70, 255]), bag, kind), [w, h] = BAG_SIZE[kind];
    const green: number[] = [];
    for (let i = 0; i < w * h; i++) { if (bag.data[i * 4 + 3]) green.push(out[i * 4 + 1]); else expect(out[i * 4 + 3]).toBe(0); }
    expect(Math.max(...green) - Math.min(...green)).toBeGreaterThan(60);           // 平的圖變得有立體感
    const mid = green.reduce((a, b) => a + b, 0) / green.length;
    expect(Math.abs(mid - 160)).toBeLessThan(45);                                  // 顏色還是原本那個顏色
  });
  it("圖案跟著皺摺走位，不是平平貼上去", () => {
    const art = solid(150, 205, [255, 255, 255, 255]);
    for (let y = 0; y < 205; y++) for (let x = 0; x < 150; x += 10) art.data.set([0, 0, 0, 255], (y * 150 + x) * 4);
    const bag = mask("snack"), out = pressPrint(art, bag, "snack"), row = (y: number) => Array.from({ length: 150 }, (_, x) => out[(y * 150 + x) * 4]).join();
    expect(row(30)).not.toBe(row(100));
  });
  it("去背的圖認得出來，一般照片不會被當成去背", () => {
    const cut = solid(20, 20, [0, 200, 0, 0]); cut.data[(10 * 20 + 10) * 4 + 3] = 255;
    expect(isCutout(cut)).toBe(true);
    expect(isCutout(solid(20, 20, [0, 200, 0, 255]))).toBe(false);
  });
  it.each([[[210, 40, 40], "red"], [[240, 196, 25], "yellow"], [[240, 140, 30], "yellow"], [[40, 160, 70], null], [[40, 80, 200], null], [[240, 240, 240], null], [[20, 20, 20], null]] as const)("主要顏色 %j → %s", (rgb, want) => {
    expect(alarmColour(solid(40, 40, [...rgb, 255]))).toBe(want);
  });
  it("綠色包裝上有黃色圖案的不算黃色", () => {
    const p = solid(100, 100, [40, 160, 70, 255]);
    for (let y = 35; y < 65; y++) for (let x = 30; x < 70; x++) p.data.set([245, 200, 40, 255], (y * 100 + x) * 4);
    expect(alarmColour(p)).toBeNull();
  });
  it("輪廓的兩種擺法都畫得出來", () => { for (const k of ["snack", "snack-flat"] as const) expect(bagPaths(k, ...BAG_SIZE[k]).seals).toMatch(/^M/); });
});
