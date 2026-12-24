/**
 * 「遊戲滑鼠」模式的 Pointer Lock（規格 4.4）。位移的換算與送出在 input.ts 與 mouse.ts。
 *
 * 狀態：off（沒開）、active（已鎖定）、paused（使用者想要，但鎖被瀏覽器收回，例如切換視窗、按了 Esc、
 * 或要求太頻繁被拒絕）。paused 時畫面顯示「點一下繼續控制」，由使用者的點擊再呼叫一次 enter()。
 */
export type LockState = "off" | "active" | "paused";

type LockRequest = (o?: { unadjustedMovement: boolean }) => Promise<void> | void;

export class GameMouse {
  state: LockState = "off";
  private wanted = false;

  constructor(private readonly el: HTMLElement, private readonly changed: (s: LockState) => void) {
    document.addEventListener("pointerlockchange", this.onChange);
  }

  /** 手機等沒有滑鼠的環境沒有這個功能 */
  get supported(): boolean { return typeof this.el.requestPointerLock === "function"; }

  /** 一定要在使用者的動作裡呼叫，瀏覽器才會准 */
  async enter(): Promise<void> {
    if (!this.supported) return;
    this.wanted = true;
    const request: LockRequest = this.el.requestPointerLock.bind(this.el);
    try {
      // 不套用本機的滑鼠加速；有些平台不支援會拒絕，再用一般的
      await request({ unadjustedMovement: true });
    } catch {
      if (this.wanted) await Promise.resolve(request()).catch(() => { this.onChange(); });
    }
    if (!this.wanted) this.release();
  }

  exit(): void {
    this.wanted = false;
    this.release();
    this.set("off");
  }

  /** 連線斷了：先把滑鼠還給使用者，才點得到「立即重連」；連上之後點一下就繼續 */
  pause(): void { this.release(); }

  dispose(): void {
    this.exit();
    document.removeEventListener("pointerlockchange", this.onChange);
  }

  private release(): void {
    if (document.pointerLockElement === this.el) document.exitPointerLock();
  }

  private readonly onChange = (): void => {
    if (!this.wanted) return;
    this.set(document.pointerLockElement === this.el ? "active" : "paused");
  };

  private set(s: LockState): void {
    if (s === this.state) return;
    this.state = s;
    this.changed(s);
  }
}
