/** 5.25 吋與 3.5 吋外接槽的抽取架：畫在哪、占幾槽、托盤怎麼排；圖上沒有外接槽的型號不受影響。 */
import { describe, expect, it } from "vitest";
import { cageGrid, drawPlate, spanned, type SlotCard } from "../draw";

const SPEC = "at pwr@5,40 od3@20,5,60,60 fd1@20,70,40,20", BIG = "4U";
const cage = (bay_key: string, drives: string | null, span = 1): SlotCard => ({ bay_key, ports: [], drives, span });
const draw = (cards: SlotCard[] = [], style: "real" | "line" = "real", spec = SPEC) => drawPlate(BIG, "black", spec, "front", style, true, cards);

describe("drive bay accessories", () => {
  it("numbers the external bays from the top when the drawing does not name them", () => {
    const p = draw();
    expect(p.slots.map((s) => s.key)).toEqual(["od1", "od2", "od3", "fd1"]);
    expect(p.slots[0].y).toBeLessThan(p.slots[1].y); expect(p.slots[1].y).toBeLessThan(p.slots[2].y);
    expect(draw([], "real", "at od2@20,5,60,60:od2,od1").slots.map((s) => s.key)).toEqual(["od2", "od1"]);
    expect(p.bays.filter((b) => b.external)).toHaveLength(4);
  });
  it("draws the cage inside its bay in both styles, and only there", () => {
    for (const style of ["real", "line"] as const) {
      const empty = draw([], style), full = draw([cage("od2", "6x2.5")], style);
      expect(full.shapes).not.toEqual(empty.shapes);
      expect(full.slots).toEqual(empty.slots);                                        // 只占一槽：位置不變
      expect(full.bays).toEqual(empty.bays);
    }
  });
  it("shows a cage over two bays as one, and drops the covered bay", () => {
    const p = draw([cage("od1", "3x3.5", 2)]), e = draw(), at = (k: string) => e.slots.find((s) => s.key === k)!;
    expect(p.slots.map((s) => s.key)).toEqual(["od1", "od3", "fd1"]);
    expect(p.slots[0].h).toBeCloseTo(at("od2").y + at("od2").h - at("od1").y, 0);
  });
  it("keeps the cover for an accessory behind it, and ignores a bay that is not drawn", () => {
    expect(draw([cage("od1", null)])).toEqual(draw());
    expect(draw([cage("od7", "4x2.5")])).toEqual(draw());
  });
  it("draws every size and count without throwing, lying and standing", () => {
    for (const drives of ["1x2.5", "2x2.5", "4x2.5", "6x2.5", "8x2.5", "12x2.5", "16x2.5", "2x3.5", "1x3.5", "4xM.2", "8xM.2", "2xE3.S", "ODD", "READER", "USB", "FAN", "LCD", "DRAWER"]) for (const spec of [SPEC, "at od1@20,5,9,90 od1@30,5,9,90"]) {
      const bad = draw([cage("od1", drives)], "real", spec).shapes.filter((s) => /NaN|undefined/.test(s.d));
      expect(bad, `${drives} ${spec}`).toEqual([]);
    }
  });
  it("arranges the trays like the real cages", () => {
    const one = [149, 41] as const, two = [149, 84] as const, three = [149, 126] as const;
    expect(cageGrid("2x2.5", ...one)).toEqual([1, 2]); expect(cageGrid("4x2.5", ...one)).toEqual([2, 2]);
    expect(cageGrid("6x2.5", ...one)).toEqual([2, 3]); expect(cageGrid("8x2.5", ...one)).toEqual([2, 4]);
    expect(cageGrid("3x3.5", ...two)).toEqual([1, 3]); expect(cageGrid("4x3.5", ...three)).toEqual([1, 4]); expect(cageGrid("5x3.5", ...three)).toEqual([5, 1]); expect(cageGrid("1x3.5", ...one)).toEqual([1, 1]);
    expect(cageGrid("8xM.2", ...one)).toEqual([8, 1]); expect(cageGrid("2x2.5", 101, 25)).toEqual([1, 2]);
  });
  it("knows which bays a cage covers", () => {
    expect(spanned("od2", 2)).toEqual(["od2", "od3"]); expect(spanned("ocp")).toEqual(["ocp"]);
  });
});
