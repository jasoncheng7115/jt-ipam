import { describe, expect, it } from "vitest";
import { alignOf, planStack, supportOf, type Spot } from "../stacking";

const level = { w: 1200, h: 374 };
const das: Spot = { id: "das", name: "das", h0: 20, h1: 37, v0: 0, v1: 60 };
const base = { id: "nas", below: das, others: [das], level, span: 60, vspan: 60, align: "left" as const };

describe("同一層上下疊放", () => {
  it("照實際尺寸：貼著下面那台，下面那台縮成自己的高度", () => {
    expect(planStack({ ...base, size: { w: 170, h: 168 }, belowSize: { w: 329, h: 188 } })).toEqual({ ok: true, slot: 20, span: 9, vslot: 31, vspan: 27, belowSpan: 31 });
  });
  it("太高放不下就說還剩多少", () => {
    expect(planStack({ ...base, size: { w: 170, h: 300 }, belowSize: { w: 329, h: 188 } })).toEqual({ ok: false, reason: "tall", free: 181 });
  });
  it("頂板上面沒有上限", () => {
    expect(planStack({ ...base, open: true, size: { w: 170, h: 300 }, belowSize: { w: 329, h: 188 } })).toMatchObject({ ok: true, vslot: 31, vspan: 29 });
  });
  it("上面已經有一台：放在它右邊；沒有位置就擋下", () => {
    const top: Spot = { id: "a", name: "a", h0: 20, h1: 29, v0: 31, v1: 50 };
    const o = { ...base, others: [das, top], belowSize: { w: 329, h: 188 } };
    expect(planStack({ ...o, size: { w: 100, h: 100 } })).toMatchObject({ ok: true, slot: 29, span: 5 });
    expect(planStack({ ...o, others: [das, { ...top, h1: 60 }], size: { w: 100, h: 100 } })).toMatchObject({ ok: false, reason: "wide" });
  });
  it("不知道尺寸：沿用現在的格數，下面佔滿整層的先讓出一半", () => {
    expect(planStack({ ...base, size: null, belowSize: null })).toEqual({ ok: true, slot: 20, span: 17, vslot: 30, vspan: 30, belowSpan: 30 });
    expect(planStack({ ...base, below: { ...das, v1: 20 }, vspan: 20, span: 10, size: null, belowSize: null })).toEqual({ ok: true, slot: 20, span: 10, vslot: 20, vspan: 20, belowSpan: null });
  });
  it("靠左、置中、靠右；沒選就置中", () => {
    const o = { ...base, size: { w: 170, h: 168 }, belowSize: { w: 329, h: 188 } }, at = (align?: "left" | "center" | "right") => { const p = planStack({ ...o, align }); return p.ok ? [p.slot, p.span] : null; };
    expect([at("left"), at("center"), at("right"), at()]).toEqual([[20, 9], [24, 9], [28, 9], [24, 9]]);
    expect([20, 24, 28, 22].map((h0) => alignOf({ h0, h1: h0 + 9 }, das))).toEqual(["left", "center", "right", null]);
    // 比下面那台寬的也能置中；靠邊時不超出層架；中間已經有別台就放最近的空位
    expect(planStack({ ...o, size: { w: 480, h: 100 } })).toMatchObject({ slot: 20 });
    expect(planStack({ ...o, align: undefined, size: { w: 480, h: 100 } })).toMatchObject({ ok: true, slot: 17, span: 24 });
    expect(planStack({ ...o, align: undefined, below: { ...das, h0: 0, h1: 10 }, size: { w: 480, h: 100 } })).toMatchObject({ ok: true, slot: 0 });
    const mid: Spot = { id: "m", name: "m", h0: 24, h1: 33, v0: 31, v1: 50 };
    expect(planStack({ ...o, align: undefined, others: [das, mid], size: { w: 100, h: 100 } })).toMatchObject({ ok: true, slot: 33, span: 5 });
  });
  it("站在誰上面", () => {
    const me: Spot = { id: "me", name: "me", h0: 22, h1: 30, v0: 40, v1: 50 };
    const mid: Spot = { id: "mid", name: "mid", h0: 20, h1: 25, v0: 31, v1: 40 }, side: Spot = { id: "s", name: "s", h0: 0, h1: 20, v0: 0, v1: 38 };
    expect(supportOf(me, [{ ...das, v1: 31 }, side, mid, me])?.id).toBe("mid");
    expect(supportOf({ ...me, v0: 0 }, [das])).toBeNull();
  });
});
