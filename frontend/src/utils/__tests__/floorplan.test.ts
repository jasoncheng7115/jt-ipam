import { describe, expect, it } from "vitest";
import {
  aabb, alignItems, autoArrange, clampDelta, convertCanvas, distribute, dockDoor, findFree, fitView, FloorHistory, footprint,
  fractionOf, gapsAround, imageCanvas, itemsIn, legacySize, lineUp, overlapping, planArrange, resizeItem, rotateItems, roomCanvas,
  rulerStep, snapMove, suggestRoom, zoomAt, type FloorItem,
} from "@/utils/floorplan";

const rack = (id: string, x: number, y: number, o: Partial<FloorItem> = {}): FloorItem =>
  ({ key: `r:${id}`, kind: "rack", id, x, y, w: 600, h: 1000, rot: 0, ...o });
const room = roomCanvas(9000, 6000);

describe("尺寸與座標", () => {
  it("沒填尺寸的機櫃用 600 × 1000；層架用自己的常見寬度", () => {
    expect(footprint({ width_mm: null, depth_mm: null, kind: "rack" })).toEqual({ w: 600, h: 1000 });
    expect(footprint({ width_mm: 800, depth_mm: 1200, kind: "rack" })).toEqual({ w: 800, h: 1200 });
    expect(footprint({ width_mm: null, depth_mm: null, kind: "angle_shelf" }).w).toBe(900);
  });

  it("轉 90 度後外框寬深對調；斜放的外框變大", () => {
    expect(aabb(rack("a", 1000, 1000, { rot: 90 }))).toEqual({ l: 500, t: 700, r: 1500, b: 1300 });
    const b = aabb(rack("a", 0, 0, { rot: 45 }));
    expect(b.r - b.l).toBeGreaterThan(1100);
  });

  it("座標存成 0..1，讀回來是同一個位置（誤差在 1 公釐內）", () => {
    const f = fractionOf(rack("a", 1234, 4321), room);
    expect(f.x).toBeCloseTo(0.13711, 5);
    expect(Math.abs(f.x * room.w - 1234)).toBeLessThan(1);
    expect(fractionOf(rack("a", -50, 99999), room)).toMatchObject({ x: 0, y: 1 });
  });

  it("有底圖沒設房間尺寸：照原本的比例與大小（沒存大小的是固定寬）", () => {
    const c = imageCanvas(2000, 1000);
    expect(c.real).toBe(false);
    expect(c.h / c.w).toBe(0.5);
    expect(legacySize({ pos_w: 0.1, pos_h: null, width_mm: 600, depth_mm: 1200, u_height: 42 }, c)).toEqual({ w: c.w * 0.1, h: c.w * 0.2 });
    expect(legacySize({ pos_w: 0.1, pos_h: 0.3, width_mm: null, depth_mm: null, u_height: 42 }, c).h).toBeCloseTo(c.h * 0.3);
    expect(legacySize({ pos_w: null, pos_h: null, width_mm: null, depth_mm: null, u_height: 42 }, c)).toEqual({ w: 46, h: 72 });
  });

  it("改房間大小：沒有底圖時東西留在原地，有底圖時跟著底圖縮放", () => {
    const bigger = roomCanvas(18000, 6000);
    const items = [rack("a", 3000, 3000)];
    expect(convertCanvas(items, room, bigger, "absolute")[0]).toMatchObject({ x: 3000, y: 3000 });
    expect(convertCanvas(items, room, bigger, "scale")[0]).toMatchObject({ x: 6000, y: 3000, w: 600 });
    // 房間縮小：超出去的拉回房間裡
    expect(convertCanvas([rack("a", 8000, 3000)], room, roomCanvas(4000, 6000), "absolute")[0].x).toBe(3700);
  });
});

describe("對齊與間距", () => {
  it("靠近別的機櫃時貼齊，並回報對齊線", () => {
    const s = snapMove(aabb(rack("a", 1620, 1015)), [aabb(rack("b", 1000, 1000))], { tol: 30, canvas: room });
    expect(s.dx).toBe(-20);                    // 左邊貼著 b 的右邊
    expect(s.dy).toBe(-15);                    // 上緣對齊
    expect(s.guides.length).toBeGreaterThan(0);
  });

  it("附近沒有機櫃就貼齊 60 公分格線與牆；超過容許距離就不動", () => {
    expect(snapMove(aabb(rack("a", 1510, 2300)), [], { tol: 30, canvas: room, grid: 600 })).toMatchObject({ dx: -10, dy: 0 });
    expect(snapMove(aabb(rack("a", 320, 3300)), [], { tol: 30, canvas: room }).dx).toBe(-20);
    expect(snapMove(aabb(rack("a", 1700, 2300)), [], { tol: 30, canvas: room, grid: 600 }).dx).toBe(0);
  });

  it("四個方向最近的距離：有機櫃量到機櫃，沒有就量到牆", () => {
    const g = gapsAround(aabb(rack("a", 3000, 3000)), [aabb(rack("b", 1000, 3000))], room);
    const by = Object.fromEntries(g.map((x) => [x.side, x.dist]));
    expect(by).toEqual({ left: 1400, right: 5700, up: 2500, down: 2500 });
  });

  it("不會拖出房間；本來就在外面的不會被強迫跳進來", () => {
    expect(clampDelta(aabb(rack("a", 400, 600)), -999, 0, room)).toEqual({ dx: -100, dy: 0 });
    expect(clampDelta(aabb(rack("a", 100, 600)), 0, 0, room)).toEqual({ dx: 0, dy: 0 });
  });

  it("門拖到牆邊會貼上去、開向房間；離牆遠就不動", () => {
    const door = (x: number, y: number): FloorItem => ({ key: "o:d", kind: "object", id: "d", type: "door", x, y, w: 900, h: 120, rot: 0 });
    expect(dockDoor(door(3000, 5800), room, 300)).toMatchObject({ x: 3000, y: 5940, rot: 180 });
    expect(dockDoor(door(8500, 3000), room, 300)).toMatchObject({ x: 8940, y: 3000, rot: 90 });
    expect(dockDoor(door(3000, 3000), room, 300)).toEqual(door(3000, 3000));
    expect(dockDoor(door(3000, 3400), room, Infinity)).toMatchObject({ y: 5940, rot: 180 }); expect(dockDoor(door(1200, 3000), room, Infinity)).toMatchObject({ x: 60, rot: 270 });      // 一律貼到最近的牆
  });

  it("重疊的機櫃會標出來；相鄰的不算，冷通道可以疊", () => {
    const aisle: FloorItem = { key: "o:1", kind: "object", id: "1", type: "cold_aisle", x: 1000, y: 1000, w: 3000, h: 1200, rot: 0 };
    const list = [rack("a", 1000, 1000), rack("b", 1600, 1000), rack("c", 1700, 1200), aisle];
    expect([...overlapping(list)].sort()).toEqual(["r:b", "r:c"]);
  });
});

describe("多選操作", () => {
  const list = [rack("a", 1000, 1000), rack("b", 2000, 1500), rack("c", 4000, 1200)];
  it("對齊", () => {
    expect(alignItems(list, "top").map((i) => i.y)).toEqual([1000, 1000, 1000]);
    expect(alignItems(list, "right").map((i) => i.x)).toEqual([4000, 4000, 4000]);
    expect(alignItems([rack("a", 1000, 1000), rack("b", 2000, 1000, { rot: 90 })], "left").map((i) => i.x)).toEqual([1000, 1200]);
  });
  it("平均分布：頭尾不動，中間間距相等", () => {
    expect(distribute(list, "h").map((i) => i.x)).toEqual([1000, 2500, 4000]);
    expect(distribute(list.slice(0, 2), "h")).toEqual(list.slice(0, 2));
  });
  it("排成一列：並排、同一條線、同一個朝向", () => {
    const out = lineUp([rack("b", 3000, 1500, { rot: 180 }), rack("a", 1000, 1000), rack("c", 5000, 900)]);
    const by = Object.fromEntries(out.map((i) => [i.id, i]));
    expect([by.a.x, by.b.x, by.c.x]).toEqual([1000, 1600, 2200]);
    expect(new Set(out.map((i) => i.y)).size).toBe(1);
    expect(out.every((i) => i.rot === 0)).toBe(true);
  });
  it("單台原地轉，多台一起轉就繞著中心", () => {
    expect(rotateItems([rack("a", 1000, 1000)], 90)[0]).toMatchObject({ x: 1000, y: 1000, rot: 90 });
    const two = rotateItems([rack("a", 1000, 1000), rack("b", 2000, 1000)], 90);
    expect(two[0]).toMatchObject({ x: 1500, y: 500, rot: 90 });
    expect(rotateItems([rack("a", 1000, 1000, { rot: 270 })], 90)[0].rot).toBe(0);
  });
  it("框選：碰到就算", () => {
    expect(itemsIn(list, { l: 1250, t: 900, r: 1800, b: 1100 }).map((i) => i.id)).toEqual(["a", "b"]);
  });
  it("拉大小：對邊不動，轉過的也一樣", () => {
    const o: FloorItem = { ...rack("a", 1000, 1000), w: 1000, h: 400 };
    expect(resizeItem(o, 1, 0, 200, 50, 100)).toMatchObject({ x: 1100, y: 1000, w: 1200, h: 400 });
    expect(resizeItem({ ...o, rot: 90 }, 1, 0, 0, 200, 100)).toMatchObject({ x: 1000, y: 1100, w: 1200, h: 400 });
    expect(resizeItem(o, 1, 0, -5000, 0, 100).w).toBe(100);
    expect(resizeItem(o, 1, 1, 200, 0, 100, 0.5)).toMatchObject({ w: 1200, h: 600 });
  });
});

describe("自動排列", () => {
  const sizes = Array.from({ length: 5 }, (_, i) => ({ key: `r${i}`, w: 600, h: i === 1 ? 1200 : 1000 }));
  it("兩排正面對正面，中間是冷通道；第三排背對背，中間是熱通道", () => {
    const a = autoArrange(sizes, { perRow: 2, cold: 1200, hot: 900, x: 1000, y: 1000, vertical: false });
    expect(a.rows).toBe(3);
    const it = Object.fromEntries(a.items.map((i) => [i.key, i]));
    expect([it.r0.rot, it.r2.rot, it.r4.rot]).toEqual([0, 180, 0]);
    // 第一排正面（下緣）齊平，深度不同也一樣
    expect(it.r0.y + 500).toBe(it.r1.y + 600);
    expect(it.r2.y - 500 - (it.r0.y + 500)).toBe(1200);
    expect(it.r4.y - 500 - (it.r2.y + 500)).toBe(900);
    expect(a.aisles.map((x) => x.type)).toEqual(["cold_aisle", "hot_aisle"]);
    expect(a.aisles[0]).toMatchObject({ w: 1200, h: 1200 });
  });
  it("直排：整個轉 90 度，正面還是對著冷通道", () => {
    const a = autoArrange(sizes.slice(0, 4), { perRow: 2, cold: 1200, hot: 900, x: 0, y: 0, vertical: true });
    const it = Object.fromEntries(a.items.map((i) => [i.key, i]));
    expect(it.r0.x).toBeLessThan(it.r2.x);
    expect([it.r0.rot, it.r2.rot]).toEqual([270, 90]);     // 右、左
    expect(it.r2.x - 500 - (it.r0.x + 500)).toBe(1200);
  });
  const racks8 = Array.from({ length: 8 }, (_, i) => ({ key: `r:${i}`, id: String(i), w: 600, h: 1000 }));
  const base = { perRow: 4, cold: 1200, hot: 1000, vertical: false, aisles: true, grow: true };
  it("套用排列：全部重排時換掉舊的走道，留下門與柱子，不疊到別人", () => {
    const door: FloorItem = { key: "o:d", kind: "object", id: "d", type: "door", x: 500, y: 60, w: 900, h: 120, rot: 0 };
    const old: FloorItem = { key: "o:c", kind: "object", id: "c", type: "cold_aisle", x: 500, y: 3000, w: 900, h: 1200, rot: 0 };
    const p = planArrange({ ...base, canvas: room, items: [door, old, rack("0", 100, 100)], racks: racks8, replace: true });
    expect(p.fits).toBe(true);
    expect(p.items.filter((i) => i.kind === "rack")).toHaveLength(8);
    expect(p.items.filter((i) => i.type === "cold_aisle")).toHaveLength(1);
    expect(p.items.some((i) => i.key === "o:c")).toBe(false);
    expect(p.items.some((i) => i.key === "o:d")).toBe(true);
    expect(overlapping(p.items).size).toBe(0);
    expect(p.canvas).toEqual(room);
  });
  it("只排未擺放的：已經擺好的不動；放不下就加大房間，不准加大就說放不下", () => {
    const small = roomCanvas(3600, 3000), kept = rack("x", 1800, 1500);
    const p = planArrange({ ...base, canvas: small, items: [kept], racks: racks8, replace: false });
    expect(p.items.find((i) => i.key === "r:x")).toEqual(kept);
    expect(p.canvas.h).toBeGreaterThan(small.h);
    expect(p.fits).toBe(true);
    expect(overlapping(p.items).size).toBe(0);
    for (const i of p.items) { const b = aabb(i); expect(b.l >= 0 && b.t >= 0 && b.r <= p.canvas.w && b.b <= p.canvas.h).toBe(true); }
    expect(planArrange({ ...base, canvas: small, items: [kept], racks: racks8, replace: false, grow: false }).fits).toBe(false);
  });
  it("房間加大時，靠牆的門跟著牆走", () => {
    const door: FloorItem = { key: "o:d", kind: "object", id: "d", type: "door", x: 3000, y: 5940, w: 900, h: 120, rot: 180 };
    expect(convertCanvas([door], room, roomCanvas(9000, 8000), "absolute")[0]).toMatchObject({ x: 3000, y: 7940 });
  });
  it("建議的房間放得下全部機櫃", () => {
    for (const n of [0, 1, 7, 40]) {
      const r = suggestRoom(Array.from({ length: n }, (_, i) => ({ key: `${i}`, w: 600, h: 1000 })));
      expect(r.w).toBeGreaterThanOrEqual(6000);
      expect(r.w * r.h).toBeGreaterThan(n * 600_000 * 1.5);
    }
  });
  it("放進來的機櫃找空位，不疊在別人上面", () => {
    const items: FloorItem[] = [];
    for (let i = 0; i < 6; i++) items.push(rack(`${i}`, 0, 0, findFree({ w: 600, h: 1000 }, items, room)));
    expect(overlapping(items).size).toBe(0);
  });
});

describe("檢視與復原", () => {
  it("看全部置中；縮放以游標為中心", () => {
    const v = fitView(room, 1000, 500, 20);
    expect(room.h * v.k).toBeCloseTo(460);
    const z = zoomAt(v, 300, 200, 2, 0, 99);
    expect((300 - z.tx) / z.k).toBeCloseTo((300 - v.tx) / v.k);
    expect(zoomAt(v, 0, 0, 1000, 0.01, 0.5).k).toBe(0.5);
  });
  it("尺標刻度不會擠在一起", () => {
    expect(rulerStep(0.1) * 0.1).toBeGreaterThanOrEqual(50);
    expect(rulerStep(1)).toBe(500);
  });
  it("復原與重做；復原後做新的動作就不能重做", () => {
    const h = new FloorHistory({ v: 0 });
    h.push({ v: 1 }); h.push({ v: 2 });
    expect(h.undo()).toEqual({ v: 1 });
    expect(h.redo()).toEqual({ v: 2 });
    h.undo(); h.push({ v: 3 });
    expect(h.canRedo).toBe(false);
    h.push({ v: 3 });                          // 沒有變化不記
    expect(h.undo()).toEqual({ v: 1 });
    expect(h.undo()).toEqual({ v: 0 });
    expect(h.undo()).toBeNull();
  });
});
