import { describe, expect, it } from "vitest";
import { pixelCells } from "@/utils/pixelCells";

/** 換回實體像素檢查：每格寬度與每個間隔都是整數實體像素，且間隔至少 1 */
function check(widthCss: number, dpr: number, n: number, gapCss: number) {
  const cells = pixelCells(widthCss, dpr, n, gapCss);
  expect(cells).toHaveLength(n);
  const dev = cells.map((c) => ({ l: c.left * dpr, w: c.width * dpr }));
  for (const c of dev) {
    expect(Math.abs(c.w - Math.round(c.w))).toBeLessThan(1e-6);
    expect(Math.abs(c.l - Math.round(c.l))).toBeLessThan(1e-6);
    expect(Math.round(c.w)).toBeGreaterThanOrEqual(1);
  }
  const widths = dev.map((c) => Math.round(c.w));
  expect(Math.max(...widths) - Math.min(...widths)).toBeLessThanOrEqual(1);
  for (let i = 1; i < dev.length; i++) {
    const gap = Math.round(dev[i].l) - Math.round(dev[i - 1].l + dev[i - 1].w);
    expect(gap).toBeGreaterThanOrEqual(1);              // 不會有兩格黏在一起
  }
  const right = dev[dev.length - 1].l + dev[dev.length - 1].w;
  expect(right).toBeLessThanOrEqual(Math.floor(widthCss * dpr) + 1e-6);   // 不超出容器
  return widths;
}

describe("pixelCells", () => {
  it("客戶的情況：1920 寬儀表板 90 格、1px 間隔，在 100% 與以下各種縮放都不會黏在一起", () => {
    for (const dpr of [1, 0.9, 0.8, 0.75, 0.67, 0.5, 1.1, 1.25, 1.5, 2]) {
      for (const w of [1376.4, 1391, 1200.33, 980.5, 640]) check(w, dpr, 90, 1);
    }
  });

  it("IP 詳細頁 2px 間隔", () => {
    for (const dpr of [1, 0.9, 1.25, 2]) check(911.7, dpr, 90, 2);
  });

  it("餘數平均分散，不是全部塞在開頭", () => {
    const widths = check(1000, 1, 90, 1);                  // 可用 911 像素：10 格 × 90 ＋ 11 格多 1
    const wide = widths.map((w, i) => (w > Math.min(...widths) ? i : -1)).filter((i) => i >= 0);
    expect(wide.length).toBe(11);
    expect(wide[0]).toBeGreaterThan(0);
    expect(wide[wide.length - 1]).toBeGreaterThan(80);
  });

  it("太窄放不下間隔時連成一條，格子不會變成 0 寬", () => {
    const cells = pixelCells(120, 1, 90, 1);
    expect(cells.every((c) => c.width >= 1)).toBe(true);
    expect(pixelCells(0, 1, 90, 1)).toEqual([]);
  });
});
