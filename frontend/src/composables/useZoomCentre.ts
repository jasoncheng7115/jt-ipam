/**
 * 放大縮小時，目前看到的中心留在原地（不然會往左上角縮放，正在看的地方跑掉）。
 *
 * `box` 是捲動的那一層，`target` 是裡面跟著縮放的東西（可以好幾個，例如一整排機櫃）：縮放前記下畫面中心
 * 落在哪一個的哪個比例，縮放後把同一點捲回中心。比例以外的間距不會縮放，所以不能直接拿捲動量去乘。
 */
import { nextTick, watch, type Ref } from "vue";

interface Rect { left: number; top: number; width: number; height: number }
export interface Anchor { index: number; fx: number; fy: number }

const unit = (v: number, a: number, size: number) => (size > 0 ? Math.min(1, Math.max(0, (v - a) / size)) : 0.5);
/** 中心點落在哪一個（沒落在任何一個上面就取最近的）的哪個比例 */
export function anchorAt(x: number, y: number, rects: Rect[]): Anchor | null {
  let best: Anchor | null = null, near = Infinity;
  rects.forEach((r, index) => {
    const dx = Math.max(r.left - x, 0, x - r.left - r.width), dy = Math.max(r.top - y, 0, y - r.top - r.height), d = Math.hypot(dx, dy);
    if (d < near) { near = d; best = { index, fx: unit(x, r.left, r.width), fy: unit(y, r.top, r.height) }; }
  });
  return best;
}

export function useZoomCentre(box: Ref<HTMLElement | null | undefined>, zoom: Ref<number>, target: string) {
  let pending: Anchor | null = null;
  const rects = (el: HTMLElement) => [...el.querySelectorAll<HTMLElement>(target)].map((e) => e.getBoundingClientRect());
  const middle = (el: HTMLElement) => { const r = el.getBoundingClientRect(); return { x: r.left + el.clientLeft + el.clientWidth / 2, y: r.top + el.clientTop + el.clientHeight / 2 }; };
  watch(zoom, () => {
    const el = box.value;
    if (!el || pending) return;                        // 同一次更新裡改了好幾次：以第一次看到的為準
    const m = middle(el);
    pending = anchorAt(m.x, m.y, rects(el));
    void nextTick(() => {
      const a = pending; pending = null;
      const r = a && box.value ? rects(box.value)[a.index] : null;
      if (!a || !r) return;
      const now = middle(el);
      el.scrollLeft += r.left + a.fx * r.width - now.x; el.scrollTop += r.top + a.fy * r.height - now.y;
    });
  }, { flush: "pre" });
}
