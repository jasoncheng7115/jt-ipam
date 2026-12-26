/**
 * 型號的連接埠、電源、插座在設備圖上的位置：給實體連線圖把網路線與電線接到孔上。
 * 位置每次由描述算出來，不另外存，所以改了圖、線會跟著走。單位與 Plate 相同（mm，左上角原點）；
 * 圖被撐開顯示時（機櫃圖），用 x / plate.w、y / plate.h 換成比例。找不到孔的埠不會出現在結果裡。
 */
import type { Socket } from "./draw";
import { plateOf, portKind, type PlateModel } from "./index";

export interface Spot { side: "front" | "rear"; kind: Socket["kind"]; x: number; y: number; w: number; h: number }
export interface Spots { ports: Map<string, Spot>; power: Map<string, Spot>; outlets: Map<string, Spot> }

const MGMT = /^(mgmt|management|mg\d|meth|me0|fxp\d|em\d$|out.?of.?band|oob|idrac|ilo|bmc|ipmi|xcc|imm|cimc|irmc|ibmc|fastethernet0$|gigabitethernet0\/0$)/i;

export function locate(m: PlateModel): Spots {
  const free: (Socket & { side: Spot["side"] })[] = (["front", "rear"] as const).flatMap((side) => plateOf(m, side, "line").sockets.map((s) => ({ ...s, side })));
  const take = (ok: (s: Socket) => boolean): Spot | null => {
    const i = free.findIndex(ok);
    if (i < 0) return null;
    const [{ side, kind, x, y, w, h }] = free.splice(i, 1);
    return { side, kind, x, y, w, h };
  };
  const out: Spots = { ports: new Map(), power: new Map(), outlets: new Map() }, later: { name: string; kind: string }[] = [], last: typeof later = [];
  const tagged = (s: Socket, t: string) => !!s.tag && s.tag.split("+").includes(t);
  const put = (to: Map<string, Spot>, name: string, s: Spot | null) => { if (s) to.set(name, s); return !!s; };

  const de9 = m.components.ports.some((p) => p.type === "console" && portKind(p.type, (p.media ?? "").toLowerCase()) === "com");
  // 指名的先放（埠名、管理、主控台），剩下的照順序
  for (const p of m.components.ports) {
    const kind = portKind(p.type, (p.media ?? "").toLowerCase()), name = p.name.toLowerCase();
    if (!kind) continue;
    if (put(out.ports, p.name, take((s) => tagged(s, name) && s.kind !== "iec"))) continue;
    const role = p.type === "console" ? "con" : MGMT.test(p.name) ? "mgmt" : null;
    if (!role) { later.push({ name: p.name, kind }); continue; }
    if (put(out.ports, p.name, take((s) => s.kind === kind && tagged(s, role)))) continue;
    if (role === "con" && put(out.ports, p.name, take((s) => !s.tag && s.kind === (kind === "rj" && !de9 ? "com" : kind)))) continue;
    if (role === "mgmt" || !free.some((s) => tagged(s, "con"))) last.push({ name: p.name, kind });     // 圖上沒標管理埠時，一般埠先佔
  }
  later.push(...last);
  const noSfp = !later.some((p) => p.kind === "sfp" || p.kind === "qsfp");                      // 型號庫把 SFP 上行埠寫成電口的
  for (const kind of ["rj", "sfp", "qsfp", "stack", "usb", "com"] as const) {
    const byNumber = new Map<string, Spot>();                                                  // 同一個孔登記成兩種速率（ge-0/1/0 與 xe-0/1/0）
    for (const p of later.filter((x) => x.kind === kind)) {
      const num = /^(?:ge|xe|et|mge)-(.+)$/.exec(p.name)?.[1], same = num ? byNumber.get(num) : undefined;
      const s = same ?? take((x) => x.kind === kind && !x.tag) ?? (kind === "sfp" || kind === "qsfp" ? take((x) => (x.kind === "sfp" || x.kind === "qsfp") && !x.tag) : null)
        ?? (kind === "rj" && noSfp ? take((x) => x.kind === "sfp" && !x.tag) : null);
      if (put(out.ports, p.name, s) && num) byNumber.set(num, s!);
    }
  }
  // 沒標出入的插座：扣掉要給輸出的，剩下的才是電源輸入
  let inlets = free.filter((s) => s.kind === "iec" && s.tag !== "out").length - Math.max(0, m.components.outlets.length - free.filter((s) => s.kind === "iec" && s.tag === "out").length);
  for (const p of m.components.power) {
    const dc = /^dc|barrel|usb/i.test(p.media ?? "");
    if (/smartpower|rps/i.test(p.media ?? "")) { put(out.power, p.name, take((s) => s.kind === "rps")); continue; }
    put(out.power, p.name, take((s) => s.tag === "in") ?? (dc ? take((s) => s.kind === "dc") : null) ?? take((s) => s.kind === "psu")
      ?? (inlets-- > 0 ? take((s) => s.kind === "iec" && s.tag !== "out") : null) ?? take((s) => s.kind === "dc"));
  }
  for (const o of m.components.outlets) put(out.outlets, o.name, take((s) => s.kind === "iec" && (!s.tag || s.tag === "out")));
  return out;
}
