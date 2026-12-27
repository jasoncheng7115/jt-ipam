/** 型號 → 設備圖。models.txt 有寫的照那一行畫；沒有的依規格（U 數、連接埠、電源）排一張簡單的。 */
import type { ModelComponents } from "@/api/deviceModels";
import rawBezels from "./bezels.txt?raw";
import raw from "./models.txt?raw";
import rawSeries from "./series.txt?raw";
import { autoSpec, bayKind, DC_NAME, MGMT, portKind, stockOf, withCages } from "./auto";
import { finder, parseCatalog, type Drawn, type Entry } from "./catalog";
import { drawPlate, type Plate, type PlateStyle } from "./draw";
import { applySeries } from "./series";

export interface PlateModel { manufacturer: string; model: string; u_height: number; device_type?: string | null; components: ModelComponents }
/** 站台與型號庫的型號名稱找設備圖描述 */
const ALL = parseCatalog(raw);
export const ENTRIES = ALL.filter((e) => e.size);
/** 只寫了正面磁碟槽或背面的型號 */
export const FACES = ALL.filter((e) => !e.size);
const find = finder(ENTRIES), faceOf = finder(FACES);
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
function counts(e: Drawn, bays: string[]): Drawn {
  const fans = bays.filter((b) => bayKind(b) === "fan").length, pci = Math.min(16, bays.filter((b) => /pci/i.test(b) && !/nvme/i.test(b)).length);
  let rear = e.rear;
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
const FACE: [RegExp, string][] = [[/c19|c21/, "iecl"], [/^nema-l|^cs\d/, "twist"], [/^nema/, "nema"], [/^ita-[efhjkln]|schuko/, "schuko"], [/^usb-a/, "usb"], [/^usb/, "usbc"], [/^dc-|hardwired|^other/, "dct"]];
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
/** 伺服器與 NAS 的網路孔是選配的：規格有列幾個就畫幾個，沒列的畫成空的插槽。規格完全沒列埠時照描述畫 */
function fit(e: Drawn, m: PlateModel): Drawn {
  const { ports } = m.components, n = { rj: 0, sfp: 0 }, mgmt = /mgmt/.test(e.rear);
  const power = m.components.power;
  if (DC_NAME.test(m.model) && (!power.length || power.every((p) => /^dc/i.test(p.media ?? "")))) e = { ...e, rear: e.rear.replace(/\bpsu/g, "psud").replace(/\biec\b(?!:)/g, "dct")};
  e = counts(e, m.components.bays ?? []);
  // 描述是單電源的，同系列備援電源的那一款（RS822RP+、DL20）規格有兩個電源槽
  if (!TWO_PSU.test(e.rear) && (m.components.bays ?? []).filter((b) => bayKind(b) === "psu").length > 1) {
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
  const empty = (m.components.bays ?? []).some((b) => /ndc|lom|ocp|daughter|network/i.test(b)) ? "slot1" : "_";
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
  return c?.power.length === 1 && !(c.bays ?? []).some((b) => /psu|power/i.test(b)) && TWO_PSU.test(e.rear) ? { ...e, rear: e.rear.replace(TWO_PSU, "psu") } : e;
};

export { autoSpec, bayKind, MGMT, portKind, withCages };
export const isDrawn = (m: { manufacturer: string; model: string }) => !!drawn(m) || !!faceOf(`${m.manufacturer} ${m.model}`);
/** 這個型號要畫的描述：寫好的、照系列畫的、或依規格排的 */
const planOf = (model: PlateModel): Drawn => { const m = withCages(model), e = drawn(m);
  if (e?.rear === "=") return outlets({ ...e, rear: autoSpec(m).rear }, m);        // 沒看過背面的照規格排
  if (e?.front === "=") return outlets(fit({ ...e, front: autoSpec(m).front }, m), m);
  if (e) return outlets(fit(e, m), m);
  const f = faceOf(`${m.manufacturer} ${m.model}`), s = autoSpec(m, f?.front || undefined);
  if (!f) { const g = seriesFor(m), k = g && stockOf(m, !g.rear || g.rear === "="); if (g && k) return outlets(applySeries(g, k, s, Math.max(1, Math.ceil(m.u_height))), m); }
  return outlets(f?.rear ? { ...s, rear: f.rear } : s, m); };
/** 規格沒寫電源的機架式網路設備與主機：一定要插電，補畫一個插座（不會有名稱，接線時選不到）。配線架、模組不補 */
const PASSIVE = /patch|panel|enclosure|cassette|module|\btap\b|splitter|shelf|\bfiber|\bfibre|keystone|\bmpo\b|\bmtp\b|wdm|\bmux\b/i;
export function specOf(m: PlateModel): Drawn {
  const s = planOf(m), c = m.components;
  if (!/^\dU$/.test(s.size) || c.power.length || c.outlets.length || c.blades || (c.bays ?? []).some((b) => bayKind(b) === "psu") || PASSIVE.test(m.model)) return s;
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
export function plateOf(m: PlateModel, side: "front" | "rear", style: PlateStyle, ears = true, bezel = false): Plate {
  const open = specOf(m), cover = bezel && side === "front" ? bezelOf(m) : null, s = cover ? { ...open, look: cover.look, front: cover.spec } : open;
  const key = `${s.size};${s.look};${side};${style};${ears};${s[side]}`, had = plates.get(key);
  if (had) return had;
  if (plates.size > 300) plates.clear();
  const p = drawPlate(s.size, s.look, s[side], side, style, ears);
  plates.set(key, p);
  return p;
}
