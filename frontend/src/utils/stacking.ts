/** 層架同一層上下疊放：疊在哪一台上面、位置要怎麼算。橫向與層內垂直都是 60 格，垂直由層板往上長。 */
import { RACK_SLOTS } from "./rackSlots";

export interface Spot { id: string; name: string; h0: number; h1: number; v0: number; v1: number }
export interface Size { w: number; h: number }
export type StackPlan =
  | { ok: true; slot: number; span: number; vslot: number; vspan: number; /** 下面那台要縮成實際高度時的新跨度 */ belowSpan: number | null }
  | { ok: false; reason: "tall" | "wide"; free: number };

export type StackAlign = "left" | "center" | "right";

const over = (a0: number, a1: number, b0: number, b1: number) => a0 < b1 && b0 < a1;
/** 站在哪一台上面：正下方、橫向有交集的裡面最高的那台；直接放在層板上就是 null */
export function supportOf<T extends Omit<Spot, "name">>(self: Omit<Spot, "name">, others: T[]): T | null {
  if (self.v0 <= 0) return null;
  let best: T | null = null;
  for (const o of others) if (o.id !== self.id && o.v1 <= self.v0 && over(self.h0, self.h1, o.h0, o.h1) && (!best || o.v1 > best.v1)) best = o;
  return best;
}
/** 現在的位置是靠左、置中還是靠右；自己指定的位置就是 null。差不到一格（格線的誤差）算置中 */
export function alignOf(self: Pick<Spot, "h0" | "h1">, below: Pick<Spot, "h0" | "h1">): StackAlign | null {
  if (Math.abs(self.h0 + self.h1 - below.h0 - below.h1) <= 1) return "center";
  return self.h0 === below.h0 ? "left" : self.h1 === below.h1 ? "right" : null;
}
/**
 * 疊在 `below` 上面要放哪裡。實際尺寸（mm）知道就照尺寸，不知道的用現在的格數；下面那台原本佔滿整層時縮成它的高度。
 * `open`：最上面那片板的上面，沒有上限。`align`：靠左、置中、靠右；那裡已經有別台就放最近的空位（一樣近時放右邊），還要有一部分站在下面那台上。
 */
export function planStack(o: { id: string; below: Spot; others: Spot[]; level: Size; size: Size | null; belowSize: Size | null; span: number; vspan: number; open?: boolean; align?: StackAlign }): StackPlan {
  const cells = (mm: number, all: number) => Math.min(RACK_SLOTS, Math.max(1, Math.ceil((mm / all) * RACK_SLOTS - 0.02)));
  const { below: b } = o, had = b.v1 - b.v0;
  let under = o.belowSize ? cells(o.belowSize.h, o.level.h) : had < RACK_SLOTS ? had : RACK_SLOTS / 2;
  if (o.open) under = Math.min(under, RACK_SLOTS - 1 - b.v0);
  const v0 = b.v0 + under, room = RACK_SLOTS - v0, free = Math.max(0, Math.round((room / RACK_SLOTS) * o.level.h));
  const need = o.size ? cells(o.size.h, o.level.h) : Math.min(o.vspan, Math.max(1, room));
  if (room < 1 || (need > room && !o.open)) return { ok: false, reason: "tall", free };
  const vspan = Math.min(need, room), span = o.size ? cells(o.size.w, o.level.w) : Math.min(o.span, b.h1 - b.h0);
  const busy = o.others.filter((x) => x.id !== o.id && x.id !== b.id && over(v0, v0 + vspan, x.v0, x.v1));
  const end = RACK_SLOTS - span, fit = (v: number) => Math.min(end, Math.max(0, v)), align = o.align ?? "center";
  const want = fit(align === "left" ? b.h0 : align === "right" ? b.h1 - span : Math.round((b.h0 + b.h1 - span) / 2));
  const from = Math.min(want, fit(b.h0)), last = Math.min(b.h1 - 1, end);
  const tries = Array.from({ length: Math.max(0, last - from + 1) }, (_, i) => from + i).sort((x, y) => Math.abs(x - want) - Math.abs(y - want) || y - x);
  for (const s of tries)
    if (!busy.some((x) => over(s, s + span, x.h0, x.h1))) return { ok: true, slot: s, span, vslot: v0, vspan, belowSpan: under !== had ? under : null };
  return { ok: false, reason: "wide", free };
}
