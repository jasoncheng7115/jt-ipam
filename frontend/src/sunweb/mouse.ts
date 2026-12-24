/**
 * 滑鼠（規格 4.4）：座標換算、滾輪換算、移動合併。DOM 事件的綁定在 input.ts，Pointer Lock 在 gameMouse.ts。
 */
import {
  buildAbsMouse, buildHWheel, buildMouseButton, buildRelMouse, buildWheel,
} from "./protocol";
import type { Rect } from "./present";

const I16_MAX = 32767;

/** 主機座標與參考寬高（已經縮到有號 16 位元放得下） */
export interface VideoPoint { x: number; y: number; w: number; h: number }

/**
 * 畫面上的一點 → 主機座標。rect 是影像本身（不含黑邊）的位置。落在影像外回傳 null；
 * clampOutside（拖曳中）時改成貼齊邊緣。
 */
export function pointToVideo(px: number, py: number, rect: Rect, videoW: number, videoH: number,
                             clampOutside = false): VideoPoint | null {
  if (!(rect.w > 0 && rect.h > 0 && videoW > 0 && videoH > 0)) return null;
  const s = Math.min(1, I16_MAX / Math.max(videoW, videoH));
  const w = Math.max(1, Math.floor(videoW * s));
  const h = Math.max(1, Math.floor(videoH * s));
  const x = Math.floor((px - rect.x) * w / rect.w);
  const y = Math.floor((py - rect.y) * h / rect.h);
  if (!clampOutside && (x < 0 || y < 0 || x >= w || y >= h)) return null;
  return { x: Math.min(w - 1, Math.max(0, x)), y: Math.min(h - 1, Math.max(0, y)), w, h };
}

/** DOM MouseEvent.buttons 的位元 → 規格的按鍵編號（左 1、中 2、右 3、上一頁 4、下一頁 5） */
export const BUTTON_BITS: readonly (readonly [number, number])[] = [[1, 1], [4, 2], [2, 3], [8, 4], [16, 5]];

const NOTCH = 120;
const WHEEL_MAX = 1200;
/** deltaMode：像素、行、頁各自多少算一格 */
const PER_NOTCH: readonly number[] = [100, 3, 1];

/** 滾輪：換算成「一格 120」的整數，零頭留到下一次，換方向時清掉 */
export class WheelAccumulator {
  private v = 0;
  private h = 0;

  /** 往上與往右為正；0 表示這個方向這次不用送 */
  push(deltaX: number, deltaY: number, deltaMode: number): { v: number; h: number } {
    const k = NOTCH / (PER_NOTCH[deltaMode] ?? PER_NOTCH[0]);
    const take = (left: number, add: number): [number, number] => {
      if (!add) return [0, left];
      const sum = (Math.sign(left) === Math.sign(add) ? left : 0) + add;
      const n = Math.trunc(sum);
      // 超過上限的部分丟掉，不要變成之後的暴衝
      if (Math.abs(n) > WHEEL_MAX) return [Math.sign(n) * WHEEL_MAX, 0];
      return [n || 0, sum - n];
    };
    const [v, vLeft] = take(this.v, -deltaY * k);
    const [h, hLeft] = take(this.h, deltaX * k);
    this.v = vLeft;
    this.h = hLeft;
    return { v, h };
  }

  reset(): void { this.v = 0; this.h = 0; }
}

type Send = (bytes: Uint8Array) => void;

/**
 * 移動每個影格最多送一則；按下、放開、滾輪之前先把還沒送的位置送掉，否則會點在舊位置。
 * 絕對位置與相對位移（遊戲滑鼠）不會同時用，但切換的瞬間兩種都可能還有，照絕對、相對的順序送。
 */
export class MouseSender {
  private abs: VideoPoint | null = null;
  private lastAbs: VideoPoint | null = null;
  private dx = 0;
  private dy = 0;
  private armed: number | null = null;
  private readonly down = new Set<number>();
  private readonly wheelAcc = new WheelAccumulator();

  constructor(
    private readonly send: Send,
    private readonly raf: (cb: () => void) => number = (cb) => requestAnimationFrame(cb),
    private readonly caf: (id: number) => void = (id) => cancelAnimationFrame(id),
  ) {}

  get anyDown(): boolean { return this.down.size > 0; }
  isDown(button: number): boolean { return this.down.has(button); }

  moveTo(p: VideoPoint): void {
    this.abs = p;
    this.arm();
  }

  /** 遊戲滑鼠：瀏覽器給的位移 × 倍率（devicePixelRatio × 靈敏度） */
  moveBy(dx: number, dy: number, factor: number): void {
    this.dx += dx * factor;
    this.dy += dy * factor;
    this.arm();
  }

  button(button: number, down: boolean): void {
    if (down === this.down.has(button)) return;
    this.flush();
    if (down) this.down.add(button);
    else this.down.delete(button);
    this.send(buildMouseButton(button, down));
  }

  wheel(deltaX: number, deltaY: number, deltaMode: number): void {
    const { v, h } = this.wheelAcc.push(deltaX, deltaY, deltaMode);
    if (!v && !h) return;
    this.flush();
    if (v) this.send(buildWheel(v));
    if (h) this.send(buildHWheel(h));
  }

  flush(): void {
    if (this.armed !== null) this.caf(this.armed);
    this.armed = null;
    const p = this.abs;
    this.abs = null;
    const l = this.lastAbs;
    if (p && !(l && l.x === p.x && l.y === p.y && l.w === p.w && l.h === p.h)) {
      this.lastAbs = p;
      this.send(buildAbsMouse(p.x, p.y, p.w, p.h));
    }
    let x = Math.trunc(this.dx);
    let y = Math.trunc(this.dy);
    this.dx -= x;
    this.dy -= y;
    if (x || y) this.lastAbs = null;           // 相對移動過之後，同一個絕對位置也要再送
    while (x || y) {
      const sx = Math.max(-I16_MAX, Math.min(I16_MAX, x));
      const sy = Math.max(-I16_MAX, Math.min(I16_MAX, y));
      this.send(buildRelMouse(sx, sy));
      x -= sx;
      y -= sy;
    }
  }

  releaseAll(): void {
    for (const b of [...this.down].reverse()) this.button(b, false);
    this.wheelAcc.reset();
  }

  /** 連線已經沒了：只忘掉，不送 */
  clear(): void {
    if (this.armed !== null) this.caf(this.armed);
    this.armed = null;
    this.abs = null;
    this.lastAbs = null;
    this.dx = 0;
    this.dy = 0;
    this.down.clear();
    this.wheelAcc.reset();
  }

  private arm(): void {
    this.armed ??= this.raf(() => { this.armed = null; this.flush(); });
  }
}
