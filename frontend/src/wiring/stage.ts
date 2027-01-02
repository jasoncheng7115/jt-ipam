/**
 * 接線圖的底圖：機櫃、設備圖與每一個孔在哪裡。單位一律是 mm（跟實體一樣的比例），不碰 DOM，
 * 所以畫面縮放、匯出、走線計算都用同一份座標。
 *
 * 跟機櫃頁的差別：前蓋一律打開（要看得到孔）、兩側的走線區加寬到放得下所有的線、裝在另一面的設備只要沒有
 * 明確寫「不是整櫃深」就畫出它的背面 —— 主機的網路孔幾乎都在背面，不畫就沒有地方接。
 */
import type { RackDeviceSlot, RackDiagram } from "@/api/racks";
import { faceSizes, plateOf, type PlateModel } from "@/faceplate";
import { PANEL_W, type PlateStyle, type Shape as Path } from "@/faceplate/draw";
import { locate, locateCards } from "@/faceplate/locate";
import { openFrameSvg, type ExportDiagram } from "@/utils/rackGraphicsExport";
import { RACK_SLOTS, usesLevels } from "@/utils/rackSlots";
import { guessBmc, guessCardPorts, guessPorts, holeKey, isBmc, matchPorts, matchPower, matchSpots, type PortLike, type SocketGroup, spotKey, standIn } from "./match";
import { MGMT } from "@/faceplate/auto";
import { VIA, type Panel } from "./route";

export type Face = "front" | "rear";
/** 看哪一種線：網路線、電力線；兩種都給＝全部 */
export type Layer = "net" | "power";
/** 電力的孔：插座（PDU、UPS 的輸出）與電源（設備的輸入）；網路的孔回 null */
export const powerSide = (h: Pick<Hole, "group">): "out" | "in" | null => (h.group === "power;out" ? "out" : h.group === "power;in" ? "in" : null);
const isPower = (p: { type: string }) => p.type === "power" || p.type === "outlet";
export interface WiringPort extends PortLike { device_id: string; peer_port_id: string | null; card_id: string | null; card_port: number | null; /** 裝卡或選主機板時建立、還沒有別的來源認領的埠 */ blank?: boolean }
/** 圖上的一個孔。`key` 是型號上的名稱（背面的寫 rear:），擴充卡的孔寫 card:卡:第幾孔 */
export interface Hole { id: string; device: string; key: string; name: string; group: string; x: number; y: number; w: number; h: number; port: WiringPort | null; /** 推定是這個埠，沒有人確認過 */ guess?: boolean }
export interface Box { id: string; name: string; type: string; model: string | null; x: number; y: number; w: number; h: number; shapes: Path[]; transform: string; holes: Hole[]; /** 有設備圖 */ drawn: boolean; /** 看到的是設備的哪一面 */ plate?: Face; /** 擴充槽（PCIe、OCP、上行模組）與前面的 5.25 / 3.5 吋槽（`drive`）；`empty`：還沒裝東西 */ slots?: { key: string; x: number; y: number; w: number; h: number; empty: boolean; drive: boolean }[]; /** 直立在機櫃側邊：名稱直著寫在它上面，不列在機櫃左邊 */ side?: true; /** 機殼上主機板背板的開口；`empty`：還沒選主機板 */ board?: { key: string; x: number; y: number; w: number; h: number; empty: boolean } }
export interface StagePanel extends Panel { rack: string; name: string; face: Face; x: number; y: number; w: number; h: number; rows: { u: number; label: string; y: number; h: number }[]; boxes: Box[]; /** 層架與 LackRack 的骨架（SVG 片段）；有外殼的機櫃沒有這個 */ open: { under: string; over: string; sx: number; sy: number } | null; shelf: boolean; /** 這一面標題的基準線 */ cap: number }

export const U = 44.45, TAGS_W = 210, HEAD = 60, FRAME = 14;
const PX = 250 / 482.6;                                                    // 後端給的繪製大小（px）換回 mm
/** 走線區多寬：看有幾條線，走線計算最多用掉 110 mm */
const lanesFor = (n: number) => Math.min(128, 24 + 9 * n), STRIP = 60;
const NAME_MAX = 26;
/** 設備名稱寫在機櫃左邊；同一格並排、高度只差一點的接成一行（分兩行會疊在一起），太長的截短。`line`＝一行字佔多高 */
export function namesOf(boxes: Pick<Box, "name" | "x" | "y" | "h" | "side">[], line = 16): { y: number; full: string; text: string }[] {
  const mid = (b: { y: number; h: number }) => b.y + b.h / 2, rows: (typeof boxes)[] = [];
  for (const b of boxes.filter((q) => !q.side).sort((p, q) => mid(p) - mid(q))) { const last = rows[rows.length - 1]; if (last && mid(b) - mid(last[0]) < line) last.push(b); else rows.push([b]); }
  return rows.map((r) => { const y = Math.round(mid(r[0])), full = [...r].sort((p, q) => p.x - q.x || p.y - q.y).map((b) => b.name).join("、"); return { y, full, text: full.length > NAME_MAX ? `${full.slice(0, NAME_MAX - 1)}…` : full }; });
}
/** 字大概多寬（13 級字）：中日文字是英文的兩倍 */
const wide = (s: string) => [...s].reduce((n, c) => n + (c.charCodeAt(0) > 0x2e7f ? 13 : 7.4), 0);

export interface Input { racks: RackDiagram[]; faces: Face[]; models: Map<string, PlateModel>; ports: WiringPort[]; style: PlateStyle; /** 哪些機櫃（機櫃;面）右邊要留標籤的位置 */ tags?: Set<string>; /** 每一座（機櫃;面）有幾條線 */ load?: Map<string, number>; /** 有幾條線從機櫃上面、下面繞過去：留位置 */ over?: number; under?: number; /** 上下兩排：上排放幾座（不給＝全部一排）；`gap`＝兩排中間要走幾條線、`over2`＝下排從上面繞的 */ first?: number; gap?: number; over2?: number; /** 有接線的埠與線的類型 */ wired?: Map<string, string | null>; /** 每一條線兩端的埠 */ links?: [string, string][]; /** 畫哪些孔；沒給就是網路孔 */ layers?: Layer[]; /** 每一座的列名（辦公桌的桌面、桌下）；沒給就是列號 */ rowNames?: Record<string, Record<number, string> | undefined> }

/** 一列一列的位置。層架與 LackRack 照匯出圖的骨架（層高、板厚、頂板都一樣），機櫃每 U 一樣高 */
const rowsOf = (d: RackDiagram, top: number, open: ReturnType<typeof openFrameSvg>, names?: Record<number, string>) => {
  if (open) { const k = tallOf(d); return open.rows.map((r) => ({ u: r.u, label: r.isTop ? "" : names?.[r.u] ?? String(r.u), y: top + r.y * k, h: (r.h - r.board) * k, step: r.h * k })); }
  const n = d.u_height, order = Array.from({ length: n }, (_, i) => (d.numbering === "bottom-up" ? i + 1 : n - i));
  return order.map((u, i) => ({ u, label: String(u), y: top + i * U, h: U, step: U }));
};
/** 骨架的 px 直向換成 mm：層架寬高同一個比例，以 U 計的 1U 是 28 px */
const tallOf = (d: RackDiagram) => (usesLevels(d.kind) ? 1 / PX : U / 28);

/** 沒有名稱的孔怎麼稱呼；電源與 USB 不算接線的孔 */
const LOOSE: Partial<Record<string, string>> = { rj: "RJ45", sfp: "SFP", qsfp: "QSFP", stack: "Stack", com: "Serial", sas: "SAS" };

/** 同型號、同一種擺法的孔位只算一次：整排機櫃常常是幾十台一樣的交換器 */
const spotsAt = new WeakMap<PlateModel, Map<string, ReturnType<typeof locate>>>();
function spotsOf(model: PlateModel, m: PlateModel, ears: boolean): ReturnType<typeof locate> {
  const had = spotsAt.get(model) ?? new Map<string, ReturnType<typeof locate>>(), key = JSON.stringify([ears, m.layout]), got = had.get(key) ?? locate(m, ears);
  spotsAt.set(model, had.set(key, got));
  return got;
}

const RANKED = ["switch", "router", "firewall", "patch_panel"];
/** 網卡 → 主機板或擴充卡上的孔（推定）。兩面都要算：孔在背面，正面那一張圖也要得到同一個答案 */
function cardGuess(held: WiringPort[], at: ReturnType<typeof locateCards>, cards: NonNullable<RackDeviceSlot["cards"]>, ports: WiringPort[], placed: Set<string>, wired: Map<string, string | null>, far: Map<string, string>): Map<string, string> {
  const groups = new Map<string, SocketGroup>(), board = new Set(cards.filter((c) => /^mb\d+$/.test(c.bay_key)).map((c) => c.id));
  for (const q of held) {
    const s = at[q.card_id!]?.[q.card_port!], mb = board.has(q.card_id!);
    // RJ45 形狀的序列主控台孔不是網路孔
    if (!s || !["rj", "sfp", "qsfp"].includes(s.kind) || cards.find((c) => c.id === q.card_id)?.ports?.[q.card_port! - 1]?.type === "console") continue;
    const k = `${q.card_id};${mb ? (isBmc(q.name) ? "bmc" : s.kind) : ""}`, g = groups.get(k) ?? { card: q.card_id!, board: mb, sockets: [] };
    g.sockets.push({ key: `card:${q.card_id}:${q.card_port}`, name: q.blank ? q.name : "", kind: s.kind, no: q.card_port!, open: !!q.blank && !wired.has(q.id), port: q.blank ? null : q });
    groups.set(k, g);
  }
  const all = [...groups.values()], bmc = all.filter((g) => g.sockets.some((s) => isBmc(s.name))), list = ports.filter((q) => !placed.has(q.id) && (!q.card_id || !q.blank));
  // 線的另一端是什麼接頭：RJ45 對 RJ45；QSFP 的線這一頭也是 QSFP；SFP 的孔可能裝了 RJ45 模組，要看線的類型
  const kind = (p: PortLike) => { const f = far.get(p.id), c = wired.get(p.id) ?? "", m = /^en\w*s\d+d\d/i.test(p.name); return f === "rj" ? ["rj"] : f === "qsfp" ? ["qsfp"] : m || /dac|aoc|fib/i.test(c) ? ["sfp", "qsfp"] : null; };
  return new Map([...guessCardPorts(list, all.filter((g) => !bmc.includes(g)), new Set(wired.keys()), kind), ...guessBmc(list, bmc)]);
}

/** 交換器、路由器、防火牆的每一個埠是什麼接頭 → 線的另一端（主機的網卡）就知道是哪一種孔 */
function farKinds(racks: RackDiagram[], models: Map<string, PlateModel>, ports: Map<string, WiringPort[]>, links: [string, string][]): Map<string, string> {
  const at = new Map<string, string>(), out = new Map<string, string>();
  for (const d of racks.flatMap(everyDevice) as RackDeviceSlot[]) {
    const model = d.photo && models.get(d.photo.id);
    if (!model || !RANKED.includes(d.type)) continue;
    const spots = spotsOf(model, { ...model, layout: { front: d.front_layout, rear: d.rear_layout } as PlateModel["layout"] }, d.rack_ears !== false).ports;
    for (const [id, key] of matchPorts(model, (ports.get(d.device_id) ?? []).filter((q) => !q.card_id && !isPower(q)), d.type)) { const k = spots.get(key)?.kind; if (k) at.set(id, k); }
  }
  for (const [a, b] of links) { if (at.has(a)) out.set(b, at.get(a)!); if (at.has(b)) out.set(a, at.get(b)!); }
  return out;
}

/** 接了線、自己沒有孔的埠（橋接、改名前的網卡、拆分埠的第二路）→ 它實際用的那一孔 */
export function standIns(panels: StagePanel[], ports: WiringPort[], wired: Map<string, unknown>): Map<string, Hole> {
  const on = new Map<string, { port: WiringPort; hole: string; at: Hole }[]>(), has = new Set<string>(), out = new Map<string, Hole>(), mine = new Map<string, WiringPort[]>();
  for (const p of ports) mine.set(p.device_id, [...(mine.get(p.device_id) ?? []), p]);
  for (const p of panels) for (const b of p.boxes) for (const h of b.holes) if (h.port && !has.has(h.port.id)) { has.add(h.port.id); on.set(h.device, [...(on.get(h.device) ?? []), { port: h.port, hole: h.key, at: h }]); }
  for (const p of ports) {
    if (!wired.has(p.id) || has.has(p.id) || isPower(p) || p.card_id) continue;
    const list = on.get(p.device_id) ?? [], id = standIn(p, list, mine.get(p.device_id)), hit = id && list.find((q) => q.port.id === id);
    if (hit) out.set(p.id, hit.at);
  }
  return out;
}

function box(d: RackDeviceSlot, view: Face, at: { x: number; y: number; w: number; h: number }, whole: boolean, model: PlateModel | null, all: WiringPort[], style: PlateStyle, wired: Map<string, string | null> = new Map(), stand?: "up" | "down", layers: Layer[] = ["net"], far: Map<string, string> = new Map()): Box {
  const net = layers.includes("net"), ports = net ? all.filter((q) => !isPower(q)) : [], supply = layers.includes("power") ? all.filter(isPower) : [];
  const same = (d.rack_face ?? "front") === view, out: Box = { id: d.device_id, name: d.name, type: d.type, model: d.photo?.name ?? d.model, ...at, shapes: [], transform: "", holes: [], drawn: false };
  if (!model) {
    // 沒有設備圖：把登錄的埠排成一列列小方塊，照樣可以接線（只是位置跟實機無關）
    const list = [...ports.filter((q) => (q.type === "rear") !== same && ["network", "front", "rear", "console"].includes(q.type)), ...supply].sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
    const cols = Math.max(1, Math.floor((at.w - 16) / 16)), lines = Math.ceil(list.length / cols), step = Math.min(14, (at.h - 4) / Math.max(1, lines)), top = at.y + at.h / 2 - ((lines - 1) * step) / 2;
    out.holes = list.map((q, i) => ({ id: `${d.device_id}|port:${q.id}`, device: d.device_id, key: `port:${q.id}`, name: q.name, group: q.type === "outlet" ? "power;out" : q.type === "power" ? "power;in" : `plain;${q.type}`, x: at.x + 16 + (i % cols) * 16, y: top + Math.floor(i / cols) * step, w: 11, h: Math.min(10, step - 2), port: q }));
    return out;
  }
  const m: PlateModel = { ...model, layout: { front: d.front_layout, rear: d.rear_layout } as PlateModel["layout"] }, side: Face = same ? "front" : "rear", ears = same && d.rack_ears !== false, cards = d.cards ?? [];
  const p = plateOf(m, side, style, ears, false, cards), turn = stand ?? (d.on_edge && !whole ? "up" : null), [pw, ph] = turn ? [p.h, p.w] : [p.w, p.h];
  const kx = whole ? Math.min(1, at.w / pw) : Math.min(1, at.w / pw, at.h / ph), ky = whole ? at.h / ph : kx;
  const w = pw * kx, h = ph * ky, x = at.x + (at.w - w) / 2, y = at.y + at.h - h;
  const r = (n: number) => Math.round(n * 1000) / 1000;
  Object.assign(out, { x, y, w, h, shapes: p.shapes, drawn: true, transform: `translate(${r(x)} ${r(y)}) scale(${r(kx)} ${r(ky)})${turn === "up" ? ` translate(${r(p.h)} 0) rotate(90)` : turn ? ` translate(0 ${r(p.w)}) rotate(-90)` : ""}` });
  const put = (s: { x: number; y: number; w: number; h: number }) => (turn ? { x: x + (turn === "up" ? p.h - s.y - s.h / 2 : s.y + s.h / 2) * kx, y: y + (turn === "up" ? s.x + s.w / 2 : p.w - s.x - s.w / 2) * ky, w: s.h * kx, h: s.w * ky } : { x: x + (s.x + s.w / 2) * kx, y: y + (s.y + s.h / 2) * ky, w: s.w * kx, h: s.h * ky });
  const io = p.slots.find((q) => /^mb\d+$/.test(q.key));
  if (io) out.board = { key: io.key, ...put(io), empty: !cards.some((c) => c.bay_key === io.key) };
  const kinds = new Map((m.components.bays ?? []).flatMap((q) => (typeof q !== "string" ? [[q.key, q.kind] as const] : []))), fits = ["pcie", "ocp", "uplink", "od", "fd"];
  out.plate = side; out.slots = p.slots.filter((q) => fits.includes(kinds.get(q.key) ?? "")).map((q) => ({ key: q.key, ...put(q), empty: !cards.some((c) => c.bay_key === q.key), drive: ["od", "fd"].includes(kinds.get(q.key)!) }));
  const spots = spotsOf(model, m, ears);
  for (const [kind, at3, group] of [["power", spots.power, "power;in"], ["outlet", spots.outlets, "power;out"]] as const) {
    if (!layers.includes("power")) break;
    const mine = supply.filter((q) => q.type === kind), names = [...at3.keys()], on = matchPower(names, mine), by = new Map([...on].map(([id, v]) => [v.hole, { port: mine.find((q) => q.id === id)!, guess: v.guess }]));
    for (const name of names) { const s = at3.get(name)!, hit = by.get(name); if (s.side === side) out.holes.push({ id: `${d.device_id}|${kind}:${name}`, device: d.device_id, key: name, name, group, ...put(s), port: hit?.port ?? null, guess: hit?.guess }); }
  }
  if (!net) return out;
  const ids = new Map(ports.map((q) => [q.id, q])), of = new Map([...matchPorts(m, ports.filter((q) => !q.card_id && !q.model_port?.startsWith("@")), d.type)].map(([id, key]) => [key, ids.get(id)!]));
  const loose = m.components.ports.filter((q) => q.type !== "rear" && q.type !== "console" && !MGMT.test(q.name) && spots.ports.get(q.name)?.kind === "rj" && !of.has(q.name)).map((q) => q.name), taken = new Set([...of.values()].map((q) => q.id));
  const guess = new Map(RANKED.includes(d.type) ? [] : [...guessPorts(loose, ports.filter((q) => !q.card_id && !taken.has(q.id)), wired)].map(([id, key]) => [key, ports.find((q) => q.id === id)!]));
  for (const q of m.components.ports) {
    const rear = q.type === "rear", s = (rear ? spots.back : spots.ports).get(q.name);
    if (!s || s.side !== side) continue;
    const key = holeKey(q.name, rear);
    if (out.holes.some((o) => o.key === key)) continue;
    out.holes.push({ id: `${d.device_id}|${key}`, device: d.device_id, key, name: q.name, group: `${q.type};${s.kind}`, ...put(s), port: of.get(key) ?? guess.get(key) ?? null, guess: guess.has(key) });
  }
  // 型號資料沒列、圖上卻畫得出來的孔：一樣可以接線，接的時候才登錄成連接埠
  const mid = p.w / 2, extra = spots.rest.filter((s) => s.side === side && LOOSE[s.kind]).map((s) => ({ s, key: spotKey(side, s.x + s.w / 2 - mid, s.y + s.h / 2) }));
  const told = new Map([...matchSpots(extra.map((e) => e.key), ports)].map(([id, key]) => [key, ports.find((q) => q.id === id)!])), seen: Record<string, number> = {};
  for (const { s, key } of extra) { const label = LOOSE[s.kind]!, n = (seen[label] = (seen[label] ?? 0) + 1); out.holes.push({ id: `${d.device_id}|${key}`, device: d.device_id, key, name: `${side === "rear" ? "Rear" : "Front"} ${label} ${n}`, group: `spot;${s.kind}`, ...put(s), port: told.get(key) ?? null }); }
  const held = ports.filter((q) => q.card_id && q.card_port != null);
  if (held.length) {
    const at2 = locateCards(m, cards, ears), key = (q: WiringPort) => `card:${q.card_id}:${q.card_port}`, by = RANKED.includes(d.type) ? new Map<string, string>() : cardGuess(held, at2, cards, ports, new Set([...taken, ...guess.values()].map((q) => (typeof q === "string" ? q : q.id))), wired, far);
    const nic = new Map([...by].map(([id, k]) => [k, ids.get(id)!]));
    for (const q of held) { const s = at2[q.card_id!]?.[q.card_port!]; if (s && s.side === side) out.holes.push({ id: `${d.device_id}|${key(q)}`, device: d.device_id, key: key(q), name: q.name, group: `card;${s.kind}`, ...put(s), port: nic.get(key(q)) ?? q, guess: nic.has(key(q)) || undefined }); }
  }
  return out;
}

/** 這座機櫃裡所有的設備：佔 U 位的、放在頂端的、直立在側邊的 */
export const everyDevice = (d: RackDiagram): (Pick<RackDeviceSlot, "device_id" | "name" | "photo">)[] => [...d.devices, ...(d.top_devices ?? []), ...(d.side_devices ?? [])];

/** 這一面看得到哪些設備。機身沒有整櫃深的也算：只要這幾 U 的這一面沒有別的設備擋著，就看得到它的背板，線也是從那裡接的 */
function visible(d: RackDiagram, view: Face): RackDeviceSlot[] {
  const span = (x: RackDeviceSlot) => Array.from({ length: x.u_size }, (_, i) => x.u_position + i), here = d.devices.filter((x) => (x.rack_face ?? "front") === view);
  const taken = new Set(here.flatMap(span));
  return [...here, ...d.devices.filter((x) => (x.rack_face ?? "front") !== view && !span(x).some((u) => taken.has(u)))];
}

/** 放在機櫃頂端的設備：底部貼著頂板，照實際大小置中在它的格位裡；沒有設備圖的畫滿格位。x 從設備區左緣算起（mm） */
function onTop(d: RackDiagram, view: Face, W: number, models: Map<string, PlateModel>): { v: RackDeviceSlot; model: PlateModel | null; x: number; w: number; h: number }[] {
  return (d.top_devices ?? []).map((t) => {
    const model = t.photo ? models.get(t.photo.id) ?? null : null, slot = Number(t.rack_slot), n = Number(t.rack_slot_span), span = (n / RACK_SLOTS) * W, size = model && faceSizes(model), k = size ? Math.min(1, span / size.w) : 1, w = size ? size.w * k : span;
    return { v: { ...t, u_position: 0, rack_ears: false } as unknown as RackDeviceSlot, model, w, h: size ? size.h * k : Math.max(1, t.u_size) * U, x: ((t.rack_face === view ? slot : RACK_SLOTS - slot - n) / RACK_SLOTS) * W + (span - w) / 2 };
  });
}

/** `text`：設備名稱與標籤的字級；一次看好幾面時整張會縮小，字先放大一點才看得清楚 */
export function buildStage(o: Input): { panels: StagePanel[]; w: number; h: number; text: number } {
  const width = (d: RackDiagram) => (usesLevels(d.kind) ? (d.render_width_px ?? 250) / PX : PANEL_W);
  // 寬的（辦公桌、大層架）整張圖會縮得比較小，字跟著放大才看得清楚
  const k = (o.racks.length * o.faces.length > 1 ? 1.5 : 1) * Math.min(2, Math.max(1, ...o.racks.map((d) => width(d) / 700)));
  const panels: StagePanel[] = [], first = o.first && o.first < o.racks.length ? o.first : o.racks.length, two = first < o.racks.length;
  let x = 0, wide0 = 0;
  const opens = new Map(o.racks.flatMap((d) => (["front", "rear"] as const).map((f) => [`${d.rack_id};${f}`, openFrameSvg(d as unknown as ExportDiagram, f)] as const)));
  const crown = (d: RackDiagram) => Math.max(0, ...onTop(d, "front", width(d), o.models).map((q) => q.h)), via = (n?: number) => (n ? 10 + n * VIA : 0), high = (d: RackDiagram) => rowsOf(d, 0, opens.get(`${d.rack_id};front`)!).reduce((a, r) => a + r.step, 0);
  /** 一排：`from` 是這一排的上緣，機櫃底部對齊 */
  const line = (racks: RackDiagram[], from: number, over?: number) => { const head = from + HEAD * Math.max(1, k / 1.5) + Math.max(0, ...racks.map(crown)) + via(over), tall = Math.max(0, ...racks.map(high)); return { from, foot: head + tall, end: head + tall + FRAME + 24 }; };
  const upper = line(o.racks.slice(0, first), 0, o.over), lower = two ? line(o.racks.slice(first), upper.end + via(o.gap), o.over2) : null;
  const mine = new Map<string, WiringPort[]>();
  for (const p of o.ports) mine.set(p.device_id, [...(mine.get(p.device_id) ?? []), p]);
  const far = farKinds(o.racks, o.models, mine, o.links ?? []);
  for (const [i, d] of o.racks.entries()) for (const face of o.faces) {
    if (i === first && face === o.faces[0]) { wide0 = x; x = 0; }
    const at0 = i < first ? upper : lower!;
    const shelf = usesLevels(d.kind), W = width(d), tops = onTop(d, face, W, o.models), open = opens.get(`${d.rack_id};${face}`) ?? null, post = open ? open.edge / PX : 0, real = open ? 0 : ((d as { render_side_px?: number }).render_side_px ?? 0) / PX;
    const strips = (d.side_devices ?? []).map((s) => ({ s, side: ((s.rack_face ?? "front") === face) === (s.side_mount === "left") ? "left" as const : "right" as const }));
    const cols = (side: "left" | "right") => Math.max(0, ...strips.filter((q) => q.side === side).map((q) => q.s.side_col + 1));
    const lanes = lanesFor(o.load?.get(`${d.rack_id};${face}`) ?? 0);
    const sideL = Math.max(real, cols("left") * STRIP + lanes + post), sideR = Math.max(real, cols("right") * STRIP + lanes + post), names = Math.max(40, ...namesOf([...tops.map((q) => ({ name: q.v.name, x: q.x, y: 9e3 - q.h / 2, h: 0 })), ...visible(d, face).map((v) => ({ name: v.name, x: 0, y: -(v.u_position + v.u_size / 2) * U, h: 0 }))], 13 * k * 1.25).map((n) => wide(n.text) * k)) + 18;
    x += names;
    const top = at0.foot - high(d), left = x + FRAME + sideL, rows = rowsOf(d, top, open, o.rowNames?.[d.rack_id]), bottom = rows.length ? rows[rows.length - 1].y + rows[rows.length - 1].step : top;
    const boxes = visible(d, face).flatMap((v) => {
      const at = rows.filter((r) => r.u >= v.u_position && r.u < v.u_position + v.u_size);
      if (!at.length) return [];
      const y0 = Math.min(...at.map((r) => r.y)), y1 = Math.max(...at.map((r) => r.y + r.h)), span = Number(v.rack_slot_span ?? RACK_SLOTS), slot = Number(v.rack_slot ?? 0), same = (v.rack_face ?? "front") === face;
      const vs = Number(v.rack_vslot ?? 0), vn = Number(v.rack_vslot_span ?? RACK_SLOTS), H = y1 - y0, whole = !shelf && !v.on_edge && span === RACK_SLOTS;
      const a = { x: left + ((same ? slot : RACK_SLOTS - slot - span) / RACK_SLOTS) * W, w: (span / RACK_SLOTS) * W, y: at.length > 1 ? y0 : y1 - ((vs + vn) / RACK_SLOTS) * H, h: at.length > 1 ? H : (vn / RACK_SLOTS) * H };
      return [box(v, face, a, whole, v.photo ? o.models.get(v.photo.id) ?? null : null, mine.get(v.device_id) ?? [], o.style, o.wired, undefined, o.layers, far)];
    });
    const roof = open ? top : top - FRAME;                                  // 頂板的上緣
    boxes.unshift(...tops.map((q) => box(q.v, face, { x: left + q.x, y: roof - q.h, w: q.w, h: q.h }, false, q.model, mine.get(q.v.device_id) ?? [], o.style, o.wired, undefined, o.layers, far)));
    // 直立在側邊的（長條 PDU）：照實際長度立起來，管理埠一樣能接線
    for (const { s, side } of strips) {
      const at = rows.filter((r) => r.u >= s.side_u && r.u < s.side_u + s.side_len);
      if (!at.length) continue;
      const y = Math.min(...at.map((r) => r.y)), a = { x: 2 + (side === "left" ? left - (s.side_col + 1) * STRIP : left + W + s.side_col * STRIP), y, w: STRIP - 4, h: Math.max(...at.map((r) => r.y + r.h)) - y };
      boxes.push({ ...box({ ...s, rack_ears: false } as unknown as RackDeviceSlot, face, a, false, s.photo ? o.models.get(s.photo.id) ?? null : null, mine.get(s.device_id) ?? [], o.style, o.wired, s.side_flip ? "down" : "up", o.layers, far), side: true });
    }
    panels.push({
      rack: d.rack_id, name: d.name, face, shelf, x, y: top - FRAME, w: 2 * FRAME + sideL + W + sideR, h: bottom - top + 2 * FRAME, rows, boxes,
      left, right: left + W, top, bottom, outL: left - cols("left") * STRIP - post - 2, outR: left + W + cols("right") * STRIP + post + 2, outT: top - FRAME - Math.max(0, ...tops.map((q) => q.h)), outB: bottom + FRAME,
      open: open && { under: open.under, over: open.over, sx: 1 / PX, sy: tallOf(d) }, blockedL: cols("left") > 0, blockedR: cols("right") > 0, pxPerMm: 1, unit: U, row: i < first ? 0 : 1, cap: at0.from + 13 * k * 1.8,
      tagR: x + 2 * FRAME + sideL + W + sideR + 14, tagH: 13 * k * 1.25,
    });
    x += 2 * FRAME + sideL + W + sideR + (o.tags?.has(`${d.rack_id};${face}`) ? TAGS_W * k : 24);
  }
  return { panels, w: Math.max(x, wide0), h: (lower ?? upper).end + via(o.under), text: 13 * k };
}

/**
 * 排成一排時圖會縮得太小：上排放幾座，兩排一起看最大；一排就好的話回 null。
 * `had`＝現在的排法：差不多大就不換，視窗拉一點點不會跳來跳去。
 */
export function foldAt(panels: StagePanel[], one: { w: number; h: number }, screen: { w: number; h: number }, had: number | null): number | null {
  const racks = [...new Set(panels.map((p) => p.rack))], ends = racks.map((id) => Math.max(...panels.filter((p) => p.rack === id).map((p) => p.x + p.w))), tall = racks.map((id) => Math.max(...panels.filter((p) => p.rack === id).map((p) => p.h)));
  if (racks.length < 2 || !(screen.w > 0) || !(screen.h > 0)) return null;
  const most = Math.max(...tall), rest = one.h - most, size = (w: number, h: number) => Math.min(1.3, screen.w / w, screen.h / h);
  const tries: [number | null, number][] = [[null, size(one.w, one.h)], ...racks.slice(1).map((_r, i): [number, number] => [i + 1, size(Math.max(ends[i], ends[ends.length - 1] - ends[i]) + 24, Math.max(...tall.slice(0, i + 1)) + Math.max(...tall.slice(i + 1)) + 2 * rest)])];
  const score = ([n, v]: [number | null, number]) => v * (n === had ? 1.1 : 1) * (n === null ? 1.1 : 1);
  return tries.reduce((a, b) => (score(b) > score(a) + 1e-9 ? b : a))[0];
}

/** 從這個孔往後數，連續幾個同類、還沒接線的孔（一次接一排）。照型號上的順序，遇到第一個接了線的就停 */
export function runFrom(b: Box, hole: Hole, busy: (h: Hole) => boolean): Hole[] {
  const same = b.holes.filter((h) => h.group === hole.group), out: Hole[] = [];
  for (let i = same.indexOf(hole); i >= 0 && i < same.length && !busy(same[i]); i++) out.push(same[i]);
  return out;
}

/** 線標往後編號：A-01 → A-02；沒有數字就不編，一次多條時補上 -1、-2 */
export function nextLabel(label: string, i: number, many: boolean): string | null {
  const s = label.trim();
  if (!s) return null;
  const m = /^(.*?)(\d+)(\D*)$/.exec(s);
  if (!m) return many ? `${s}-${i + 1}` : s;
  return `${m[1]}${String(Number(m[2]) + i).padStart(m[2].length, "0")}${m[3]}`;
}

/** 介面名稱的慣用縮寫：標籤位置不多，截掉後面會剛好少了最重要的埠號 */
export const shortPort = (s: string) => s.replace(/\b(Gigabit|TenGigabit|TwentyFiveGig(?:abit)?|FortyGigabit|HundredGig(?:abit)?|Fast)(?:Ethernet|E)(?=[\d ])/g, (_m, k: string) => ({ G: "Gi", Te: "Te", Tw: "Twe", Fo: "Fo", H: "Hu", Fa: "Fa" })[/^(G|Te|Tw|Fo|H|Fa)/.exec(k)![0]]!);

/** 線的顏色：登錄的顏色看得懂就用，不然照類型 */
const NAMED: Record<string, string> = { 水: "#13a8a8", 青: "#13a8a8", 藍: "#2f7de1", 紅: "#d9363e", 綠: "#2f9e55", 黃: "#d9a400", 黑: "#4a4f57", 白: "#aeb6c0", 灰: "#8a929c", 橘: "#e8730c", 橙: "#e8730c", 紫: "#8a4fd3", 粉: "#dd5f9b", 赤: "#d9363e", 緑: "#2f9e55", 黄: "#d9a400", オレンジ: "#e8730c", ピンク: "#dd5f9b", グレー: "#8a929c", 桃: "#dd5f9b",
  blue: "#2f7de1", red: "#d9363e", green: "#2f9e55", yellow: "#d9a400", black: "#4a4f57", white: "#aeb6c0", gray: "#8a929c", grey: "#8a929c", orange: "#e8730c", purple: "#8a4fd3", pink: "#dd5f9b", aqua: "#13a8a8" };
const TYPED: Record<string, string> = { cat5e: "#7a8794", cat6: "#2f7de1", cat6a: "#13a8a8", dac: "#4a4f57", "fiber-mm": "#13a8a8", "fiber-sm": "#d9a400" };
/** 依 VLAN 上色：一個 VLAN 一個顏色（照編號排），trunk、沒有 VLAN 資料、兩端 VLAN 不同的各一個固定的顏色 */
const VLAN_COLORS = ["#2f7de1", "#2f9e55", "#e8730c", "#8a4fd3", "#13a8a8", "#c026a0", "#b08900", "#7a4a12", "#dd5f9b", "#6b8e00"], TRUNK = "#4a4f57", NO_VLAN = "#aeb6c0", MISMATCH = "#d9363e";
/** 用完一輪之後是同一組顏色的深色與淺色，超過三輪才會重複 */
const shade = (hex: string, n: number) => (n ? `#${[1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).map((v) => Math.round(n === 1 ? v * 0.58 : v + (255 - v) * 0.45).toString(16).padStart(2, "0")).join("")}` : hex);
type VlanEnds = { a: { vlan?: { mode: "access" | "trunk"; id: number | null } | null } | null; b: { vlan?: { mode: "access" | "trunk"; id: number | null } | null } | null };
/** 一條線的 VLAN：一端是 trunk 就是 trunk；兩端都說 access 但編號不同，兩個都列出來。都沒說就是 null */
export function cableVlan(c: VlanEnds): "trunk" | number[] | null {
  const says = [c.a?.vlan, c.b?.vlan].filter((v) => !!v);
  if (says.some((v) => v!.mode === "trunk")) return "trunk";
  const ids = [...new Set(says.map((v) => v!.id).filter((v): v is number => v != null))].sort((x, y) => x - y);
  return ids.length ? ids : null;
}
export function vlanColors(cables: VlanEnds[]): (c: VlanEnds) => string {
  const ids = [...new Set(cables.map(cableVlan).filter((v): v is number[] => Array.isArray(v) && v.length === 1).map((v) => v[0]))].sort((x, y) => x - y);
  return (c) => { const v = cableVlan(c); if (v === "trunk" || !v) return v ? TRUNK : NO_VLAN; if (v.length > 1) return MISMATCH; const i = ids.indexOf(v[0]); return shade(VLAN_COLORS[i % VLAN_COLORS.length], Math.floor(i / VLAN_COLORS.length) % 3); };
}
/** 電力線一個來源一個顏色：A、B 兩路有沒有分開一眼看得出來；避開網路線常用的藍色，全部一起看時分得出來 */
export const POWER_COLORS = ["#e8730c", "#c026a0", "#7a4a12", "#6d28d9", "#d9363e", "#0f766e", "#b08900", "#4a4f57"];
/** 每個來源的顏色：網路線用掉的顏色先跳過，全部一起看時 PDU 的橘色才不會跟橘色的網路線混在一起；來源太多才用回來 */
export function powerColors(n: number, used: Iterable<string>): string[] {
  const busy = new Set(used), order = [...POWER_COLORS.filter((c) => !busy.has(c)), ...POWER_COLORS.filter((c) => busy.has(c))];
  return Array.from({ length: n }, (_, i) => order[i % order.length]);
}
export function cableColor(color: string | null, type: string | null): string {
  const c = (color ?? "").trim().toLowerCase();
  if (/^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/.test(c)) return c;
  const hit = Object.keys(NAMED).find((k) => c.includes(k));
  return hit ? NAMED[hit] : TYPED[(type ?? "").toLowerCase()] ?? "#2f7de1";
}
