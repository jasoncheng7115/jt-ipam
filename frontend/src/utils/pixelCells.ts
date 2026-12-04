/**
 * 一排等寬小格（可用性長條：90 天 90 格）對齊到**實體像素**。
 *
 * 客戶 2026-12-03 回報：1920×1080、100% 以下的縮放時，格子會「奇怪地合併」。原因是 flex 等分 + 1px 間隔：
 * 每格寬度不是整數、瀏覽器縮放時 1 CSS px 又不到 1 個實體像素，間隔被四捨五入成 0 的地方兩格就黏在一起。
 * 這裡在實體像素上分配：間隔至少 1 個實體像素、每格寬度是整數實體像素（彼此最多差 1），餘數平均分散，
 * 再換回 CSS px（位置都落在實體像素格線上）。
 *
 * 畫的時候用 SVG（viewBox 以實體像素為單位、shape-rendering="crispEdges"）：用 HTML 方塊的話，瀏覽器內部以
 * 1/64 px 記錄位置，125% 這類縮放換算回來仍有幾處邊界差一個像素（實測 15 處兩格黏在一起）。
 */
export function pixelTotal(widthCss: number, dpr: number): number {
  return Math.floor(widthCss * (dpr > 0 ? dpr : 1) + 1e-6);
}
/** left / width 是 CSS px；x / w 是實體像素（整數，給 SVG 的 viewBox 用） */
export interface PixelCell { left: number; width: number; x: number; w: number }

export function pixelCells(widthCss: number, dpr: number, count: number, gapCss: number): PixelCell[] {
  if (count <= 0 || !(widthCss > 0)) return [];
  const ratio = dpr > 0 ? dpr : 1;
  const total = pixelTotal(widthCss, ratio);
  let gap = gapCss > 0 ? Math.max(1, Math.round(gapCss * ratio)) : 0;
  // 太窄放不下「每格 1 像素＋間隔」就拿掉間隔（寧可連成一條，也不要格子寬度變成 0）
  if (total - gap * (count - 1) < count) gap = 0;
  const usable = Math.max(count, total - gap * (count - 1));
  const base = Math.floor(usable / count);
  const rem = usable - base * count;
  const out: PixelCell[] = [];
  let x = 0;
  for (let i = 0; i < count; i++) {
    // 餘數平均撒在整排上，而不是全塞在開頭（否則左邊幾格明顯比較寬）
    const extra = Math.floor(((i + 1) * rem) / count) - Math.floor((i * rem) / count);
    const w = base + extra;
    out.push({ left: x / ratio, width: w / ratio, x, w });
    x += w + gap;
  }
  return out;
}
