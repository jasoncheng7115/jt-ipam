/**
 * 機房平面圖的計算：座標換算、對齊、分布、自動排列、縮放、復原。純函式，不碰畫面。
 *
 * 座標：畫布單位。設定了房間尺寸時就是公釐（`real`）；只有底圖、沒設尺寸的舊資料是固定寬 1100 的虛擬單位，
 * 比例照底圖。存檔一律換成 0..1（相對畫布），所以換底圖解析度、第一次設定房間尺寸都不會跑位。
 *
 * 方向：`rot` 順時針。0 度＝正面（門）朝下，90＝朝左，180＝朝上，270＝朝右。x / y 是中心點。
 */
import { rackDefaults } from "@/utils/rackSlots";

export const OBJECT_TYPES = ["door", "wall", "column", "cooling", "panel", "ups", "cold_aisle", "hot_aisle", "text"] as const;
export type FloorObjectType = (typeof OBJECT_TYPES)[number];
export const MAX_OBJECTS = 200;
/** 高架地板一片 60 公分 */
export const TILE = 600;

export interface FloorItem {
  key: string; kind: "rack" | "object"; id: string;
  x: number; y: number; w: number; h: number; rot: number;
  type?: FloorObjectType; label?: string | null;
  /** 門軸在另一側（從房間裡面對門：不換是左開、換了是右開） */
  flip?: boolean;
}
export interface Canvas { w: number; h: number; /** 單位是公釐 */ real: boolean }
export interface Rect { l: number; t: number; r: number; b: number }
export interface View { k: number; tx: number; ty: number }
export interface Sized { key: string; w: number; h: number }

/** 新放進來的物件多大（公釐；寬 × 深） */
export const OBJECT_SIZES: Record<FloorObjectType, { w: number; h: number }> = {
  door: { w: 900, h: 120 }, wall: { w: 3000, h: 120 }, column: { w: 600, h: 600 },
  cooling: { w: 900, h: 900 }, panel: { w: 800, h: 300 }, ups: { w: 600, h: 900 },
  cold_aisle: { w: 3600, h: 1200 }, hot_aisle: { w: 3600, h: 1000 }, text: { w: 1800, h: 300 },
};
/** 不擋路的物件：機櫃可以疊在上面 */
const FLAT = new Set<FloorObjectType>(["cold_aisle", "hot_aisle", "text", "door"]);
export const isFlat = (i: FloorItem) => i.kind === "object" && !!i.type && FLAT.has(i.type);

const SHELF_DEPTH: Record<string, number> = { shelf: 450, wire_shelf: 450, wood_shelf: 300, angle_shelf: 450, kallax: 390, lackrack: 550, desk: 700 };
const LEGACY_W = 1100;

export const mod360 = (d: number) => ((Math.round(d) % 360) + 360) % 360;
const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

// ── 尺寸與座標 ──

export function footprint(r: { width_mm?: number | null; depth_mm?: number | null; kind?: string | null }): { w: number; h: number } {
  return { w: r.width_mm || rackDefaults(r.kind).width, h: r.depth_mm || SHELF_DEPTH[r.kind ?? ""] || 1000 };
}
export const roomCanvas = (w: number, h: number): Canvas => ({ w, h, real: true });
export const imageCanvas = (natW: number, natH: number): Canvas =>
  ({ w: LEGACY_W, h: natW > 0 && natH > 0 ? (LEGACY_W * natH) / natW : LEGACY_W * 0.6, real: false });

/** 只有底圖、沒設房間尺寸時的方塊大小：跟改版前一樣（手動拉過的用比例，否則固定寬、高看深度或 U 數）。 */
export function legacySize(r: { pos_w?: number | null; pos_h?: number | null; width_mm?: number | null; depth_mm?: number | null; u_height?: number },
                           c: Canvas): { w: number; h: number } {
  const w = r.pos_w != null ? r.pos_w * c.w : 46;
  if (r.width_mm && r.depth_mm) return { w, h: (w * r.depth_mm) / r.width_mm };
  return { w, h: r.pos_h != null ? r.pos_h * c.h : Math.round(34 + Math.min(60, r.u_height || 42) * 0.9) };
}

export function aabb(i: Pick<FloorItem, "x" | "y" | "w" | "h" | "rot">): Rect {
  const q = mod360(i.rot);
  let w = i.w, h = i.h;
  if (q === 90 || q === 270) { w = i.h; h = i.w; }
  else if (q !== 0 && q !== 180) {
    const a = (q * Math.PI) / 180, c = Math.abs(Math.cos(a)), s = Math.abs(Math.sin(a));
    w = i.w * c + i.h * s; h = i.w * s + i.h * c;
  }
  return { l: i.x - w / 2, t: i.y - h / 2, r: i.x + w / 2, b: i.y + h / 2 };
}
export function unionRect(rs: Rect[]): Rect {
  return rs.reduce((a, r) => ({ l: Math.min(a.l, r.l), t: Math.min(a.t, r.t), r: Math.max(a.r, r.r), b: Math.max(a.b, r.b) }),
                   { l: Infinity, t: Infinity, r: -Infinity, b: -Infinity });
}
export const boundsOf = (items: FloorItem[]): Rect => unionRect(items.map(aabb));

const r5 = (v: number) => Math.round(v * 1e5) / 1e5;
export function fractionOf(i: FloorItem, c: Canvas): { x: number; y: number; w: number; h: number } {
  return { x: r5(clamp(i.x / c.w, 0, 1)), y: r5(clamp(i.y / c.h, 0, 1)),
           w: clamp(r5(i.w / c.w), 0.0001, 2), h: clamp(r5(i.h / c.h), 0.0001, 2) };
}

/** 畫布換了大小。absolute：東西留在原本的實際位置（房間加大）；scale：照比例（有底圖，尺寸是在校正底圖）。
 *  機櫃的大小由呼叫端重算，這裡只動位置；物件照比例時大小也跟著換。 */
export function convertCanvas(items: FloorItem[], from: Canvas, to: Canvas, mode: "absolute" | "scale"): FloorItem[] {
  const fx = mode === "scale" ? to.w / from.w : 1, fy = mode === "scale" ? to.h / from.h : 1;
  return items.map((i) => {
    const o = i.kind === "object" ? { ...i, x: i.x * fx, y: i.y * fy, w: i.w * fx, h: i.h * fy } : { ...i, x: i.x * fx, y: i.y * fy };
    if (mode === "scale") return o;
    if (o.type === "door") {                                   // 靠右牆、下牆的門跟著牆走
      const b = aabb(i);
      if (from.w - b.r < 150 && b.l > 150) o.x += to.w - from.w;
      if (from.h - b.b < 150 && b.t > 150) o.y += to.h - from.h;
    }
    return pullInside(o, to);
  });
}
function pullInside(i: FloorItem, c: Canvas): FloorItem {
  const b = aabb(i), w = b.r - b.l, h = b.b - b.t;
  return { ...i, x: w >= c.w ? c.w / 2 : clamp(i.x, w / 2, c.w - w / 2), y: h >= c.h ? c.h / 2 : clamp(i.y, h / 2, c.h - h / 2) };
}

// ── 對齊與間距 ──

export interface Guide { axis: "x" | "y"; at: number; from: number; to: number }
export interface SnapOptions { tol: number; canvas: Canvas; /** 格線間距；不給就不貼格線 */ grid?: number }

/** 拖拉時要再移多少才對齊：先看別的機櫃與牆（邊對邊、中心對中心），附近沒有才貼格線。 */
export function snapMove(box: Rect, others: Rect[], o: SnapOptions): { dx: number; dy: number; guides: Guide[] } {
  const guides: Guide[] = [];
  const axis = (lo: number, hi: number, list: { lo: number; hi: number; from: number; to: number }[], size: number,
                name: "x" | "y", from: number, to: number): number => {
    const mid = (lo + hi) / 2;
    let best = Infinity, line: Guide | null = null;
    const hit = (d: number, at: number, a: number, b: number, guide: boolean) => {
      if (Math.abs(d) <= o.tol && Math.abs(d) < Math.abs(best) - 1e-6) {
        best = d;
        line = guide ? { axis: name, at, from: Math.min(from, a), to: Math.max(to, b) } : null;
      }
    };
    for (const e of list) {
      for (const at of [e.lo, e.hi]) { hit(at - lo, at, e.from, e.to, true); hit(at - hi, at, e.from, e.to, true); }
      hit((e.lo + e.hi) / 2 - mid, (e.lo + e.hi) / 2, e.from, e.to, true);
    }
    hit(-lo, 0, from, to, false); hit(size - hi, size, from, to, false);
    if (best === Infinity && o.grid) {
      for (const v of [lo, hi]) hit(Math.round(v / o.grid) * o.grid - v, 0, 0, 0, false);
    }
    if (line) guides.push(line);
    return best === Infinity ? 0 : best;
  };
  const dx = axis(box.l, box.r, others.map((e) => ({ lo: e.l, hi: e.r, from: e.t, to: e.b })), o.canvas.w, "x", box.t, box.b);
  const dy = axis(box.t, box.b, others.map((e) => ({ lo: e.t, hi: e.b, from: e.l, to: e.r })), o.canvas.h, "y", box.l, box.r);
  return { dx, dy, guides };
}

export interface Gap { side: "left" | "right" | "up" | "down"; dist: number; x1: number; y1: number; x2: number; y2: number }

/** 四個方向最近的東西離多遠：同一排（或同一欄）有機櫃量到機櫃，沒有就量到牆。貼著的不列。 */
export function gapsAround(box: Rect, others: Rect[], c: Canvas): Gap[] {
  const cx = (box.l + box.r) / 2, cy = (box.t + box.b) / 2;
  const inRow = others.filter((e) => e.t < box.b && e.b > box.t), inCol = others.filter((e) => e.l < box.r && e.r > box.l);
  const left = Math.max(0, ...inRow.filter((e) => e.r <= box.l + 1).map((e) => e.r));
  const right = Math.min(c.w, ...inRow.filter((e) => e.l >= box.r - 1).map((e) => e.l));
  const up = Math.max(0, ...inCol.filter((e) => e.b <= box.t + 1).map((e) => e.b));
  const down = Math.min(c.h, ...inCol.filter((e) => e.t >= box.b - 1).map((e) => e.t));
  const all: Gap[] = [
    { side: "left", dist: box.l - left, x1: left, y1: cy, x2: box.l, y2: cy },
    { side: "right", dist: right - box.r, x1: box.r, y1: cy, x2: right, y2: cy },
    { side: "up", dist: box.t - up, x1: cx, y1: up, x2: cx, y2: box.t },
    { side: "down", dist: down - box.b, x1: cx, y1: box.b, x2: cx, y2: down },
  ];
  return all.filter((g) => g.dist > 1);
}

/** 位移不可以把東西帶出房間；本來就超出去的不會被強迫跳進來，只是不能再往外。 */
export function clampDelta(b: Rect, dx: number, dy: number, c: Canvas): { dx: number; dy: number } {
  const one = (d: number, lo: number, hi: number, size: number) => clamp(d, Math.min(0, -lo), Math.max(0, size - hi)) || 0;
  return { dx: one(dx, b.l, b.r, c.w), dy: one(dy, b.t, b.b, c.h) };
}

/** 門靠近牆：貼上去並轉成開向房間（背後朝牆）。離每面牆都遠（或沒有房間尺寸）就不動；
 *  `tol` 給 Infinity 就一律貼到最近的牆（看中心點離哪一面近）。 */
export function dockDoor(i: FloorItem, c: Canvas, tol: number): FloorItem {
  if (!c.real) return i;
  const b = aabb(i);
  const near = (tol === Infinity ? [{ d: i.y, rot: 0 }, { d: c.w - i.x, rot: 90 }, { d: c.h - i.y, rot: 180 }, { d: i.x, rot: 270 }]
    : [{ d: b.t, rot: 0 }, { d: c.w - b.r, rot: 90 }, { d: c.h - b.b, rot: 180 }, { d: b.l, rot: 270 }])
    .sort((x, y) => x.d - y.d)[0];
  if (near.d > tol) return i;
  const half = i.h / 2;
  const o = { ...i, rot: near.rot };
  if (near.rot === 0) o.y = half; else if (near.rot === 180) o.y = c.h - half;
  else if (near.rot === 90) o.x = c.w - half; else o.x = half;
  return pullInside(o, c);
}

const hits = (a: Rect, b: Rect, eps: number) => a.l < b.r - eps && a.r > b.l + eps && a.t < b.b - eps && a.b > b.t + eps;

/** 疊在一起的機櫃（也包括壓到柱子、牆、冷氣）。緊鄰不算；斜放的用外框估，寧可不報也不要誤報。 */
export function overlapping(items: FloorItem[]): Set<string> {
  const solid = items.filter((i) => !isFlat(i)).map((i) => ({ i, b: i.rot % 90 ? inner(i) : aabb(i) }));
  const out = new Set<string>();
  for (let a = 0; a < solid.length; a++) for (let b = a + 1; b < solid.length; b++) {
    if (solid[a].i.kind !== "rack" && solid[b].i.kind !== "rack") continue;
    if (hits(solid[a].b, solid[b].b, 5)) { out.add(solid[a].i.key); out.add(solid[b].i.key); }
  }
  return out;
}
function inner(i: FloorItem): Rect {
  const s = Math.min(i.w, i.h) / 2;
  return { l: i.x - s, t: i.y - s, r: i.x + s, b: i.y + s };
}
export const itemsIn = (items: FloorItem[], r: Rect): FloorItem[] => items.filter((i) => hits(aabb(i), r, 0));

// ── 多選操作（回傳新的陣列，順序不變）──

export type AlignMode = "left" | "center" | "right" | "top" | "middle" | "bottom";
export function alignItems(items: FloorItem[], mode: AlignMode): FloorItem[] {
  const g = boundsOf(items);
  return items.map((i) => {
    const b = aabb(i);
    switch (mode) {
      case "left": return { ...i, x: i.x + g.l - b.l };
      case "right": return { ...i, x: i.x + g.r - b.r };
      case "center": return { ...i, x: (g.l + g.r) / 2 };
      case "top": return { ...i, y: i.y + g.t - b.t };
      case "bottom": return { ...i, y: i.y + g.b - b.b };
      default: return { ...i, y: (g.t + g.b) / 2 };
    }
  });
}

export function distribute(items: FloorItem[], axis: "h" | "v"): FloorItem[] {
  if (items.length < 3) return items;
  const size = (i: FloorItem) => { const b = aabb(i); return axis === "h" ? b.r - b.l : b.b - b.t; };
  const pos = (i: FloorItem) => (axis === "h" ? i.x : i.y);
  const sorted = [...items].sort((a, b) => pos(a) - pos(b));
  const first = sorted[0], last = sorted[sorted.length - 1];
  const start = pos(first) - size(first) / 2, end = pos(last) + size(last) / 2;
  const gap = (end - start - sorted.reduce((s, i) => s + size(i), 0)) / (sorted.length - 1);
  const at = new Map<string, number>();
  let p = start;
  for (const i of sorted) { at.set(i.key, p + size(i) / 2); p += size(i) + gap; }
  return items.map((i) => (axis === "h" ? { ...i, x: at.get(i.key)! } : { ...i, y: at.get(i.key)! }));
}

/** 排成一列：並排、正面同一條線、同一個朝向（照最前面那一台）。選取範圍比較高的就排成直的。 */
export function lineUp(items: FloorItem[]): FloorItem[] {
  if (items.length < 2) return items;
  const g = boundsOf(items);
  const horizontal = g.r - g.l >= g.b - g.t;
  const sorted = [...items].sort((a, b) => (horizontal ? a.x - b.x : a.y - b.y));
  const head = sorted[0], hb = aabb(head);
  const at = new Map<string, FloorItem>();
  let p = horizontal ? hb.l : hb.t;
  for (const i of sorted) {
    const n = { ...i, rot: head.rot }, b = aabb(n), w = b.r - b.l, h = b.b - b.t;
    if (horizontal) { n.x = p + w / 2; n.y = mod360(head.rot) === 180 ? hb.t + h / 2 : hb.b - h / 2; p += w; }
    else { n.y = p + h / 2; n.x = mod360(head.rot) === 90 ? hb.l + w / 2 : hb.r - w / 2; p += h; }
    at.set(i.key, n);
  }
  return items.map((i) => at.get(i.key)!);
}

export function rotateItems(items: FloorItem[], deg: number): FloorItem[] {
  if (items.length === 1) return [{ ...items[0], rot: mod360(items[0].rot + deg) }];
  const g = boundsOf(items), cx = (g.l + g.r) / 2, cy = (g.t + g.b) / 2, a = (deg * Math.PI) / 180;
  const c = Math.round(Math.cos(a) * 1e9) / 1e9, s = Math.round(Math.sin(a) * 1e9) / 1e9;
  return items.map((i) => ({ ...i, rot: mod360(i.rot + deg),
                             x: cx + (i.x - cx) * c - (i.y - cy) * s, y: cy + (i.x - cx) * s + (i.y - cy) * c }));
}

/** 拉某一邊或某個角（hx、hy 是 -1 / 0 / 1，在物件自己的方向上）；對邊不動。aspect＝高 ÷ 寬，給了就鎖比例。 */
export function resizeItem(i: FloorItem, hx: number, hy: number, dx: number, dy: number, min: number, aspect?: number): FloorItem {
  const a = (i.rot * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a);
  const lx = dx * c + dy * s, ly = -dx * s + dy * c;
  const w = Math.max(min, i.w + hx * lx);
  const h = aspect ? w * aspect : Math.max(min, i.h + hy * ly);
  const ox = (hx * (w - i.w)) / 2, oy = (hy * (h - i.h)) / 2;
  const r = (v: number) => Math.round(v * 1000) / 1000;
  return { ...i, w: r(w), h: r(h), x: r(i.x + ox * c - oy * s), y: r(i.y + ox * s + oy * c) };
}

// ── 自動排列 ──

export interface ArrangeOptions {
  perRow: number; /** 冷通道（正面對正面）寬 */ cold: number; /** 熱通道（背對背）寬 */ hot: number;
  /** 左上角從哪裡開始 */ x: number; y: number; /** 每排直的排 */ vertical: boolean;
}
export interface Arranged {
  items: { key: string; x: number; y: number; rot: number }[];
  aisles: { type: "cold_aisle" | "hot_aisle"; x: number; y: number; w: number; h: number }[];
  rows: number; /** 右下角到哪裡 */ right: number; bottom: number;
}
/** 排成幾排、正面對正面：第 1、2 排中間是冷通道，第 2、3 排背對背、中間是熱通道，依此類推。同一排的正面齊平。 */
export function autoArrange(list: Sized[], o: ArrangeOptions): Arranged {
  const per = Math.max(1, Math.floor(o.perRow));
  const rows: Sized[][] = [];
  for (let i = 0; i < list.length; i += per) rows.push(list.slice(i, i + per));
  const items: Arranged["items"] = [], aisles: Arranged["aisles"] = [];
  let y = 0, wide = 0, prevW = 0;
  rows.forEach((row, ri) => {
    const down = ri % 2 === 0;                                 // 這一排的正面朝向冷通道那一側
    const depth = Math.max(...row.map((r) => r.h)), width = row.reduce((s, r) => s + r.w, 0);
    if (ri > 0) {
      const cold = !down, gap = cold ? o.cold : o.hot;
      aisles.push({ type: cold ? "cold_aisle" : "hot_aisle", x: Math.max(width, prevW) / 2, y: y + gap / 2, w: Math.max(width, prevW), h: gap });
      y += gap;
    }
    let x = 0;
    for (const r of row) {
      items.push({ key: r.key, x: x + r.w / 2, y: down ? y + depth - r.h / 2 : y + r.h / 2, rot: down ? 0 : 180 });
      x += r.w;
    }
    y += depth; prevW = width; wide = Math.max(wide, width);
  });
  const usable = aisles.filter((a) => a.h > 0);
  if (!o.vertical) {
    return { items: items.map((i) => ({ ...i, x: o.x + i.x, y: o.y + i.y })), aisles: usable.map((a) => ({ ...a, x: o.x + a.x, y: o.y + a.y })),
             rows: rows.length, right: o.x + wide, bottom: o.y + y };
  }
  return { items: items.map((i) => ({ key: i.key, x: o.x + i.y, y: o.y + i.x, rot: i.rot === 0 ? 270 : 90 })),
           aisles: usable.map((a) => ({ type: a.type, x: o.x + a.y, y: o.y + a.x, w: a.h, h: a.w })),
           rows: rows.length, right: o.x + y, bottom: o.y + wide };
}

/** 四周留的走道 */
export const MARGIN = 1200;
export const perRowFor = (n: number) => clamp(Math.ceil(Math.sqrt(n * 2.5)), 4, 12);
const upTo = (v: number, step: number) => Math.ceil(v / step) * step;
/** 還沒設定房間時先給一個放得下所有機櫃的大小（以 60 公分地板為單位，最小 6 × 4.8 公尺）。 */
export function suggestRoom(list: Sized[]): Canvas {
  const a = autoArrange(list, { perRow: perRowFor(list.length), cold: 1200, hot: 1200, x: MARGIN, y: MARGIN, vertical: false });
  return roomCanvas(Math.max(6000, upTo((list.length ? a.right : 0) + MARGIN, TILE)), Math.max(4800, upTo((list.length ? a.bottom : 0) + MARGIN, TILE)));
}

function freeSpot(size: { w: number; h: number }, items: FloorItem[], c: Canvas): { x: number; y: number } | null {
  const step = c.real ? TILE / 2 : c.w / 40, busy = items.filter((i) => !isFlat(i)).map(aabb);
  const edge = Math.min(c.real ? TILE : step, Math.max(0, (c.w - size.w) / 2), Math.max(0, (c.h - size.h) / 2));
  for (let t = edge; t + size.h <= c.h + 1; t += step) for (let l = edge; l + size.w <= c.w + 1; l += step) {
    const r = { l, t, r: l + size.w, b: t + size.h };
    if (!busy.some((b) => hits(b, r, 1))) return { x: l + size.w / 2, y: t + size.h / 2 };
  }
  return null;
}
/** 找一個不會疊到別人的空位；真的塞滿了就放中間。 */
export const findFree = (size: { w: number; h: number }, items: FloorItem[], c: Canvas): { x: number; y: number } =>
  freeSpot(size, items, c) ?? { x: c.w / 2, y: c.h / 2 };

/** 畫布單位 ÷ 公釐。沒設定房間尺寸時沒有真實大小，以「機櫃寬 46 單位＝600 mm」估，走道與物件才不會大得離譜 */
export const unitOf = (c: Canvas): number => (c.real ? 1 : 46 / 600);

/** 自動排列放進現在的房間：先試正中間，再找空位；放不下而且可以加大，就把房間往下、往右加大。 */
export function planArrange(o: {
  canvas: Canvas; items: FloorItem[]; racks: (Sized & { id: string })[]; /** 全部重排（先拿掉目前的機櫃） */ replace: boolean;
  perRow: number; /** mm */ cold: number; /** mm */ hot: number; vertical: boolean; /** 加上走道標示 */ aisles: boolean; grow: boolean;
}): { items: FloorItem[]; canvas: Canvas; rows: number; fits: boolean } {
  const u = unitOf(o.canvas), M = MARGIN * u;
  const mine = new Set(o.racks.map((r) => r.id));
  const keep = o.items.filter((i) => (i.kind === "rack" ? !mine.has(i.id) : !(o.replace && o.aisles && (i.type === "cold_aisle" || i.type === "hot_aisle"))));
  if (!o.racks.length) return { items: keep, canvas: o.canvas, rows: 0, fits: true };
  const at = (x: number, y: number) => autoArrange(o.racks, { perRow: o.perRow, cold: o.cold * u, hot: o.hot * u, x, y, vertical: o.vertical });
  const size = at(0, 0), w = size.right, h = size.bottom, solid = keep.filter((i) => !isFlat(i));
  let canvas = o.canvas, spot: { x: number; y: number } | null = null, items = keep;
  if (w <= canvas.w && h <= canvas.h) {
    const c = { l: (canvas.w - w) / 2, t: (canvas.h - h) / 2, r: (canvas.w + w) / 2, b: (canvas.h + h) / 2 };
    const wide = { l: c.l - 300 * u, t: c.t - 300 * u, r: c.r + 300 * u, b: c.b + 300 * u };
    if (!solid.some((i) => hits(aabb(i), wide, 1))) spot = { x: c.l, y: c.t };
    else {
      // 跟既有的機櫃隔一條走道；真的擠不出來才緊鄰著放
      for (const g of [o.cold * u, 0]) {
        const f = freeSpot({ w: w + g * 2, h: h + g * 2 }, keep, canvas);
        if (f) { spot = { x: f.x - w / 2, y: f.y - h / 2 }; break; }
      }
    }
  }
  if (!spot && o.grow) {
    const top = solid.length ? Math.max(boundsOf(solid).b + o.cold * u, M) : M;
    const next = { ...canvas, w: Math.max(canvas.w, upTo(w + M * 2, TILE)), h: Math.max(canvas.h, upTo(top + h + M, TILE)) };
    items = convertCanvas(keep, canvas, next, "absolute"); canvas = next;
    spot = { x: (canvas.w - w) / 2, y: top };
  }
  const done = at(spot?.x ?? (canvas.w - w) / 2, spot?.y ?? (canvas.h - h) / 2), by = new Map(o.racks.map((r) => [r.key, r]));
  const racks = done.items.map((i): FloorItem => { const r = by.get(i.key)!; return { key: r.key, kind: "rack", id: r.id, x: i.x, y: i.y, w: r.w, h: r.h, rot: i.rot }; });
  const used = new Set(items.map((i) => i.id));
  const aisles = o.aisles ? done.aisles.map((a): FloorItem => { const id = newId(used); return { key: `o:${id}`, kind: "object", id, type: a.type, x: a.x, y: a.y, w: a.w, h: a.h, rot: 0, label: null }; }) : [];
  return { items: [...items, ...aisles, ...racks], canvas, rows: size.rows, fits: !!spot };
}
/** 房間物件的代號：這張圖裡不重複就好 */
export function newId(used: Set<string>): string {
  let n = used.size + 1;
  while (used.has(`o${n}`)) n++;
  used.add(`o${n}`);
  return `o${n}`;
}

// ── 檢視 ──

export function fitView(c: Canvas, vw: number, vh: number, pad: number): View {
  const k = Math.max(1e-6, Math.min((vw - pad * 2) / c.w, (vh - pad * 2) / c.h));
  return { k, tx: (vw - c.w * k) / 2, ty: (vh - c.h * k) / 2 };
}
export function zoomAt(v: View, px: number, py: number, factor: number, min: number, max: number): View {
  const k = clamp(v.k * factor, min, max), f = k / v.k;
  return { k, tx: px - (px - v.tx) * f, ty: py - (py - v.ty) * f };
}
/** 尺標多少公釐標一次：畫面上至少隔 50 px */
export function rulerStep(k: number): number {
  return [500, 1000, 2000, 5000, 10_000, 20_000, 50_000].find((s) => s * k >= 50) ?? 100_000;
}

// ── 復原 ──

export class FloorHistory<T> {
  private stack: string[]; private at = 0;
  constructor(first: T, private readonly limit = 100) { this.stack = [JSON.stringify(first)]; }
  push(s: T): void {
    const j = JSON.stringify(s);
    if (j === this.stack[this.at]) return;
    this.stack = [...this.stack.slice(0, this.at + 1), j].slice(-this.limit);
    this.at = this.stack.length - 1;
  }
  get canUndo() { return this.at > 0; }
  get canRedo() { return this.at < this.stack.length - 1; }
  get current(): string { return this.stack[this.at]; }
  undo(): T | null { return this.canUndo ? (JSON.parse(this.stack[--this.at]) as T) : null; }
  redo(): T | null { return this.canRedo ? (JSON.parse(this.stack[++this.at]) as T) : null; }
}
