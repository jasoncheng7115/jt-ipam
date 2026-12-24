/**
 * 把解出來的畫格畫到畫布上的時機（規格 3.3），與縮放的計算。
 *
 * 反應快優先：這個影格還沒畫過就在解碼器的回呼裡直接畫，不等 requestAnimationFrame；同一個影格內又來的只留最新一張，
 * 下一個影格再畫。分頁在背景時沒有影格，手上就一直只有最新的一張，回到前景立刻畫出來。
 */
export interface PresenterSink {
  /** 畫到畫布。不必 close */
  draw(frame: VideoFrame): void;
  /** 畫格大小第一次出現或改變時，在 draw 之前呼叫 */
  resize(width: number, height: number): void;
  raf?(cb: () => void): number;
  caf?(id: number): void;
}

export class FramePresenter {
  private pending: VideoFrame | null = null;
  private armed: number | null = null;
  private closed = false;
  private w = 0;
  private h = 0;
  /** 來不及畫、被更新的一張取代的畫格數 */
  dropped = 0;

  constructor(private readonly sink: PresenterSink) {}

  push(frame: VideoFrame): void {
    if (this.closed) { frame.close(); return; }
    if (this.armed === null) {
      this.paint(frame);
      this.arm();
      return;
    }
    if (this.pending) {
      this.pending.close();
      this.dropped++;
    }
    this.pending = frame;
  }

  close(): void {
    this.closed = true;
    this.pending?.close();
    this.pending = null;
    if (this.armed !== null) (this.sink.caf ?? cancelAnimationFrame)(this.armed);
    this.armed = null;
  }

  private arm(): void {
    this.armed = (this.sink.raf ?? requestAnimationFrame)(() => {
      this.armed = null;
      const f = this.pending;
      this.pending = null;
      if (this.closed || !f) return;
      this.paint(f);
      this.arm();
    });
  }

  private paint(frame: VideoFrame): void {
    try {
      const { displayWidth, displayHeight } = frame;
      if (displayWidth !== this.w || displayHeight !== this.h) {
        this.w = displayWidth;
        this.h = displayHeight;
        this.sink.resize(displayWidth, displayHeight);
      }
      this.sink.draw(frame);
    } catch { /* 畫布的 context 遺失等：下一張再試 */ } finally {
      frame.close();
    }
  }
}

export interface Rect { x: number; y: number; w: number; h: number }

/** 符合視窗：影像在方框裡的位置（保持比例、置中，四周黑邊） */
export function fitRect(boxW: number, boxH: number, videoW: number, videoH: number): Rect {
  if (!(boxW > 0 && boxH > 0 && videoW > 0 && videoH > 0)) return { x: 0, y: 0, w: 0, h: 0 };
  // 貼齊的那一軸直接用方框的長度，不要乘除之後多出浮點誤差
  const wide = boxW * videoH <= boxH * videoW;
  const w = wide ? boxW : boxH * videoW / videoH;
  const h = wide ? boxW * videoH / videoW : boxH;
  return { x: (boxW - w) / 2, y: (boxH - h) / 2, w, h };
}

/** 原始大小：1 個主機像素對 1 個實體像素，換成 CSS 像素 */
export function nativeCssSize(videoW: number, videoH: number, dpr: number): { w: number; h: number } {
  const d = dpr > 0 ? dpr : 1;
  return { w: videoW / d, h: videoH / d };
}

/**
 * 從連續幾個影格的時間（毫秒）估螢幕的更新率。頁面忙的時候影格只會變慢、不會變快，
 * 所以取比較短的那幾個間隔，不取平均。樣本太少時回 null。
 */
export function refreshRate(times: readonly number[]): number | null {
  const gaps = times.slice(1).map((t, i) => t - times[i]).filter((g) => g > 0).sort((a, b) => a - b);
  if (gaps.length < 10) return null;
  return Math.round(1000 / gaps[Math.floor(gaps.length * 0.25)]);
}
