/**
 * 手把震動（規格 4.7）。主機只在強度改變時送一則，強度一直維持到下一則，所以播完之前要重新播放，
 * 直到收到兩個 0。10 秒沒有新的指令就停，避免斷線之後一直震。
 */
export interface Actuator {
  effects?: readonly string[];
  playEffect(type: string, params?: GamepadEffectParameters): Promise<string>;
  reset?(): Promise<string>;
}

const EFFECT_MS = 1000;
const RENEW_MS = 800;
const HOLD_MS = 10_000;

/** 沒有列出 effects 的瀏覽器只當成有 dual-rumble */
export function canPlay(a: Actuator | null, type: "dual-rumble" | "trigger-rumble"): boolean {
  if (!a) return false;
  return a.effects ? a.effects.includes(type) : type === "dual-rumble";
}

interface State { low: number; high: number; left: number; right: number; commandAt: number; playedAt: number }

export class RumbleController {
  private readonly pads = new Map<number, State>();
  private enabled = true;

  constructor(
    private readonly actuator: (slot: number) => Actuator | null,
    private readonly now: () => number = () => performance.now(),
  ) {}

  /** 0x010b：低頻、高頻，0 到 65535 */
  dual(slot: number, low: number, high: number): void {
    this.command(slot, (s) => { s.low = low / 65535; s.high = high / 65535; });
  }

  /** 0x5500：左、右扳機。不支援就忽略 */
  trigger(slot: number, left: number, right: number): void {
    if (!canPlay(this.actuator(slot), "trigger-rumble")) return;
    this.command(slot, (s) => { s.left = left / 65535; s.right = right / 65535; });
  }

  /** 工具列的「測試震動」 */
  test(slot: number): void {
    this.play(slot, { low: 0.8, high: 0.8, left: 0, right: 0 }, 400);
  }

  setEnabled(v: boolean): void {
    this.enabled = v;
    if (!v) this.stopAll();
  }

  /** 定期呼叫：快播完的重新播放、太久沒有指令的停掉 */
  tick(): void {
    const t = this.now();
    for (const [slot, s] of this.pads) {
      if (t - s.commandAt >= HOLD_MS) this.stop(slot);
      else if (t - s.playedAt >= RENEW_MS) { s.playedAt = t; this.play(slot, s, EFFECT_MS); }
    }
  }

  stopAll(): void {
    for (const slot of [...this.pads.keys()]) this.stop(slot);
  }

  private command(slot: number, set: (s: State) => void): void {
    if (!this.enabled || !this.actuator(slot)) return;
    const t = this.now();
    const s = this.pads.get(slot) ?? { low: 0, high: 0, left: 0, right: 0, commandAt: t, playedAt: t };
    set(s);
    if (!s.low && !s.high && !s.left && !s.right) {
      if (this.pads.has(slot)) this.stop(slot);
      return;
    }
    s.commandAt = t;
    s.playedAt = t;
    this.pads.set(slot, s);
    this.play(slot, s, EFFECT_MS);
  }

  private play(slot: number, s: Pick<State, "low" | "high" | "left" | "right">, duration: number): void {
    const a = this.actuator(slot);
    if (!a) return;
    const base = { startDelay: 0, duration, strongMagnitude: s.low, weakMagnitude: s.high };
    // 兩種效果會互相蓋掉，有扳機震動時用一種把四個值一起送
    const p = s.left || s.right
      ? a.playEffect("trigger-rumble", { ...base, leftTrigger: s.left, rightTrigger: s.right } as GamepadEffectParameters)
      : a.playEffect("dual-rumble", base);
    Promise.resolve(p).catch(() => { /* 手把剛拔掉等 */ });
  }

  private stop(slot: number): void {
    this.pads.delete(slot);
    const a = this.actuator(slot);
    if (!a) return;
    // 有些瀏覽器沒有 reset()：播一個 0 強度的蓋過去
    Promise.resolve(a.reset ? a.reset() : a.playEffect("dual-rumble", {
      startDelay: 0, duration: 1, strongMagnitude: 0, weakMagnitude: 0,
    })).catch(() => { /* 同上 */ });
  }
}
