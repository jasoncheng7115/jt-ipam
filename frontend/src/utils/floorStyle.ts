/**
 * 機房平面圖的顏色：深色 / 淺色兩套、依什麼上色與圖例。
 *
 * 顏色都直接寫進 SVG 屬性（不靠 CSS 類別），匯出成單一檔案時才不會掉色。
 * 用量是單一色相由淺到深（深色主題反過來）；狀態色只給「有沒有問題」用，而且一定配圖例或數字。
 */
import type { FloorObjectType } from "@/utils/floorplan";

export const COLOR_BY = ["none", "usage", "power", "health", "kind"] as const;
export type ColorBy = (typeof COLOR_BY)[number];
export const isColorBy = (v: unknown): v is ColorBy => (COLOR_BY as readonly unknown[]).includes(v);

export interface RackStat {
  id: string; name: string; kind: string; rows: number; unit: "u" | "level"; used: number; devices: number;
  known_total_w: number; completeness: { known: number; included: number } | null;
  offline: number; /** null＝沒有權限看異常 */ alerts: number | null;
  problem_devices: number; problems: { id: string; name: string; offline: boolean; alerts: number }[];
}

export interface FloorTheme {
  dark: boolean;
  /** 房間外（畫布底）、地板、格線、牆、標題與次要文字 */
  outside: string; floor: string; tile: string; tileMajor: string; wall: string; text: string; muted: string;
  /** 機櫃：機身、外框、正面門、背面 */
  body: string; border: string; door: string; doorMesh: string;
  track: string; bar: string; barHot: string;
  select: string; guide: string; bad: string; warn: string; good: string; unknown: string;
  ramp: string[]; kinds: Record<string, string>;
  object: Record<FloorObjectType, { fill: string; stroke: string }>;
}

const LIGHT: FloorTheme = {
  dark: false,
  outside: "#eef1f6", floor: "#ffffff", tile: "#edf0f5", tileMajor: "#dbe1ea", wall: "#64748b", text: "#0f172a", muted: "#64748b",
  body: "#f8fafc", border: "#94a3b8", door: "#334155", doorMesh: "#94a3b8",
  track: "rgba(100,116,139,0.28)", bar: "#18a058", barHot: "#d97706",
  select: "#2563eb", guide: "#db2777", bad: "#dc3c3d", warn: "#fbb315", good: "#8fd3a6", unknown: "#d7dce4",
  ramp: ["#cce3fd", "#9dc8f7", "#6aabf1", "#2370cd", "#0f4a96"],
  kinds: { rack: "#9dc8f7", industrial: "#f6b48d", lackrack: "#7fdcc7", shelf: "#f8d27f", wire_shelf: "#f4b6d0",
           angle_shelf: "#8ecb99", wood_shelf: "#b9abf2", kallax: "#f3a5a5", desk: "#d3bd95" },
  object: {
    door: { fill: "#ffffff", stroke: "#64748b" }, wall: { fill: "#94a3b8", stroke: "#64748b" }, column: { fill: "#cbd5e1", stroke: "#64748b" },
    cooling: { fill: "#e0f2fe", stroke: "#0284c7" }, panel: { fill: "#fef3c7", stroke: "#b45309" }, ups: { fill: "#fef3c7", stroke: "#b45309" },
    cold_aisle: { fill: "rgba(14,165,233,0.13)", stroke: "#0369a1" }, hot_aisle: { fill: "rgba(239,68,68,0.10)", stroke: "#b91c1c" },
    text: { fill: "transparent", stroke: "#334155" },
  },
};
const DARK: FloorTheme = {
  dark: true,
  outside: "#0a111c", floor: "#111c2b", tile: "#192638", tileMajor: "#25364d", wall: "#7d8fa9", text: "#e8f0fb", muted: "#8a9ab3",
  body: "#22324a", border: "#5b7090", door: "#a9b8cd", doorMesh: "#5b7090",
  track: "rgba(148,163,184,0.28)", bar: "#34d399", barHot: "#fbbf24",
  select: "#60a5fa", guide: "#f472b6", bad: "#c93a3e", warn: "#d99a10", good: "#1f7a4d", unknown: "#35445a",
  ramp: ["#0f4a96", "#2370cd", "#338ced", "#6aabf1", "#b6d5f8"],
  kinds: { rack: "#1f5fa8", industrial: "#a5501f", lackrack: "#0c7f6c", shelf: "#94680a", wire_shelf: "#a13c67",
           angle_shelf: "#1c7a35", wood_shelf: "#5b4bb0", kallax: "#a34348", desk: "#6d5a38" },
  object: {
    door: { fill: "#111c2b", stroke: "#93a4bd" }, wall: { fill: "#5b6d87", stroke: "#93a4bd" }, column: { fill: "#3b4c66", stroke: "#93a4bd" },
    cooling: { fill: "#0c3248", stroke: "#38bdf8" }, panel: { fill: "#3c2f10", stroke: "#fbbf24" }, ups: { fill: "#3c2f10", stroke: "#fbbf24" },
    cold_aisle: { fill: "rgba(56,189,248,0.14)", stroke: "#7dd3fc" }, hot_aisle: { fill: "rgba(248,113,113,0.13)", stroke: "#fca5a5" },
    text: { fill: "transparent", stroke: "#c6d3e6" },
  },
};
export const floorTheme = (dark: boolean): FloorTheme => (dark ? DARK : LIGHT);

/** 底色上看得清楚的字色 */
export function inkOn(fill: string): string {
  const m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(fill);
  if (!m) return "#0f172a";
  const [r, g, b] = m.slice(1).map((x) => parseInt(x, 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  const l = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return 1.05 / (l + 0.05) > (l + 0.05) / 0.0585 ? "#ffffff" : "#0f172a";
}

export interface LegendItem {
  key: string; color: string;
  /** 數值級距（usage 是 %、power 是 W） */ range?: [number, number];
}
export interface Colored { fill: Map<string, string>; legend: LegendItem[] }

const USAGE = [25, 50, 75, 90, 100];
export const usagePct = (s: RackStat) => (s.rows > 0 ? Math.min(100, (s.used / s.rows) * 100) : 0);

/** 最大值分成四到五個整數級距（1 / 2 / 2.5 / 5 × 10 的次方） */
export function powerBins(max: number): number[] {
  if (max <= 0) return [];
  const raw = max / 4, p = 10 ** Math.floor(Math.log10(raw));
  const step = Math.max(1, ([1, 2, 2.5, 5, 10].map((m) => m * p).find((s) => s >= raw - 1e-9) ?? raw));
  return Array.from({ length: Math.ceil(max / step) }, (_, i) => step * (i + 1));
}

const KINDS = ["rack", "industrial", "lackrack", "shelf", "wire_shelf", "angle_shelf", "wood_shelf", "kallax", "desk"];

export function colorize(by: ColorBy, racks: { id: string; kind?: string | null }[], stats: Map<string, RackStat>, T: FloorTheme): Colored {
  const fill = new Map<string, string>();
  if (by === "none") return { fill, legend: [] };
  if (by === "kind") {
    const kinds = new Set(racks.map((r) => r.kind || "rack"));
    for (const r of racks) fill.set(r.id, T.kinds[r.kind || "rack"] ?? T.unknown);
    return { fill, legend: KINDS.filter((k) => kinds.has(k)).map((k) => ({ key: k, color: T.kinds[k] })) };
  }
  let unknown = false;
  const put = (id: string, c: string | null) => { if (c == null) unknown = true; fill.set(id, c ?? T.unknown); };
  const legend: LegendItem[] = [];
  if (by === "usage") {
    for (const r of racks) {
      const s = stats.get(r.id);
      const i = s ? USAGE.findIndex((m) => usagePct(s) < m) : -1;
      put(r.id, s ? T.ramp[i < 0 ? 4 : i] : null);
    }
    USAGE.forEach((m, i) => legend.push({ key: `u${i}`, color: T.ramp[i], range: [i ? USAGE[i - 1] : 0, m] }));
  } else if (by === "power") {
    const known = (s?: RackStat) => (s && (s.known_total_w > 0 || !s.completeness || s.completeness.known > 0) ? s.known_total_w : null);
    const bins = powerBins(Math.max(0, ...racks.map((r) => known(stats.get(r.id)) ?? 0)));
    // 級距少於五個時從深的那一端往回取，最重的一定是最深的顏色
    const color = (i: number) => (bins.length <= 1 ? T.ramp[2] : T.ramp[Math.round((i * 4) / (bins.length - 1))]);
    for (const r of racks) {
      const w = known(stats.get(r.id));
      put(r.id, w == null ? null : bins.length ? color(Math.max(0, bins.findIndex((m) => w <= m))) : T.ramp[0]);
    }
    bins.forEach((m, i) => legend.push({ key: `w${i}`, color: color(i), range: [i ? bins[i - 1] : 0, m] }));
  } else {
    for (const r of racks) {
      const s = stats.get(r.id);
      put(r.id, !s || !s.devices ? null : s.offline ? T.bad : s.alerts ? T.warn : T.good);
    }
    legend.push({ key: "good", color: T.good }, { key: "warn", color: T.warn }, { key: "bad", color: T.bad });
  }
  if (unknown) legend.push({ key: "unknown", color: T.unknown });
  return { fill, legend };
}
