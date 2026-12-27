/**
 * models.txt 沒有寫的型號，依規格排一張圖：孔數、電源、插槽都照規格，配色照廠牌（brands.ts），非機架式的照外形（shapes.ts）。
 * 只排規格裡有的東西；磁碟槽之類規格沒寫的不亂猜，畫成散熱孔。
 */
import type { PlateModel } from "./index";
import type { Drawn } from "./catalog";
import { lookOf } from "./brands";
import { panelEars as ears } from "./draw";
import type { Stock } from "./series";
import { shapeOf } from "./shapes";

const PORT_W: Record<string, number> = { bnc: 14.2, idc: 14.2, rj: 14.2, sfp: 14.2, qsfp: 18.6, stack: 24, usb: 14, com: 26 };
/** 埠畫成哪一種孔；沒有孔的回 null */
export function portKind(type: string, media: string): string | null {
  if (/^(ieee802|lag|virtual|bridge|lte|.*-k[rx]\d?$|5g(?!base)|4g|gsm|cdma|cellular|other|sonet|satellite)/.test(media)) return null;     // 無線與邏輯介面沒有孔
  if (/^usb/.test(media)) return "usb";
  if (/^(de-9|db-|vga)/.test(media)) return "com";
  if (/^(bnc|docsis|moca|t3$|f-type)/.test(media)) return "bnc";
  if (/punch/.test(media)) return "idc";
  if (/stack|-vcp|-cx4/.test(media)) return "stack";
  if (/qsfp|osfp|cfp|infiniband|x-x2$|xenpak/.test(media)) return "qsfp";
  if (/sfp|xfp|gbic|pon$|base-(?:fx|sx|lx|bx|ex|zx)|^(lc|sc|st|fc|mpo|mtp|mu|lsh|lx5|cs|sn|urm|splice|sma)/.test(media)) return "sfp";
  return type === "power" ? null : "rj";
}
/** 管理埠的名稱 */
export const MGMT = /^(mgmt|management|mg\d|meth|me0|fxp\d|em\d$|out.?of.?band|oob|idrac|ilo|bmc|ipmi|xcc|imm|xclarity|cimc|irmc|ibmc|fastethernet0$|gigabitethernet0\/0$)/i;
type Port = { name?: string; type: string; media?: string | null };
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
/** 直流供電：機房設備是端子台（型號帶 DC），其他是變壓器的圓孔 */
const DC = /^dc-|molex/i;
export const DC_NAME = /[- ]DC\b|-48V/i;
const inlet = (media: string | null | undefined, name: string) => (/^usb/i.test(media ?? "") ? "usbc:in" : /c20$/i.test(media ?? "") ? "iecl:in" : !DC.test(media ?? "") ? "iec" : DC_NAME.test(name) || /rugged|sg1595r/i.test(name) ? "dct" : "dc");
/** 規格裡的名稱寫明在哪一面（Front USB、Rear Outlet 3） */
export const sideOf = (name: string): "front" | "rear" | null => /\bfront\b(?![- ]?end)/i.test(name) ? "front" : /\brear\b/i.test(name) ? "rear" : null;
/** 每個插座在哪一面；只有一部分寫明時，其餘的在另一面。都沒寫就是空的 */
export const outletSides = (outlets: { name: string }[]): ("front" | "rear")[] => {
  const named = outlets.map((o) => sideOf(o.name)), some = named.find(Boolean);
  return some ? named.map((x) => x ?? (some === "front" ? "rear" : "front")) : [];
};
const outletRows = (n: number, perRow: number) => Array.from({ length: Math.ceil(n / perRow) }, (_, i) => {
  const k = Math.min(perRow, n - i * perRow);
  return `iec${k}:${"out,".repeat(k).slice(0, -1)}`;
});

/** 上游把光纖孔寫成「收發器槽」的型號：槽的名稱就是埠名（1/25、Transceiver bay 49、Ethernet 1/1/1、c1） */
const CAGE = /^(?:(?:fabric )?transceiver(?: bay)? \w+|sfp ?\d+|ethernet \d+\/\d+\/\d+|c\d+|\d+\/\d+)$/i;
/** 哪幾個是 QSFP：型號裡的 32C、8DE 這類字；數量少於全部時是最後幾個 */
function qsfpFrom(name: string, n: number): number {
  if (/^ufispace/i.test(name)) return 0;
  if (/7250 ixr-xs/i.test(name)) return 48;
  if (!/fabricengine|switchengine|^extreme/i.test(name)) return n;
  if (/-?5[57]20-/.test(name)) return n - 2;                                    // 最後兩個是堆疊用的 QSFP28
  const q = [...name.matchAll(/(?:^|-)(\d+)(?:CE?|DE?|XQ|Q)(?![a-z0-9])/gi)].reduce((a, x) => a + Number(x[1]), 0);
  return q ? Math.max(0, n - q) : n;
}
export function withCages(m: PlateModel): PlateModel {
  const c = m.components, cages = (c.bays ?? []).filter((b) => CAGE.test(b));
  if (!cages.length) return m;
  const name = `${m.manufacturer} ${m.model}`, dell = /z9332f/i.test(name), from = qsfpFrom(name, cages.length);
  const ports = cages.map((b, i) => ({ name: b, type: "network" as const, media: (dell ? i < 32 : i >= from) ? "qsfp" : "sfp" }));
  return { ...m, components: { ...c, ports: [...c.ports, ...ports], bays: c.bays!.filter((b) => !CAGE.test(b)) } };
}

/** 機箱的電源多半在背面；這些系列依原廠文件是在正面。SPLIT：模組在正面，電源線插在背面 */
const FRONT_PSU = /^cisco (?:catalyst (?:c?45\d\d|c?65\d\d|6807|94\d\dr|96\d\dr)|76\d\d|nexus (?:95(?:0[48]|16)|n7k-c7004)|n77-|ncs-55(?:0[48]|16))|^juniper mx104\b|^arista dcs-730[48]|^fortinet fortigate 7121f/i;
const SPLIT_PSU = /^hpe aruba 64\d\d\b|^allied telesis switchblade x81|\bmlxe-/i;
/** 插槽名稱 → 種類；看不出來的回 null */
export function bayKind(name: string): "psu" | "fan" | "pcie" | "drive" | "od" | "fd" | "slim" | "card" | null {
  if (/5\.25/.test(name)) return "od";
  if (/external 3\.5/i.test(name)) return "fd";
  if (/^slim bay/i.test(name)) return "slim";
  if (/^(psu|psm|pem|ps[-# ]?[\dabc]|pwr|power(?! tray)|pm ?\d|ps\d|piu|pdm\d)|^\d+\/(?:pt\d-)?p[sm][-\d]/i.test(name)) return "psu";
  if (/fan|^(?:\d+\/)?ft\d|^f\d$|cooling|blower/i.test(name)) return "fan";
  if (/^m\.?2|nvme m\.|transceiver|sfp|^c\d+$|^ethernet|optic/i.test(name)) return null;
  if (/pci|riser|ocp|flexlom|lom|mezz|^aiom|^adapter \d/i.test(name)) return "pcie";
  if (/drive|hdd|ssd|disk|\bbay ?\d|^nvme ?\d|^sata\/sas/i.test(name)) return "drive";
  if (/slot|line ?-?card|fpc|lpu|mpu|sfu|supervisor|module|linecard|fabric|sic|mic\d|pic ?\d|^\d+(\/\d+)?$|^[a-l]$|^s\d+$|lc ?\d|expansion|extension|^vim|^(?:pim|nim|sm|v?wic|vic|vic-wic|nm|ehwic-?|spa|rs?p|s?re|cb|cb-re|sf|l?mic|mpm|cpm|cma|ctm|mm|sru|cmu|ipu|card) ?[\da-b]?\d*$|interface card/i.test(name)) return "card";
  return null;
}
const HOST = /idrac|\bilo\b|bmc|ipmi|xcc|imm\d?|cimc/i;
/** 名稱沒寫 UPS 的常見 UPS 系列 */
const UPS_NAME = /powercom |(?:^|[^a-z])ups(?![a-z])|\bsua\d|\bsurt\d|\bsrvpm|\b5sx\d|innova rt|xanto|powerman online|\bgxt\d|\bpr\d{4}ert|\bkr\d{4}-rm|riello s?d[hl]|riello dld|delta (?:rt-|sg-?1)|liteon pf-|forza fdc|smart-ups|\bsmt?x?\d{3}|\bsrt|\b(?:9px|9sx|5px|5p)\d|\bsdu \d|\bor\d{3,4}[a-z]|tripp lite su(?:int)?\d{3}|tripp lite smart\d{3}|\bbn450/i;
const HOST_NAME = /smart-ups|\bups\b|\bsm[tx]\d{3}|\bsrt\d|poweredge|proliant|thinksystem|system x|primergy|supermicro|ucs|server|storage|nvr|dvr|\bxvr|hikvision ds-[79]\d{3}|asus rs\d|cisco (?:esa c|sma m|wsa s|sns-|cti-\d)|synology|qnap|appliance|storeonce|powervault|powerprotect|nas\b|recorder|optiplex|precision|cohesity|rubrik|nutanix|truenas|netapp|xeon|epyc|barebone|workstation|asus esc\d|^apple macpro|^hp (?:z\d|prodesk|elitedesk)|^lts ltn|equallogic|^qsan/i;

/** 只賣機箱的廠牌：沒有外接槽的型號也照機箱畫 */
const CHASSIS = /^(?:rackchoice|aic rsc|sliger|inter-tech|rosewill|chenbro|silverstone|in win|antec|iei rack|advantech (?:ipc|acp|hpc)-|siemens simatic ipc)/i;
/** 名稱或管理埠像伺服器，其實網路孔在正面的 */
/** 主控台伺服器與 KVM：孔與電源都在背面（Opengear IM4200、CM8100、OM2200 例外，孔在正面） */
const REAR_PORTS = /^(?:avocent|vertiv) (?:acs|cyclades|dsr)|^raritan d[ks]x|^perle iolan sc[gr]|^lantronix slc|^opengear (?:im72|cm71)|^aten k[nh]\d/i;
const NETWORK = /^a10 |\bsnr s\d|supermicro sse-|supermicro .*\bsse-|asa ?5585|catalyst 9800|^ciena 81|^stormshield|^caswell|^infoblox te-8|^dell vep4600|supermicro .*(?:501[89]d|510d).*-fn\d/i;
/** 磁帶櫃：正面是左右兩個磁帶匣與螢幕，磁帶機在背面 */
const TAPE = /storeever (?:msl|1\/8)|neos (?:storageloader|t\d)|\bts(?:2900|3[12]00|4300)\b|tape library|autoloader|powervault (?:tl|ml|124t)|scalar i\d|superloader/i;
/** 工控設備裝在盤內的導軌上，沒有風扇，電源是直流端子 */
const INDUSTRIAL = /^(rockwell|allen[- ]bradley|siemens|moxa|phoenix contact|schweitzer|certa|wago|beckhoff|schneider electric modicon|hirschmann|westermo|advantech adam|cisco (?:catalyst )?ie-?\d{4}|etherwan|fs ies\d+|fortinet fortigate ?rugged)\b/i;
/** 桌上型大小、兩個直流插孔的小設備：不是抽換式電源，也沒有風扇 */
const NVR = /\bnvr|hikvision ds-[79]\d{3}|^lts ltn/i, SMALL = /^apple macpro/i, JACKS = /fortigate[- ](?:rugged )?\d{2}[a-z]?\b|^mikrotik|^opengear|check point sg[123]\d{3}|livebox|cisco (?:catalyst |c)?8\d\d(?!\d)|assurance sensor|commscope 360-imv/i;
/** 只知道是儲存設備、沒有零件資料的：正面畫散熱孔，不要畫成空白面板 */
const STORAGE = /flash(array|blade|system)|directflash|eternus|powerstore|powervault|powerscale|oceanstor|dorado|thinksystem d[gm]\d|hitachi.*\bvsp\b|\b(aff|asa|fas)[ -]?\w*\d|3par|primera|alletra|eonstor|storwize|san volume controller|storagegrid|\bscv?\d{4}\b|flashblade|^aic j\d|powerprotect dd|unity xt/i;
/** ASUS 機架式伺服器的磁碟槽數寫在型號最後（RS300-E11-RS4、RS720-E11-RS24U） */
function asusFace(name: string, u: number): string | undefined {
  const n = Number(/^asus (?:rs|esc)\d.*-rs(\d+)/i.exec(name)?.[1] ?? 0);
  if (!n || n > 48) return undefined;
  if (u === 1) return n <= 4 ? `b${n}x1` : `b${Math.ceil(n / 2)}x2`;
  return n <= u * 6 && n % 4 === 0 ? `b4x${n / 4}` : n > 26 ? `v${Math.ceil(n / 2)}x2` : `v${n}`;
}
/** 型號庫寫了 U 數、實際上是放在層板或導軌上的小機器：照實際外形畫，不要撐成 19 吋寬 */
const BOXES: [RegExp, string][] = [
  [/^rockwell automation (?:1783-|compact)|^cisco ie-?(?:[23]\d{3}|400\d)|^moxa eds|^eltex mes3510|fortigate rugged 70/i, "din"],
  [/^ugreen d(?:xp|h)\d{4}/i, "nas"], [/^ugreen dxp480t|^apple mac ?(?:mini|studio)|^hp elitedesk .*mini|^lenovo thinkcentre .*tiny|^minisforum|home assistant green/i, "mini"], [/^cisco 17\d\d\b|^mikrotik netpower|^tfortis/i, "desk"]];
/** 系列畫法（series.ts）要用的零件清單。`behind`：背面照規格排時，規格會放在背面的孔不算進來 */
export function stockOf(m: PlateModel, behind: boolean): Stock | null {
  const c = m.components, name = `${m.manufacturer} ${m.model}`, u = Math.max(1, Math.ceil(m.u_height)), seen = new Set<string>();
  if (c.ports.some((p) => p.type === "front" || p.type === "rear")) return null;
  const split = behind && u <= 2 ? BEHIND.find(([re]) => re.test(name))?.[1] : undefined, holes: Stock["holes"] = [];
  for (const p of c.ports) {
    const kind = portKind(p.type, (p.media ?? "").toLowerCase()), at = /^(?:ge|xe|et|mge)-(.+)$/.exec(p.name)?.[1];
    if (!kind || split?.test(p.name) || (behind && sideOf(p.name) === "rear") || (at && seen.has(`${at}:${kind}`))) continue;
    if (at) seen.add(`${at}:${kind}`);
    holes.push({ kind, name: p.name, role: p.type === "console" ? "con" : MGMT.test(p.name) ? "mgmt" : null });
  }
  const feeds = c.power.filter((p) => !RPS.test(`${p.name} ${p.media ?? ""}`)), count = (k: string) => (c.bays ?? []).filter((b) => bayKind(b) === k).length, mods = count("psu");
  const n = Math.min(u > 3 ? 6 : 4, Math.max(mods, feeds.length)), dc = feeds.length ? feeds.every((p) => DC.test(p.media ?? "")) : DC_NAME.test(name);
  return { holes, fans: Math.min(7, count("fan") || (FANS.find(([re]) => re.test(name))?.[1] ?? 0)), cards: count("card"),
    psu: !n ? "" : mods || (n > 1 && !dc) ? `${dc ? "psud" : "psu"}${n}` : feeds.map((f) => inlet(f.media, name)).join(" ") };
}
/** `given`：models.txt 只寫了正面磁碟槽的型號，照那一塊畫 */
export function autoSpec(m: PlateModel, given?: string): Drawn {
  const c = m.components, name = `${m.manufacturer} ${m.model}`, bays: Record<string, number> = {};
  const face = given ?? asusFace(name, m.u_height);
  for (const b of c.bays ?? []) { const k = bayKind(b); if (k) bays[k] = (bays[k] ?? 0) + 1; }
  if (!bays.fan) { const n = FANS.find(([re]) => re.test(name))?.[1]; if (n) bays.fan = n; }
  // 同一個孔登記成兩種速率（ge-0/1/0 與 xe-0/1/0）只畫一個
  const holes = new Set<string>(), real = c.ports.filter((p) => {
    const at = /^(?:ge|xe|et|mge)-(.+)$/.exec(p.name)?.[1], key = `${at}:${portKind(p.type, (p.media ?? "").toLowerCase())}`;
    return !at || (!holes.has(key) && !!holes.add(key));
  });
  const of = (t: string[]) => real.filter((p) => t.includes(p.type)), outlets = Math.min(60, c.outlets.length);
  const shape = m.u_height > 0 ? undefined : shapeOf(c.shape ?? "desk") ?? shapeOf("desk");
  if (shape) return outline(m, c.shape && shapeOf(c.shape) ? c.shape : "desk", shape, of, outlets);
  const box = given ? undefined : BOXES.find(([re, k]) => re.test(name) && (k !== "din" || m.u_height >= 2))?.[1];
  if (box) return outline(m, box, shapeOf(box)!, of, outlets, Math.floor(m.u_height * 44));

  if (!given && c.shape === "box" && m.u_height <= 1) return desktop(name, c, of(["network", "console"]), lookOf(name));

  const u = Math.max(1, Math.min(50, Math.ceil(m.u_height))), rowsMax = Math.max(1, Math.floor(u * 2.6)), brand = lookOf(name);
  const host = !NETWORK.test(name) && (!!face || REAR_PORTS.test(name) || STORAGE.test(name) || ((bays.drive ?? 0) > 0 && !(bays.card ?? 0)) || ["server", "storage", "workstation", "ups"].includes(m.device_type ?? "") || c.ports.some((p) => HOST.test(p.name)) || UPS_NAME.test(name) || (HOST_NAME.test(name) && !/ucs[ -]fi|\bucs 6\d{3}|fabric interconnect/i.test(name)));        // 主機類的孔在背面，網路設備在正面
  const look = !host && ears(brand) ? "black" : brand;
  const split = !host && u <= 2 ? BEHIND.find(([re]) => re.test(name)) : undefined, tail = of(["network", "console"]).filter((p) => split?.[1].test(p.name) || (!host && sideOf(p.name) === "rear")),
    fore = host || (c.blades ?? 0) > 1 ? of(["network", "console"]).filter((p) => sideOf(p.name) === "front") : [];
  const io = portRows(of(["network", "console"]).filter((p) => !tail.includes(p) && !fore.includes(p)), rowsMax), panel = portRows(of(["front"]), rowsMax, false), back = portRows(of(["rear"]), rowsMax, false);
  const sides = host ? [] : outletSides(c.outlets), rearOut = sides.filter((x) => x === "rear").length, foreOut = sides.filter((x) => x === "front").length;
  const sockets = foreOut ? outletRows(outlets - foreOut, 12) : outlets ? outletRows(outlets, Math.max(1, Math.ceil(outlets / Math.min(u * 2 - 1, Math.ceil(outlets / 12) || 1)))) : [];
  const feeds = c.power.filter((p) => !RPS.test(`${p.name} ${p.media ?? ""}`)), rps = c.power.length - feeds.length,
    psus = Math.min(u > 3 ? 12 : u > 2 ? 6 : 4, Math.max(feeds.length, bays.psu ?? 0)), size = `${u}U`;
  // 只有插槽的機框（光纖匣、keystone 空板、轉換器機框）：把槽畫出來，不要是一片空白
  if (!host && !c.blades && u <= 4 && !io.length && !panel.length && !back.length && !psus && !outlets && !bays.drive && !bays.fan && (c.bays?.length ?? 0) > 0) {
    const n = Math.min(u * 24, c.bays!.length), rows = Math.min(u * 2, Math.max(n > 1 && n <= u * 12 && n % u === 0 && n > 4 ? u : 1, Math.ceil(n / 12))), per = Math.ceil(n / rows);
    return { size, look, front: ["name", ...Array.from({ length: rows }, (_, r) => "grip ".repeat(Math.min(per, n - r * per)).trim())].join(" / "), rear: "_" };
  }
  if (!face && !c.ports.length && !psus && !outlets && !bays.card && !bays.pcie && (!c.blades || /shelf|tray|rack.?mount|rack-mnt|rack mnt/i.test(name)) && !bays.drive && !STORAGE.test(name) && !UPS_NAME.test(name)) {                          // 空白面板、理線架、托盤
    const cable = /cable|manage|理線|wire(?!less)|organi|brush|lacing/i.test(name), open = /shelf|tray|vent|fan/i.test(name);
    return { size, look: ears(look) ? "black" : look, front: cable ? `name / ${"grip ".repeat(8)}` : open ? "name / vent" : "_ / name / _", rear: "_" };
  }
  if (/battery|\bebm|ebm\d|(xl|rm|rl)bp|\bbp\d|external bat/i.test(name) && !io.length) return { size, look: ears(look) ? "black" : look, front: "name / vent", rear: `${["vent", ...sockets].join(" / ")}${psus ? (DC.test(feeds[0]?.media ?? "") ? " | dct:in" : " | iec:in") : ""}` };   // UPS 的電池箱
  if (/enclosure|cassette|fap|fiber|fibre|patch|panel/i.test(name) && (bays.card ?? 0) + (c.bays?.length ?? 0) > 1 && !io.length && !panel.length && !psus && !bays.drive) {      // 光纖箱：一格一格的面板座
    const n = Math.min(24, c.bays!.length), rows = Math.min(u * 2, Math.ceil(n / 12)), per = Math.ceil(n / rows);
    return { size, look, front: ["name", ...Array.from({ length: rows }, () => Array.from({ length: per }, () => "grip").join(" "))].join(" / "), rear: "_" };
  }
  const cards = bays.card ?? 0, blades = c.blades ?? 0;
  // 工業電腦與組裝機箱：左邊散熱與按鍵，右邊外接槽；背面是擴充槽與電源
  if (!face && blades < 2 && (bays.od || bays.fd || bays.slim || CHASSIS.test(name))) {
    const sff = (c.bays ?? []).filter((b) => /^2\.5/.test(b)).length, big = (bays.drive ?? 0) - sff, wide = big > 6 || sff > 6;
    const outer = [bays.slim ? `slim${bays.slim}` : "", bays.od ? (bays.od <= Math.min(4, u) ? `od${bays.od}` : `od${Math.ceil(bays.od / 2)} od${Math.floor(bays.od / 2)}`) : "", bays.fd ? `fd${bays.fd}` : ""], trays = [big ? grid(big, wide ? (u === 1 ? Math.ceil(big / 2) : 4) : [1, 2, 3, 4, 5, 6].find((n) => big % n === 0 && big / n <= Math.floor(u * 1.4)) ?? big) : "", sff > 6 ? (u === 1 ? grid(sff, Math.ceil(sff / 2)) : `v${sff}`) : sff ? `b${sff}x1` : ""].filter(Boolean);
    const right = [...outer.filter(Boolean), ...(wide ? [] : trays)].join(" / ");
    const slots = bays.pcie ?? 0, flat = u === 1 || (u === 2 && slots < 5), side = slots < 9 || io.length ? ["vent", ...io, ...(io.length ? [] : ["_"])] : [];
    const cage = !slots ? "" : flat ? (u === 1 ? "slot1" : `slot${slots}`) : `slotv${slots}`;
    return { size, look, front: `name / ${wide ? `${u * 44 > Math.ceil(big / 4) * 55 && big ? "vent / " : ""}${trays.join(" / ")}` : "vent"} / pwr led3 usb usb _${right ? ` | ${right}` : ""}`,
      rear: [side.join(" / ") || (cage ? "" : "vent"), cage, psus ? `psu${psus > 1 && u > 1 ? " / psu" : psus}` : ""].filter(Boolean).join(" | ") };
  }
  // 大機箱：橫插卡一片一片，每片都有兩側的把手
  const wrap = (f: string) => (ears(look) ? `led3 | ${f} | pwr` : f);
  const unit = (feeds.length ? feeds.every((p) => DC.test(p.media ?? "")) : DC_NAME.test(name)) ? "psud" : "psu";
  const right = (n: number, room: number) => {
    if (!n) return "";
    const per = Math.min(room, n), stack = u > 1 && n > 1 ? Math.max(2, Math.ceil(n / per)) : 1, rows = Math.min(stack, u);
    return Array.from({ length: rows }, (_, i) => `${unit}${Math.ceil((n - i) / rows)}`).join(" / ");
  };
  if (!face && TAPE.test(name)) {
    const drv = Math.min(u, bays.drive ?? 1);
    return { size, look, front: wrap("name / vent lcd vent"), rear: [...Array.from({ length: Math.max(1, drv) }, () => "slot1 vent"), io.length ? io.join(" ") : ""].filter(Boolean).join(" / ") + ` | ${right(Math.max(1, psus), 1)}` };
  }
  // 四節點的 2U 與雙控制器的儲存設備：節點或控制器從背面插，正面是硬碟
  const behind = !host && u > 1 && blades > 1 && blades <= 4 && !/\bfx2\b/i.test(name) && ((u === 2 && blades === 4) || (blades === 2 && psus > 0)) || (STORAGE.test(name) && blades > 1 && blades <= 4) || (!!face && blades > 1);
  if (behind) {
    const per = blades > 2 ? 2 : 1, node = Array.from({ length: Math.ceil(blades / per) }, () => Array.from({ length: per }, () => "slot1").join(" "));
    return { size, look, front: wrap(`name / ${face ?? (!bays.drive || bays.drive > 48 ? "vent" : bays.drive > 30 ? `v${Math.ceil(bays.drive / 2)}x2` : `v${bays.drive}`)}`), rear: [...node, ...io].join(" / ") + (psus ? ` | ${right(psus, 2)}` : "") };
  }
  if (u > 1 && blades > 1 && !bays.drive) {
    const per = blades > 8 ? Math.ceil(blades / 2) : blades, rows = Math.ceil(blades / per);
    return { size, look, front: wrap(`name led3${fore.length ? ` ${behindRow(fore)}` : ""} / v${per}x${rows}`), rear: INDUSTRIAL.test(name) ? "_" : [...io, `fan${Math.min(5, Math.max(3, bays.fan ?? 4))}`, bays.card ? `slot${Math.min(8, bays.card)}` : "vent", psus ? `${unit}${Math.min(6, psus)}` : ""].filter(Boolean).join(" / ") };
  }
  if (u > 2 && cards > 1 && !host) {
    const cols = Math.ceil(cards / (u * 1.6)), per = Math.ceil(cards / cols);
    const where = SPLIT_PSU.test(name) ? "split" : FRONT_PSU.test(name) ? "front" : "rear", rows = psus <= 4 && u > 5 ? `${unit}${psus}` : right(psus, 4);
    return { size, look, front: ["name led3", Array.from({ length: cols }, () => `card${per}`).join(" "), ...io, psus ? { front: rows, split: "vent", rear: "" }[where] : ""].filter(Boolean).join(" / "),
      rear: /\bmx104\b/i.test(name) ? "_" : [`fan${Math.max(2, Math.min(4, bays.fan ?? 3))}`, u > 8 ? "fan3" : "vent", psus ? { front: "", split: `_ iecl${Math.min(4, psus)}`, rear: rows }[where] : ""].filter(Boolean).join(" / ") };
  }
  const drives = bays.drive ?? 0, driveRows = u === 1 ? (drives > 4 ? 2 : 1) : Math.min(u * 2, Math.ceil(drives / 4));
  const upright = drives > 24 || (u === 1 ? drives > 12 : drives > u * 6 && drives !== u * 8);     // 2.5 吋直插
  // 超過 48 槽的是上開式抽屜，正面看不到硬碟
  const bayRow = !drives ? "" : drives > 48 && u > 2 ? "vent" : !upright ? `b${Math.ceil(drives / driveRows)}x${driveRows}` : drives > 30 ? `v${Math.ceil(drives / 2)}x2` : `v${drives}`;
  const slots = Math.min(u * 4, bays.pcie ?? 0);
  const ups = host && UPS_NAME.test(name) && (outlets > 0 || !c.ports.length);
  const inFront = ups ? ["vent lcd vent"] : host ? [face ?? (bayRow || "vent")] : [...(cards && u > 1 ? [`${"slot1 ".repeat(Math.min(2, cards))}`] : []), ...io, ...panel];
  // 1U 網路設備的擴充模組槽在連接埠右邊；埠太多就放不下
  const modules = (c.bays ?? []).filter((b) => bayKind(b) === "card" && !/^\d+\/\d+$|\baim\b/i.test(b) && (REAR_SLOT.test(name) || !/stack/i.test(b))).length, modsBehind = !host && u === 1 && modules > 0 && modules < 5 && REAR_SLOT.test(name);
  const many = of(["network", "console"]).length - tail.length;
  const mods = !host && u === 1 && !modsBehind && modules && modules <= (many < 29 ? 8 : 1) && (c.ports.length || psus) && many < (modules === 1 ? 58 : 29) && !panel.length ? Array.from({ length: modules > 4 ? 2 : 1 }, (_, i) => "slot1 ".repeat(modules > 4 ? Math.ceil((modules - i) / 2) : modules).trim()).join(" / ").replace(/^slot1$/, "_ slot1") : "";
  const pdu = !host && outlets && !io.length;
  const front = [["name", behindRow(fore)].filter(Boolean).join(" "), ...(foreOut && !pdu && inFront.length ? [`${inFront.join(" ")} ${outletRows(foreOut, 12)[0]}`] : inFront)];
  const cols = psus > u ? 2 : 1, stand = host && u > 2 && slots > 3 && slots * 21 + cols * 90 + 90 < 440;                    // 3U 以上的伺服器與橫放的塔式機種：擴充槽是直的
  const left = [...(slots && !stand ? (u > 1 ? [`slot${slots > u * 2 ? Math.ceil(slots / 2) : slots}${slots > u * 2 ? ` slot${Math.floor(slots / 2)}` : ""}`] : [Array.from({ length: Math.min(4, slots) }, () => "slot1").join(" ")]) : []), ...(host ? io : []), ...back, ...(host ? [] : sockets)];
  if (pdu && rearOut) return { size, look, front: ["name", ...outletRows(outlets - rearOut, 12)].join(" / "), rear: [...outletRows(rearOut, 12), psus ? `_ ${"iec:in ".repeat(Math.min(4, psus)).trim()}` : ""].filter(Boolean).join(u > 1 ? " / " : " _ ") };
  if (pdu) return { size, look, front: ["name", ...sockets].join(" / "), rear: psus ? `_ ${"iec:in ".repeat(Math.min(4, psus))}_` : "_" };
  const fixed = (u === 1 || NVR.test(name) || SMALL.test(name)) && psus === 1 && !bays.psu && (!host || NVR.test(name) || SMALL.test(name) || /external|adapter/i.test(feeds[0]?.name ?? ""));                                      // 小型交換器：電源做在機身裡，只有一個插座，沒有風扇
  // 電源模組槽只有第 2 個：第 1 個電源做在機身裡
  const half = u === 1 && !host && feeds.length === 1 && bays.psu === 1 && (c.bays ?? []).some((b) => bayKind(b) === "psu" && /2$/.test(b));
  const jacks = u === 1 && !host && !bays.fan && !bays.psu && ((feeds.length > 1 && feeds.every((p) => DC.test(p.media ?? "")) && JACKS.test(name)) || m.u_height < 1);
  const ats = !host && !bays.psu && c.outlets.some((o) => /60320|60309|nema|ita-/i.test(o.media ?? ""));          // 插座類設備沒有電源模組，直接是輸入插座
  const rugged = INDUSTRIAL.test(name) && !bays.fan && !host, plain = !bays.fan && !host && (ats || jacks || (rugged && !bays.psu));
  const fans = plain || rugged || (panel.length && !psus && !io.length) ? "_" : host || back.length || u > 3 ? "vent" : (fixed || half || !psus) && !bays.fan ? "_" : `fan${u > 1 ? Math.max(2, Math.min(4, bays.fan ?? 3)) : Math.min(7, bays.fan ?? 3)}`;       // 大機框的一個「風扇匣」裡有好幾顆
  if (host) left.push(...(panel.length ? panel : []), ...sockets);
  const head = (left.length > 1 && u === 1) || (fans === "_" && left.length) ? [] : [fans], p = ats || jacks || (REAR_PORTS.test(name) && feeds.length) ? feeds.slice(0, 4).map((f) => inlet(f.media, name)).map((k) => (k === "iec" ? "iec:in" : k)).join(u > 1 ? " / " : " ") : half ? `${inlet(feeds[0]?.media, name)} ${unit}` : fixed ? `${rps ? "rps " : ""}${inlet(feeds[0]?.media, name)}` : [rps ? "rps" : "", right(psus, stand ? cols : u > 1 ? 2 : 4)].filter(Boolean).join(u > 1 ? " / " : " ");
  if (plain && INDUSTRIAL.test(name)) return { size, look, front: [...front, ...sockets, psus ? feeds.map((f) => `${inlet(f.media, name).split(":")[0].replace(/^dc$/, "dct")}:in`).slice(0, 4).join(" ") : "_"].join(" / "), rear: "_" };
  if (feeds.length && !host && u === 1 && feeds.every((p) => sideOf(p.name) === "front")) return { size, look, front: `${front.join(" / ")} | ${feeds.map((f) => inlet(f.media, name)).join(" ")}`, rear: "_" };
  const aft = [behindRow(tail), modsBehind ? "slot1 ".repeat(modules).trim() : ""].filter(Boolean).join(" ");
  if (aft && head[0] && !left.length) head[0] = `${aft} ${head[0] === "_" ? "_" : /^fan/.test(head[0]) ? `fan${Math.min(modsBehind ? 2 : 5, Number(head[0].slice(3)))}` : head[0]}`;
  const plate = mods && many > 28 && io.length === 1 ? `name / ${io[0].replace(/ _$/, "")} slot1` : mods ? `${front.length > 1 ? front.join(" / ") : "name / _"} | ${mods}` : front.length > 1 ? front.join(" / ") : host ? "name / vent" : "name / _";
  if (GRILLE.test(name) && u > 1 && front.length > 1 && !mods) return { size, look, front: wrap([front[0], "vent", ...front.slice(1)].join(" / ")), rear: `${[...head, ...left].join(" / ")}${p ? ` | ${p}` : ""}` };
  const ends = u === 1 && !host && psus === 2 && !left.length && !sockets.length ? ENDS.find(([rx]) => rx.test(name))?.[1] : 0;
  if (u === 2 && /^palo alto networks pa-54[1-4]0/i.test(name)) return { size, look, front: wrap(plate), rear: `${unit} | fan3 | ${unit}` };
  if (ends) return { size, look, front: wrap(plate), rear: `${unit} ${aft ? `${aft} ` : ""}fan${ends} ${unit}` };
  return { size, look, front: wrap(plate), rear: `${[...head, ...left].join(" / ")}${stand ? ` | slotv${slots}` : ""}${p ? ` | ${p}` : ""}` };
}

/** 正面只有燈號、連接埠都在背面的桌上型設備（查過各家的安裝手冊與資料表；FortiGate 30G、90G 與 Zyxel 200H 以上在正面） */
const REAR = new RegExp([
  "^fortinet forti(?:gate|wifi) (?:30e|[45]0[cdefg]|[45]1[efg]|6[01][cdef]|7[01][fg]|8[01][ef]|9[01]e)", "^check point sg(?:1[1-5]|25[3-7]|3600|3920)",
  "^sophos (?:xgs? ?(?:8|1[0-3])\\d|sd-red)", "^sonicwall (?:tz|soho)", "^watchguard firebox t\\d", "^zyxel (?:usg flex (?:50|100)(?!\\d)|atp100)",
  "^supermicro .*-e300-", "^cisco (?:c88\\d|asa550[56]|(?:catalyst |isr)8[89]\\d|891fw|isr c?11[1-6]\\d|c11[1-3]\\d|meraki (?:mx[67]|z\\d))", "^netgate (?:2100|3100|4[12]00|6100)", "^lancom (?:1[678]\\d\\d|88\\d)", "^opengear acm70", "^lantronix emg", "^securepoint rc100", "^hpe aruba ec-(?:xs|us)", "^orange livebox", "^avm fritz"].join("|"), "i");
/** 1U 交換器放在背面的埠（查過各家的安裝手冊）：管理、主控台與堆疊埠常在背面，QSFP 上行埠有的也在背面 */
const BEHIND: [RegExp, RegExp][] = [
  [/^juniper ex4400-(?!24x)/i, /^(?:console|mgmt|me0|et-0\/1\/\d)$/i], [/^juniper ex4300/i, /^(?:console|me0|et-0\/1\/\d)$/i],
  [/^juniper (?:ex4100|ex4000-(?:24|48)|ex2200|ex4650|qfx5110|qfx5120-48|qfx5130-48)/i, /^(?:console|me0|em\d|fxp0|c[01]|re0:mgmt-0)$/i],
  [/^juniper ex4200/i, /^(?:console|me0|vcp-\d)$/i], [/^juniper ex5200/i, /^me0$/i],
  [/^extreme networks (?:fabricengine-)?(?:5[57]20|4120)/i, /^(?:mgmt(?:-oob)?|console|rj45)$/i], [/^extreme networks x(?:150|250e|350|450[ae]?-(?!g2))/i, /^mgmt$|stack/i], [/^extreme networks x440-(?:24|48)\w+$/i, /stack/i],
  [/^arista dcs-(?:7050\w+-72q|7050(?:sx|tx)3|7060(?:sx2|[pd]x4)|7020tr|7160-48|7280(?:[st]ra?m?|sr2\w?)-48|7280qra|7280[cdps]r3k?-(?:32|24|48))/i, /^(?:management\d|console|usb)/i],
  [/^cisco nexus (?:c?3(?:016|048|064|132|172|1108|232)|9332pq|9372|92160|9316|93600|9332d)/i, /^(?:mgmt\d|console|usb\d)$/i],
  [/^cisco (?:catalyst |ws-)?c?(?:9200l|9300|9350|3[57][56]0x|3650|3850)/i, /^(?:stack\w*[ /\d]*|gigabitethernet0\/0|fastethernet0|con ?0|console)$/i],
  [/^cisco (?:catalyst |ws-)?c?(?:2960\+(?!8)|(?:2960g?|3560[eg]?|3750[eg]?|3560v2|3750v2)-(?!8|12pc))\d\d/i, /^(?:stack\w*[ /\d]*|fastethernet0|con ?0|console)$/i],
  [/^cisco meraki ms(?:150|2[125]\d|3\d\d|4\d\d)/i, /stack|^management/i], [/^dell powerconnect 55/i, /^stack/i],
  [/^hpe procurve 26(?:26|50)/i, /^console$/i], [/^fortinet fortiswitch (?:2(?:24|48)[de]|4(?:24|48)[de]|m426|108f$)/i, /^console$/i], [/^sophos xg 210/i, /^usb4$/i], [/^extreme networks vsp-72/i, /^(?:mgmt|console)$/i],
];
/** 備援電源的專用插座：不是電源模組 */
export const RPS = /smartpower|\bf?rps(?:con|\d*)\b|cisco-rps/i;
/** 正面上半是散熱孔、連接埠排在下緣的 2U、3U 機種 */
const GRILLE = /^fortinet fortigate \d/i;
/** 規格沒列風扇模組、但原廠文件寫明數量的 1U、2U 交換器與路由器 */
const FANS: [RegExp, number][] = [[/^nvidia qm97/i, 7], [/^palo alto networks pa-14[12]0/i, 5], [/^mellanox sn3700(?!c)/i, 6], [/^nvidia sn3420/i, 5], [/^(?:mellanox sn3700c|nvidia sn(?:2201|5[46]00))/i, 4],
  [/^extreme networks (?:fabricengine-)?(?:5120-44|7520|7720)/i, 6], [/^extreme networks (?:fabricengine-)?(?:5120-24|5720|7830)/i, 4], [/^extreme networks (?:fabricengine-)?(?:4120|5420f-(?:16|48p)|5520-(?:12|48|24w))/i, 3], [/^extreme networks (?:fabricengine-)?(?:5420f|5520-24[tx]$)/i, 2], [/^extreme networks (?:fabricengine-)?5420m/i, 1],
  [/^juniper (?:acx5448|qfx5120-32c|qfx5130|qfx5200-48y|qfx5220|srx4300)/i, 6], [/^juniper (?:ex4600|ex4650|qfx5100|qfx5110|qfx5120|srx4600)/i, 5], [/^juniper (?:mx10003|qfx524\d-64|srx2300|srx4[12]00)/i, 4], [/^juniper (?:mx204|mx304|ptx10003|ex9251)/i, 3], [/^juniper (?:ex4100|ex4300|ex4400)/i, 2]];
/** 兩個電源在背面左右兩端、風扇在中間的 1U 交換器 → 風扇數 */
const ENDS: [RegExp, number][] = [[/^arista dcs-7020sr/i, 3], [/^arista dcs-7060[pd]x4/i, 5], [/^arista dcs-7(?:020|050(?![stq]-)|060|160|170|280)/i, 4], [/^nokia 7220 ixr-d[2-5]/i, 6], [/^extreme networks br-slx-9240/i, 6], [/^extreme networks vsp-72/i, 3]];
/** 擴充模組槽在背面的 1U 交換器；其餘的在正面連接埠的右邊 */
const REAR_SLOT = /^(?:h3c s\w+-\d+[qh]?[cf]\b|hpe (?:hpe 5500|a5[15][02]0|aruba (?:2920|2930m|3810m)|procurve 2910al|flexnetwork 51\d0)|allied telesis x930|extreme networks x(?:350|450[ae]?-(?!g2)|4[68]0-(?!g2)|650|670v-48t))/i;
/** 背面的埠排成一列，管理與主控台埠標出來，連線圖才接得對 */
function behindRow(ports: (Port & { name: string })[]): string {
  const kinds = ports.map((p) => [portKind(p.type, (p.media ?? "").toLowerCase()), p.type === "console" && !(/usb/i.test(p.name) && !/con/i.test(p.name)) ? "con" : MGMT.test(p.name) ? "mgmt" : ""] as const).filter(([k]) => k);
  const tagged = kinds.filter(([, t]) => t).map(([k, t]) => `${k}:${t}`), plain: Record<string, number> = {};
  for (const [k, t] of kinds) if (!t) plain[k!] = (plain[k!] ?? 0) + 1;
  return [...tagged, ...Object.entries(plain).map(([k, n]) => `${k}${n}`)].join(" ");
}
/** 桌上型 NAS 正面的 USB 孔（規格裡註明的） */
const FRONT_USB: [RegExp, string][] = [[/^synology ds(?:214play|71[36]plus)/i, "usb3"], [/^synology ds723plus/i, "usb1"]];
/** 電源插座在正面、背面什麼都沒有的桌上型設備 */
const FRONT_POWER = /^palo alto networks pa-4(?:[14]5|55)(?!r)/i;
/** 其中留在正面的孔 */
const FORE: [RegExp, RegExp][] = [[/forti\w+ (?:30|5[01])e/i, /usb/], [/forti\w+ 9[01]e/i, /usb|console/], [/lantronix emg75/i, /./], [/lantronix emg85/i, /console|port-/i]];
/** 寫成 1U、實際上放在層板上的小機器：機身只有放得下連接埠的寬度，沒有機櫃耳 */
function desktop(name: string, c: PlateModel["components"], ports: Port[], brand: string): Drawn {
  const kinds: Record<string, number> = {};
  for (const p of ports) { const k = portKind(p.type, (p.media ?? "").toLowerCase()); if (k) kinds[k] = (kinds[k] ?? 0) + 1; }
  const n = Object.values(kinds), rows = n.some((x) => x > 10) ? 2 : 1;                    // 同一種孔超過 10 個就排兩列
  const w = Math.max(160, Math.min(400, Math.ceil(Object.entries(kinds).reduce((a, [k, x]) => a + (x > 10 ? Math.ceil(x / 2) + (x % 2) : x) * (PORT_W[k] ?? 15) * 1.05 + 5, 26))));
  const feed = (media?: string | null) => (/^usb/i.test(media ?? "") ? "usbc:in" : /^(dc|molex|other)/i.test(media ?? "") ? "dc" : "iec:in");
  const look = ears(brand) ? "black" : brand;
  if (REAR.test(name)) {
    const ahead = ports.filter((p) => FORE.some(([re, k]) => re.test(name) && k.test(`${p.type} ${p.media ?? ""}`))), behind = ports.filter((p) => !ahead.includes(p));
    const row = (list: Port[]) => portRows(list, rows, true, 1e4, 10)[0]?.replace(/ _$/, "") ?? "";
    return { size: `${Math.min(400, w + 24)}x43`, look, front: `name / led1 led1 led1 _ ${row(ahead)}`.trim(),
      rear: `vent / ${c.power.slice(0, 2).map((p) => feed(p.media)).join(" ")} _ ${row(behind)}` };
  }
  return { size: `${w}x${rows > 1 ? 43 : 38}`, look, front: ["name", ...portRows(ports, rows, true, 1e4, 10)].join(" / "),
    rear: `_ ${c.power.slice(0, 2).map((p) => feed(p.media)).join(" ")}` };
}

/** n 個抽取槽排成每列 per 個，最後一列放剩下的 */
const grid = (n: number, per: number) => [n >= per ? `b${per}x${Math.floor(n / per)}` : "", n % per ? `b${n % per}x1` : ""].filter(Boolean).join(" / ");

/** NAS 的磁碟槽數寫在型號裡：QNAP 的開頭一位（四位數時兩位），Synology 有自己的對照；看不出來當四槽 */
function nasBays(model: string): number {
  const ugreen = /^(?:DXP|DH)(\d)\d{3}/i.exec(model)?.[1];
  if (ugreen) return Number(ugreen);
  const syno = /\bDS(\d+)/i.exec(model)?.[1], qnap = /\b(?:TS|TVS|TBS|HS|F)-?[a-z]*(\d+)/i.exec(model)?.[1];
  if (syno) return syno.length === 3 ? ({ 1: 1, 2: 2, 3: 4, 4: 4, 5: 5, 6: 6, 7: 2, 9: 4 } as Record<string, number>)[syno[0]] ?? 4 : ({ 10: 5, 15: 5, 16: 6, 18: 8, 20: 8, 24: 12, 36: 12 } as Record<string, number>)[syno.slice(0, 2)] ?? 5;
  const n = qnap ? Number(qnap.length > 3 ? qnap.slice(0, 2) : qnap[0]) : 4;
  return n > 0 && n <= 16 ? n : 4;
}

function outline(m: PlateModel, key: string, shape: NonNullable<ReturnType<typeof shapeOf>>, of: (t: string[]) => Port[], outlets: number, room = Infinity): Drawn {
  const c = m.components, both = of(["front"]).length > 0, back = both ? portRows(of(["rear"]), 2, false, shape.size[0] - 30) : [], ports = of(both ? ["network", "console", "front"] : ["network", "console", "rear"]).filter((p) => (p.name ?? "").toLowerCase() !== FRONT_USB.find(([re]) => key === "nas" && re.test(`${m.manufacturer} ${m.model}`))?.[1]), n = ports.filter((p) => portKind(p.type, (p.media ?? "").toLowerCase())).length;
  const usb = key === "nas" ? FRONT_USB.find(([re]) => re.test(`${m.manufacturer} ${m.model}`))?.[1] : undefined;      // 正面那一個 USB 孔
  const bays = (c.bays ?? []).filter((b) => bayKind(b) === "drive").length || nasBays(m.model);
  let [w, h] = shape.size, rows = [] as string[];
  const cam = key.startsWith("cam") || key === "intercom" || key === "reader";
  if (key === "desk" || key === "mini") { const r = n > 10 ? 2 : 1; w = Math.max(w * 0.7, Math.min(360, Math.ceil(n / r) * 16 + 50)); h = r > 1 ? 62 : h; rows = portRows(ports, r, true, 1e4, 10); }
  else if (key === "din") {
    const r = Math.max(1, Math.min(Math.ceil(n / 4), Math.floor((room - 60) / 17))), per = Math.max(4, Math.ceil(n / r));       // 高度有限時加寬
    w = (w * per) / 4; h = Math.max(110, 60 + r * 17); rows = portRows(ports, r, false, 15 * per, 4);
  }
  else if (key === "nas") { w = Math.max(105, 40 + (bays > 8 ? bays / 2 : bays) * 31); rows = portRows(ports, 2, true, w - 30); }
  else if (key === "module") { const r = n > 24 ? 2 : 1; h = r > 1 ? 56 : h; rows = portRows(ports, r, true, 340); }
  else rows = portRows(ports, cam ? 1 : 3, false, w - 30);
  const ac = (p: { media?: string | null }) => /c14|c20|c6|c8|nema|iec|as-?3112|cee|bs-/i.test(p.media ?? "");
  const dc = c.power.slice(0, 4).map((p) => (ac(p) ? "iec:in" : /^usb/i.test(p.media ?? "") ? "usbc:in" : key === "din" ? "dct:in" : "dc")).join(" ") || "_";      // 導軌設備接端子台
  const strip = key === "strip", io = rows.length ? rows.join(" / ") : cam ? "rj1" : "_";
  const look = key === "nas" && /synology/i.test(m.manufacturer) ? "syno" : shape.look;
  const fill = (spec: string) => spec.split("|").map((col) => col.trim()).map((col) => col
    .replace("@ports", strip ? rows.join(" ").replace(/_/g, "") || "_" : io)
    .replace("@outlets", outlets ? outletRows(outlets, strip ? Math.max(1, Math.ceil(outlets / (outlets > 18 ? 2 : 1))) : 4).join(" / ") : "_")
    .replace("@bays", bays > 6 && bays % 2 === 0 && bays !== 8 ? `v${bays / 2}x2` : `v${bays}`).replace("@in", c.power.length ? "iec:in ".repeat(Math.min(4, c.power.length)).trim() : "_").replace("@psu", c.power.length ? `psu${Math.min(2, c.power.length)}` : "vent").replace(/@dc|\bdc\b(?!:)/, dc)).join(" | ");
  const behind = fill(key === "nas" && bays < 3 ? shape.rear.replace("fan2", "fan1") : shape.rear);
  h = Math.min(h, room);
  if (key === "desk" && rows.length && REAR.test(`${m.manufacturer} ${m.model}`)) return { size: `${Math.round(w + (outlets ? 0 : 30))}x${Math.round(h)}@${key}`, look, front: "name / _ led2 _", rear: `_ / ${dc} ${io}` };
  if (key === "desk" && FRONT_POWER.test(`${m.manufacturer} ${m.model}`)) return { size: `${Math.round(w + 40)}x${Math.round(h)}@${key}`, look, front: `name led2 / ${dc} ${io}`, rear: "_" };
  return { size: `${Math.round(w)}x${Math.round(h)}@${key}`, look, front: fill(usb ? shape.spec.replace("_ / pwr", `usb:${usb} / pwr`) : shape.spec), rear: back.length && !cam ? `${back.join(" / ")} / ${behind}` : behind };
}
