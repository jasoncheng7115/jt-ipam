/**
 * 播放緩衝（規格 6.5）：環形緩衝區，在 AudioWorklet 裡執行，所以不可以用到 window、document 或其他模組。
 *
 * - 累積到目標（40 ms）才出聲；用完就輸出靜音並重新累積
 * - 10 秒內用完 3 次：這條線路不夠穩，目標加 20 ms，最多 100 ms
 * - 超過目標加 80 ms：丟掉最舊的回到目標，不然延遲會一直累積
 * - 每次重新出聲都淡入 5 ms，避免爆音
 */
const TARGET_MS = 40;
const TARGET_STEP_MS = 20;
const TARGET_MAX_MS = 100;
const EXCESS_MS = 80;
const FADE_MS = 5;
const UNDERRUN_LIMIT = 3;
const UNDERRUN_SPAN_S = 10;

export class AudioRing {
  private readonly buf: Float32Array[];
  private readonly cap: number;
  private readAt = 0;
  private count = 0;
  private filling = true;
  /** 淡入還剩幾個取樣 */
  private fade = 0;
  private readonly fadeLen: number;
  /** 已經輸出的取樣數，當作時鐘 */
  private clock = 0;
  private underruns: number[] = [];
  targetMs = TARGET_MS;

  constructor(channels: number, private readonly rate: number) {
    this.cap = this.frames(TARGET_MAX_MS + EXCESS_MS) + 1;
    this.buf = Array.from({ length: Math.max(1, channels) }, () => new Float32Array(this.cap));
    this.fadeLen = this.frames(FADE_MS);
  }

  get bufferedMs(): number { return this.count / this.rate * 1000; }

  /** 每個聲道一個陣列，長度相同 */
  push(chans: readonly Float32Array[]): void {
    const n = chans[0]?.length ?? 0;
    if (!n) return;
    const target = this.frames(this.targetMs);
    const over = this.count + n > target + this.frames(EXCESS_MS);
    // 只留最新的 target 個取樣：先丟緩衝裡的，不夠再丟這一批前面的
    const drop = over ? this.count + n - target : 0;
    const fromBuf = Math.min(drop, this.count);
    this.readAt = (this.readAt + fromBuf) % this.cap;
    this.count -= fromBuf;
    const skip = drop - fromBuf;
    const at = (this.readAt + this.count) % this.cap;
    const size = n - skip;
    this.buf.forEach((b, c) => {
      const src = chans[c] ?? chans[0];
      const head = Math.min(size, this.cap - at);
      b.set(src.subarray(skip, skip + head), at);
      b.set(src.subarray(skip + head, n), 0);
    });
    this.count += size;
    if (over) this.fade = this.fadeLen;
  }

  /** 填滿 out；不夠的部分是靜音 */
  pull(out: readonly Float32Array[]): void {
    const n = out[0]?.length ?? 0;
    this.clock += n;
    if (this.filling && this.count >= this.frames(this.targetMs)) {
      this.filling = false;
      this.fade = this.fadeLen;
    }
    const take = this.filling ? 0 : Math.min(n, this.count);
    out.forEach((o, c) => {
      const b = this.buf[Math.min(c, this.buf.length - 1)];
      for (let i = 0; i < take; i++) {
        const left = this.fade - i;
        const v = b[(this.readAt + i) % this.cap];
        o[i] = left > 0 ? v * (1 - left / this.fadeLen) : v;
      }
      o.fill(0, take);
    });
    this.readAt = (this.readAt + take) % this.cap;
    this.count -= take;
    this.fade = Math.max(0, this.fade - take);
    if (!this.filling && take < n) this.ranDry();
  }

  private ranDry(): void {
    this.filling = true;
    this.underruns = this.underruns.filter((t) => this.clock - t < UNDERRUN_SPAN_S * this.rate);
    this.underruns.push(this.clock);
    if (this.underruns.length < UNDERRUN_LIMIT) return;
    this.underruns = [];
    this.targetMs = Math.min(TARGET_MAX_MS, this.targetMs + TARGET_STEP_MS);
  }

  private frames(msec: number): number { return Math.round(this.rate * msec / 1000); }
}
