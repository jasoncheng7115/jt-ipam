/**
 * models.txt 沒有寫的型號，依規格排一張圖：孔數、電源、插槽都照規格，配色照廠牌（brands.ts），非機架式的照外形（shapes.ts）。
 * 只排規格裡有的東西；磁碟槽之類規格沒寫的不亂猜，畫成散熱孔。
 */
import type { PlateModel } from "./index";
import type { Drawn } from "./catalog";
import { lookOf } from "./brands";
import { panelEars as ears } from "./draw";
import { shapeOf } from "./shapes";

const PORT_W: Record<string, number> = { rj: 14.2, sfp: 14.2, qsfp: 18.6, stack: 24, usb: 14, com: 26 };
/** 埠畫成哪一種孔；沒有孔的回 null */
export function portKind(type: string, media: string): string | null {
  if (/^(ieee802|lag|virtual|bridge|lte|5g(?!base)|4g|gsm|cdma|cellular|other|sonet|satellite)/.test(media)) return null;     // 無線與邏輯介面沒有孔
  if (/^usb/.test(media)) return "usb";
  if (/^(de-9|db-|vga)/.test(media)) return "com";
  if (/stack/.test(media)) return "stack";
  if (/qsfp|osfp|cfp|infiniband/.test(media)) return "qsfp";
  if (/sfp|xfp|gbic|^(lc|sc|st|fc|mpo|mtp|mu|lsh|lx5|cs|sn|urm|splice|sma)/.test(media)) return "sfp";
  return type === "power" ? null : "rj";
}
type Port = { type: string; media?: string | null };
/** 同一種孔排成幾列：一列放不下就加列，列數不超過機身放得下的。`stacked` 是上下疊（先上後下編號），配線架是一列編完再換列 */
function portRows(ports: Port[], max: number, stacked = true, room = 420, split = 12): string[] {
  const n: Record<string, number> = {};
  for (const p of ports) { const k = portKind(p.type, (p.media ?? "").toLowerCase()); if (k) n[k] = (n[k] ?? 0) + 1; }
  const kinds = Object.entries(n);
  if (!kinds.length) return [];
  let rows = max > 1 && kinds.some(([, c]) => c > split) ? 2 : 1;
  const width = (r: number) => kinds.reduce((a, [k, c]) => a + Math.ceil(c / r) * PORT_W[k] + 3, 0);
  while (rows < max && width(rows) > room) rows++;
  if (rows === 1) return [`${kinds.map(([k, c]) => `${k}${c}`).join(" ")} _`];
  if (stacked) return [`${kinds.map(([k, c]) => {
    const full = Math.floor(c / rows), rest = c % rows;
    return [full ? `${k}${full}x${rows}` : "", rest ? `${k}1x${rest}` : ""].filter(Boolean).join(" ");
  }).join(" ")} _`];
  return Array.from({ length: rows }, (_, r) => kinds.map(([k, c]) => {
    const per = Math.ceil(c / rows), here = Math.min(per, c - r * per);
    return here > 0 ? `${k}${here}` : "";
  }).filter(Boolean).join(" ")).filter(Boolean).map((r) => `${r} _`);
}
const outletRows = (n: number, perRow: number) => Array.from({ length: Math.ceil(n / perRow) }, (_, i) => {
  const k = Math.min(perRow, n - i * perRow);
  return `iec${k}:${"out,".repeat(k).slice(0, -1)}`;
});

/** 插槽名稱 → 種類；看不出來的回 null */
function bayKind(name: string): "psu" | "fan" | "pcie" | "drive" | "card" | null {
  if (/^(psu|psm|pem|ps[-# ]?[\dab]|pwr|power(?! tray)|pm ?\d|ps\d)/i.test(name)) return "psu";
  if (/fan|^ft\d|cooling|blower/i.test(name)) return "fan";
  if (/^m\.?2|nvme m\.|transceiver|sfp|^c\d+$|^ethernet|optic/i.test(name)) return null;
  if (/pci|riser|ocp|flexlom|lom|mezz/i.test(name)) return "pcie";
  if (/drive|hdd|ssd|disk|\bbay ?\d/i.test(name)) return "drive";
  if (/slot|line ?-?card|fpc|lpu|mpu|sfu|supervisor|module|linecard|fabric|sic|mic\d|pic ?\d|^\d+(\/\d+)?$|^[a-j]$|^s\d+$|lc\d|expansion|extension/i.test(name)) return "card";
  return null;
}
const HOST = /idrac|\bilo\b|bmc|ipmi|xcc|imm\d?|cimc/i;
/** 名稱沒寫 UPS 的常見 UPS 系列 */
const UPS_NAME = /\bups\b|smart-ups|\bsmt?x?\d{3}|\bsrt|\b(?:9px|9sx|5px|5p)\d|\bor\d{3,4}[a-z]|\bbn450/i;
const HOST_NAME = /smart-ups|\bups\b|\bsm[tx]\d{3}|\bsrt\d|poweredge|proliant|thinksystem|system x|primergy|supermicro|ucs|server|storage|nvr|dvr|\bxvr|synology|qnap|appliance|storeonce|powervault|powerprotect|nas\b|recorder|optiplex|precision|cohesity|rubrik|nutanix|truenas|netapp|xeon|epyc|barebone|workstation/i;

/** 只知道是儲存設備、沒有零件資料的：正面畫散熱孔，不要畫成空白面板 */
const STORAGE = /flash(array|blade|system)|directflash|eternus|powerstore|powervault|powerscale|oceanstor|\bvsp\b|\b(aff|asa|fas)[ -]?\w*\d|3par|primera|alletra|eonstor|storwize/i;
/** `face`：models.txt 只寫了正面磁碟槽的型號，照那一塊畫 */
export function autoSpec(m: PlateModel, face?: string): Drawn {
  const c = m.components, name = `${m.manufacturer} ${m.model}`, bays: Record<string, number> = {};
  for (const b of c.bays ?? []) { const k = bayKind(b); if (k) bays[k] = (bays[k] ?? 0) + 1; }
  const of = (t: string[]) => c.ports.filter((p) => t.includes(p.type)), outlets = Math.min(60, c.outlets.length);
  const shape = m.u_height > 0 ? undefined : shapeOf(c.shape ?? "desk") ?? shapeOf("desk");
  if (shape) return outline(m, c.shape && shapeOf(c.shape) ? c.shape : "desk", shape, of, outlets);

  const u = Math.max(1, Math.min(50, Math.ceil(m.u_height))), rowsMax = Math.max(1, Math.floor(u * 2.6)), brand = lookOf(name);
  const host = !!face || STORAGE.test(name) || ((bays.drive ?? 0) > 0 && !(bays.card ?? 0)) || ["server", "storage", "workstation", "ups"].includes(m.device_type ?? "") || c.ports.some((p) => HOST.test(p.name)) || UPS_NAME.test(name) || (HOST_NAME.test(name) && !/ucs[ -]fi|\bucs 6\d{3}|fabric interconnect/i.test(name));        // 主機類的孔在背面，網路設備在正面
  const look = !host && ears(brand) ? "black" : brand;
  const io = portRows(of(["network", "console"]), rowsMax), panel = portRows(of(["front"]), rowsMax, false), back = portRows(of(["rear"]), rowsMax, false);
  const sockets = outlets ? outletRows(outlets, Math.max(1, Math.ceil(outlets / Math.min(u * 2 - 1, Math.ceil(outlets / 12) || 1)))) : [];
  const feeds = c.power.filter((p) => !/smartpower|rps/i.test(p.media ?? "")), rps = c.power.length - feeds.length,
    psus = Math.min(u > 3 ? 12 : 4, Math.max(feeds.length, bays.psu ?? 0)), size = `${u}U`;
  if (!c.ports.length && !psus && !outlets && !bays.card && !c.blades && !bays.drive && !STORAGE.test(name)) {                          // 空白面板、理線架、托盤
    const cable = /cable|manage|理線|wire|organi|brush|lacing/i.test(name), open = /shelf|tray|vent|fan/i.test(name);
    return { size, look: ears(look) ? "black" : look, front: cable ? `name / ${"grip ".repeat(8)}` : open ? "name / vent" : "_ / name / _", rear: "_" };
  }
  if (/battery|\bebm|ebm\d|(xl|rm|rl)bp|\bbp\d|external bat/i.test(name) && !io.length) return { size, look: ears(look) ? "black" : look, front: "name / vent", rear: `${["vent", ...sockets].join(" / ")}${psus ? " | iec:in" : ""}` };   // UPS 的電池箱
  if (/enclosure|cassette|fap|fiber|fibre|patch|panel/i.test(name) && (bays.card ?? 0) + (c.bays?.length ?? 0) > 1 && !io.length && !panel.length && !psus && !bays.drive) {      // 光纖箱：一格一格的面板座
    const n = Math.min(24, c.bays!.length), rows = Math.min(u * 2, Math.ceil(n / 12)), per = Math.ceil(n / rows);
    return { size, look, front: ["name", ...Array.from({ length: rows }, () => Array.from({ length: per }, () => "grip").join(" "))].join(" / "), rear: "_" };
  }
  // 大機箱：橫插卡一片一片，每片都有兩側的把手
  const cards = bays.card ?? 0, blades = c.blades ?? 0;
  const wrap = (f: string) => (ears(look) ? `led3 | ${f} | pwr` : f);
  const right = (n: number, room: number) => {
    if (!n) return "";
    const per = Math.min(room, n), stack = u > 1 && n > 1 ? Math.max(2, Math.ceil(n / per)) : 1, rows = Math.min(stack, u);
    return Array.from({ length: rows }, (_, i) => `psu${Math.ceil((n - i) / rows)}`).join(" / ");
  };
  if (u > 1 && blades > 1) {
    const per = blades > 8 ? Math.ceil(blades / 2) : blades, rows = Math.ceil(blades / per);
    return { size, look, front: wrap(`name led3 / v${per}x${rows}`), rear: [...io, `fan${Math.min(5, Math.max(3, bays.fan ?? 4))}`, bays.card ? `slot${Math.min(8, bays.card)}` : "vent", psus ? `psu${Math.min(6, psus)}` : ""].filter(Boolean).join(" / ") };
  }
  if (u > 2 && cards > 1 && !host) {
    const cols = Math.ceil(cards / (u * 1.6)), per = Math.ceil(cards / cols);
    return { size, look, front: ["name led3", Array.from({ length: cols }, () => `card${per}`).join(" "), ...io, psus > 0 && u > 5 ? `psu${Math.min(4, psus)}` : ""].filter(Boolean).join(" / "),
      rear: [`fan${Math.max(2, Math.min(4, bays.fan ?? 3))}`, u > 8 ? "fan3" : "vent", psus > 4 || (psus && u <= 5) ? `psu${Math.min(4, psus)}` : ""].filter(Boolean).join(" / ") };
  }
  const drives = bays.drive ?? 0, driveRows = u === 1 ? (drives > 4 ? 2 : 1) : Math.min(u * 2, Math.ceil(drives / 4)), bayRow = drives >= 40 && u >= 4 ? "vent" : drives ? (drives > 24 || (drives > u * 6 && u > 1 && drives !== u * 8) ? `v24${drives > 24 && u > 2 ? "x2" : ""}` : `b${Math.ceil(drives / driveRows)}x${driveRows}`) : "";
  const slots = Math.min(u * 3, bays.pcie ?? 0);
  const ups = UPS_NAME.test(name) && outlets > 0;
  const inFront = ups ? ["vent lcd vent"] : host ? [face ?? (bayRow || "vent")] : [...(cards && u > 1 ? [`${"slot1 ".repeat(Math.min(2, cards))}`] : []), ...io, ...panel];
  const front = ["name", ...inFront];
  const left = [...(slots ? (u > 1 ? [`slot${slots > u * 2 ? Math.ceil(slots / 2) : slots}${slots > u * 2 ? ` slot${Math.floor(slots / 2)}` : ""}`] : [Array.from({ length: Math.min(3, slots) }, () => "slot1").join(" ")]) : []), ...(host ? io : []), ...back, ...(host || panel.length ? [] : sockets)];
  const pdu = !host && outlets && !io.length;
  if (pdu) return { size, look, front: ["name", ...sockets].join(" / "), rear: psus ? `_ ${"iec:in ".repeat(Math.min(4, psus))}_` : "_" };
  const fixed = !host && u === 1 && psus === 1 && !bays.psu;                                      // 小型交換器：電源做在機身裡，只有一個插座，沒有風扇
  const fans = panel.length && !psus && !io.length ? "_" : host || back.length || u > 3 ? "vent" : (fixed || !psus) && !bays.fan ? "_" : `fan${Math.max(2, Math.min(4, bays.fan ?? 3))}`;
  if (host) left.push(...(panel.length ? panel : []), ...sockets);
  const head = (left.length > 1 && u === 1) || (fans === "_" && left.length) ? [] : [fans], p = fixed ? `${rps ? "rps " : ""}iec` : [rps ? "rps" : "", right(psus, u > 1 ? 2 : 4)].filter(Boolean).join(u > 1 ? " / " : " ");
  const plate = front.length > 1 ? front.join(" / ") : host ? "name / vent" : "name / _";
  return { size, look, front: wrap(plate), rear: `${[...head, ...left].join(" / ")}${p ? ` | ${p}` : ""}` };
}

/** NAS 的磁碟槽數寫在型號裡：QNAP 的開頭一位（四位數時兩位），Synology 有自己的對照；看不出來當四槽 */
function nasBays(model: string): number {
  const syno = /\bDS(\d+)/i.exec(model)?.[1], qnap = /\b(?:TS|TVS|TBS|HS|F)-?[a-z]*(\d+)/i.exec(model)?.[1];
  if (syno) return syno.length === 3 ? ({ 1: 1, 2: 2, 3: 4, 4: 4, 5: 5, 6: 6, 7: 2, 9: 4 } as Record<string, number>)[syno[0]] ?? 4 : ({ 10: 5, 15: 5, 16: 6, 18: 8, 24: 12, 36: 12 } as Record<string, number>)[syno.slice(0, 2)] ?? 5;
  const n = qnap ? Number(qnap.length > 3 ? qnap.slice(0, 2) : qnap[0]) : 4;
  return n > 0 && n <= 16 ? n : 4;
}

function outline(m: PlateModel, key: string, shape: NonNullable<ReturnType<typeof shapeOf>>, of: (t: string[]) => Port[], outlets: number): Drawn {
  const c = m.components, ports = of(["network", "console", "front", "rear"]), n = ports.filter((p) => portKind(p.type, (p.media ?? "").toLowerCase())).length;
  const bays = (c.bays ?? []).filter((b) => bayKind(b) === "drive").length || nasBays(m.model);
  let [w, h] = shape.size, rows = [] as string[];
  const cam = key.startsWith("cam") || key === "intercom" || key === "reader";
  if (key === "desk" || key === "mini") { const r = n > 10 ? 2 : 1; w = Math.max(w * 0.7, Math.min(360, Math.ceil(n / r) * 16 + 50)); h = r > 1 ? 62 : h; rows = portRows(ports, r, true, 1e4, 10); }
  else if (key === "din") { const r = Math.max(1, Math.ceil(n / 4)); h = Math.max(110, 60 + r * 17); rows = portRows(ports, r, false, 60, 4); }
  else if (key === "nas") { w = Math.max(105, 40 + (bays > 8 ? bays / 2 : bays) * 31); rows = portRows(ports, 2, true, w - 30); }
  else if (key === "module") { const r = n > 24 ? 2 : 1; h = r > 1 ? 56 : h; rows = portRows(ports, r, true, 340); }
  else rows = portRows(ports, cam ? 1 : 3, false, w - 30);
  const ac = (p: { media?: string | null }) => /c14|c20|c6|c8|nema|iec|as-?3112|cee|bs-/i.test(p.media ?? "");
  const dc = c.power.slice(0, 4).map((p) => (ac(p) ? "iec:in" : "dc")).join(" ") || "_";
  const strip = key === "strip", io = rows.length ? rows.join(" / ") : cam ? "rj1" : "_";
  const look = key === "nas" && /synology/i.test(m.manufacturer) ? "syno" : shape.look;
  const fill = (spec: string) => spec.split("|").map((col) => col.trim()).map((col) => col
    .replace("@ports", strip ? rows.join(" ").replace(/_/g, "") || "_" : io)
    .replace("@outlets", outlets ? outletRows(outlets, strip ? Math.max(1, Math.ceil(outlets / (outlets > 18 ? 2 : 1))) : 4).join(" / ") : "_")
    .replace("@bays", bays > 6 && bays % 2 === 0 && bays !== 8 ? `v${bays / 2}x2` : `v${bays}`).replace("@in", c.power.length ? "iec:in" : "_").replace("@psu", c.power.length ? `psu${Math.min(2, c.power.length)}` : "vent").replace(/@dc|\bdc\b(?!:)/, dc)).join(" | ");
  return { size: `${Math.round(w)}x${Math.round(h)}@${key}`, look, front: fill(shape.spec), rear: fill(key === "nas" && bays < 3 ? shape.rear.replace("fan2", "fan1") : shape.rear) };
}
