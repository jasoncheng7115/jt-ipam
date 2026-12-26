import { describe, expect, it, vi } from "vitest";
import type { TraceCell } from "../trace";
import { axisMax, cellAt, CHART, drawTimeline, type ChartColors } from "../traceChart";

const cell = (key: number, o: Partial<TraceCell> = {}): TraceCell => ({
  key, seg: [null, null, null, null, null], total: null, gap: null, audio: null, rtt: null, hostRtt: null, lag: null, late: null,
  lostDecode: 0, lostPaint: 0, hidden: false, ...o,
});
const COLORS: ChartColors = {
  seg: ["#1", "#2", "#3", "#4", "#5"], surface: "#surface", ink: "#ink", grid: "#grid", gap: "#gap", audio: "#audio", bad: "#bad", away: "#away",
};
/** 記下畫了哪些長方形的替身 */
function recorder() {
  const rects: { fill: string; x: number; y: number; w: number; h: number }[] = [];
  const text: string[] = [];
  const ctx = new Proxy({ fillStyle: "" } as Record<string, unknown>, {
    get: (t, k) => {
      if (k === "fillRect") return (x: number, y: number, w: number, h: number) => { rects.push({ fill: String(t.fillStyle), x, y, w, h }); };
      if (k === "fillText") return (s: string) => { text.push(s); };
      return k in t ? t[k as string] : vi.fn();
    },
  });
  return { ctx: ctx as unknown as CanvasRenderingContext2D, rects, text };
}

describe("時間軸的刻度與位置", () => {
  it("刻度自動，但平穩時不會把 2 ms 的抖動放大", () => {
    expect([0, 2, 49, 50, 51, 180, 900, 7000].map((v) => axisMax(v, 50))).toEqual([50, 50, 50, 50, 100, 200, 1000, 10_000]);
    expect(axisMax(20, 100)).toBe(100);
  });
  it("點到哪一格：左邊的刻度區不算，最右邊是最後一格", () => {
    const w = CHART.gutter + 120;
    expect(cellAt(CHART.gutter - 1, w, 120)).toBeNull();
    expect(cellAt(CHART.gutter, w, 120)).toBe(0);
    expect(cellAt(w, w, 120)).toBe(119);
  });
});

describe("畫時間軸", () => {
  const draw = (cells: TraceCell[], pick: number | null = null) => {
    const r = recorder();
    drawTimeline(r.ctx, { cells, width: CHART.gutter + 400, colors: COLORS, pick, gapLabel: "出圖", audioLabel: "聲音" });
    return r;
  };
  it("直條照順序往上疊，高度跟毫秒成比例", () => {
    const r = draw([cell(0, { seg: [10, 0, 20, 5, 15], total: 50 })]);
    const bars = r.rects.filter((x) => COLORS.seg.includes(x.fill));
    expect(bars.map((b) => b.fill)).toEqual(["#1", "#3", "#4", "#5"]);        // 0 ms 的不畫
    for (let i = 1; i < bars.length; i++) expect(bars[i].y + bars[i].h).toBeLessThanOrEqual(bars[i - 1].y + 0.01);
    expect(bars[1].h / bars[0].h).toBeCloseTo(2, 0);
    expect(bars[bars.length - 1].y).toBeGreaterThanOrEqual(CHART.plotTop - 0.01);
  });
  it("刻度與兩條細軌道的名稱都寫出來；聲音斷掉的那一格用警示色", () => {
    const r = draw([cell(0, { total: 3, seg: [0, 1, 1, 1, 0], audio: 6, gap: 20 }), cell(1, { audio: 90 })]);
    expect(r.text).toEqual(expect.arrayContaining(["50 ms", "出圖", "聲音"]));
    expect(r.rects.filter((x) => x.fill === "#bad")).toHaveLength(1);
    expect(r.rects.filter((x) => x.fill === "#audio")).toHaveLength(1);
    expect(r.rects.filter((x) => x.fill === "#gap")).toHaveLength(1);
  });
  it("在背景的那一段標出來", () => {
    expect(draw([cell(0, { hidden: true }), cell(1)]).rects.filter((x) => x.fill === "#away")).toHaveLength(1);
  });
});
