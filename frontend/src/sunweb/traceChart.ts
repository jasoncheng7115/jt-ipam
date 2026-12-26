/**
 * 「慢在哪一段」的時間軸（規格 5.4），畫在 canvas 上。只管畫，不碰時間與 Vue。
 *
 * 上面是延遲：一格一條，第 2 到 6 段由下往上疊。下面兩條細的軌道是間隔（PC 出圖、聲音），跟延遲不能相加，所以分開畫。
 * 相鄰的段一段實心、一段橫紋，不靠顏色也分得出來。
 */
import type { TraceCell } from "./trace";

/** 版面，CSS 像素 */
export const CHART = { gutter: 46, plotTop: 12, plot: 92, track: 15, trackGap: 8, height: 154 } as const;
const PLOT_FLOOR_MS = 50;
const TRACK_FLOOR_MS = 100;
/** 跟結論的門檻一樣：聲音間隔到這裡就聽得出來 */
const AUDIO_BAD_MS = 60;

export interface ChartColors {
  /** 第 2 到 6 段 */
  seg: string[];
  surface: string; ink: string; grid: string; gap: string; audio: string; bad: string; away: string;
}
export interface TimelineOptions {
  cells: readonly TraceCell[];
  width: number;
  colors: ChartColors;
  /** 選取的那一格（TraceCell.key） */
  pick: number | null;
  gapLabel: string;
  audioLabel: string;
}

/** 刻度的上限：1、2、5 的倍數。有下限，平穩時才不會把很小的抖動畫得很嚇人 */
export function axisMax(ms: number, floor: number): number {
  let v = floor;
  for (const p of [10, 100, 1_000, 10_000, 100_000]) for (const k of [1, 2, 5]) if (v < ms && k * p > floor) v = k * p;
  return v;
}

/** 滑鼠在第幾格；左邊寫刻度的地方不算 */
export function cellAt(x: number, width: number, count: number): number | null {
  const at = (x - CHART.gutter) / (width - CHART.gutter);
  return at < 0 || !count ? null : Math.min(count - 1, Math.floor(at * count));
}

/** 第 2 與第 5 段（伺服器、解碼）用橫紋 */
export const isStriped = (seg: number) => seg % 2 === 1;

export function drawTimeline(g: CanvasRenderingContext2D, o: TimelineOptions): void {
  const { cells, width, colors: c } = o;
  const step = (width - CHART.gutter) / Math.max(1, cells.length);
  const gapPx = step >= 3 ? 1 : 0;
  const w = Math.max(1, step - gapPx);
  const base = CHART.plotTop + CHART.plot;
  const left = (i: number) => CHART.gutter + i * step;
  const rect = (fill: string, x: number, y: number, rw: number, h: number) => { g.fillStyle = fill; g.fillRect(x, y, rw, h); };
  const label = (text: string, y: number) => { g.fillStyle = c.ink; g.fillText(text, CHART.gutter - 6, y); };

  g.clearRect(0, 0, width, CHART.height);
  g.font = "10px system-ui, sans-serif";
  g.textAlign = "right";
  g.textBaseline = "middle";

  cells.forEach((v, i) => {
    if (v.hidden) rect(c.away, left(i), CHART.plotTop, step, CHART.height - CHART.plotTop);
    if (v.key === o.pick) rect(c.grid, left(i) - 1, 0, step + 1, CHART.height);
  });

  // ── 延遲 ──
  const max = axisMax(Math.max(0, ...cells.map((v) => v.total ?? 0)), PLOT_FLOOR_MS);
  for (const part of [0, 0.5, 1]) {
    const y = base - CHART.plot * part;
    rect(c.grid, CHART.gutter, Math.round(y), width - CHART.gutter, 1);
    label(max * part >= 1000 ? `${max * part / 1000} s` : `${max * part} ms`, y);
  }
  cells.forEach((v, i) => {
    if (v.total === null) return;
    let y = base;
    v.seg.forEach((ms, k) => {
      const h = (ms ?? 0) / max * CHART.plot;
      if (h <= 0) return;
      y -= h;
      // 夠高才留縫，否則很小的段會整個不見
      const seam = h >= 4 ? 1 : 0;
      rect(c.seg[k], left(i), y + seam, w, h - seam);
      if (isStriped(k)) for (let s = Math.ceil(y + seam); s < y + h - 0.5; s++) if (s % 3 === 0) rect(c.surface, left(i), s, w, 1);
    });
  });

  // ── 丟掉的畫格：解碼用三角形，顯示用小點 ──
  cells.forEach((v, i) => {
    const x = left(i) + w / 2;
    g.beginPath();
    if (v.lostDecode) {
      g.fillStyle = c.bad;
      g.moveTo(x - 4, 1); g.lineTo(x + 4, 1); g.lineTo(x, 8);
    } else if (v.lostPaint) {
      g.fillStyle = c.ink;
      g.arc(x, 5, 1.5, 0, Math.PI * 2);
    } else return;
    g.fill();
  });

  // ── 間隔 ──
  const spanMax = axisMax(Math.max(0, ...cells.map((v) => Math.max(v.gap ?? 0, v.audio ?? 0))), TRACK_FLOOR_MS);
  const track = (n: number, name: string, value: (v: TraceCell) => number | null, color: (ms: number) => string) => {
    const bottom = base + (CHART.trackGap + CHART.track) * (n + 1);
    rect(c.grid, CHART.gutter, bottom, width - CHART.gutter, 1);
    label(name, bottom - CHART.track / 2);
    cells.forEach((v, i) => {
      const ms = value(v);
      if (ms) rect(color(ms), left(i), bottom - Math.max(1, ms / spanMax * CHART.track), w, Math.max(1, ms / spanMax * CHART.track));
    });
  };
  track(0, o.gapLabel, (v) => v.gap, () => c.gap);
  track(1, o.audioLabel, (v) => v.audio, (ms) => (ms >= AUDIO_BAD_MS ? c.bad : c.audio));
}
