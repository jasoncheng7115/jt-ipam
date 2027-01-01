/**
 * 裝置登錄的連接埠 → 型號圖上的哪一孔。整合回報的埠名常是縮寫（Gi1/0/1、eth1/0/1），型號庫寫的是全名。
 *
 * 只收有把握的：使用者指定的、同名、縮寫展開後同名、交換器與配線架「同一個號碼只有一個孔」。主機的 eno1、enp35s0f1
 * 看不出是哪一孔，不猜 —— 畫在設備邊緣並標「尚未定位」，讓使用者指定。
 */
import type { PlateModel } from "@/faceplate";
import { MGMT } from "@/faceplate/auto";

export interface PortLike { id: string; name: string; type: string; position: number | null; model_port: string | null; mac?: string | null }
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
/** 完整的編號：`Eth1/3`、`IB1/3` 都是 1/3；只有一個號碼的回 null（用 last 就夠） */
const pathOf = (name: string): string | null => { const m = /\d+(?:[/:.]\d+)+(?=\D*$)/.exec(name); return m ? m[0].replace(/[:.]/g, "/") : null; };
/** 拆分埠（一個 QSFP 拆成四個）屬於哪一孔：`Eth1/5/2` 是 `IB1/5` 的第二路。沒有那一孔、或它自己就是一個埠時回 null */
function parentOf(name: string, holes: Set<string>, ports: Set<string>): string | null {
  const p = pathOf(name), m = p && /^(.+)\/(\d+)$/.exec(p);
  return m && Number(m[2]) <= 8 && !holes.has(p) && holes.has(m[1]) && !ports.has(m[1]) ? m[1] : null;
}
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
  // 拆分埠只有第一路代表那一孔；其他幾路的號碼（1/5/2 的 2）跟別的孔無關，不能拿來對
  const all = new Set(holes.flatMap((h) => pathOf(h.name) ?? [])), names = new Set(ports.flatMap((p) => pathOf(p.name) ?? [])), split = new Map<string, string>(), lanes = new Set<string>();
  if (!panel) for (const p of rest().sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }))) { const up = parentOf(p.name, all, names); if (!up) continue; lanes.add(p.id); if (![...split.values()].includes(up)) split.set(p.id, up); }
  const pathFor = (p: PortLike) => (lanes.has(p.id) ? split.get(p.id) ?? null : pathOf(p.name));
  if (!panel) {
    const mine = rest().filter((p) => p.type !== "console" && !MGMT.test(p.name));
    for (const p of mine) { const k = pathFor(p), hit = k ? pool(p).filter((h) => !MGMT.test(h.name) && pathOf(h.name) === k) : []; if (hit.length === 1 && mine.filter((q) => pathFor(q) === k).length === 1) put(p, hit[0].key); }
  }
  for (const rear of [false, true]) {
    // 配線架：埠名常是 F1、R1，照號碼對；型號庫也有只寫一種孔（沒分正背面）的
    const mine = rest().filter((p) => !lanes.has(p.id) && (p.type === "rear") === rear && p.type !== "console" && !MGMT.test(p.name) && (panel ? /\d+$/.test(p.name) : NUMBERED.test(p.name)));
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

// ─── 組裝的主機：網卡是主機板還是哪一張擴充卡上的孔 ───

/** 一組孔：主機板背板上同一種接頭的，或一張擴充卡的。`open`：還沒有人認領、也沒有接線 */
export interface SocketGroup { card: string; board: boolean; sockets: { key: string; name: string; kind: string; no: number; open: boolean; port: PortLike | null }[] }
const BMC = /ipmi|bmc|mgmt|idrac|ilo/i, BSD = /^(igb|igc|ix|ixl|em|re|bge|vmx|mce|mlxen|cxl)\d+$/i;
/** 名稱看得出是同一張卡的：enp35s0f0、enp35s0f1 → enp35s0；主機板上的 eno1、eno2 → board。看不出來的（nic0、eth0）回 null */
function family(name: string): string | null {
  if (/^eno\d/i.test(name)) return "board";
  const m = /^(en(?!x)[a-z0-9]*?s\d+)(?=f\d|d\d|n[ps]?\d|$)/i.exec(name) ?? BSD.exec(name);
  return m ? m[1].toLowerCase() : null;
}
/** `np0`、`np1` 是驅動程式加的尾巴：eno2 與 eno2np1 是同一張網卡 */
const bare = (name: string) => name.toLowerCase().replace(/(?<=\d)n[a-z]\d+$/, "");
/** 哪些埠其實是同一張網卡：名稱只差尾巴的，以及改過名稱（enp23s0 → nic2）、MAC 相同的。bond 成員的 MAC 也相同，但名稱是同一種寫法，不算 */
function physical(nics: PortLike[]): PortLike[][] {
  const by = new Map<string, PortLike[]>();
  for (const p of nics) { const k = family(p.name) ? bare(p.name) : p.id; by.set(k, [...(by.get(k) ?? []), p]); }
  const out = [...by.values()], named = out.filter((x) => family(x[0].name));
  return out.filter((x) => {
    if (named.includes(x) || !x[0].mac) return true;
    const hit = named.filter((y) => y.some((p) => p.mac === x[0].mac));
    if (hit.length !== 1 || out.filter((y) => !named.includes(y) && y[0].mac === x[0].mac).length !== 1) return true;
    hit[0].push(...x);
    return false;
  });
}
const macNo = (m: string | null | undefined) => (m ? parseInt(m.replace(/[^0-9a-f]/gi, ""), 16) : NaN);
const byName = (a: { name: string }, b: { name: string }) => a.name.localeCompare(b.name, undefined, { numeric: true });

/**
 * 主機的網卡在哪一張卡的哪一孔。埠名看不出來，但一張卡有幾個孔、是什麼接頭是知道的：把網卡依名稱與連號的 MAC 分組，
 * 數量與接頭都只有一張卡合得起來時才算推定；有兩種可能就不猜。`kind`：這張網卡只可能插在哪些接頭（看線的另一端）。
 */
export function guessCardPorts(ports: PortLike[], groups: SocketGroup[], wired: Set<string>, kind: (p: PortLike) => string[] | null): Map<string, string> {
  const out = new Map<string, string>(), fixed = new Map(groups.flatMap((g) => g.sockets.flatMap((s) => (s.port ? [[s.port.id, g] as const] : []))));
  const nics = ports.filter((p) => p.type === "network" && !p.model_port && !noSocket(p.name) && (NIC.test(p.name) || BSD.test(p.name)));
  const one = physical(nics).map((ps) => { const named = ps.find((p) => family(p.name)), at = ps.find((p) => fixed.has(p.id)); return { ps, fam: named ? family(named.name) : null, plain: ps.some((p) => PLAIN.test(p.name) && !family(p.name)), at, name: (named ?? ps[0]).name, mac: macNo(ps.find((p) => p.mac)?.mac), id: (at ?? ps.find((p) => wired.has(p.id)) ?? ps.find((p) => !family(p.name)) ?? ps[0]).id }; });
  type Nic = (typeof one)[number];
  const runs = (ns: Nic[]) => { const r: Nic[][] = []; for (const n of [...ns].sort((a, b) => a.mac - b.mac)) { const l = r[r.length - 1]; if (l && n.mac - l[l.length - 1].mac === 1) l.push(n); else r.push([n]); } return r; };
  // 名稱看得出來的照名稱；nic0、eth0 這種照連號的 MAC。改過名稱的兩種都有，把兩邊接在一起
  let sets: Nic[][] = [...new Set(one.map((n) => n.fam).filter((f): f is string => !!f))].map((f) => one.filter((n) => n.fam === f));
  for (const r of runs(one.filter((n) => n.plain && !Number.isNaN(n.mac)))) { const join = sets.filter((x) => x.some((n) => r.includes(n))); sets = [...sets.filter((x) => !join.includes(x)), [...new Set([...join.flat(), ...r])]]; }
  sets = sets.flatMap((ns) => (ns.every((n) => n.fam === "board" && !Number.isNaN(n.mac)) && !groups.some((g) => g.board && g.sockets.length === ns.length) ? runs(ns) : [ns]));
  const allowed = (ns: Nic[], g: SocketGroup) => {
    const pin = ns.find((n) => n.at);
    if (pin) return fixed.get(pin.at!.id) === g && (g.board || !ns.some((n) => n.fam === "board"));
    if (ns.length !== g.sockets.length || g.sockets.some((s) => s.port) || (ns.some((n) => n.fam === "board") && !g.board)) return false;
    return ns.every((n) => n.ps.every((p) => { const k = kind(p); return !k || g.sockets.every((s) => k.includes(s.kind)); }));
  };
  let left = sets.map((ns) => ({ ns, can: groups.filter((g) => allowed(ns, g)) })).filter((x) => x.can.length);
  for (let again = true; again;) {
    again = false;
    for (const x of left) {
      if (x.can.length !== 1 || left.some((y) => y !== x && y.can.length === 1 && y.can[0] === x.can[0])) continue;
      const g = x.can[0], mac = x.ns.some((n) => n.plain) && x.ns.every((n) => !Number.isNaN(n.mac)), had = new Set(x.ns.filter((n) => n.at).map((n) => n.at!.id)), order = [...x.ns].sort((a, b) => (mac ? a.mac - b.mac : byName(a, b))), spots = [...g.sockets].sort((a, b) => (last(a.name) ?? a.no) - (last(b.name) ?? b.no) || a.no - b.no);
      // 有人指定過其中幾個：剩下的網卡照順序放進剩下的孔
      const rest = order.filter((n) => !n.at), free = had.size ? spots.filter((s) => !s.port) : spots;
      if (rest.length === free.length) rest.forEach((n, i) => { if (free[i].open) out.set(n.id, free[i].key); });
      left = left.filter((y) => y !== x).map((y) => ({ ...y, can: y.can.filter((q) => q !== g) })).filter((y) => y.can.length);
      again = true; break;
    }
  }
  return out;
}
/** 交換器看到的管理埠（系統以 `NIC <MAC>` 登錄，主機自己看不到它）→ 主機板上的 IPMI 孔：跟主機的網卡同一個廠商代碼、而且只有一個 */
export function guessBmc(ports: PortLike[], groups: SocketGroup[]): Map<string, string> {
  const hole = groups.flatMap((g) => g.sockets).filter((s) => BMC.test(s.name) && s.open), oui = (m?: string | null) => (m ?? "").toLowerCase().slice(0, 8);
  const own = new Set(ports.filter((p) => family(p.name) || /^(?:nic|eth)\d/i.test(p.name)).map((p) => oui(p.mac)).filter(Boolean)), cand = ports.filter((p) => /^NIC [0-9a-f]{2}[:0-9a-f]+$/i.test(p.name) && own.has(oui(p.mac)));
  return new Map(hole.length === 1 && cand.length === 1 ? [[cand[0].id, hole[0].key]] : []);
}
export const isBmc = (name: string) => BMC.test(name);

/**
 * 接了線、自己卻沒有孔的埠用哪一孔：橋接（vmbr0）與改名前的埠跟網卡是同一個 MAC；拆分埠的第二路以後跟第一路同一孔。
 * 一定要只有一個可能（bond 的成員 MAC 都一樣，看不出是哪一個）。`placed`：這台設備已經有孔的埠；`all`：這台設備全部的埠。
 */
export function standIn(p: PortLike, placed: { port: PortLike; hole: string }[], all: PortLike[] = []): string | null {
  if (p.mac && physical(all.filter((q) => q.mac === p.mac && q.type === "network" && !noSocket(q.name) && (NIC.test(q.name) || BSD.test(q.name)))).length > 1) return null;
  const mine = p.mac ? placed.filter((q) => q.port.mac === p.mac) : [];
  if (new Set(mine.map((q) => q.hole)).size === 1) return mine[0].port.id;
  const m = /^(.+)\/(\d+)$/.exec(pathOf(p.name) ?? ""), lanes = m && Number(m[2]) <= 8 && m[1].includes("/") ? placed.filter((q) => { const o = pathOf(q.port.name); return !!o && o.startsWith(`${m[1]}/`) && pathOf(q.hole) === m[1]; }) : [];
  return lanes.length === 1 ? lanes[0].port.id : null;
}
