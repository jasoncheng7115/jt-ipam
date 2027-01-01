/**
 * 裝置登錄的連接埠 → 型號圖上的哪一孔。整合回報的埠名常是縮寫（Gi1/0/1、eth1/0/1），型號庫寫的是全名。
 *
 * 只收有把握的：使用者指定的、同名、縮寫展開後同名、交換器與配線架「同一個號碼只有一個孔」。主機的 eno1、enp35s0f1
 * 看不出是哪一孔，不猜 —— 畫在設備邊緣並標「尚未定位」，讓使用者指定。
 */
import type { PlateModel } from "@/faceplate";
import { MGMT } from "@/faceplate/auto";

export interface PortLike { id: string; name: string; type: string; position: number | null; model_port: string | null }
/** 型號圖上的孔：背面的寫 `rear:<埠名>` */
export const holeKey = (name: string, rear: boolean) => (rear ? `rear:${name}` : name);

/**
 * 圖上看得到、型號資料卻沒列名稱的孔（很多儲存設備只登錄了外觀）：用位置當代號 `@面:x,y`。
 * x 從面板中線算（有沒有耳朵都一樣），y 從上緣算，單位 mm；圖稍微修過（差 5 mm 以內）還認得。
 */
export const spotKey = (side: string, x: number, y: number) => `@${side}:${Math.round(x)},${Math.round(y)}`;
const SPOT = /^@(front|rear):(-?\d+),(-?\d+)$/;
export function matchSpots(keys: string[], ports: PortLike[]): Map<string, string> {
  const at = (k: string | null) => { const m = SPOT.exec(k ?? ""); return m && { side: m[1], x: Number(m[2]), y: Number(m[3]) }; }, out = new Map<string, string>(), used = new Set<string>();
  for (const p of ports) {
    const a = at(p.model_port);
    if (!a) continue;
    let best = "", near = 5;
    for (const k of keys) { const b = at(k)!, d = Math.hypot(a.x - b.x, a.y - b.y); if (b.side === a.side && d <= near && !used.has(k)) { best = k; near = d; } }
    if (best) { out.set(p.id, best); used.add(best); }
  }
  return out;
}

/** 沒有實體孔的介面：無線、迴環、橋接、聚合、VLAN 與子介面、通道、容器與虛擬機的虛擬網卡。整合會回報，但沒有孔可以指定 */
const VIRTUAL = /^(?:lo(?:opback)?[-_ ]?\d*$|wl|wwan|virbr|docker|br[-_\d]|bridge|vmbr|bond|lagg|team\d|veth|vnet|tap|tun|vti|gre|sit\d|cali|cilium|flannel|cni|dummy|ifb|fw(?:br|ln|pr)|ovs|vxlan|vlan|irb|port-?channel|po\d|null|ppp|utun|awdl|llw|zt|wg\d|tailscale|kube|nerdctl|podman|ip6)/i, SUBIF = /^[a-z][\w/-]*\d[.:]\d+$/i;
export const noSocket = (name: string) => VIRTUAL.test(name.trim()) || SUBIF.test(name.trim()) || name.includes("@");

/** 網卡的名稱（橋接、bond、VLAN 子介面、容器與虛擬介面沒有孔） */
const NIC = /^(?:en(?!x)|eth|nic|lan|em\d|p\d+p\d)[\w ]*$/i, PLAIN = /^(?:eth|eno|nic|lan|em) ?\d+(?:np\d+)?$/i;
const COPPER = (type: string | null) => !/dac|aoc|fib|qsfp|sfp|sas/i.test(type ?? "");
/**
 * 主機的埠名（eth0、enP7s7）看不出是哪一孔，但有兩種情形可以推定：依序編號的網卡數量剛好等於網路孔數；
 * 或只剩一個網路孔、也只有一條銅線還沒有孔。推定的照樣列在「看不出在哪個孔」，隨時可以改。
 */
export function guessPorts(free: string[], ports: PortLike[], wired: Map<string, string | null>): Map<string, string> {
  const nics = ports.filter((p) => !p.model_port && p.type === "network" && NIC.test(p.name)), out = new Map<string, string>();
  const plain = nics.filter((p) => PLAIN.test(p.name)).sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
  if (free.length && plain.length === free.length && new Set(plain.map((p) => p.name.replace(/\d.*/, ""))).size === 1) { plain.forEach((p, i) => out.set(p.id, free[i])); return out; }
  const used = nics.filter((p) => wired.has(p.id) && COPPER(wired.get(p.id)!));
  if (free.length === 1 && used.length === 1) out.set(used[0].id, free[0]);
  return out;
}

const LONG: [RegExp, string][] = [
  [/^(?:gi|gig|ge|gigabitethernet|gigethernet)(?=[\d ])/, "ge"], [/^(?:te|ten|tengige|tengigabitethernet|xe|xge|xgigabitethernet)(?=[\d ])/, "te"], [/^(?:fa|fastethernet)(?=[\d ])/, "fa"],
  [/^(?:twe|tw|twentyfivegige|twentyfivegigabitethernet)(?=[\d ])/, "twe"], [/^(?:fo|fortygigabitethernet|fortygige)(?=[\d ])/, "fo"], [/^(?:hu|hundredgige|hundredgigabitethernet)(?=[\d ])/, "hu"], [/^(?:eth|et|ethernet)(?=[\d ])/, "eth"],
];
/** 縮寫與全名換成同一種寫法 */
export function normal(name: string): string {
  const s = name.toLowerCase().trim().replace(/[-_]/g, "");
  for (const [re, to] of LONG) if (re.test(s)) return s.replace(re, to).replace(/\s+/g, "");
  return s.replace(/\s+/g, "");
}
/** 最後一個號碼。機架編號（1/0/12）的取 12；「1/0/12」與「12」是同一個孔 */
const last = (name: string): number | null => { const m = /(\d+)\D*$/.exec(name); return m ? Number(m[1]) : null; };
/** 交換器的編號方式：前面是介面種類或沒有字，後面是號碼 */
const NUMBERED = /^(?:port|p|eth|ethernet|ge|gi|gig|gigabitethernet|te|ten|tengigabitethernet|xe|xge|fa|fastethernet|twe|fo|hu|et|ib|swp|lan|sfp|sfpplus|slot)?[-_ ]*(?:\d+[/:.])*\d+$/i;

/** 比過的結果：埠名都一樣的同型號設備（整排交換器）與畫面重算時不必再比一次。存的是第幾個埠對到哪一孔 */
const matched = new WeakMap<PlateModel["components"], Map<string, [number, string][]>>();
export function matchPorts(model: PlateModel, ports: PortLike[], deviceType: string): Map<string, string> {
  const had = matched.get(model.components) ?? new Map<string, [number, string][]>(), key = JSON.stringify([deviceType, ports.map((p) => [p.name, p.type, p.position, p.model_port])]);
  let got = had.get(key);
  if (!got) {
    const at = new Map(ports.map((p, i) => [p.id, i]));
    got = [...compare(model, ports, deviceType)].map(([id, hole]) => [at.get(id)!, hole]);
    if (had.size > 500) had.clear();
    matched.set(model.components, had.set(key, got));
  }
  return new Map(got.map(([i, hole]) => [ports[i].id, hole]));
}

function compare(model: PlateModel, ports: PortLike[], deviceType: string): Map<string, string> {
  const out = new Map<string, string>(), used = new Set<string>();
  const holes = model.components.ports.map((p) => ({ key: holeKey(p.name, p.type === "rear"), name: p.name, type: p.type }));
  const known = new Set(holes.map((h) => h.key));
  const put = (p: PortLike, key: string) => { out.set(p.id, key); used.add(key); };
  for (const p of ports) if (p.model_port && known.has(p.model_port) && !used.has(p.model_port)) put(p, p.model_port);
  const rest = () => ports.filter((p) => !out.has(p.id));
  const pool = (p: PortLike) => holes.filter((h) => !used.has(h.key) && (p.type === "rear") === (h.type === "rear") && (p.type === "console") === (h.type === "console"));
  for (const same of [(a: string, b: string) => a === b, (a: string, b: string) => a.toLowerCase() === b.toLowerCase(), (a: string, b: string) => normal(a) === normal(b)])
    for (const p of rest()) { const hit = pool(p).filter((h) => same(h.name, p.name)); if (hit.length === 1) put(p, hit[0].key); }
  const panel = deviceType === "patch_panel", ranked = panel || ["switch", "router", "firewall"].includes(deviceType);
  if (!ranked) return out;
  for (const rear of [false, true]) {
    // 配線架：埠名常是 F1、R1，照號碼對；型號庫也有只寫一種孔（沒分正背面）的
    const mine = rest().filter((p) => (p.type === "rear") === rear && p.type !== "console" && !MGMT.test(p.name) && (panel ? /\d+$/.test(p.name) : NUMBERED.test(p.name)));
    const free = holes.filter((h) => !used.has(h.key) && (h.type === "rear") === rear && h.type !== "console" && !MGMT.test(h.name));
    const n = (xs: { name: string }[]) => { const m = new Map<number, number>(); for (const x of xs) { const k = last(x.name); if (k != null) m.set(k, (m.get(k) ?? 0) + 1); } return m; };
    const a = n(mine), b = n(free);
    for (const p of mine) { const k = last(p.name); if (k != null && a.get(k) === 1 && b.get(k) === 1) put(p, free.find((h) => last(h.name) === k)!.key); }
  }
  return out;
}

/**
 * 登錄的電源與插座 → 型號圖上的哪一個。指定過的、同名（大小寫與符號不計）先對；剩下的用最後的號碼對，
 * 兩邊都只剩一個時就是它（推定）。對不起來的畫在設備邊緣，讓使用者指定。
 */
export function matchPower(holes: string[], ports: PortLike[]): Map<string, { hole: string; guess: boolean }> {
  const out = new Map<string, { hole: string; guess: boolean }>(), used = new Set<string>(), put = (p: PortLike, hole: string, guess = false) => { out.set(p.id, { hole, guess }); used.add(hole); };
  const rest = () => ports.filter((p) => !out.has(p.id)), free = () => holes.filter((h) => !used.has(h)), plain = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, "");
  for (const same of [(p: PortLike, h: string) => p.model_port === h, (p: PortLike, h: string) => !p.model_port && p.name === h, (p: PortLike, h: string) => !p.model_port && plain(p.name) === plain(h)])
    for (const p of rest()) { const hit = free().filter((h) => same(p, h)); if (hit.length === 1) put(p, hit[0]); }
  const n = (xs: string[], k: number | null) => xs.filter((x) => last(x) === k).length;
  for (const p of rest()) { const k = last(p.name); if (!p.model_port && k != null && n(free(), k) === 1 && n(rest().map((q) => q.name), k) === 1) put(p, free().find((h) => last(h) === k)!); }
  if (rest().length === 1 && free().length === 1 && !rest()[0].model_port) put(rest()[0], free()[0], true);
  return out;
}
