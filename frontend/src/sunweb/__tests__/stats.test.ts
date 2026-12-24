import { describe, expect, it } from "vitest";
import { CongestionDetector, DelayTracker, StreamStats } from "../stats";

describe("5.1 統計", () => {
  it("只算過去 1 秒：更新率、位元率、解碼時間", () => {
    const s = new StreamStats();
    for (let i = 0; i < 120; i++) {
      const t = i * 1000 / 60;
      s.received(t, 1250);
      s.decoded(t, i < 60 ? 100 : 4);
      s.painted(t);
    }
    const r = s.snapshot(1999);
    expect(r.fps).toBe(60);
    expect(r.kbps).toBe(600);
    expect(r.decodeMs).toBe(4);
    expect(s.snapshot(9000)).toMatchObject({ fps: 0, kbps: 0, decodeMs: 0 });
  });
});

describe("5.2 額外延遲", () => {
  it("減去過去 30 秒的最小值，取過去 2 秒的中位數", () => {
    const d = new DelayTracker(1e6 / 60);
    for (let i = 0; i < 60; i++) d.push(5000 + i * 16 + 3, i * 16_000);
    expect(d.value(5963)).toBe(0);
    // 之後每張多 40 ms，夾雜幾個突波
    let now = 0;
    for (let i = 60; i < 260; i++) { now = 5003 + i * 16 + (i % 10 === 0 ? 900 : 40); d.push(now, i * 16_000); }
    expect(d.value(now)).toBe(40);
  });
  it("30 秒前的最小值會過期", () => {
    const d = new DelayTracker(1e6 / 60);
    d.push(1000, 0);
    let now = 0;
    for (let i = 1; i <= 40 * 60; i++) { now = 1000 + i * 1000 / 60 + 200; d.push(now, i * 1e6 / 60); }
    expect(d.value(now)).toBeCloseTo(0, 5);
  });
  it("沒有資料時是 0；重設後重新起算", () => {
    const d = new DelayTracker(1e6 / 60);
    expect(d.value(0)).toBe(0);
    d.push(1000, 0);
    d.push(1100, 0);
    d.reset();
    d.push(5000, 0);
    expect(d.value(5000)).toBe(0);
  });
});

describe("5.2 靜止畫面的重複畫格不算延遲", () => {
  /**
   * 扮演主機與線路。靜止時每 2 個畫格間隔重送上一張，時間戳照排程給：比真正送出的時間早一個重送間隔。
   * delay 是線路真正多出來的延遲；first 是第一張重送的時間戳與上一張差多少（實際值不明，都要能處理）。
   */
  class Rig {
    t = 1000;
    private us = 0;
    private last = 0;
    private n = 0;
    readonly d: DelayTracker;
    readonly c = new CongestionDetector(0);
    firedAt: number | null = null;
    seen: { t: number; v: number; delay: number }[] = [];
    delay: (t: number) => number = () => 0;
    constructor(private readonly fps: number, private readonly first = 0) { this.d = new DelayTracker(1e6 / fps); }
    private send(stampMs: number) {
      this.us = Math.max(this.us, Math.round(stampMs * 1000));
      const jitter = [0, 2, 1, 3, 0.5, 2.5][this.n++ % 6];
      const at = Math.max(this.last, this.t + 5 + jitter + this.delay(this.t));
      this.last = at;
      this.d.push(at, this.us);
    }
    /** 每秒看一次，和播放器一樣 */
    private tick(before: number) {
      if (Math.floor(before / 1000) === Math.floor(this.t / 1000)) return;
      const v = this.d.value(this.last);
      this.seen.push({ t: this.t, v, delay: this.delay(this.t) });
      const sec = Math.floor(this.t / 1000) * 1000;     // 判斷要整整 5 秒，用整秒才不會差一次
      if (this.c.check(sec, v) === "delay") this.firedAt ??= sec;
    }
    /** 每一張都是真的擷取。every 是幾個畫格間隔一張 */
    moving(ms: number, every = 1) {
      for (const end = this.t + ms; this.t < end;) {
        const b = this.t;
        this.t += every * 1000 / this.fps;
        this.send(this.t);
        this.tick(b);
      }
      return this;
    }
    /** blink：每隔多久畫面動一下（例如游標閃爍） */
    still(ms: number, blink = Infinity) {
      const gap = 2000 / this.fps;
      let stamp = this.t - gap + this.first;
      let next = this.t + blink;
      for (const end = this.t + ms; this.t < end;) {
        const b = this.t;
        if (this.t + gap > next) {
          this.t = next;
          this.send(this.t);
          stamp = this.t - gap + this.first;
          next += blink;
        } else {
          this.t += gap;
          stamp += gap;
          this.send(stamp);
        }
        this.tick(b);
      }
      return this;
    }
    /** 某個時間之後，顯示的值與真正的延遲差多少 */
    errors(from: number) { return this.seen.filter((s) => s.t >= from).map((s) => s.v - s.delay); }
  }
  const worst = (e: number[]) => Math.max(...e.map(Math.abs));

  it.each([[60, 0], [60, 3], [120, 0], [30, 0]])("%i fps（第一張差 %i ms）：靜止和動的時候一樣小", (fps, first) => {
    for (const blink of [Infinity, 530, 1000, 47]) {
      const r = new Rig(fps, first).moving(5000).still(100_000, blink).moving(3000).still(20_000, blink);
      expect(r.seen.length).toBeGreaterThan(100);
      expect(worst(r.errors(0)), `blink ${blink}`).toBeLessThan(6);
    }
  });
  it("一開始就是靜止的：動過一次之後，很快就回到很小的值", () => {
    const r = new Rig(60).still(10_000);
    expect(worst(r.errors(0))).toBeLessThan(6);
    r.moving(500).still(20_000);
    expect(worst(r.errors(13_500))).toBeLessThan(6);
  });
  it("靜止時線路真的變慢：照實顯示，和動的時候同時判定壅塞", () => {
    const grow = (t: number) => Math.min(400, Math.max(0, (t - 20_500) / 20));
    const run = (go: (r: Rig) => void) => { const r = new Rig(60); r.delay = grow; go(r.moving(5000)); return r; };
    const m = run((r) => r.moving(40_000));
    expect(m.firedAt).not.toBeNull();
    for (const blink of [Infinity, 530]) {
      const s = run((r) => r.still(40_000, blink));
      expect(s.firedAt).toBe(m.firedAt);
      // 中位數落後 1 秒左右，那段時間增加 50 ms；和動的時候比就看不到這個落差
      for (let i = 0; i < Math.min(s.seen.length, m.seen.length); i++) {
        expect(Math.abs(s.seen[i].v - m.seen[i].v), `${blink} ${s.seen[i].t}`).toBeLessThan(10);
      }
    }
  });
  it("剛超過、剛好不到 150 ms：靜止時的界線和動的時候一樣", () => {
    for (const [extra, bad] of [[160, true], [140, false]] as const) {
      const r = new Rig(60);
      r.delay = (t) => (t > 20_000 ? extra : 0);
      r.moving(10_000).still(35_000, 530);
      expect(r.firedAt !== null, `${extra}`).toBe(bad);
    }
  });
  it("壅塞中才變成靜止：不會把真的延遲藏起來，線路恢復後回到很小的值", () => {
    const r = new Rig(60);
    r.delay = (t) => (t > 10_000 && t < 30_000 ? 200 : 0);
    r.moving(15_000).still(35_000, 530);
    expect(r.firedAt).not.toBeNull();
    expect(Math.min(...r.errors(0).slice(12))).toBeGreaterThan(-10);
    expect(worst(r.errors(33_000))).toBeLessThan(6);
  });
  it("內容本身就是一半的更新率（例如影片）：那是真的擷取，不扣", () => {
    const r = new Rig(60);
    r.delay = (t) => Math.min(200, Math.max(0, (t - 8000) / 50));
    r.moving(5000).moving(20_000, 2);
    expect(Math.min(...r.errors(0))).toBeGreaterThan(-25);      // 只有中位數落後的 20 ms 左右
    expect(r.firedAt).not.toBeNull();
    const j = new Rig(60);
    j.delay = (t) => (t > 10_000 ? 200 : 0);
    j.moving(5000).moving(15_000, 2);
    expect(worst(j.errors(13_000))).toBeLessThan(6);
    // 延遲剛好多了一個重送間隔左右，看起來和重送最像；中間掉一張也不可以認錯
    const k = new Rig(60);
    k.delay = (t) => (t > 10_000 ? 34 : 0);
    k.moving(5000).moving(7000, 2).moving(60, 4).moving(8000, 2);
    expect(worst(k.errors(13_000))).toBeLessThan(6);
  });
});

describe("5.2 壅塞判斷", () => {
  it("額外延遲超過 150 ms 要持續 5 秒才算", () => {
    const c = new CongestionDetector(0);
    expect(c.check(10_000, 151)).toBeNull();
    expect(c.check(14_900, 300)).toBeNull();
    expect(c.check(15_000, 300)).toBe("delay");
    expect(c.check(16_000, 150)).toBeNull();
    expect(c.check(17_000, 151)).toBeNull();
    expect(c.check(21_000, 100)).toBeNull();
  });
  it("20 秒內 6 個不是自己要求的關鍵畫格", () => {
    const c = new CongestionDetector(0);
    for (const t of [6000, 9000, 12_000, 15_000, 18_000]) c.keyframe(t);
    expect(c.check(18_000, 0)).toBeNull();
    c.keyframe(25_900);
    expect(c.check(25_900, 0)).toBe("keyframes");
    expect(c.check(26_100, 0)).toBeNull();
  });
  it("超過 20 秒的不累計", () => {
    const c = new CongestionDetector(0);
    for (const t of [6000, 10_000, 14_000, 18_000, 22_000, 26_100]) c.keyframe(t);
    expect(c.check(26_100, 0)).toBeNull();
  });
  it("連線後前 5 秒不計", () => {
    const c = new CongestionDetector(1000);
    for (const t of [1100, 3000, 5999, 6001, 6100, 6200, 6300, 6400]) c.keyframe(t);
    expect(c.check(6400, 0)).toBeNull();
    c.keyframe(6500);
    expect(c.check(6500, 0)).toBe("keyframes");
  });
  it("自己要求後 2 秒內的第一個不算，第二個算，超過 2 秒的算", () => {
    const c = new CongestionDetector(0);
    c.requested(10_000); c.keyframe(10_300);
    c.requested(11_300); c.keyframe(11_500);
    c.requested(12_500); c.keyframe(12_700);
    expect(c.check(12_700, 0)).toBeNull();
    // 沒有新的要求
    for (const t of [12_800, 12_820, 12_840, 12_860, 12_880]) c.keyframe(t);
    expect(c.check(12_900, 0)).toBeNull();
    c.requested(13_000); c.keyframe(15_001);   // 逾時才來
    expect(c.check(15_001, 0)).toBe("keyframes");
  });
  it("靜止桌面（約 28 fps、間隔不均）不誤報", () => {
    const c = new CongestionDetector(0);
    const d = new DelayTracker(1e6 / 60);
    let us = 0;
    for (let i = 0; i < 28 * 60; i++) {
      us += i % 3 === 0 ? 50_000 : 28_000;
      const now = 5000 + us / 1000 + (i % 7);
      d.push(now, us);
      expect(c.check(now, d.value(now))).toBeNull();
    }
  });
});
