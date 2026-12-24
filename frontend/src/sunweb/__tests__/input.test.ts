import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GameMouse, type LockState } from "../gameMouse";
import { InputController, type InputHost } from "../input";
import type { SunPrefs } from "../quality";
import { decodeClient, type ClientMsg } from "./wire";
import { FakeRaf } from "./fakes";

/** jsdom 沒有 Pointer Lock：照標準的行為做一個 */
class FakeLock {
  calls: unknown[] = [];
  reject: ((o: unknown) => boolean) | null = null;
  current: Element | null = null;
  constructor(private readonly el: HTMLElement) {
    Object.defineProperty(document, "pointerLockElement", { configurable: true, get: () => this.current });
    (el as unknown as { requestPointerLock: unknown }).requestPointerLock = async (o?: unknown) => {
      this.calls.push(o);
      if (this.reject?.(o)) throw new DOMException("no", "NotSupportedError");
      this.set(this.el);
    };
    document.exitPointerLock = () => { this.set(null); };
  }
  set(e: Element | null): void {
    this.current = e;
    document.dispatchEvent(new Event("pointerlockchange"));
  }
}

const flush = async () => { for (let i = 0; i < 6; i++) await Promise.resolve(); };

describe("4.4 遊戲滑鼠的狀態", () => {
  let el: HTMLElement;
  let lock: FakeLock;
  let states: LockState[];
  let gm: GameMouse;
  beforeEach(() => {
    el = document.createElement("canvas");
    lock = new FakeLock(el);
    states = [];
    gm = new GameMouse(el, (s) => { states.push(s); });
  });
  afterEach(() => { gm.dispose(); });

  it("要求時帶 unadjustedMovement；自己離開回到 off", async () => {
    await gm.enter();
    expect(lock.calls).toEqual([{ unadjustedMovement: true }]);
    expect(gm.state).toBe("active");
    gm.exit();
    expect(gm.state).toBe("off");
    expect(states).toEqual(["active", "off"]);
  });
  it("瀏覽器不支援 unadjustedMovement：退回一般的", async () => {
    lock.reject = (o) => o !== undefined;
    await gm.enter();
    expect(lock.calls).toHaveLength(2);
    expect(gm.state).toBe("active");
  });
  it("被動離開是 paused，再要求一次就繼續；兩次都被拒絕也停在 paused 等使用者點", async () => {
    await gm.enter();
    lock.set(null);
    expect(gm.state).toBe("paused");
    lock.reject = () => true;
    await gm.enter();
    expect(gm.state).toBe("paused");
    lock.reject = null;
    await gm.enter();
    expect(gm.state).toBe("active");
  });
  it("要求還沒完成就離開：鎖定成功之後立刻放掉", async () => {
    const p = gm.enter();
    gm.exit();
    await p;
    expect(lock.current).toBeNull();
    expect(gm.state).toBe("off");
  });
  it("舊瀏覽器的 requestPointerLock 不回傳 Promise", async () => {
    (el as unknown as { requestPointerLock: unknown }).requestPointerLock = () => { lock.set(el); };
    await gm.enter();
    expect(gm.state).toBe("active");
  });
  it("完全沒有 Pointer Lock：supported 為 false", () => {
    const bare = document.createElement("div");
    (bare as unknown as { requestPointerLock: unknown }).requestPointerLock = undefined;
    expect(new GameMouse(bare, () => {}).supported).toBe(false);
  });
});

describe("輸入控制（4.3、4.4、4.5、4.7）", () => {
  let el: HTMLCanvasElement;
  let sent: ClientMsg[];
  let live: boolean;
  let ctl: InputController;
  let raf: FakeRaf;
  let lock: FakeLock;
  let prefs: Pick<SunPrefs, "sensitivity" | "swapAB" | "rumble">;
  let hot: string[];
  let video: { width: number; height: number };
  const host = { gesture: vi.fn(), activity: vi.fn(), lockChanged: vi.fn(), padsChanged: vi.fn(), inside: vi.fn() };
  let pads: unknown[];

  const ptr = (type: string, x: number, y: number, buttons: number, over: Record<string, unknown> = {}) => {
    const e = new MouseEvent(type, { bubbles: true, cancelable: true, clientX: x, clientY: y, buttons });
    const { movementX = 0, movementY = 0, pointerType = "mouse", pointerId = 1 } = over;
    Object.defineProperties(e, {
      pointerType: { value: pointerType }, pointerId: { value: pointerId },
      movementX: { value: movementX }, movementY: { value: movementY },
    });
    el.dispatchEvent(e);
    return e;
  };
  const key = (type: string, code: string, init: KeyboardEventInit = {}, target: EventTarget = el) => {
    const e = new KeyboardEvent(type, { code, bubbles: true, cancelable: true, ...init });
    target.dispatchEvent(e);
    return e;
  };

  beforeEach(() => {
    vi.useFakeTimers();
    el = document.createElement("canvas");
    el.tabIndex = 0;
    document.body.append(el);
    // 1000×800 的方框放 2000×1000 的影像：上下各有 150 的黑邊
    el.getBoundingClientRect = () => ({ left: 100, top: 50, width: 1000, height: 800, right: 1100, bottom: 850, x: 100, y: 50 }) as DOMRect;
    lock = new FakeLock(el);
    raf = new FakeRaf();
    sent = [];
    live = true;
    video = { width: 2000, height: 1000 };
    prefs = { sensitivity: 1, swapAB: false, rumble: true };
    hot = [];
    pads = [];
    Object.values(host).forEach((f) => f.mockClear());
    vi.stubGlobal("devicePixelRatio", 1);
    const h: InputHost = {
      send: (b) => { if (!live) return false; sent.push(decodeClient(b)); return true; },
      videoSize: () => video, prefs: () => prefs, hotkey: (k) => { hot.push(k); },
      getGamepads: () => pads as Gamepad[], raf: raf.request, caf: raf.cancel, mac: false, ...host,
    };
    ctl = new InputController(el, h);
    ctl.setLive(true);
    el.focus();
  });
  afterEach(() => {
    ctl.dispose();
    el.remove();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("移動：換算到影像座標，一個影格只送最新的", () => {
    ptr("pointermove", 100, 200, 0);
    ptr("pointermove", 600, 450, 0);
    expect(sent).toEqual([]);
    raf.tick();
    expect(sent).toEqual([{ t: "abs", x: 1000, y: 500, w: 2000, h: 1000 }]);
  });
  it("黑邊上不送；按在黑邊再拖進影像也不會變成按下", () => {
    ptr("pointermove", 600, 60, 0);
    ptr("pointerdown", 600, 60, 1);
    ptr("pointermove", 600, 450, 1);
    raf.tick();
    ptr("pointerup", 600, 450, 0);
    expect(sent.filter((m) => m.t === "button")).toEqual([]);
    expect(host.inside.mock.calls.map((c) => c[0])).toEqual([false, true]);
  });
  it("按下之前先送位置；拖出影像貼齊邊緣；放開一定送到", () => {
    ptr("pointermove", 200, 300, 0);
    ptr("pointerdown", 600, 450, 1);
    ptr("pointermove", 5000, 60, 1);
    ptr("pointerup", 5000, 60, 0);
    expect(sent).toEqual([
      { t: "abs", x: 1000, y: 500, w: 2000, h: 1000 }, { t: "button", down: true, button: 1 },
      { t: "abs", x: 1999, y: 0, w: 2000, h: 1000 }, { t: "button", down: false, button: 1 },
    ]);
  });
  it("第二個按鍵只在 pointermove 的 buttons 裡看得到", () => {
    ptr("pointerdown", 600, 450, 1);
    ptr("pointermove", 600, 450, 1 | 2);
    ptr("pointermove", 600, 450, 1 | 2 | 8);
    ptr("pointermove", 600, 450, 2 | 8);
    ptr("pointerup", 600, 450, 0);
    expect(sent.filter((m) => m.t === "button")).toEqual([
      { t: "button", down: true, button: 1 }, { t: "button", down: true, button: 3 }, { t: "button", down: true, button: 4 },
      { t: "button", down: false, button: 1 }, { t: "button", down: false, button: 3 }, { t: "button", down: false, button: 4 },
    ]);
  });
  it("影像大小改變之後，座標照新的換算", () => {
    video = { width: 1000, height: 800 };
    ptr("pointermove", 600, 450, 0);
    raf.tick();
    expect(sent).toEqual([{ t: "abs", x: 500, y: 400, w: 1000, h: 800 }]);
  });
  it("攔掉右鍵選單、中鍵捲動與滾輪", () => {
    for (const t of ["contextmenu", "mousedown", "auxclick"]) {
      const e = new MouseEvent(t, { cancelable: true, bubbles: true });
      el.dispatchEvent(e);
      expect(e.defaultPrevented).toBe(true);
    }
    const w = new WheelEvent("wheel", { deltaY: -100, clientX: 600, clientY: 450, cancelable: true });
    el.dispatchEvent(w);
    expect(w.defaultPrevented).toBe(true);
    expect(sent).toEqual([{ t: "wheel", v: 120 }]);
    el.dispatchEvent(new WheelEvent("wheel", { deltaY: -100, clientX: 600, clientY: 60 }));
    expect(sent).toHaveLength(1);
  });
  it("按鍵：送出去的才 preventDefault", () => {
    expect(key("keydown", "KeyA").defaultPrevented).toBe(true);
    expect(key("keydown", "BrowserBack").defaultPrevented).toBe(false);
    live = false;
    ctl.setLive(false);
    expect(key("keydown", "F5").defaultPrevented).toBe(false);
    expect(sent).toHaveLength(1);
  });

  describe("放開全部的時機", () => {
    const hold = () => {
      key("keydown", "ControlLeft"); key("keydown", "KeyA");
      ptr("pointerdown", 600, 450, 1);
      sent = [];
    };
    const released = [
      { t: "key", down: false, vk: 0x41, mods: 2 }, { t: "key", down: false, vk: 0xa2, mods: 0 },
      { t: "button", down: false, button: 1 },
    ];
    it("視窗失去焦點", () => { hold(); window.dispatchEvent(new Event("blur")); expect(sent).toEqual(released); });
    it("分頁轉到背景", () => {
      hold();
      const v = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
      document.dispatchEvent(new Event("visibilitychange"));
      expect(sent).toEqual(released);
      v.mockRestore();
    });
    it("畫布失去焦點", () => { hold(); el.blur(); expect(sent).toEqual(released); });
    it("Pointer Lock 結束", async () => {
      await ctl.gameMouse.enter();
      hold();
      lock.set(null);
      expect(sent).toEqual(released);
      expect(host.lockChanged).toHaveBeenLastCalledWith("paused");
    });
    it("中斷連線之前、傳送文字之前（releaseAll）", () => { hold(); ctl.releaseAll(); expect(sent).toEqual(released); });
    it("元件卸載", () => { hold(); ctl.dispose(); expect(sent).toEqual(released); });
    it("快速鍵：先放開全部再動作", () => {
      hold();
      const e = key("keydown", "KeyM", { ctrlKey: true, altKey: true, shiftKey: true }, document.body);
      expect(e.defaultPrevented).toBe(true);
      expect(sent).toEqual(released);
      key("keydown", "KeyT", { ctrlKey: true, altKey: true, shiftKey: true });
      expect(hot).toEqual(["mouse", "toolbar"]);
      expect(sent).toHaveLength(3);
    });
  });

  it("沒有連線時不送也不記：恢復之後不會補送，也不會送出多餘的放開", () => {
    key("keydown", "KeyW");
    ptr("pointerdown", 600, 450, 1);
    live = false;
    ctl.setLive(false);
    key("keydown", "KeyE");
    ptr("pointermove", 700, 450, 1);
    key("keyup", "KeyW");
    sent = [];
    live = true;
    ctl.setLive(true);
    raf.tick();
    key("keyup", "KeyE");
    ptr("pointerup", 700, 450, 0);
    expect(sent.filter((m) => m.t !== "abs")).toEqual([]);
  });

  it("遊戲滑鼠：位移 × devicePixelRatio × 靈敏度，按下前先送", async () => {
    vi.stubGlobal("devicePixelRatio", 2);
    prefs.sensitivity = 0.75;
    await ctl.gameMouse.enter();
    ptr("pointermove", 0, 0, 0, { movementX: 1, movementY: -1 });
    ptr("pointermove", 0, 0, 0, { movementX: 1, movementY: 0 });
    ptr("pointerdown", 0, 0, 1);
    expect(sent).toEqual([{ t: "rel", dx: 3, dy: -1 }, { t: "button", down: true, button: 1 }]);
    ptr("pointermove", 0, 0, 1, { movementX: 0, movementY: -1 });
    raf.tick();
    expect(sent[2]).toEqual({ t: "rel", dx: 0, dy: -2 });
  });
  it("暫停時點一下只用來繼續，不送到主機", async () => {
    await ctl.gameMouse.enter();
    lock.set(null);
    ptr("pointermove", 600, 450, 0);
    ptr("pointerdown", 600, 450, 1);
    await flush();
    ptr("pointerup", 600, 450, 0);
    raf.tick();
    expect(ctl.gameMouse.state).toBe("active");
    expect(sent).toEqual([]);
  });

  it("觸控：輕點是左鍵，點在黑邊不送，雙指捲動", () => {
    const t = { pointerType: "touch" };
    ptr("pointerdown", 600, 60, 1, t); ptr("pointerup", 600, 60, 0, t);
    expect(sent).toEqual([]);
    ptr("pointerdown", 600, 450, 1, t); ptr("pointerup", 600, 450, 0, t);
    expect(sent).toEqual([
      { t: "abs", x: 1000, y: 500, w: 2000, h: 1000 }, { t: "button", down: true, button: 1 }, { t: "button", down: false, button: 1 },
    ]);
    sent = [];
    ptr("pointerdown", 600, 450, 1, t); ptr("pointerdown", 700, 450, 1, { ...t, pointerId: 2 });
    ptr("pointermove", 600, 350, 1, t); ptr("pointermove", 700, 350, 1, { ...t, pointerId: 2 });
    expect(sent).toEqual([{ t: "wheel", v: -60 }, { t: "wheel", v: -60 }]);
  });

  describe("手把", () => {
    const pad = (over = {}) => ({
      index: 0, id: "Pad (Vendor: 045e)", mapping: "standard", connected: true, axes: [0, 0, 0, 0],
      buttons: Array.from({ length: 17 }, () => ({ pressed: false, value: 0 })), ...over,
    });
    it("每 4 ms 讀一次；視窗失去焦點歸零，畫布失去焦點不影響", () => {
      const p = pad();
      pads = [p];
      vi.advanceTimersByTime(4);
      expect(sent.map((m) => m.t)).toEqual(["arrival", "pad"]);
      expect(host.padsChanged).toHaveBeenCalled();
      p.buttons[0] = { pressed: true, value: 1 };
      host.activity.mockClear();
      vi.advanceTimersByTime(4);
      expect(sent[2]).toMatchObject({ t: "pad", buttons: 0x1000 });
      expect(host.activity).toHaveBeenCalledTimes(1);
      el.blur();
      vi.advanceTimersByTime(8);
      expect(sent).toHaveLength(3);
      window.dispatchEvent(new Event("blur"));
      expect(sent[3]).toMatchObject({ t: "pad", mask: 1, buttons: 0 });
      window.dispatchEvent(new Event("focus"));
      vi.advanceTimersByTime(4);
      expect(sent[4]).toMatchObject({ buttons: 0x1000 });
      host.activity.mockClear();
      vi.advanceTimersByTime(1100);
      expect(sent.length).toBeGreaterThan(5);
      expect(host.activity).not.toHaveBeenCalled();       // 補送不算有人操作
    });
    it("改設定重連（suspend）之後恢復；重連時視窗不在前景就繼續歸零", () => {
      const p = pad();
      p.buttons[0] = { pressed: true, value: 1 };
      pads = [p];
      vi.advanceTimersByTime(4);
      ctl.suspend(); ctl.setLive(false);
      sent = [];
      ctl.setLive(true);
      expect(sent[1]).toMatchObject({ t: "pad", buttons: 0x1000 });
      ctl.setLive(false);
      window.dispatchEvent(new Event("blur"));
      sent = [];
      ctl.setLive(true);
      expect(sent[1]).toMatchObject({ t: "pad", buttons: 0 });
      window.dispatchEvent(new Event("focus"));
    });
    it("重新連線之後重新送接上；卸載之後不再讀", () => {
      pads = [pad()];
      vi.advanceTimersByTime(4);
      ctl.setLive(false);
      sent = [];
      vi.advanceTimersByTime(40);
      expect(sent).toEqual([]);
      ctl.setLive(true);
      expect(sent[0]).toMatchObject({ t: "arrival" });
      ctl.dispose();
      expect(sent[sent.length - 1]).toMatchObject({ t: "pad", buttons: 0 });
      const n = sent.length;
      vi.advanceTimersByTime(5000);
      expect(sent).toHaveLength(n);
    });
    it("斷線、失去焦點、卸載時停止震動；關掉震動就不播", () => {
      const act = { playEffect: vi.fn(async () => "complete"), reset: vi.fn(async () => "complete") };
      pads = [pad({ vibrationActuator: act })];
      vi.advanceTimersByTime(4);
      ctl.rumble.dual(0, 9, 9);
      window.dispatchEvent(new Event("blur"));
      expect(act.reset).toHaveBeenCalledTimes(1);
      ctl.rumble.dual(0, 9, 9);
      ctl.setLive(false);
      expect(act.reset).toHaveBeenCalledTimes(2);
      ctl.setLive(true);
      ctl.rumble.dual(0, 9, 9);
      ctl.dispose();
      expect(act.reset).toHaveBeenCalledTimes(3);
    });
  });

  it("使用者的動作：點一下與按鍵都會通知（給聲音 resume 用），也算有人操作", () => {
    ptr("pointerdown", 600, 450, 1);
    key("keydown", "KeyA");
    expect(host.gesture).toHaveBeenCalledTimes(2);
    expect(host.activity).toHaveBeenCalled();
  });
});
