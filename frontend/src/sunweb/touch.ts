/**
 * 觸控轉成滑鼠（規格 4.5，第一版不送觸控封包）：
 * 單指輕點為左鍵、長按 500 ms 為右鍵、單指拖曳按住左鍵、雙指上下滑動為滾輪。
 */
import { Button } from "./protocol";

const LONG_PRESS_MS = 500;
/** 手指按著時本來就會晃，超過這個距離（CSS 像素）才算拖曳 */
const SLOP_PX = 8;

export interface TouchSink {
  move(clientX: number, clientY: number): void;
  button(button: number, down: boolean): void;
  /** 與 WheelEvent 的 deltaY 同方向（往下捲為正），單位是像素 */
  wheel(deltaY: number): void;
}

interface Finger { x: number; y: number }

export class TouchMouse {
  private readonly fingers = new Map<number, Finger>();
  private mode: "idle" | "pending" | "drag" | "scroll" | "done" = "idle";
  private start: Finger = { x: 0, y: 0 };
  private timer: ReturnType<typeof setTimeout> | null = null;

  constructor(private readonly sink: TouchSink) {}

  down(id: number, x: number, y: number): void {
    this.fingers.set(id, { x, y });
    if (this.fingers.size === 1) {
      this.mode = "pending";
      this.start = { x, y };
      this.timer = setTimeout(() => {
        this.timer = null;
        this.mode = "done";
        this.click(Button.Right);
      }, LONG_PRESS_MS);
      return;
    }
    this.stopTimer();
    if (this.mode === "drag") this.sink.button(Button.Left, false);
    if (this.mode !== "done") this.mode = "scroll";
  }

  move(id: number, x: number, y: number): void {
    const f = this.fingers.get(id);
    if (!f) return;
    const dy = y - f.y;
    f.x = x;
    f.y = y;
    if (this.mode === "pending" && Math.hypot(x - this.start.x, y - this.start.y) > SLOP_PX) {
      this.stopTimer();
      this.mode = "drag";
      this.sink.move(this.start.x, this.start.y);
      this.sink.button(Button.Left, true);
    }
    if (this.mode === "drag") this.sink.move(x, y);
    // 兩根手指各自會有事件，各算一半；內容跟著手指走，所以往下拉是往上捲
    else if (this.mode === "scroll" && dy) this.sink.wheel(-dy / this.fingers.size);
  }

  up(id: number): void {
    if (!this.fingers.delete(id)) return;
    this.stopTimer();
    if (this.mode === "pending") this.click(Button.Left);
    else if (this.mode === "drag") this.sink.button(Button.Left, false);
    // 雙指捲動放開一根之後，剩下的那根不要變成拖曳
    this.mode = this.fingers.size ? "done" : "idle";
  }

  cancel(): void {
    this.stopTimer();
    if (this.mode === "drag") this.sink.button(Button.Left, false);
    this.fingers.clear();
    this.mode = "idle";
  }

  private click(button: number): void {
    this.sink.move(this.start.x, this.start.y);
    this.sink.button(button, true);
    this.sink.button(button, false);
  }

  private stopTimer(): void {
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
  }
}
