/** 型號 → 設備圖。models.txt 有寫的照那一行畫；沒有的依規格（U 數、連接埠、電源）排一張簡單的。 */
import type { ModelComponents } from "@/api/deviceModels";
import rawBezels from "./bezels.txt?raw";
import rawLayouts from "./layouts.txt?raw";
import rawSeries from "./series.txt?raw";
import { autoSpec, DC_NAME, MGMT, portKind, stockOf, withCages } from "./auto";
import { finder, keyOf, parseCatalog, type Drawn, type Entry } from "./catalog";
import { CHASSIS_W, drawPlate, feetOf, PANEL_W, type Plate, type PlateStyle, type SlotCard } from "./draw";
import { COMMON, FILES, WORDS } from "./plateLines";
import { applySeries, fill as fillSide } from "./series";
import { wordOf } from "./shards";
import { bayKind, bayNames, powerOf } from "./slots";
import { isBag, type BagKind } from "./bag";

export interface PlateModel { manufacturer: string; model: string; u_height: number; device_type?: string | null; components: ModelComponents;
  /** 這一台的硬碟配置（代號），沒寫或型號沒有這種就照預設 */
  layout?: { front?: string | null; rear?: string | null } }
/** 站台與型號庫的型號名稱找設備圖描述 */
const ALL = parseCatalog(COMMON);
export const ENTRIES = ALL.filter((e) => e.size);
/** 只寫了正面磁碟槽或背面的型號 */
export const FACES = ALL.filter((e) => !e.size);
/** 每一份檔各有自己的索引：再載入別的廠牌時，已經好的不必重建 */
const indexOf = (own: Entry[]) => ({ size: finder([...ENTRIES, ...own.filter((e) => e.size)]), face: finder([...FACES, ...own.filter((e) => !e.size)]) });
const SHARED = indexOf([]), byFile = new Map<string, typeof SHARED>();
const indexFor = (name: string) => byFile.get(WORDS[wordOf(name)]) ?? SHARED;
const find = (name: string) => indexFor(name).size(name), faceOf = (name: string) => indexFor(name).face(name);
/** 打包後描述依廠牌分檔：畫某個廠牌的型號、看它的尺寸或配置以前要先載入（開發與測試一次就有整份） */
const PARTS = COMMON.split("\n").filter((l) => l.startsWith("@")).join("\n"), coming = new Map<string, Promise<void>>();
export const platesReady = (maker: string): boolean => { const id = WORDS[wordOf(maker)]; return !id || byFile.has(id); };
export function loadPlates(maker: string): Promise<void> {
  const id = WORDS[wordOf(maker)];
  if (!id || byFile.has(id)) return Promise.resolve();
  let p = coming.get(id);
  if (!p) {
    p = FILES[id]().then(({ default: text }) => { byFile.set(id, indexOf(parseCatalog(`${PARTS}\n${text}`))); }).finally(() => coming.delete(id));   // 載入失敗（斷線）下次再試
    coming.set(id, p);
  }
  return p;
}
/** 系列畫法：名稱與高度都要符合 */
export const SERIES = parseCatalog(rawSeries);
const seriesExact = new Map(SERIES.filter((e) => !e.match).map((e) => [e.name.toLowerCase(), e])), seriesGlobs = SERIES.filter((e) => e.match);
export function seriesFor(m: { manufacturer: string; model: string; u_height: number }): Entry | null {
  const name = `${m.manufacturer} ${m.model}`.toLowerCase(), high = (e: Entry) => (/^\d+U$/.test(e.size) ? Math.ceil(m.u_height) === parseInt(e.size) : /x/.test(e.size) ? m.u_height <= 1 : true);
  const e = seriesExact.get(name);
  return e && high(e) ? e : seriesGlobs.find((x) => x.match!.test(name) && high(x)) ?? null;
}
const TWO_PSU = /psu2|psu \/ psu/;
/** 風扇與 PCIe 槽照規格的數量 */
/** 照實機量過位置的描述（`at `）：照寫的畫，不依規格增減 */
const measured = (spec: string) => /^\s*at\s/.test(spec);
export function counts(e: Drawn, bays: string[]): Drawn {
  if (measured(e.rear)) return e;
  const fans = bays.filter((b) => bayKind(b) === "fan").length, pci = Math.min(16, bays.filter((b) => /pci/i.test(b) && !/nvme/i.test(b)).length);
  let rear = e.rear;
  if (/\b(?:slotv?\d*|ocp\d*|nm):/.test(`${e.front} ${rear}`)) return e;                       // 照原廠背面圖寫了每一槽的代號：槽數與風扇都已經對過
  if (fans > 1 && fans < 7 && (rear.match(/\bfan\d*/g) ?? []).length === 1) rear = rear.replace(/\bfan\d*/, `fan${fans}`);
  if (!pci) return { ...e, rear };
  const cages = [...rear.matchAll(/\bslotv?(\d*)/g)].map((x) => Number(x[1] || 1));
  if (cages.length > 2 && cages.reduce((a, b) => a + b, 0) >= pci) return { ...e, rear };   // 照原廠背面圖寫的插槽位置已經夠用
  if (/\bslotv/.test(rear)) return { ...e, rear: rear.replace(/\bslotv(\d*)/, (_, n) => `slotv${Math.min(Math.max(5, +n), pci)}`) };
  if (/^1U|@|x/.test(e.size)) {
    const row = Array.from({ length: Math.min(4, pci) }, () => "slot1").join(" ");
    return { ...e, rear: /\bslot1/.test(rear) ? rear.replace(/\bslot1(?: slot1)*/, row) : /\bvent\b/.test(rear) ? rear.replace(/\bvent\b/, row) : rear.replace(/ _(?= (?:iec|dc))/, " slot1") };
  }
  const n = (rear.match(/\bslot\d/g) ?? []).length;
  if (!n) return { ...e, rear };
  if (n === 1 && pci > 3) return { ...e, rear: rear.replace(/\bslot\d/, `slot${Math.ceil(pci / 2)} slot${Math.floor(pci / 2)}`) };
  let left = pci, i = 0;
  rear = rear.replace(/\bslot\d/g, () => { const k = Math.ceil(left / (n - i++)); left -= k; return k ? `slot${k}` : "vent"; });
  return { ...e, rear };
}
/** 插座的外形照規格：版面上先都寫成 iec，這裡依序換成 C19、美規、歐規等 */
const FACE: [RegExp, string][] = [[/c19|c21/, "iecl"], [/^nema-l|^cs\d/, "twist"], [/^nema-[56]-20/, "nemat"], [/^nema/, "nema"], [/^ita-[efhjkln]|schuko/, "schuko"], [/^usb-a/, "usb"], [/^usb/, "usbc"], [/^dc-|hardwired|^other/, "dct"]];
const faceOfOutlet = (media?: string | null) => FACE.find(([re]) => re.test((media ?? "").toLowerCase()))?.[1] ?? "iec";
function outlets(e: Drawn, m: PlateModel): Drawn {
  const kinds = m.components.outlets.map((o) => faceOfOutlet(o.media));
  if (kinds.every((k) => k === "iec")) return e;
  let at = 0;
  const swap = (s: string) => s.replace(/\biec(\d*)(x\d+)?:(out(?:,out)*)(?=[ /|]|$)/g, (whole, n: string, rows: string | undefined, tags: string) => {
    const k = Number(n || 1) * Number(rows?.slice(1) ?? 1), here = kinds.slice(at, at += k);
    if (here.length && here.every((x) => x === here[0])) return `${here[0]}${n}${rows ?? ""}:${tags}`;
    if (rows || here.length < k) return whole;
    const runs: [string, number][] = [];
    for (const x of here) { const last = runs[runs.length - 1]; if (last?.[0] === x) last[1]++; else runs.push([x, 1]); }
    return runs.map(([x, c]) => `${x}${c}:${Array(c).fill("out").join(",")}`).join(" ");
  });
  return { ...e, front: swap(e.front), rear: swap(e.rear) };
}
/** 網路子卡（NDC、OCP）的插槽寫了 `=rj4`：規格列的埠扣掉主機板上畫好的才是子卡的，沒有就是空的插槽 */
function optionalNic(rear: string, m: PlateModel): string {
  if (!/:ocp1=/.test(rear) || !m.components.ports.length) return rear;
  const board = holesOn(rear.replace(/\b(?:rj|sfp)[^ ]*:(?:mgmt|con)\b|=\w+/g, "")).n, n: Record<string, number> = { rj: 0, sfp: 0 };
  for (const p of m.components.ports) { const k = p.type === "console" || MGMT.test(p.name) ? null : portKind(p.type, (p.media ?? "").toLowerCase()); if (k) n[k] = (n[k] ?? 0) + 1; }
  const left = (["rj", "sfp"] as const).filter((k) => n[k] > board[k]).map((k) => `${k}${Math.min(4, n[k] - board[k])}`)[0];
  return rear.replace(/(:ocp1)=\w+/, left ? `$1=${left}` : "$1");
}
/** 伺服器與 NAS 的網路孔是選配的：規格有列幾個就畫幾個，沒列的畫成空的插槽。規格完全沒列埠時照描述畫 */
function fit(e: Drawn, m: PlateModel): Drawn {
  const { ports } = m.components, n = { rj: 0, sfp: 0 }, mgmt = /mgmt/.test(e.rear);
  const power = m.components.power;
  if (DC_NAME.test(m.model) && (!power.length || power.every((p) => /^dc/i.test(p.media ?? "")))) e = { ...e, rear: e.rear.replace(/\bpsu/g, "psud").replace(/\biec\b(?!:)/g, "dct")};
  e = counts(e, bayNames(m.components));
  if (measured(e.rear)) return { ...e, rear: optionalNic(e.rear, m) };
  // 描述是單電源的，同系列備援電源的那一款（RS822RP+、DL20）規格有兩個電源槽
  if (!TWO_PSU.test(e.rear) && bayNames(m.components).filter((b) => bayKind(b) === "psu").length > 1) {
    const one = e.rear.match(/\b(?:psu|iec)(?=[ /|]|$)/g) ?? [];
    if (one.length === 1) e = { ...e, rear: e.rear.replace(/^iec \| fan3 \//, "psu2 | vent /").replace(/(?: _)? iec$/, " | psu2").replace(/\bpsu$/, "psu2") };
  }
  if (/^(net|ubnt)/.test(e.look) || !ports.length) return e;
  for (const p of ports) {
    const k = p.type === "console" || (mgmt && MGMT.test(p.name)) ? null : portKind(p.type, (p.media ?? "").toLowerCase());
    if (k === "rj") n.rj++; else if (k === "sfp" || k === "qsfp") n.sfp++;
  }
  // 管理埠與一般埠共用、沒有獨立的孔
  if (mgmt && n.rj && !ports.some((p) => p.type !== "console" && MGMT.test(p.name))) e = { ...e, rear: e.rear.replace(/\brj:mgmt ?/, "") };
  const own = e.rear.match(/\b(rj|sfp)\d*(?=[ /|]|$)/g) ?? [];
  if (own.filter((t) => t.startsWith("rj")).length !== 1 || own.length > 2) return e;                       // 雙控制器的照描述
  let left = n.sfp;
  const nics = (rj: boolean) => { const s = [rj && n.rj ? `rj${n.rj}` : "", left ? `sfp${Math.min(left, 8)}` : ""].filter(Boolean).join(" "); left = 0; return s; };
  const empty = bayNames(m.components).some((b) => /ndc|lom|ocp|daughter|network/i.test(b)) ? "slot1" : "_";
  const hasSfp = own.some((t) => t.startsWith("sfp"));
  let rear = e.rear.replace(/\bsfp\d*(?=[ /|]|$)/, () => nics(false)).replace(/\brj\d*(?=[ /|]|$)/, () => nics(true) || (hasSfp && n.sfp ? "" : empty));
  if (!ports.some((p) => p.type === "console")) rear = rear.replace(/\bcom\b(?!:)/, "");
  return { ...e, rear: rear.replace(/ {2,}/g, " ").replace(/([/|]) (?=[/|])/g, "$1 _ ").replace(/^ (?=[/|])/, "_ ").trim() };
}
const drawn = (m: { manufacturer: string; model: string; u_height?: number; components?: PlateModel["components"] }) => {
  const e = find(`${m.manufacturer} ${m.model}`);
  if (!e || !/^\d+U$/.test(e.size) || m.u_height === undefined) return e;
  if (Math.ceil(m.u_height) !== parseInt(e.size)) return null;                              // 高度對不上（0U 是機箱裡的模組、同系列也有別種機箱）就不套
  // 同系列有單電源與備援電源兩種（RS2418+ 與 RS2418RP+）：規格只有一個電源、也沒有另一個電源槽時只畫一個
  const c = m.components;
  return c?.power.length === 1 && !bayNames(c).some((b) => /psu|power/i.test(b)) && TWO_PSU.test(e.rear) ? { ...e, rear: e.rear.replace(TWO_PSU, "psu") } : e;
};

export { autoSpec, bayKind, bayNames, MGMT, portKind, powerOf, withCages };
/** 這個型號是不是零食包（使用者上傳的圖要印到包裝上） */
export function bagOf(m: { manufacturer: string; model: string }): BagKind | null { const s = find(`${m.manufacturer} ${m.model}`)?.size.split("@")[1]; return isBag(s) ? s : null; }
export const isDrawn = (m: { manufacturer: string; model: string }) => !!drawn(m) || !!faceOf(`${m.manufacturer} ${m.model}`);
/** 只看過一面的型號：另一面照規格排，再對一次孔數。看過的那一面已經畫齊的不重複畫，兩面都沒有的補上去 */
const NET = /\b(rj|sfp|qsfp)v?(\d*)(?:x(\d+))?[~^<>]?(?:@[\d.,-]+)?(?::([\w,+/.#~-]+))?(?=[ /|]|$)/g;
function holesOn(spec: string): { n: Record<string, number>; tags: string } {
  const n: Record<string, number> = { rj: 0, sfp: 0, qsfp: 0 };
  let tags = "";
  for (const x of spec.matchAll(NET)) { n[x[1]] += Number(x[2] || 1) * Number(x[3] ?? 1); tags += `,${x[4] ?? ""},`; }
  return { n, tags };
}
/** 看過的那一面已經有全部的插座（或進線孔），沒看過的那一面就不再排一份：實物只有一組 */
function onceOnly(known: string, auto: string, m: PlateModel): string {
  const n = (k: string) => (known.match(new RegExp(`[:,]${k}\\b`, "g")) ?? []).length, gone = [["out", m.components.outlets.length], ["in", m.components.power.length]].filter(([k, want]) => want && n(k as string) >= (want as number)).map(([k]) => k);
  if (!gone.length) return auto;
  const left = auto.replace(new RegExp(`(?<![\\w@])[a-z]+\\d*:(?:${gone.join("|")})(?:,(?:${gone.join("|")}))*(?![\\w,])`, "g"), "").replace(/ {2,}/g, " ").split(" | ").map((c) => c.split(" / ").map((r) => r.trim()).filter((r) => /[^_ ]/.test(r)).join(" / ")).filter(Boolean).join(" | ");
  return left || "_";
}
function unseen(known: string, guess: string, m: PlateModel): string {
  const auto = onceOnly(known, guess, m);
  const s = stockOf(m, false);
  if (!s) return auto;
  const seen = holesOn(known), kinds = Object.keys(seen.n), all = (k: string) => s.holes.filter((h) => h.kind === k).length;
  const full = kinds.some((k) => all(k)) && kinds.every((k) => seen.n[k] >= all(k));
  const side = full ? auto.replace(NET, "").replace(/ {2,}/g, " ").split(" | ").map((c) => c.split(" / ").map((r) => r.trim() || "_").join(" / ")).join(" | ") : auto, there = holesOn(side);
  const tagged = (h: { role: string | null }) => !!h.role && new RegExp(`,${h.role}\\b`).test(seen.tags + there.tags);
  const left = kinds.flatMap((k) => { const of = s.holes.filter((h) => h.kind === k), short = of.length - seen.n[k] - there.n[k]; return short > 0 ? [...of.filter((h) => h.role && !tagged(h)), ...of.filter((h) => !h.role), ...of.filter(tagged)].slice(0, short) : []; });
  const feed = m.components.power.length && s.psu && !/\b(?:psu|iec|dc|nema|usbc)/.test(`${known} ${side}`) ? "@psu" : "";
  if (!left.length && !feed) return side;
  const row = fillSide(`@mgmt @con @ports ${feed}`, left, s, Math.max(1, Math.ceil(m.u_height)));
  return side === "_" || !side ? row : `${side} | ${row}`;
}
/** 這個型號要畫的描述：寫好的、照系列畫的、或依規格排的 */
export const planOf = (model: PlateModel): Drawn => { const m = withCages(model), e = drawn(m);
  if (e?.rear === "=") return outlets({ ...e, rear: unseen(e.front, autoSpec(m).rear, m) }, m);        // 沒看過背面的照規格排
  if (e?.front === "=") return outlets(fit({ ...e, front: unseen(e.rear, autoSpec(m).front, m) }, m), m);
  if (e) return outlets(fit(e, m), m);
  const f = faceOf(`${m.manufacturer} ${m.model}`), s = autoSpec(m, f?.front || undefined);
  if (!f) { const g = seriesFor(m), k = g && stockOf(m, !g.rear || g.rear === "="); if (g && k) return outlets(applySeries(g, k, s, Math.max(1, Math.ceil(m.u_height))), m); }
  return outlets(f?.rear ? { ...s, rear: f.rear } : s, m); };
const PASSIVE = /patch|panel|enclosure|cassette|module|\btap\b|splitter|shelf|\bfiber|\bfibre|keystone|\bmpo\b|\bmtp\b|wdm|\bmux\b/i;
/** 同一型號的硬碟配置（layouts.txt）：代號與描述，第一種是預設；`=` 是 models.txt 畫的那一種 */
export interface Layout { key: string; spec: string }
const LAYOUTS = parseCatalog(rawLayouts);
const known = new Map<string, Layout[]>();
export function layoutsOf(m: { manufacturer: string; model: string }, side: "front" | "rear"): Layout[] {
  const name = keyOf(`${m.manufacturer} ${m.model}`), id = `${side} ${name}`;
  let out = known.get(id);
  if (!out) {
    out = [];
    const here = LAYOUTS.filter((e) => e.size === side), exact = here.filter((e) => !e.match && keyOf(e.name) === name);
    for (const e of exact.length ? exact : here.filter((x) => x.match?.test(name))) if (!out.some((x) => x.key === e.look)) out.push({ key: e.look, spec: e.front });
    known.set(id, out);
  }
  return out;
}
/** 這一台要畫的描述：型號的圖，加上這一台選的硬碟配置 */
export function specOf(m: PlateModel): Drawn {
  const s = baseSpec(m), of = (side: "front" | "rear") => { const l = layoutsOf(m, side), spec = (l.find((x) => x.key === m.layout?.[side]) ?? l[0])?.spec; return !spec || spec === "=" ? s[side] : spec; };
  return keyed({ ...s, front: of("front"), rear: of("rear") }, m);
}
/** 圖上畫了插槽但沒寫是哪一槽：數量跟規格剛好一樣多的，照各家慣用的順序（由左到右、每一直排由上往下）對上去。數量不同的不猜 */
const SLOT_PARTS = { pcie: /\b(slotv?|pciv?)(\d*)(@[\d.,-]+)?(?=[ |/]|$)/g, ocp: /\b(ocp\d*)()(@[\d.,-]+)?(?=[ |/]|$)/g, boss: /\b(boss\d*)()(@[\d.,-]+)?(?=[ |/]|$)/g, uplink: /\b(nm)(\d*)(@[\d.,-]+)?(?=[ |/]|$)/g };
function keyed(s: Drawn, m: PlateModel): Drawn {
  const out = { ...s };
  for (const [kind, re] of Object.entries(SLOT_PARTS)) {
    const left = (m.components.bays ?? []).filter((b): b is Exclude<typeof b, string> & { key: string } => typeof b !== "string" && !!b.key && (b.kind ?? bayKind(b.name)) === kind && !new RegExp(`[:,]${b.key}(?=[=, /|]|$)`).test(`${out.front} ${out.rear}`)).map((b) => b.key);
    if (!left.length) continue;
    const parts = (["front", "rear"] as const).flatMap((side) => [...out[side].matchAll(re)].map((x) => ({ side, from: x.index, len: x[0].length, text: x[0], n: Number(x[2] || 1), at: x[3]?.slice(1).split(",").map(Number) })));
    if (parts.reduce((a, p) => a + p.n, 0) !== left.length) continue;
    const order = [...parts].sort((a, b) => a.side.localeCompare(b.side) || (a.at && b.at ? (Math.abs(a.at[0] - b.at[0]) < 5 ? a.at[1] - b.at[1] : a.at[0] - b.at[0]) : a.from - b.from));
    const text = new Map(order.map((p) => [p, `${p.text}:${left.splice(0, p.n).join(",")}`]));
    for (const p of [...parts].reverse()) out[p.side] = out[p.side].slice(0, p.from) + text.get(p) + out[p.side].slice(p.from + p.len);
  }
  return out;
}
/** 規格沒寫電源的機架式網路設備與主機：一定要插電，補畫一個插座（不會有名稱，接線時選不到）。配線架、模組不補 */
function baseSpec(m: PlateModel): Drawn {
  const s = planOf(m), c = m.components;
  if (measured(s.rear) || !/^\dU$/.test(s.size) || c.power.length || c.outlets.length || c.blades || bayNames(c).some((b) => bayKind(b) === "psu") || PASSIVE.test(m.model)) return s;
  if (!c.ports.some((p) => p.type === "network" || p.type === "console") || /\b(?:psu|iec|dc|usbcv\d*:in)/.test(`${s.front} ${s.rear}`)) return s;
  return { ...s, rear: `${s.rear || "_"} | iec` };
}
/** 可拆的前蓋板：bezels.txt 有寫的型號才有。`included`：隨機附的（選購的預設當作沒裝） */
export interface Bezel { look: string; spec: string; included: boolean }
export const BEZELS = parseCatalog(rawBezels);
const bezelFor = finder(BEZELS);
export function bezelOf(m: { manufacturer: string; model: string }): Bezel | null {
  const e = bezelFor(`${m.manufacturer} ${m.model}`);
  return e ? { look: e.look, spec: e.front, included: e.size === "included" } : null;
}
/** 這台設備有沒有裝蓋板：裝置上有設定照設定，沒設定照型號預設；型號沒有蓋板就一定沒有 */
export const hasBezel = (m: { manufacturer: string; model: string }, setting?: boolean | null): boolean => { const b = bezelOf(m); return !!b && (setting ?? b.included); };
/** 同一種設備在一排機櫃裡會出現很多次，畫過就留著 */
const plates = new Map<string, Plate>();
export function plateOf(m: PlateModel, side: "front" | "rear", style: PlateStyle, ears = true, bezel = false, cards: SlotCard[] = []): Plate {
  const open = specOf(m), cover = bezel && side === "front" ? bezelOf(m) : null, s = cover ? { ...open, look: cover.look + feetOf(open.look), front: cover.spec } : open;
  const fitted = cards.filter((c) => new RegExp(`[:,]${c.bay_key}(?=[=, /|]|$)`).test(s[side]) || (/^(?:od|fd)\d/.test(c.bay_key) && new RegExp(`(?:^|[ /|])${c.bay_key.slice(0, 2)}\\d*(?=[@ /|]|$)`).test(s[side])));      // 這一面沒畫到的槽不影響這張圖
  const conf = fitted.map((c) => `${c.bay_key}=${c.height ?? ""}${c.ports.map((p) => `${p.type ?? ""}.${p.media ?? ""}`)}${c.drives || (c.span ?? 1) > 1 ? `*${c.drives ?? ""}*${c.span}` : ""}${c.panel ? JSON.stringify(c.panel) : ""}`).join("+");
  const key = `${s.size};${s.look};${side};${style};${ears};${s[side]};${conf}${cover ? `;${open.look};${open.front}` : ""}`, had = plates.get(key);
  if (had) return had;
  if (plates.size > 300) plates.clear();
  // 蓋板鏤空的地方看到的是這一台真正的正面（同一種硬碟配置）
  const p = drawPlate(s.size, s.look, s[side], side, style, ears, fitted, cover && style === "real" ? drawPlate(open.size, open.look, open.front, "front", style, ears).shapes : null);
  plates.set(key, p);
  return p;
}
/** 正面與背面合起來的大小（機箱補上機架耳的寬度）：兩面要用同一個比例縮放 */
export function faceSizes(m: PlateModel): { w: number; h: number } {
  const p = (["front", "rear"] as const).map((side) => plateOf(m, side, "line"));
  return { w: Math.max(...p.map((x) => (x.w === CHASSIS_W ? PANEL_W : x.w))), h: Math.max(...p.map((x) => x.h)) };
}
/** 高的設備（無線基地台、NAS、直立主機、帶天線的路由器）：正面與背面並排，不要上下疊出一大片空白 */
export const isTall = (m: PlateModel): boolean => { const { w, h } = faceSizes(m); return w < h * 2.6 || isUpright(m); };
/** 直立裝在機櫃側邊的長條 PDU：描述檔是橫著寫的（左端是電源線那一頭），看的時候要立起來 */
export function isUpright(m: PlateModel): boolean { if (m.u_height) return false; const { w, h } = faceSizes(m); return w >= 600 && w > h * 8; }
/** 立起來佔幾 U 高 */
export const uprightUnits = (m: PlateModel): number => Math.min(99, Math.ceil(faceSizes(m).w / 44.45));
