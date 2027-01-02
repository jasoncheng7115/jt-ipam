/**
 * 接線圖的走線：給每條線兩端在畫面上的位置，算出要畫的折線。純計算，不碰 DOM。
 *
 * - 線從插孔短短出來，沿設備邊緣橫走到機櫃側邊，上下走一段再橫著進另一端；同一側的線各走各的道，不重疊
 * - 很近的跳線（隔幾個 U、孔位差不多對齊）直接連，不繞到側邊
 * - 同樣的資料每次算出來都一樣（照 id 排），多一條線不會讓別條換邊以外的位置亂跳
 * - 使用者拖過的（route）照他拖的位置；長度記成 mm，縮放、換螢幕都一樣
 */
export type Shape = "side" | "horizontal" | "direct" | "orthogonal";
export type Side = "left" | "right";
export type ShapeMode = "auto" | Shape;
export type SideMode = "smart" | "balanced" | Side;
/** 跨機櫃的線怎麼過去：從機櫃上面、下面繞，或直接拉過去 */
export type Cross = "over" | "under" | "direct";
export type CrossMode = "auto" | Cross;
export interface CableRoute { cross?: Cross | null; shape?: Shape | null; side?: Side | null; out_mm?: number | null; a_mm?: number | null; b_mm?: number | null }
export interface Pt { x: number; y: number }
/** 一座機櫃的一面。left／right 是設備區的邊緣，outL／outR 是那一側第一條道可以從哪裡開始（有直立 PDU 時在它外面） */
export interface Panel { left: number; right: number; top: number; bottom: number; outL: number; outR: number; /** 外框的上下緣：從上面、下面繞的線走在它外面 */ outT?: number; outB?: number; /** 機櫃多時分成上下兩排：在第幾排 */ row?: number; /** 這一面的設備：斜拉的線不從別台上面跨過去 */ boxes?: { id: string; x: number; y: number; w: number; h: number }[]; blockedL?: boolean; blockedR?: boolean; pxPerMm: number; unit: number; /** 另一端不在畫面上時，標籤從哪裡開始寫、一行字佔多高 */ tagR?: number; tagH?: number }
/** 線的一端：插孔中心、孔的半高，和那台設備的上下緣 */
export interface EndAt extends Pt { panel: number; half: number; top: number; bottom: number; device: string }
export interface Wire { id: string; a: EndAt; /** 另一端不在畫面上：null，線畫到側邊 */ b: EndAt | null; route?: CableRoute | null }
export interface Drawn { id: string; d: string; pts: Pt[]; shape: Shape; side: Side | null; /** 可以拖的三段：直的那段、A 端與 B 端橫的那段 */ seg: { out?: [Pt, Pt]; a?: [Pt, Pt]; b?: [Pt, Pt] }; /** 另一端不在畫面上：標籤放這裡 */ tag?: Pt & { side: Side } }

const NEAR_UNITS = 3.2;
/** 從機櫃上面、下面繞的線，一條佔多高（mm） */
export const VIA = 5;
const rowOf = (p?: Panel) => p?.row ?? 0;
/** 兩端在不同排的機櫃：一律走兩排中間的空隙，跟「跨櫃的線」選哪一種無關 */
const between = (w: Wire, panels: Panel[]) => !!w.b && rowOf(panels[w.a.panel]) !== rowOf(panels[w.b.panel]);
/** 自動：隔壁直接拉，中間隔著別座的從上面繞 */
export const crossOf = (w: Wire, mode: CrossMode, panels: Panel[]): Cross | "row" | null => (!w.b || w.b.panel === w.a.panel ? null : between(w, panels) ? "row" : w.route?.cross ?? (mode !== "auto" ? mode : Math.abs(w.b.panel - w.a.panel) > 1 ? "over" : "direct"));
/** 跨櫃的線從這一座的哪一側出去：往另一座的那一側；正好在上下兩排的同一直欄時都走右側 */
function toward(from: number, to: number, panels: Panel[]): Side {
  const p = panels[from], q = panels[to], dx = (q.left + q.right - p.left - p.right) / 2;
  return dx < 0 && Math.abs(dx) > (p.right - p.left) * 0.3 ? "left" : "right";
}
const byId = (p: { id: string }, q: { id: string }) => (p.id < q.id ? -1 : p.id > q.id ? 1 : 0);

/** 圓角折線 */
export function rounded(pts: Pt[], r: number): string {
  const p = pts.filter((q, i) => !i || Math.abs(q.x - pts[i - 1].x) > 0.05 || Math.abs(q.y - pts[i - 1].y) > 0.05), f = (n: number) => Math.round(n * 10) / 10;
  if (p.length < 2) return p.length ? `M${f(p[0].x)} ${f(p[0].y)}` : "";
  let d = `M${f(p[0].x)} ${f(p[0].y)}`;
  for (let i = 1; i < p.length - 1; i++) {
    const a = p[i - 1], b = p[i], c = p[i + 1], ab = Math.hypot(b.x - a.x, b.y - a.y), bc = Math.hypot(c.x - b.x, c.y - b.y), k = Math.min(r, ab / 2, bc / 2);
    d += `L${f(b.x + ((a.x - b.x) / ab) * k)} ${f(b.y + ((a.y - b.y) / ab) * k)}Q${f(b.x)} ${f(b.y)} ${f(b.x + ((c.x - b.x) / bc) * k)} ${f(b.y + ((c.y - b.y) / bc) * k)}`;
  }
  const e = p[p.length - 1];
  return `${d}L${f(e.x)} ${f(e.y)}`;
}

/** 兩端之間還夾著別台設備：直接拉過去會蓋在它上面 */
function overOther(w: Wire, p: Panel): boolean {
  const [up, low] = w.a.y <= w.b!.y ? [w.a, w.b!] : [w.b!, w.a], l = Math.min(up.x, low.x), r = Math.max(up.x, low.x);
  return !!p.boxes?.some((q) => q.id !== up.device && q.id !== low.device && q.y > up.bottom - 1 && q.y + q.h < low.top + 1 && q.x < r && q.x + q.w > l);
}
/** 這條線畫成哪一種：自己指定的優先，再看整體設定；自動時很近的直接連 */
export function shapeOf(w: Wire, mode: ShapeMode, panels: Panel[]): Shape {
  if (w.route?.shape) return w.route.shape;
  if (w.route?.side) return mode === "horizontal" ? "horizontal" : "side";
  if (!w.b) return "side";
  if (mode !== "auto") return mode;
  const p = panels[w.a.panel];
  return w.a.panel === w.b.panel && Math.abs(w.a.y - w.b.y) < NEAR_UNITS * p.unit && Math.abs(w.a.x - w.b.x) < (p.right - p.left) * 0.3 && !overOther(w, p) ? "direct" : "side";
}

/** 每條線走哪一側 */
export function sidesOf(wires: Wire[], shapes: Map<string, Shape>, mode: SideMode, panels: Panel[]): Map<string, Side> {
  const out = new Map<string, Side>(), count = panels.map(() => ({ left: 0, right: 0 })), rest: Wire[] = [];
  for (const w of [...wires].sort(byId)) {
    const s = shapes.get(w.id)!;
    if (s === "direct" || s === "orthogonal") continue;
    const fixed: Side | null = w.b && w.b.panel !== w.a.panel ? toward(w.a.panel, w.b.panel, panels) : !w.b ? "right" : w.route?.side ?? (mode === "left" || mode === "right" ? mode : null);
    if (fixed) { out.set(w.id, fixed); count[w.a.panel][fixed]++; } else rest.push(w);
  }
  const cost = (w: Wire, s: Side) => { const p = panels[w.a.panel], at = s === "left" ? p.left : p.right; return Math.abs(w.a.x - at) + Math.abs(w.b!.x - at) + ((s === "left" ? p.blockedL : p.blockedR) ? (p.right - p.left) * 0.25 : 0); };
  if (mode === "balanced") {
    panels.forEach((_p, i) => {
      const mine = rest.filter((w) => w.a.panel === i).sort((x, y) => cost(x, "left") - cost(x, "right") - (cost(y, "left") - cost(y, "right")) || byId(x, y));
      const total = mine.length + count[i].left + count[i].right, first = mine[Math.floor(total / 2) - count[i].left];
      // 兩側條數相差最多 1；多出來的那一條走比較近的那一側
      const extra = total % 2 && first && cost(first, "left") <= cost(first, "right") ? 1 : 0, n = Math.max(0, Math.min(mine.length, Math.floor(total / 2) + extra - count[i].left));
      mine.forEach((w, k) => out.set(w.id, k < n ? "left" : "right"));
    });
    return out;
  }
  for (const w of rest) {
    const c = count[w.a.panel], crowd = (panels[w.a.panel].right - panels[w.a.panel].left) * 0.006;       // 兩側差不多近時，走線比較少的那一側
    const s: Side = cost(w, "left") + c.left * crowd <= cost(w, "right") + c.right * crowd ? "left" : "right";
    out.set(w.id, s); c[s]++;
  }
  return out;
}

interface Run { id: string; end: "a" | "b"; at: EndAt; side: Side; y: number; up: boolean }

/** 橫的那一段離插孔多遠：同一台設備、同一側、同一個方向的線排開；離側邊近的貼著插孔，遠的繞在外面，才不會互相切過去 */
function runs(wires: Wire[], sides: Map<string, Side>, shapes: Map<string, Shape>, panels: Panel[]): Map<string, Run> {
  const all: Run[] = [];
  for (const w of wires) for (const end of ["a", "b"] as const) {
    const at = w[end], side = sides.get(w.id);
    if (!at || !side) continue;
    const other = end === "a" ? w.b : w.a, mid = (at.top + at.bottom) / 2, tall = at.bottom - at.top;
    const up = Math.abs(at.y - mid) > tall * 0.08 ? at.y < mid : !!other && other.y < at.y;
    const s: Side = other && other.panel !== at.panel ? toward(at.panel, other.panel, panels) : side;
    all.push({ id: w.id, end, at, side: s, y: at.y, up });
  }
  const groups = new Map<string, Run[]>();
  for (const r of all) { const k = `${r.at.panel};${r.at.device};${r.side};${r.up}`; groups.set(k, [...(groups.get(k) ?? []), r]); }
  for (const g of groups.values()) {
    const p = panels[g[0].at.panel], k = p.pxPerMm, dir = g[0].up ? -1 : 1;
    g.sort((x, y) => (x.side === "left" ? x.at.x - y.at.x : y.at.x - x.at.x) || byId(x, y));
    const start = g[0].up ? Math.min(...g.map((r) => r.at.y - r.at.half)) : Math.max(...g.map((r) => r.at.y + r.at.half));
    const edge = g[0].up ? g[0].at.top : g[0].at.bottom, room = Math.max(4 * k, Math.abs(edge - start) + 3 * k);
    const step = Math.min(3.4 * k, room / (g.length + 1));
    g.forEach((r, i) => { r.y = start + dir * step * (i + 1); });
  }
  for (const w of wires) if (shapes.get(w.id) === "horizontal") for (const end of ["a", "b"] as const) { const r = all.find((x) => x.id === w.id && x.end === end); if (r) r.y = r.at.y; }
  for (const w of wires) for (const [end, mm] of [["a", w.route?.a_mm], ["b", w.route?.b_mm]] as const) { const r = mm == null ? null : all.find((x) => x.id === w.id && x.end === end); if (r) r.y = r.at.y + mm! * panels[r.at.panel].pxPerMm; }
  return new Map(all.map((r) => [`${r.id};${r.end}`, r]));
}

/** 直的那一段：每一側由內往外分道，短的走裡面；上下不重疊的可以共用一道 */
function lanes(wires: Wire[], sides: Map<string, Side>, run: Map<string, Run>, panels: Panel[], via: Map<string, number>): Map<string, number> {
  const out = new Map<string, number>();
  panels.forEach((p, i) => {
    for (const side of ["left", "right"] as const) {
      const mine = wires.flatMap((w) => {
        const Y = via.get(w.id), to = w.b && Y != null && w.b.panel === i && toward(i, w.a.panel, panels) === side ? `${w.id};b` : null;      // 繞過來的線，在另一座也要佔一道
        if (!to && (w.a.panel !== i || sides.get(w.id) !== side)) return [];
        const ya = run.get(to ?? `${w.id};a`)!.y, yb = Y ?? (w.b ? run.get(`${w.id};b`)!.y : ya);
        return [{ w, key: to ?? w.id, lo: Math.min(ya, yb), hi: Math.max(ya, yb) }];
      }).sort((x, y) => x.hi - x.lo - (y.hi - y.lo) || byId(x.w, y.w));
      const used: { lo: number; hi: number }[][] = [];
      const lane = new Map(mine.map((m) => {
        let n = used.findIndex((l) => l.every((o) => m.hi < o.lo - 2 || m.lo > o.hi + 2));
        if (n < 0) { n = used.length; used.push([]); }
        used[n].push(m);
        return [m.key, n];
      }));
      const step = Math.min(9, 110 / Math.max(1, used.length)) * p.pxPerMm, dir = side === "left" ? -1 : 1, edge = side === "left" ? p.left : p.right;
      for (const m of mine) out.set(m.key, m.key === m.w.id && m.w.route?.out_mm != null ? edge + dir * m.w.route.out_mm * p.pxPerMm : (side === "left" ? p.outL : p.outR) + dir * step * (lane.get(m.key)! + 1));
    }
  });
  return out;
}

/** 繞過去的線橫的那一段在哪個高度：近的走裡面、遠的走外面，少交叉。分成兩排時，上排從下面繞的與跨排的都走中間的空隙 */
function viaOf(wires: Wire[], panels: Panel[], mode: CrossMode): Map<string, number> {
  const out = new Map<string, number>(), far = (w: Wire) => Math.abs((panels[w.a.panel].left - panels[w.b!.panel].left));
  const order = (x: Wire, y: Wire) => far(x) - far(y) || Math.abs(x.a.x - x.b!.x) - Math.abs(y.a.x - y.b!.x) || byId(x, y);
  for (const row of new Set(panels.map(rowOf))) for (const to of ["over", "under"] as const) {
    const here = panels.filter((p) => rowOf(p) === row), how = (w: Wire) => crossOf(w, mode, panels);
    const mine = [...wires.filter((w) => how(w) === to && rowOf(panels[w.a.panel]) === row).sort(order), ...(to === "under" && row === 0 ? wires.filter((w) => how(w) === "row").sort(order) : [])];
    const edge = to === "over" ? Math.min(...here.map((p) => p.outT ?? p.top)) : Math.max(...here.map((p) => p.outB ?? p.bottom));
    mine.forEach((w, n) => out.set(w.id, edge + (to === "over" ? -1 : 1) * (6 + n * VIA) * panels[w.a.panel].pxPerMm));
  }
  return out;
}

export function layout(panels: Panel[], wires: Wire[], opts: { shape: ShapeMode; side: SideMode; cross?: CrossMode }): Drawn[] {
  const shapes = new Map(wires.map((w) => [w.id, w.b && w.a.panel !== w.b.panel ? "side" as Shape : shapeOf(w, opts.shape, panels)]));
  const sides = sidesOf(wires, shapes, opts.side, panels), run = runs(wires, sides, shapes, panels),
    via = viaOf(wires, panels, opts.cross ?? "auto"), lane = lanes(wires, sides, run, panels, via);
  // 就近折線：同一對設備之間的橫段排開
  const mids = new Map<string, number>(), pairs = new Map<string, Wire[]>();
  for (const w of wires) if (shapes.get(w.id) === "orthogonal" && w.b) { const k = [w.a.device, w.b.device].sort().join(";"); pairs.set(k, [...(pairs.get(k) ?? []), w]); }
  for (const g of pairs.values()) { g.sort((x, y) => x.a.x - y.a.x || byId(x, y)); const gap = Math.abs(g[0].a.y - g[0].b!.y), step = Math.min(3.4 * panels[g[0].a.panel].pxPerMm, (gap * 0.6) / g.length); g.forEach((w, i) => mids.set(w.id, (w.a.y + w.b!.y) / 2 + (i - (g.length - 1) / 2) * step)); }
  const out = wires.map((w): Drawn => {
    const { a, b } = w, p = panels[a.panel], shape = shapes.get(w.id)!, k = p.pxPerMm, r = 5 * k, A = { x: a.x, y: a.y };
    if (b && shape === "direct") {
      const B = { x: b.x, y: b.y }, dy = (b.y - a.y) * 0.42, bow = Math.abs(b.y - a.y) < p.unit * 0.5 ? p.unit * 0.8 : 0, f = (n: number) => Math.round(n * 10) / 10;    // 同一排的兩個孔：往下垂一點，看得出是一條線
      return { id: w.id, pts: [A, B], shape, side: null, seg: {}, d: `M${f(a.x)} ${f(a.y)}C${f(a.x)} ${f(a.y + dy + bow)} ${f(b.x)} ${f(b.y - dy + bow)} ${f(b.x)} ${f(b.y)}` };
    }
    if (b && shape === "orthogonal") {
      const y = w.route?.a_mm != null ? a.y + w.route.a_mm * k : mids.get(w.id)!, s: [Pt, Pt] = [{ x: a.x, y }, { x: b.x, y }], pts = [A, ...s, { x: b.x, y: b.y }];
      return { id: w.id, pts, shape, side: null, seg: { a: s }, d: rounded(pts, r) };
    }
    const side = sides.get(w.id)!, X = lane.get(w.id)!, ya = run.get(`${w.id};a`)!.y, dir = side === "left" ? -1 : 1;
    if (!b) {
      const pts = [A, { x: a.x, y: ya }, { x: X, y: ya }];
      return { id: w.id, pts, shape, side, seg: {}, d: "", tag: { x: side === "right" && p.tagR != null ? p.tagR : (side === "left" ? p.outL : p.outR) + dir * 30 * k, y: ya, side } };
    }
    const yb = run.get(`${w.id};b`)!.y, B = { x: b.x, y: b.y };
    const over = via.get(w.id);
    if (over != null) {
      // 從機櫃上面或下面繞過去
      const Y = lane.get(`${w.id};b`)!, pts = [A, { x: a.x, y: ya }, { x: X, y: ya }, { x: X, y: over }, { x: Y, y: over }, { x: Y, y: yb }, { x: b.x, y: yb }, B];
      return { id: w.id, pts, shape, side, seg: { out: [pts[2], pts[3]], a: [pts[1], pts[2]], b: [pts[5], pts[6]] }, d: rounded(pts, r) };
    }
    const pts = [A, { x: a.x, y: ya }, { x: X, y: ya }, { x: X, y: yb }, { x: b.x, y: yb }, B];
    return { id: w.id, pts, shape, side, seg: { out: [pts[2], pts[3]], a: [pts[1], pts[2]], b: [pts[3], pts[4]] }, d: rounded(pts, r) };
  });
  // 另一端不在畫面上的：標籤上下排開，不疊在一起，也避開橫著經過那裡、往別座機櫃去的線
  panels.forEach((p, i) => {
    const mine = out.filter((o) => o.tag && wires.find((w) => w.id === o.id)!.a.panel === i).sort((x, y) => x.tag!.y - y.tag!.y || byId(x, y));
    if (!mine.length) return;
    const line = p.tagH ?? 15, x0 = mine[0].tag!.x, clear = line * 0.5 + 3, taken = out.filter((o) => !o.tag).flatMap((o) => o.pts.flatMap((q, j) => {
      const n = o.pts[j + 1];
      return n && Math.abs(n.y - q.y) < 0.5 && Math.min(q.x, n.x) < x0 + 60 && Math.max(q.x, n.x) > x0 + 10 && o.shape !== "direct" ? [q.y] : [];
    }));
    // 擠在一起的一群以它們的中心往上下排開（不是一路往下推），最下面的不超出機櫃
    const groups: { n: number; mid: number }[] = [], high = (p.outT ?? p.top) + line / 2, low = (p.outB ?? p.bottom) - line / 2;
    const keep = (g: { n: number; mid: number }) => { const half = ((g.n - 1) / 2) * line; g.mid = Math.max(high + half, Math.min(g.mid, low - half)); return g; };
    for (const o of mine) {
      let g = keep({ n: 1, mid: o.tag!.y });
      for (let q = groups[groups.length - 1]; q && g.mid - q.mid < ((g.n + q.n) / 2) * line - 0.01; q = groups[groups.length - 1]) { groups.pop(); g = keep({ n: g.n + q.n, mid: (g.mid * g.n + q.mid * q.n) / (g.n + q.n) }); }
      groups.push(g);
    }
    const spot = groups.flatMap((g) => Array.from({ length: g.n }, (_, k) => g.mid + (k - (g.n - 1) / 2) * line));
    let last = -Infinity;
    for (const [k, o] of mine.entries()) {
      const want = Math.max(spot[k], last + line), free = (y: number) => y >= last + line && taken.every((v) => Math.abs(v - y) >= clear);
      let y = want;
      for (let n = 0; n < 400; n++) { const near = [want - n, want + n].find(free); if (near != null) { y = near; break; } }
      o.tag!.y = y; last = y;
      o.pts.push({ x: o.tag!.x - 8 * p.pxPerMm, y: o.tag!.y }, { x: o.tag!.x, y: o.tag!.y }); o.d = rounded(o.pts, 5 * p.pxPerMm);
    }
  });
  return out;
}

/** 點在線上的哪一段（拖的時候用）：直的那段左右移，橫的那段上下移 */
export function segmentAt(d: Drawn, at: Pt): "out" | "a" | "b" | null {
  let best: ["out" | "a" | "b", number] | null = null;
  for (const [k, s] of Object.entries(d.seg) as ["out" | "a" | "b", [Pt, Pt]][]) {
    const [p, q] = s, len = (q.x - p.x) ** 2 + (q.y - p.y) ** 2, t = len ? Math.max(0, Math.min(1, ((at.x - p.x) * (q.x - p.x) + (at.y - p.y) * (q.y - p.y)) / len)) : 0;
    const far = Math.hypot(at.x - p.x - t * (q.x - p.x), at.y - p.y - t * (q.y - p.y));
    if (!best || far < best[1]) best = [k, far];
  }
  return best && best[1] < 30 ? best[0] : null;
}

/** 拖到這裡之後要記住的走線。直的那段拖過機櫃中線就換到另一側；直接連的線一拖就改走側邊 */
export function dragged(w: Wire, d: Drawn, seg: "out" | "a" | "b" | null, to: Pt, panels: Panel[]): CableRoute {
  const p = panels[w.a.panel], mm = (px: number) => Math.round((px / p.pxPerMm) * 10) / 10, had: CableRoute = { ...(w.route ?? {}) };
  const same = !!w.b && w.b.panel === w.a.panel;
  if (d.shape === "direct" || seg === "out") {
    const side: Side = same ? (to.x < (p.left + p.right) / 2 ? "left" : "right") : d.side!;
    const out = Math.max(2, mm(side === "left" ? p.left - to.x : to.x - p.right));
    return { ...had, shape: d.shape === "horizontal" ? "horizontal" : "side", ...(same ? { side } : {}), out_mm: out };
  }
  const at = seg === "b" ? w.b! : w.a;
  return { ...had, shape: d.shape === "orthogonal" ? "orthogonal" : "side", ...(same && d.side ? { side: d.side } : {}), [seg === "b" ? "b_mm" : "a_mm"]: mm(to.y - at.y) };
}
