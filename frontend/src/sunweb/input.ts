/**
 * 把畫布上的滑鼠、觸控、鍵盤與手把接到送出的封包（規格第 4 節）。規則在各自的檔案，這裡只負責事件與時機：
 *
 * - 一定要放開全部的時機：視窗失去焦點、分頁轉到背景、畫布失去焦點、Pointer Lock 結束、快速鍵、中斷連線之前、
 *   傳送文字之前、卸載。漏掉任何一個，主機都會一直以為 Ctrl 或 Alt 按著
 * - 沒有連線的期間（setLive(false)）不送、不記、不補送
 * - 按了哪些鍵不可以寫進 console 或任何儲存空間
 */
import { GameMouse, type LockState } from "./gameMouse";
import { GamepadManager, POLL_MS } from "./gamepad";
import { KeyboardState } from "./keyboard";
import { BUTTON_BITS, MouseSender, pointToVideo, type VideoPoint } from "./mouse";
import { fitRect } from "./present";
import type { SunPrefs } from "./quality";
import { RumbleController } from "./rumble";
import { TouchMouse } from "./touch";

export type Hotkey = "mouse" | "toolbar";

export interface InputHost {
  /** 送到主機；沒有連線時回傳 false */
  send(bytes: Uint8Array): boolean;
  /** 目前影像的寬高；還沒有畫面時是 0 */
  videoSize(): { width: number; height: number };
  prefs(): Pick<SunPrefs, "sensitivity" | "swapAB">;
  /** Ctrl+Alt+Shift+M 與 Ctrl+Alt+Shift+T */
  hotkey(k: Hotkey): void;
  /** 使用者點了畫面或按了鍵：聲音可以趁現在 resume */
  gesture?(): void;
  /** 有人在操作（手把每秒的補送不算） */
  activity?(): void;
  lockChanged?(s: LockState): void;
  padsChanged?(): void;
  /** 滑鼠進出影像本身（黑邊算外面） */
  inside?(v: boolean): void;
  mac: boolean;
  getGamepads?(): (Gamepad | null)[];
  raf?(cb: () => void): number;
  caf?(id: number): void;
}

const HOTKEYS: Readonly<Record<string, Hotkey>> = { KeyM: "mouse", KeyT: "toolbar" };

export class InputController {
  readonly keyboard: KeyboardState;
  readonly gameMouse: GameMouse;
  readonly pads: GamepadManager;
  readonly rumble: RumbleController;
  private readonly mouse: MouseSender;
  private readonly touch: TouchMouse;
  private readonly touches = new Set<number>();
  private readonly abort = new AbortController();
  private readonly timer: ReturnType<typeof setInterval>;
  private live = false;
  /** 視窗沒有焦點，或分頁在背景 */
  private away = document.visibilityState === "hidden";
  /** 上一次看到的 DOM buttons；用來找出這次多了、少了哪些 */
  private mask = 0;
  private wasInside: boolean | null = null;

  constructor(private readonly el: HTMLElement, private readonly host: InputHost) {
    const send = (b: Uint8Array) => { if (host.send(b)) host.activity?.(); };
    this.keyboard = new KeyboardState(send, host.mac);
    this.mouse = new MouseSender(send, host.raf, host.caf);
    this.touch = new TouchMouse({
      move: (x, y) => { const p = this.point(x, y, true); if (p) this.mouse.moveTo(p); },
      button: (b, down) => this.mouse.button(b, down),
      wheel: (dy) => this.mouse.wheel(0, dy, 0),
    });
    this.gameMouse = new GameMouse(el, (s) => {
      if (s !== "active") this.releaseAll();
      host.lockChanged?.(s);
    });
    this.pads = new GamepadManager({
      getGamepads: host.getGamepads, changed: () => host.padsChanged?.(), activity: () => host.activity?.(),
    });
    this.rumble = new RumbleController((slot) => this.pads.actuator(slot));
    this.setAway(this.away);
    this.bind();
    this.timer = setInterval(() => this.poll(), POLL_MS);
  }

  /** 連線可以送輸入了，或是斷了 */
  setLive(v: boolean): void {
    this.live = v;
    if (v) {
      this.pads.setActive(!this.away);
      this.pads.swap = this.host.prefs().swapAB;
      this.pads.attach((b) => { this.host.send(b); });
      return;
    }
    this.pads.detach();
    this.rumble.stopAll();
    this.keyboard.clear();
    this.mouse.clear();
    this.touch.cancel();
    this.touches.clear();
  }

  /** 鍵盤與滑鼠全部放開。手把不動：工具列開著選單時還是可以用手把玩 */
  releaseAll(): void {
    this.keyboard.releaseAll();
    this.touch.cancel();
    this.touches.clear();
    this.mouse.releaseAll();
  }

  /** 離開這個視窗、中斷連線之前：手把也歸零、停止震動。下一次 setLive(true) 或回到視窗時恢復 */
  suspend(): void {
    this.releaseAll();
    this.pads.setActive(false);
    this.rumble.stopAll();
  }

  dispose(): void {
    if (this.abort.signal.aborted) return;
    this.abort.abort();
    clearInterval(this.timer);
    this.suspend();
    this.gameMouse.dispose();
    this.setLive(false);
  }

  private setAway(v: boolean): void {
    this.away = v;
    if (v) this.suspend();
    else this.pads.setActive(true);
  }

  private poll(): void {
    this.pads.swap = this.host.prefs().swapAB;
    this.pads.poll();
    this.rumble.tick();
  }

  private bind(): void {
    const { signal } = this.abort;
    const el = this.el;
    const on = <K extends keyof HTMLElementEventMap>(t: K, f: (e: HTMLElementEventMap[K]) => void, o = {}) => {
      el.addEventListener(t, f, { signal, ...o });
    };
    on("pointerdown", (e) => this.onPointer(e, "down"));
    on("pointermove", (e) => this.onPointer(e, "move"));
    on("pointerup", (e) => this.onPointer(e, "up"));
    on("pointercancel", (e) => this.onPointer(e, "up"));
    on("pointerleave", () => this.setInside(true));
    for (const t of ["mousedown", "auxclick", "contextmenu"] as const) on(t, (e) => e.preventDefault());
    on("wheel", (e) => {
      e.preventDefault();
      if (this.live && (this.locked || this.point(e.clientX, e.clientY, false))) {
        this.mouse.wheel(e.deltaX, e.deltaY, e.deltaMode);
      }
    }, { passive: false });
    on("keydown", (e) => {
      this.host.gesture?.();
      if (this.live && this.keyboard.down(e)) e.preventDefault();
    });
    on("keyup", (e) => { if (this.live && this.keyboard.up(e)) e.preventDefault(); });
    on("blur", () => this.releaseAll());

    // 快速鍵要在整個視窗有效：全螢幕時焦點可能在工具列上
    window.addEventListener("keydown", (e) => {
      const k = HOTKEYS[e.code];
      if (!k || !e.ctrlKey || !e.altKey || !e.shiftKey) return;
      e.preventDefault();
      e.stopPropagation();
      if (e.repeat) return;
      this.releaseAll();
      this.host.hotkey(k);
    }, { signal, capture: true });
    window.addEventListener("blur", () => this.setAway(true), { signal });
    window.addEventListener("focus", () => this.setAway(false), { signal });
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "hidden") this.setAway(true);
      else if (document.hasFocus()) this.setAway(false);
    }, { signal });
  }

  private get locked(): boolean { return this.gameMouse.state === "active"; }

  private onPointer(e: PointerEvent, phase: "down" | "move" | "up"): void {
    if (phase === "down") {
      this.host.gesture?.();
      this.el.focus({ preventScroll: true });
    }
    if (e.pointerType === "touch") { this.onTouch(e, phase); return; }
    const changed = e.buttons ^ this.mask;
    this.mask = e.buttons;
    if (!this.live) return;
    if (this.gameMouse.state === "paused") {
      if (phase === "down") void this.gameMouse.enter();
      return;
    }
    let accept = true;
    if (this.locked) {
      const k = (window.devicePixelRatio || 1) * this.host.prefs().sensitivity;
      if (e.movementX || e.movementY) this.mouse.moveBy(e.movementX, e.movementY, k);
    } else {
      const p = this.point(e.clientX, e.clientY, this.mouse.anyDown);
      this.setInside(p !== null);
      if (p) this.mouse.moveTo(p);
      accept = p !== null;
      if (phase === "down" && accept) this.capture(e.pointerId);
    }
    for (const [bit, button] of BUTTON_BITS) {
      if (!(changed & bit)) continue;
      if (!(e.buttons & bit)) this.mouse.button(button, false);
      else if (accept) this.mouse.button(button, true);
    }
  }

  private onTouch(e: PointerEvent, phase: "down" | "move" | "up"): void {
    if (!this.live) return;
    if (phase === "down") {
      // 第一根手指點在黑邊上不算；第二根是用來捲動的，在哪裡都可以
      if (!this.touches.size && !this.point(e.clientX, e.clientY, false)) return;
      this.touches.add(e.pointerId);
      this.capture(e.pointerId);
      this.touch.down(e.pointerId, e.clientX, e.clientY);
    } else if (phase === "move") {
      this.touch.move(e.pointerId, e.clientX, e.clientY);
    } else {
      this.touches.delete(e.pointerId);
      this.touch.up(e.pointerId);
    }
  }

  /** 拖出畫布、甚至拖出瀏覽器視窗時，還是收得到放開 */
  private capture(id: number): void {
    try { this.el.setPointerCapture?.(id); } catch { /* 指標已經不在了 */ }
  }

  private setInside(v: boolean): void {
    if (v === this.wasInside) return;
    this.wasInside = v;
    this.host.inside?.(v);
  }

  /** 視窗座標 → 影像座標。影像在畫布裡保持比例置中，四周是黑邊 */
  private point(x: number, y: number, clamp: boolean): VideoPoint | null {
    const { width, height } = this.host.videoSize();
    const box = this.el.getBoundingClientRect();
    const r = fitRect(box.width, box.height, width, height);
    return pointToVideo(x, y, { ...r, x: r.x + box.left, y: r.y + box.top }, width, height, clamp);
  }
}
