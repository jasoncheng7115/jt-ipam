/** 走線計算：左右分配、分道、直接連、手動位置、跨櫃、另一端不在畫面上。 */
import { describe, expect, it } from "vitest";
import { dragged, layout, segmentAt, sidesOf, type EndAt, type Panel, type Shape, type Wire } from "../route";

const P = (x = 100): Panel => ({ left: x, right: x + 500, top: 50, bottom: 950, outL: x, outR: x + 500, pxPerMm: 1, unit: 56 });
/** 第幾 U（由上往下）的設備上、離左緣多遠的孔 */
const at = (u: number, x: number, panel = 0, h = 1): EndAt => ({ panel, x: 100 + panel * 800 + x, y: 50 + u * 56 + (h * 56) / 2 + 6, half: 6, top: 50 + u * 56, bottom: 50 + (u + h) * 56, device: `d${panel}-${u}` });
/** 設計稿「同櫃 4 台主機、8 條線」：SW-A 1–4、SW-B 7、8、23、24 接到 4 台主機右邊的兩個孔 */
const EIGHT: Wire[] = [0, 1, 2, 3].flatMap((i) => [
  { id: `a${i}`, a: at(3, 30 + i * 19), b: at(6 + i * 2, 420, 0, 2) }, { id: `b${i}`, a: at(4, [150, 170, 450, 470][i]), b: at(6 + i * 2, 446, 0, 2) }]);
const of = (ws: Wire[], side: "smart" | "balanced" | "left" | "right", shape: "auto" | Shape = "side", ps = [P()]) => layout(ps, ws, { shape, side });
const split = (d: ReturnType<typeof of>) => [d.filter((x) => x.side === "left").length, d.filter((x) => x.side === "right").length];

describe("sides", () => {
  it("sends every cable down the chosen side, or half each", () => {
    expect(split(of(EIGHT, "left"))).toEqual([8, 0]);
    expect(split(of(EIGHT, "right"))).toEqual([0, 8]);
    expect(split(of(EIGHT, "balanced"))).toEqual([4, 4]);
    const smart = of(EIGHT, "smart");
    expect(smart.find((x) => x.id === "a0")!.side).toBe("left"); expect(smart.find((x) => x.id === "b3")!.side).toBe("right");
  });
  it("counts cables fixed by hand when it balances", () => {
    const ws = EIGHT.map((w, i) => (i < 3 ? { ...w, route: { side: "right" as const } } : w));
    expect(split(of(ws, "balanced"))).toEqual([4, 4]);
    expect(of(ws, "balanced").slice(0, 3).every((x) => x.side === "right")).toBe(true);
    expect(split(of(EIGHT.slice(0, 7), "balanced")).sort()).toEqual([3, 4]);
  });
  it("keeps away from a side taken by an upright PDU when the way is about as short", () => {
    const w: Wire = { id: "x", a: at(3, 240), b: at(9, 240) }, shapes = new Map([["x", "side" as const]]);
    expect(sidesOf([w], shapes, "smart", [P()]).get("x")).toBe("left");
    expect(sidesOf([w], shapes, "smart", [{ ...P(), blockedL: true }]).get("x")).toBe("right");
  });
  it("gives the same picture whatever order the cables come in", () => {
    const d = (ws: Wire[]) => Object.fromEntries(of(ws, "smart").map((x) => [x.id, x.d]));
    expect(d([...EIGHT].reverse())).toEqual(d(EIGHT));
  });
});

describe("shapes", () => {
  it("starts and ends exactly on the sockets in every shape", () => {
    for (const s of ["auto", "side", "horizontal", "direct", "orthogonal"] as const) for (const [i, d] of of(EIGHT, "smart", s).entries()) {
      expect(d.pts[0]).toEqual({ x: EIGHT[i].a.x, y: EIGHT[i].a.y }); expect(d.pts[d.pts.length - 1]).toEqual({ x: EIGHT[i].b!.x, y: EIGHT[i].b!.y });
    }
  });
  it("puts each cable in its own lane, outside the devices", () => {
    const d = of(EIGHT, "left"), xs = d.map((x) => x.seg.out![0].x);
    expect(new Set(xs).size).toBe(8); expect(Math.max(...xs)).toBeLessThan(100);
  });
  it("lets short jumpers go straight down and sends long ones to the side", () => {
    const ws: Wire[] = Array.from({ length: 16 }, (_, i) => ({ id: `j${i}`, a: at(3, 100 + i * 20), b: at(5, 100 + i * 20) }));
    expect(of(ws, "smart", "auto").every((x) => x.shape === "direct")).toBe(true);
    // 中間夾著別台設備就不斜拉過去；那台在旁邊（沒擋到）或只是兩端自己，照樣直接連
    const near: Wire = { id: "n", a: at(3, 100), b: at(5, 120) }, box = (id: string, u: number, x = 100, w = 500) => ({ id, x, y: 50 + u * 56, w, h: 56 });
    const go = (...boxes: ReturnType<typeof box>[]) => layout([{ ...P(), boxes }], [near], { shape: "auto", side: "smart" })[0].shape;
    expect([go(box("d0-3", 3), box("d0-5", 5)), go(box("d0-3", 3), box("other", 4), box("d0-5", 5)), go(box("half", 4, 400, 200))]).toEqual(["direct", "side", "direct"]);
    expect(of(EIGHT, "smart", "auto").find((x) => x.id === "a3")!.shape).toBe("side");
  });
  it("does not lose a cable in a full 112 cable rack", () => {
    const ws: Wire[] = Array.from({ length: 96 }, (_, i) => ({ id: `h${String(i).padStart(3, "0")}`, a: at(Math.floor(i / 24) * 2, 12 + (i % 24) * 20), b: at(9 + Math.floor(i / 48) * 2, 12 + (i % 24) * 20, 0, 2) }));
    const jump: Wire[] = Array.from({ length: 16 }, (_, i) => ({ id: `s${i}`, a: at(13, 100 + i * 20), b: at(15, 100 + i * 20) }));
    const d = layout([P()], [...ws, ...jump], { shape: "auto", side: "balanced" });
    expect(d).toHaveLength(112); expect(d.every((x) => x.d.startsWith("M"))).toBe(true); expect(split(d)).toEqual([48, 48]);
  });
});

describe("by hand", () => {
  it("keeps the dragged place, in millimetres, at any zoom", () => {
    const w = EIGHT[0], d = of(EIGHT, "smart")[0], r = dragged(w, d, "out", { x: 640, y: 400 }, [P()]);
    expect(r).toEqual({ shape: "side", side: "right", out_mm: 40 });
    expect(of([{ ...w, route: r }], "left")[0].seg.out![0].x).toBe(640);
    const big = { ...P(), pxPerMm: 2 };
    expect(layout([big], [{ ...w, route: r }], { shape: "auto", side: "left" })[0].seg.out![0].x).toBe(680);
  });
  it("moves only the part that was grabbed, and leaves the other cables alone", () => {
    const d = of(EIGHT, "left"), [p, q] = d[0].seg.a!, seg = segmentAt(d[0], { x: (p.x + q.x) / 2, y: p.y + 2 });
    expect(seg).toBe("a");
    const r = dragged(EIGHT[0], d[0], seg, { x: 150, y: EIGHT[0].a.y + 90 }, [P()]);
    expect(r).toMatchObject({ side: "left", a_mm: 90 }); expect(r.out_mm).toBeUndefined();
    const after = layout([P()], [{ ...EIGHT[0], route: r }, ...EIGHT.slice(1)], { shape: "side", side: "left" });
    expect(after[0].seg.a![0].y).toBe(EIGHT[0].a.y + 90);
    expect(after.map((x) => x.side)).toEqual(d.map((x) => x.side));
  });
  it("turns a straight jumper into a side route when it is dragged away", () => {
    const w: Wire = { id: "j", a: at(3, 100), b: at(5, 100) }, d = of([w], "smart", "auto")[0];
    expect(dragged(w, d, null, { x: 80, y: 300 }, [P()])).toEqual({ shape: "side", side: "left", out_mm: 20 });
  });
});

describe("other racks", () => {
  it("goes through the gap between two racks, and over the top of one in between", () => {
    const ps = [P(100), P(900), P(1700)], near: Wire = { id: "n", a: at(3, 100, 0), b: at(5, 100, 1) }, far: Wire = { id: "f", a: at(3, 200, 0), b: at(5, 100, 2) };
    const [n, f] = layout(ps, [near, far], { shape: "auto", side: "left" });
    expect(n.seg.out![0].x).toBeGreaterThan(600); expect(n.seg.out![0].x).toBeLessThan(900);
    expect(Math.min(...f.pts.map((p) => p.y))).toBeLessThan(50);
    const [back] = layout(ps, [{ id: "b", a: near.b!, b: near.a }], { shape: "auto", side: "left" });
    expect(back.seg.out![0].x).toBeLessThan(900); expect(back.seg.out![0].x).toBeGreaterThan(600);
  });
  it("takes cables to another rack over the top, under the bottom or straight across", () => {
    const ps = [P(100), P(900)], ws: Wire[] = [0, 1, 2, 3].map((i) => ({ id: `w${i}`, a: at(3 + i, 200, 0), b: at(5, 100 + i * 19, 1) }));
    const go = (cross: "auto" | "over" | "under" | "direct", list = ws) => layout(ps, list, { shape: "auto", side: "smart", cross }), ys = (d: ReturnType<typeof go>[number]) => d.pts.map((p) => p.y);
    for (const d of go("over")) expect(Math.min(...ys(d))).toBeLessThan(50);
    for (const d of go("under")) expect(Math.max(...ys(d))).toBeGreaterThan(950);
    for (const d of [...go("direct"), ...go("auto")]) { expect(Math.min(...ys(d))).toBeGreaterThan(50); expect(Math.max(...ys(d))).toBeLessThan(950); }
    const d = go("over"), flat = d.map((x) => x.pts[3].y), down = d.map((x) => x.pts[4].x);
    expect(new Set(flat).size).toBe(4); expect(new Set(down).size).toBe(4);                   // 各走各的，不重疊
    expect(down.every((x) => x > 600 && x < 900)).toBe(true);
    // 自己指定的優先；拖過以後還記得
    const [one, two] = go("over", [{ ...ws[0], route: { cross: "under" } }, ws[1]]);
    expect(Math.max(...ys(one))).toBeGreaterThan(950); expect(Math.min(...ys(two))).toBeLessThan(50);
    expect(dragged({ ...ws[0], route: { cross: "under" } }, one, "out", { x: 640, y: 500 }, ps).cross).toBe("under");
  });
  it("labels the ends that are not in the picture without stacking the labels", () => {
    const d = layout([P()], Array.from({ length: 6 }, (_, i) => ({ id: `t${i}`, a: at(3, 100 + i * 8), b: null })), { shape: "auto", side: "smart" });
    const ys = d.map((x) => x.tag!.y).sort((a, b) => a - b);
    expect(ys.every((y, i) => !i || y - ys[i - 1] >= 14.9)).toBe(true); expect(d.every((x) => x.tag!.x > 600)).toBe(true);
  });
  it("spreads crowded labels around their sockets and keeps them beside the rack", () => {
    const low = Array.from({ length: 8 }, (_, i) => ({ id: `t${i}`, a: at(15, 100 + i * 8), b: null })), d = layout([P()], low, { shape: "auto", side: "smart" }), ys = d.map((x) => x.tag!.y).sort((a, b) => a - b);
    expect(ys[7]).toBeLessThanOrEqual(950); expect(ys.every((y, i) => !i || y - ys[i - 1] >= 14.9)).toBe(true);
    const top = layout([P()], Array.from({ length: 8 }, (_, i) => ({ id: `h${i}`, a: at(1, 100 + i * 8), b: null })), { shape: "auto", side: "smart" }).map((x) => x.tag!.y);
    expect(Math.min(...top)).toBeGreaterThanOrEqual(P().top);
    const mid = layout([P()], Array.from({ length: 7 }, (_, i) => ({ id: `m${i}`, a: at(8, 100 + i * 8), b: null })), { shape: "auto", side: "smart" }).map((x) => x.tag!.y).sort((a, b) => a - b);
    expect(mid[0]).toBeLessThan(at(8, 0).y - 20); expect(mid[6]).toBeGreaterThan(at(8, 0).y + 20);
  });
  it("keeps those labels clear of the cables that run to the next rack", () => {
    const ps = [{ ...P(100), tagH: 20 }, P(900)], cross: Wire[] = [0, 1, 2].map((i) => ({ id: `c${i}`, a: at(3 + i, 480, 0), b: at(3 + i, 100, 1) }));
    const d = layout(ps, [...cross, ...[0, 1, 2, 3].map((i) => ({ id: `t${i}`, a: at(3 + (i % 3), 440, 0), b: null }))], { shape: "auto", side: "smart" });
    const tags = d.filter((x) => x.tag), ys = d.filter((x) => !x.tag).flatMap((x) => x.pts.flatMap((p, i) => { const q = x.pts[i + 1]; return q && q.y === p.y && Math.max(p.x, q.x) > tags[0].tag!.x && Math.min(p.x, q.x) < 900 ? [p.y] : []; }));
    expect(ys.length).toBeGreaterThan(0);
    for (const t of tags) for (const y of ys) expect(Math.abs(t.tag!.y - y)).toBeGreaterThanOrEqual(13);
    const at2 = tags.map((t) => t.tag!.y).sort((a, b) => a - b); expect(at2.every((y, i) => !i || y - at2[i - 1] >= 19.9)).toBe(true);
  });
});

describe("racks in two rows", () => {
  // 上排兩面、下排兩面；每一面寬 500，左右間隔 300，兩排相隔 200
  const ps = [0, 1, 2, 3].map((i): Panel => { const x = 100 + (i % 2) * 800, y = i < 2 ? 50 : 1150; return { left: x, right: x + 500, top: y, bottom: y + 900, outL: x, outR: x + 500, outT: y - 14, outB: y + 914, pxPerMm: 1, unit: 56, row: i < 2 ? 0 : 1 }; });
  const on = (panel: number, u: number, x: number): EndAt => { const p = ps[panel], y = p.top + u * 56; return { panel, x: p.left + x, y: y + 34, half: 6, top: y, bottom: y + 56, device: `d${panel}-${u}` }; };
  const one = (a: number, b: number, mode: "auto" | "over" | "under" | "direct" = "auto") => layout(ps, [{ id: "w", a: on(a, 3, 100), b: on(b, 8, 300) }], { shape: "auto", side: "smart", cross: mode })[0];
  const inside = (d: ReturnType<typeof one>, skip: number[]) => d.pts.some((p, i) => { const q = d.pts[i + 1]; return q && ps.some((r, k) => !skip.includes(k) && Math.max(p.x, q.x) > r.left && Math.min(p.x, q.x) < r.right && Math.max(p.y, q.y) > r.top && Math.min(p.y, q.y) < r.bottom); });
  it("goes through the gap between the rows, whatever is chosen for racks side by side", () => {
    for (const [a, b] of [[0, 2], [0, 3], [1, 2], [3, 0], [2, 1]]) for (const mode of ["auto", "over", "under", "direct"] as const) {
      const d = one(a, b, mode), level = d.pts.filter((p, i) => d.pts[i + 1] && Math.abs(p.y - d.pts[i + 1].y) < 0.1).map((p) => p.y);
      expect(level.some((y) => y > 964 && y < 1136), `${a}-${b} ${mode}`).toBe(true);
      expect(inside(d, [a, b]), `${a}-${b} ${mode}`).toBe(false);
    }
  });
  it("leaves towards the other rack, and on one side when they are in the same column", () => {
    expect(one(1, 2).side).toBe("left"); expect(one(0, 3).side).toBe("right");
    const same = one(0, 2); expect(same.pts.slice(2, 6).every((p) => p.x > 600)).toBe(true);
  });
  it("keeps over and under of each row outside the racks of that row", () => {
    const over = one(2, 3, "over"), under = one(0, 1, "under");
    expect(Math.min(...over.pts.map((p) => p.y))).toBeGreaterThan(964); expect(Math.min(...over.pts.map((p) => p.y))).toBeLessThan(1136);
    expect(Math.max(...under.pts.map((p) => p.y))).toBeLessThan(1136);
  });
});
