/**
 * 遊戲手把（規格 4.7）：瀏覽器的 Gamepad API → 手把接上與手把狀態。最多 4 支。
 *
 * - 編號（0 到 3）在整段連線中固定，以 Gamepad.index 對應：拔掉再接回來是同一個編號，重連之後也一樣
 * - 狀態不同才送，另外每秒補送一次；失去焦點時送全 0 但保留「接著」的旗標
 * - mapping 不是 standard 的不送：不知道哪個編號是哪個鍵，送了只會亂按。介面用 list() 說明
 */
import { buildGamepadArrival, buildGamepadState, GamepadCap, GamepadType, type PadReport } from "./protocol";
import { canPlay, type Actuator } from "./rumble";

export const MAX_PADS = 4;
export const POLL_MS = 4;
const RESEND_MS = 1000;
const DEAD_ZONE = 0.05;
const LEFT_TRIGGER = 6;
const RIGHT_TRIGGER = 7;

/** 標準配置的按鍵編號 → 旗標；6、7 是扳機，走自己的欄位 */
const FLAGS: readonly number[] = [
  0x1000, 0x2000, 0x4000, 0x8000, 0x0100, 0x0200, 0, 0, 0x0020, 0x0010, 0x0040, 0x0080,
  0x0001, 0x0002, 0x0004, 0x0008, 0x0400,
];
/** 對調 A/B 與 X/Y */
const SWAP: readonly number[] = [1, 0, 3, 2];

type PadValues = Omit<PadReport, "id" | "mask">;
const ZERO: Readonly<PadValues> = { buttons: 0, lt: 0, rt: 0, lx: 0, ly: 0, rx: 0, ry: 0 };

function axis(v: number): number {
  const n = Math.round(v * (v < 0 ? 32768 : 32767));
  return Math.max(-32768, Math.min(32767, n)) || 0;
}

/** 離中心不到死區就是 0（兩軸一起看距離），其餘原樣送，讓遊戲自己處理 */
function stick(x = 0, y = 0): [number, number] {
  // 瀏覽器往下為正，主機往上為正
  return Math.hypot(x, y) < DEAD_ZONE ? [0, 0] : [axis(x), axis(-y)];
}

export function readPad(p: Gamepad, swap: boolean): PadValues {
  let buttons = 0;
  FLAGS.forEach((_, i) => {
    if (p.buttons[i]?.pressed) buttons |= FLAGS[swap && i < 4 ? SWAP[i] : i];
  });
  const trigger = (i: number) => Math.max(0, Math.min(255, Math.round((p.buttons[i]?.value ?? 0) * 255)));
  const [lx, ly] = stick(p.axes[0], p.axes[1]);
  const [rx, ry] = stick(p.axes[2], p.axes[3]);
  return { buttons, lt: trigger(LEFT_TRIGGER), rt: trigger(RIGHT_TRIGGER), lx, ly, rx, ry };
}

/** Chrome 的寫法是「名稱 (… Vendor: 045e Product: 02ea)」，Firefox 是「045e-02ea-名稱」 */
const VENDOR_CHROME = /vendor:\s*([0-9a-f]{4})/i;
const VENDOR_FIREFOX = /^([0-9a-f]{4})-[0-9a-f]{4}-/i;

export function gamepadType(id: string): number {
  const v = (VENDOR_CHROME.exec(id) ?? VENDOR_FIREFOX.exec(id))?.[1].toLowerCase();
  return v === "045e" ? GamepadType.Xbox : v === "054c" ? GamepadType.PlayStation
    : v === "057e" ? GamepadType.Nintendo : GamepadType.Unknown;
}

/** 顯示用的名稱：去掉廠商與產品代碼 */
export function gamepadName(id: string): string {
  return id.replace(VENDOR_FIREFOX, "").replace(/\s*\([^()]*(?:vendor:|gamepad)[^()]*\)\s*$/i, "").trim() || id;
}

export function gamepadActuator(p: Gamepad | null | undefined): Actuator | null {
  const a = (p as { vibrationActuator?: Actuator | null } | null | undefined)?.vibrationActuator;
  return a && typeof a.playEffect === "function" ? a : null;
}

function arrival(slot: number, p: Gamepad): Uint8Array {
  const act = gamepadActuator(p);
  let caps: number = GamepadCap.AnalogTriggers;
  if (canPlay(act, "dual-rumble")) caps |= GamepadCap.Rumble;
  if (canPlay(act, "trigger-rumble")) caps |= GamepadCap.TriggerRumble;
  const buttons = FLAGS.reduce((m, f, i) => (i < p.buttons.length ? m | f : m), 0);
  return buildGamepadArrival({ id: slot, type: gamepadType(p.id), caps, buttons });
}

interface Slot {
  /** Gamepad.index；拔掉之後留著，接回來時對得上 */
  index: number;
  id: string;
  connected: boolean;
  /** 這一條連線已經送過「手把接上」 */
  announced: boolean;
  lastSent: string;
  lastAt: number;
}

export interface PadInfo {
  /** 送給主機的編號；配置不認得、或超過 4 支的是 null */
  slot: number | null;
  index: number;
  name: string;
  standard: boolean;
  canRumble: boolean;
}

export interface GamepadHost {
  getGamepads?(): (Gamepad | null)[];
  now?(): number;
  /** 接著的手把有增減 */
  changed?(): void;
  /** 有人在操作手把（每秒的補送不算） */
  activity?(): void;
}

export class GamepadManager {
  private readonly slots: (Slot | null)[] = [null, null, null, null];
  private send: ((bytes: Uint8Array) => void) | null = null;
  private active = true;
  private seen = "";
  /** 對調 A/B 與 X/Y */
  swap = false;

  constructor(private readonly host: GamepadHost = {}) {}

  /** 連線可以送輸入了。每一支重新送「手把接上」 */
  attach(send: (bytes: Uint8Array) => void): void {
    this.detach();
    this.send = send;
    this.poll();
  }

  /** 連線沒了：編號留著，下次 attach 時重新送接上 */
  detach(): void {
    this.send = null;
    for (const s of this.slots) if (s) s.announced = false;
  }

  /** 分頁在前景而且有焦點才送實際狀態；離開時每支立刻送一則全 0 */
  setActive(v: boolean): void {
    if (v === this.active) return;
    this.active = v;
    if (v) return;
    for (const s of this.slots) if (s?.connected && s.announced) this.report(s, ZERO, true);
  }

  /** 每 4 ms 一次。沒有連線時也讀，讓介面看得到接了哪些手把 */
  poll(): void {
    const pads = this.read();
    const usable = pads.filter((p) => p.mapping === "standard");
    const gone = this.slots.filter((s): s is Slot => !!s?.connected
      && !usable.some((p) => p.index === s.index && p.id === s.id));
    for (const s of gone) s.connected = false;
    for (const s of gone) {
      if (s.announced) this.report(s, ZERO, true);
      s.announced = false;
    }
    for (const p of usable) {
      if (!this.slots.some((s) => s?.connected && s.index === p.index)) this.assign(p);
    }
    this.sendAll(usable);
    const seen = pads.map((p) => `${p.index}:${p.id}`).join("|");
    if (seen !== this.seen) {
      this.seen = seen;
      this.host.changed?.();
    }
  }

  private sendAll(usable: Gamepad[]): void {
    if (!this.send) return;
    const on = this.slots.flatMap((s) => {
      const p = s?.connected ? usable.find((x) => x.index === s.index) : undefined;
      return s && p ? [{ s, p }] : [];
    });
    for (const { s, p } of on) {
      if (s.announced) continue;
      s.announced = true;
      s.lastSent = "";
      this.send(arrival(this.slots.indexOf(s), p));
    }
    for (const { s, p } of on) this.report(s, this.active ? readPad(p, this.swap) : ZERO, false);
  }

  list(): PadInfo[] {
    return this.read().map((p) => {
      const slot = this.slots.findIndex((s) => s?.connected && s.index === p.index);
      const standard = p.mapping === "standard";
      return {
        slot: standard && slot >= 0 ? slot : null, index: p.index, name: gamepadName(p.id), standard,
        canRumble: canPlay(gamepadActuator(p), "dual-rumble"),
      };
    });
  }

  /** 震動用：每次都要重新跟瀏覽器拿，手上的 Gamepad 可能是舊的快照 */
  actuator(slot: number): Actuator | null {
    const s = this.slots[slot];
    return s?.connected ? gamepadActuator(this.read().find((p) => p.index === s.index)) : null;
  }

  private read(): Gamepad[] {
    try {
      const all = this.host.getGamepads ? this.host.getGamepads() : navigator.getGamepads();
      return Array.from(all).filter((p): p is Gamepad => !!p && p.connected);
    } catch {
      return [];                       // 沒有 Gamepad API，或被權限政策擋住
    }
  }

  /** 同一個 index 用原來的編號；否則找沒用過的，再來才用已經拔掉的 */
  private assign(p: Gamepad): void {
    let i = this.slots.findIndex((s) => s?.index === p.index);
    if (i < 0) i = this.slots.indexOf(null);
    if (i < 0) i = this.slots.findIndex((s) => !s!.connected);
    if (i >= 0) this.slots[i] = { index: p.index, id: p.id, connected: true, announced: false, lastSent: "", lastAt: 0 };
  }

  private report(s: Slot, v: Readonly<PadValues>, force: boolean): void {
    const mask = this.slots.reduce((m, x, i) => (x?.connected ? m | (1 << i) : m), 0);
    const r: PadReport = { id: this.slots.indexOf(s), mask, ...v };
    // 只比這一支自己的值：接著哪些手把由接上或拔掉的那一則帶出去
    const key = `${r.buttons},${r.lt},${r.rt},${r.lx},${r.ly},${r.rx},${r.ry}`;
    const t = this.host.now?.() ?? performance.now();
    if (!force && key === s.lastSent && t - s.lastAt < RESEND_MS) return;
    if (!force && s.lastSent && key !== s.lastSent) this.host.activity?.();
    s.lastSent = key;
    s.lastAt = t;
    this.send?.(buildGamepadState(r));
  }
}
