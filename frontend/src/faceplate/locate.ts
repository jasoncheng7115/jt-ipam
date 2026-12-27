/**
 * 型號的連接埠、電源、插座、硬碟槽在設備圖上的位置：給實體連線圖把網路線與電線接到孔上。
 * 位置每次由描述算出來，不另外存，所以改了圖、線會跟著走。單位與 Plate 相同（mm，左上角原點）；
 * 圖被撐開顯示時（機櫃圖），用 x / plate.w、y / plate.h 換成比例。找不到孔的埠不會出現在結果裡。
 */
import { outletSides, RPS, sideOf } from "./auto";
import type { Bay, Socket } from "./draw";
import { bayKind, MGMT, plateOf, portKind, withCages, type PlateModel } from "./index";

export interface Spot { side: "front" | "rear"; kind: Socket["kind"]; x: number; y: number; w: number; h: number }
/** 硬碟槽。`no` 是面板上印的編號，`name` 是規格裡的名稱（數量對得上才有）；5.25／3.5 吋外接槽 `external` 為 true，可以改裝抽取盒 */
export interface DriveSpot { side: "front" | "rear"; no: number; name: string | null; size: Bay["size"]; external: boolean; x: number; y: number; w: number; h: number }
/** `back`：配線架背面的孔。名稱常與正面的相同，所以分開放；名稱不重複的 `ports` 裡也有 */
export interface Spots { ports: Map<string, Spot>; back: Map<string, Spot>; power: Map<string, Spot>; outlets: Map<string, Spot> }

export function locate(model: PlateModel): Spots {
  const m = withCages(model);
  const free: (Socket & { side: Spot["side"] })[] = (["front", "rear"] as const).flatMap((side) => plateOf(m, side, "line").sockets.map((s) => ({ ...s, side })));
  let want: Spot["side"] | null = null;                                                         // 名稱寫明在哪一面的，先找那一面的孔
  const take = (ok: (s: (typeof free)[number]) => boolean): Spot | null => {
    const near = want ? free.findIndex((s) => s.side === want && ok(s)) : -1, i = near < 0 ? free.findIndex(ok) : near;
    if (i < 0) return null;
    const [{ side, kind, x, y, w, h }] = free.splice(i, 1);
    return { side, kind, x, y, w, h };
  };
  const out: Spots = { ports: new Map(), back: new Map(), power: new Map(), outlets: new Map() }, later: { name: string; kind: string; rear?: boolean }[] = [], last: typeof later = [];
  const tagged = (s: Socket, t: string) => !!s.tag && s.tag.split("+").includes(t.replace(/ /g, "_"));   // 描述裡的標籤用底線代替空白
  const put = (to: Map<string, Spot>, name: string, s: Spot | null) => { if (s) to.set(name, s); return !!s; };

  const de9 = m.components.ports.some((p) => p.type === "console" && portKind(p.type, (p.media ?? "").toLowerCase()) === "com");
  // 指名的先放（埠名、管理、主控台），剩下的照順序
  for (const p of m.components.ports) {
    const kind = portKind(p.type, (p.media ?? "").toLowerCase()), name = p.name.toLowerCase();
    if (!kind) continue;
    want = sideOf(p.name);
    if (p.type === "rear") { later.push({ name: p.name, kind, rear: true }); continue; }
    if (put(out.ports, p.name, take((s) => (tagged(s, name) || (name === "aux 0" && tagged(s, "aux"))) && s.kind !== "iec"))) continue;
    const role = p.type === "console" ? "con" : MGMT.test(p.name) ? "mgmt" : null;
    if (!role) { later.push({ name: p.name, kind }); continue; }
    if (put(out.ports, p.name, take((s) => s.kind === kind && tagged(s, role)))) continue;
    if (role === "con" && put(out.ports, p.name, take((s) => !s.tag && s.kind === (kind === "rj" && !de9 ? "com" : kind)))) continue;
    if (role === "mgmt" || !free.some((s) => tagged(s, "con"))) last.push({ name: p.name, kind });     // 圖上沒標管理埠時，一般埠先佔
  }
  later.push(...last);
  const noSfp = !later.some((p) => p.kind === "sfp" || p.kind === "qsfp");                      // 型號庫把 SFP 上行埠寫成電口的
  for (const kind of ["rj", "sfp", "qsfp", "stack", "usb", "com", "bnc", "idc"] as const) {
    const byNumber = new Map<string, Spot>();                                                  // 同一個孔登記成兩種速率（ge-0/1/0 與 xe-0/1/0）
    for (const p of later.filter((x) => x.kind === kind)) {
      want = sideOf(p.name);
      const num = /^(?:ge|xe|et|mge)-(.+)$/.exec(p.name)?.[1], same = num ? byNumber.get(num) : undefined;
      const s = same ?? (p.rear ? take((x) => x.side === "rear" && x.kind === kind && !x.tag) : null) ?? take((x) => x.kind === kind && !x.tag) ?? (kind === "sfp" || kind === "qsfp" ? take((x) => (x.kind === "sfp" || x.kind === "qsfp") && !x.tag) : null)
        ?? (kind === "rj" && noSfp ? take((x) => x.kind === "sfp" && !x.tag) : null);
      if (p.rear) { put(out.back, p.name, s); if (!m.components.ports.some((x) => x.type !== "rear" && x.name === p.name)) put(out.ports, p.name, s); continue; }
      if (put(out.ports, p.name, s) && num) byNumber.set(num, s!);
    }
  }
  // 沒標出入的插座：扣掉要給輸出的，剩下的才是電源輸入
  let inlets = free.filter((s) => s.kind === "iec" && s.tag !== "out").length - Math.max(0, m.components.outlets.length - free.filter((s) => s.tag === "out").length);
  for (const p of m.components.power) {
    want = sideOf(p.name);
    const dc = /^dc|barrel|usb/i.test(p.media ?? "");
    if (RPS.test(`${p.name} ${p.media ?? ""}`) && free.some((s) => s.kind === "rps")) { put(out.power, p.name, take((s) => s.kind === "rps")); continue; }
    put(out.power, p.name, (dc && !/usb/i.test(p.media ?? "") ? take((s) => s.kind === "dc" && s.tag !== "out") : null) ?? take((s) => s.tag === "in") ?? take((s) => s.kind === "psu")
      ?? (inlets-- > 0 ? take((s) => s.kind === "iec" && s.tag !== "out") : null) ?? take((s) => s.kind === "dc" && s.tag !== "out") ?? (dc ? take((s) => s.kind === "rps") : null));
  }
  const sides = outletSides(m.components.outlets);
  for (const [i, o] of m.components.outlets.entries()) { want = sides[i] ?? null; put(out.outlets, o.name, take((s) => s.tag === "out") ?? take((s) => s.kind === "iec" && !s.tag)); }
  return out;
}

/**
 * 各廠牌硬碟槽的編號習慣：col＝由上往下再往右（Dell、HPE、Lenovo、Cisco 與多數伺服器），row＝由左往右再往下（多數 NAS），
 * up＝由下往上再往右（Supermicro）。`first` 是第一槽的號碼。面板上的標示與這裡不同時以面板為準。
 */
const NUMBERING: [RegExp, "col" | "row" | "up", number][] = [
  [/^(synology|qnap|asustor|terramaster|thecus|buffalo|netgear|ubiquiti|infortrend|qsan|truenas|promise)\b/i, "row", 1],
  [/^netapp\b/i, "row", 0], [/^supermicro\b/i, "up", 0], [/^(hpe?|cisco)\b/i, "col", 1],
];
/** 硬碟槽的位置與編號：正面先編，背面接著編；外接槽（5.25、3.5 吋）自己一組編號 */
export function locateDrives(m: PlateModel): DriveSpot[] {
  const [, order, first] = NUMBERING.find(([re]) => re.test(m.manufacturer)) ?? [null, "col" as const, 0];
  const near = (a: number, b: number) => (Math.abs(a - b) < 1 ? 0 : a - b);
  const all = (["front", "rear"] as const).flatMap((side) => plateOf(m, side, "line").bays.map((b) => ({ ...b, side })))
    .sort((a, b) => a.side.localeCompare(b.side) || a.group - b.group || (order === "row" ? near(a.y, b.y) || a.x - b.x : near(a.x, b.x) || (order === "up" ? b.y - a.y : a.y - b.y)));
  const named = (ext: boolean) => (m.components.bays ?? []).filter((b) => (ext ? /^(od|fd|slim)$/ : /^drive$/).test(bayKind(b) ?? ""));
  return [false, true].flatMap((ext) => {
    const here = all.filter((b) => b.external === ext), names = named(ext);
    return here.map(({ side, size, x, y, w, h }, i) => ({ side, no: (ext ? 1 : first) + i, name: names.length === here.length ? names[i] : null, size, external: ext, x, y, w, h }));
  });
}
