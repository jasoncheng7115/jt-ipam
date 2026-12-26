/**
 * 統計與壅塞判斷（規格 5.1、5.2）。時間一律由呼叫端給（毫秒），這裡不讀時鐘。
 *
 * 更新率低不代表有問題：桌面靜止時主機本來就會少送畫格。判斷壅塞只看「額外延遲」與「Gateway 丟過畫格」兩件事。
 */
const SECOND = 1000;

/** 過去一段時間的數值；只保留還用得到的 */
class SlidingWindow {
  private at: number[] = [];
  private v: number[] = [];
  constructor(private readonly spanMs: number) {}
  add(now: number, value: number): void {
    this.at.push(now);
    this.v.push(value);
    this.trim(now);
  }
  values(now: number): number[] {
    this.trim(now);
    return this.v;
  }
  clear(): void { this.at = []; this.v = []; }
  private trim(now: number): void {
    let n = 0;
    while (n < this.at.length && now - this.at[n] >= this.spanMs) n++;
    if (n > 0) { this.at.splice(0, n); this.v.splice(0, n); }
  }
}

export class StreamStats {
  private readonly bytes = new SlidingWindow(SECOND);
  private readonly decode = new SlidingWindow(SECOND);
  private readonly paints = new SlidingWindow(SECOND);

  received(now: number, byteLength: number): void { this.bytes.add(now, byteLength); }
  decoded(now: number, ms: number): void { this.decode.add(now, ms); }
  painted(now: number): void { this.paints.add(now, 1); }

  snapshot(now: number): { fps: number; kbps: number; decodeMs: number } {
    const sum = (a: number[]) => a.reduce((x, y) => x + y, 0);
    const d = this.decode.values(now);
    return {
      fps: this.paints.values(now).length,
      kbps: Math.round(sum(this.bytes.values(now)) * 8 / 1000),
      decodeMs: d.length ? Math.round(sum(d) / d.length * 10) / 10 : 0,
    };
  }
}

const BASE_SPAN_MS = 30_000;
const DELAY_SPAN_MS = 2_000;

/**
 * 5.2：到達時間減連續時間戳，與過去 30 秒的最小值相比多了多少。不是端到端延遲。
 *
 * 畫面沒有變化時，主機每隔 2 個畫格間隔重送上一張，時間戳依排程而不是擷取時間，每一張看起來都晚了一個重送間隔，
 * 那不是線路造成的，要扣掉。只看間隔分不出「重送」和「本來就只有一半更新率的影片」，所以兩個條件都要成立：
 *
 * - 時間戳的間隔像重送：等於重送間隔（或幾倍，中間掉過畫格），或短到不可能是另一次擷取（重送的第一張）
 * - 這一段開始時就比基準晚了差不多一個重送間隔。影片會先出現在基準附近，之後線路變慢也不會被扣
 *
 * 認定之後一律只扣一個重送間隔，所以靜止時線路真的變慢還是看得到。一段剛開始、延遲已經很大而無法判斷時，沿用上一段的結果。
 */
export class DelayTracker {
  /** 遞增的單調佇列：第一個就是範圍內的最小值，不必每次掃 30 秒的資料 */
  private mins: { at: number; v: number }[] = [];
  private readonly recent = new SlidingWindow(DELAY_SPAN_MS);
  /** 重送間隔（毫秒） */
  private readonly gapMs: number;
  private lastUs: number | null = null;
  /** 間隔像重送的畫格，目前認定是重送 */
  private repeating = false;
  /** 這一段出現過基準附近的畫格，所以是真的擷取 */
  private captured = false;

  /** frameUs：要求的更新率一個畫格的間隔（微秒） */
  constructor(frameUs: number) { this.gapMs = 2 * frameUs / 1000; }

  /** 回傳這一張比最順的時候晚多少（毫秒，已扣掉重送間隔） */
  push(now: number, us: number): number {
    const raw = now - us / 1000;
    this.expire(now);
    const base = this.mins.length ? this.mins[0].v : raw;
    let v = raw;
    if (this.isRepeat(us, raw - base)) {
      v = raw - this.gapMs;
      // 靜止再久，基準也留在真的擷取的位置；扣過的值不可以把基準往下拉
      this.addMin(now, Math.max(v, base));
    } else this.addMin(now, raw);
    this.recent.add(now, v);
    return Math.max(0, v - this.mins[0].v);
  }

  /** 過去 2 秒的中位數（毫秒）；沒有資料時是 0 */
  value(now: number): number {
    this.expire(now);
    const a = [...this.recent.values(now)].sort((x, y) => x - y);
    if (!a.length || !this.mins.length) return 0;
    const mid = a.length >> 1;
    const median = a.length % 2 ? a[mid] : (a[mid - 1] + a[mid]) / 2;
    return Math.max(0, median - this.mins[0].v);
  }

  /** 時間戳不連續時（2.1）重新起算 */
  reset(): void {
    this.mins = [];
    this.recent.clear();
    this.lastUs = null;
    this.repeating = this.captured = false;
  }

  /** excess：比基準晚多少（毫秒） */
  private isRepeat(us: number, excess: number): boolean {
    const step = this.lastUs === null ? null : (us - this.lastUs) / 1000 / this.gapMs;
    this.lastUs = us;
    const first = step !== null && step < 0.25;      // 不到半個畫格間隔
    const n = step === null ? 0 : Math.round(step);  // 2 以上是中間掉了幾張
    const even = step !== null && n >= 1 && n <= 4 && Math.abs(step - n) <= 0.15;
    if (first || !even) this.captured = false;       // 新的一段
    if (!first && !even) return false;
    const late = excess / this.gapMs;
    if (late < 0.6) {
      this.captured = true;
      this.repeating = false;
    } else if (late >= 0.7 && late <= 1.4 && !this.captured) this.repeating = true;
    return this.repeating;
  }

  private addMin(at: number, v: number): void {
    while (this.mins.length && this.mins[this.mins.length - 1].v >= v) this.mins.pop();
    this.mins.push({ at, v });
  }

  private expire(now: number): void {
    while (this.mins.length > 1 && now - this.mins[0].at >= BASE_SPAN_MS) this.mins.shift();
  }
}

const DELAY_LIMIT_MS = 150;
const DELAY_HOLD_MS = 5_000;
/** 門檻放寬過：伺服器或瀏覽器一時忙碌也會丟幾格，為此重新連線比偶爾跳一格更干擾 */
const KEYFRAME_LIMIT = 6;
const KEYFRAME_SPAN_MS = 20_000;
const OWN_KEYFRAME_MS = 2_000;
const WARMUP_MS = 5_000;

export type CongestionReason = "delay" | "keyframes";

export class CongestionDetector {
  private overSince: number | null = null;
  private lastRequest: number | null = null;
  private readonly forced = new SlidingWindow(KEYFRAME_SPAN_MS);

  constructor(private readonly startedAt: number) {}

  /** 播放器送出了關鍵畫格的要求 */
  requested(now: number): void { this.lastRequest = now; }

  /** 收到一個關鍵畫格：不是自己要的，表示 Gateway 丟過畫格 */
  keyframe(now: number): void {
    const own = this.lastRequest !== null && now - this.lastRequest <= OWN_KEYFRAME_MS;
    this.lastRequest = null;
    if (!own && now - this.startedAt >= WARMUP_MS) this.forced.add(now, 1);
  }

  check(now: number, delayMs: number): CongestionReason | null {
    if (delayMs > DELAY_LIMIT_MS) this.overSince ??= now;
    else this.overSince = null;
    if (this.overSince !== null && now - this.overSince >= DELAY_HOLD_MS) return "delay";
    return this.forced.values(now).length >= KEYFRAME_LIMIT ? "keyframes" : null;
  }
}
