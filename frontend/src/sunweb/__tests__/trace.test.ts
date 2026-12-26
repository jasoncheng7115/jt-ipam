import { describe, expect, it } from "vitest";
import { parseText, type TraceInfo } from "../protocol";
import { HISTORY_MS, LatencyTrace, mergeCells, type TraceCell, type Verdict } from "../trace";

const FPS = 60;
const T = 1000 / FPS;
/** 三台機器的時鐘起點都不同，只能相減 */
const PC0 = 777_000;
const SRV0 = -5_000;

interface Shot {
  /** PC 擷取的時間（瀏覽器時鐘，不含時鐘差） */
  t: number;
  /** 每一段實際花多久 */
  up?: number; srv?: number; down?: number; decode?: number | null; paint?: number | null;
}
interface TraceOpt { audio?: [number, number | null]; rtt?: number | null; lag?: number }

/** 照時間順序把事件餵給 LatencyTrace；每 250 ms 看一次結論，和面板一樣 */
class Sim {
  readonly tr = new LatencyTrace();
  private ev: { at: number; n: number; f: () => void }[] = [];
  private n = 0;
  seen: { at: number; v: Verdict }[] = [];
  constructor(readonly start = 10_000, fps = FPS) { this.tr.begin(start, fps); }
  at(at: number, f: () => void) { this.ev.push({ at, n: this.n++, f }); return this; }
  frame(s: Shot) {
    const raw = Math.round((s.t + PC0) * 1000) % 2 ** 32;
    const us = Math.round((s.t - this.start) * 1000);
    const recv = s.t + 2 + (s.up ?? 0);
    const sent = recv + (s.srv ?? 0.3);
    const got = sent + 3 + (s.down ?? 0);
    const done = got + (s.decode ?? 4);
    this.at(got, () => this.tr.arrived(got, raw, us, false));
    if (s.decode !== null) this.at(done, () => this.tr.decoded(done, us));
    if (s.decode !== null && s.paint !== null) this.at(done + (s.paint ?? 1), () => this.tr.painted(done + (s.paint ?? 1), us));
    this.sent.push({ sent, row: [raw, recv + SRV0, sent + SRV0] });
    return this;
  }
  private sent: { sent: number; row: [number, number, number] }[] = [];
  /** 一段順的畫面 */
  moving(from: number, to: number, patch: (t: number) => Partial<Shot> = () => ({}), every = T) {
    for (let t = from; t < to; t += every) this.frame({ t, ...patch(t) });
    return this;
  }
  /** 每 0.5 秒一則，內容是那段時間交出去的畫格 */
  traces(to: number, opt: (t: number) => TraceOpt = () => ({}), from = this.start) {
    for (let t = from + 500; t <= to; t += 500) this.trace(t, t + 3, opt(t));
    return this;
  }
  /** 伺服器在 a 整理好的那一則，瀏覽器在 at 處理 */
  trace(a: number, at: number, opt: TraceOpt = {}) {
    return this.at(at, () => {
      const mine = this.sent.filter((s) => s.sent > a - 500 && s.sent <= a).sort((x, y) => x.sent - y.sent);
      this.tr.server(at, info({ frames: mine.map((s) => s.row), ...opt }));
    });
  }
  pulses(to: number, late: (t: number) => number = () => 0) {
    let end = 0;
    for (let t = this.start; t < to; t += 50) {
      if (t < end) continue;                     // 上一次晚到還沒輪到，這幾次就不會再各來一次
      const x = end = t + late(t);
      this.at(x, () => this.tr.pulse(x));
    }
    return this;
  }
  run(to: number) {
    for (let t = this.start; t <= to; t += 250) this.at(t, () => this.seen.push({ at: t, v: this.tr.snapshot(t).verdict }));
    this.ev.sort((a, b) => a.at - b.at || a.n - b.n).filter((e) => e.at <= to).forEach((e) => e.f());
    this.ev = [];
    return this;
  }
  verdicts(from: number, to = Infinity) { return [...new Set(this.seen.filter((s) => s.at >= from && s.at <= to).map((s) => s.v))]; }
}
const info = (o: Partial<TraceInfo> = {}): TraceInfo =>
  ({ span: 500, frames: [], audio: [100, 6], rtt: 4, lag: 0.5, ...o });
const S = 10_000;
/** 7 秒：前 4 秒順，之後照 patch */
const bad = (patch: Partial<Shot>, opt: TraceOpt = {}) =>
  new Sim().moving(S, S + 4000).moving(S + 4000, S + 8000, () => patch)
    .traces(S + 8000, (t) => (t > S + 4000 ? opt : {})).pulses(S + 8000).run(S + 8000);
const last = (s: Sim) => s.seen[s.seen.length - 1].v;

describe("trace 訊息（5.4）", () => {
  const ok = { t: "trace", span: 500, frames: [[4000000000, 10.0, 12.5]], audio: [100, 5.2], rtt: 1.8, lag: 0.4 };
  it("照欄位解開；rtt 與聲音間隔可以是 null", () => {
    expect(parseText(JSON.stringify(ok))).toEqual(ok);
    expect(parseText(JSON.stringify({ ...ok, rtt: null, audio: [0, null] }))).toMatchObject({ rtt: null, audio: [0, null] });
  });
  it.each([
    ["少 span", { span: undefined }], ["span 是字串", { span: "500" }], ["少 frames", { frames: undefined }],
    ["畫格少一欄", { frames: [[1, 2]] }], ["畫格不是數字", { frames: [[1, 2, "3"]] }], ["frames 不是陣列", { frames: {} }],
    ["少 audio", { audio: undefined }], ["audio 少一欄", { audio: [3] }], ["封包數是 null", { audio: [null, 3] }],
    ["少 rtt", { rtt: undefined }], ["rtt 是布林", { rtt: true }], ["少 lag", { lag: undefined }], ["負的 lag", { lag: -1 }],
  ])("%s：整則忽略", (_n, patch) => {
    expect(parseText(JSON.stringify({ ...ok, ...patch }))).toBeNull();
  });
});

describe("六段的算法", () => {
  const cellWith = (s: Sim, at: number): TraceCell => {
    const c = s.tr.cells(at + 1000, 40).find((x) => x.key === Math.floor(at / 250))!;
    expect(c, "要有這一格").toBeTruthy();
    return c;
  };
  it("每一段各自量到自己的時間", () => {
    // 最慢的那一張各段都不同：PC 到伺服器多 30、伺服器 20、伺服器到瀏覽器多 40、解碼 50、顯示 60
    const s = new Sim().moving(S, S + 2000)
      .frame({ t: S + 2000 + T, up: 30, srv: 20, down: 40, decode: 50, paint: 60 })
      .traces(S + 3000).run(S + 3000);
    const c = cellWith(s, S + 2000 + T + 2 + 30 + 20 + 3 + 40);
    const near = (v: number | null, want: number) => { expect(v).not.toBeNull(); expect(Math.abs(v! - want)).toBeLessThan(0.6); };
    near(c.seg[0], 30); near(c.seg[1], 20);
    near(c.seg[2], 42);                       // 加上最小來回 4 ms 的一半
    near(c.seg[3], 50); near(c.seg[4], 60);
    near(c.total, 202);
  });
  it("PC 出圖是多等的間隔，不算進總延遲", () => {
    const s = new Sim().moving(S, S + 1000).frame({ t: S + 1000 + 200 }).traces(S + 2000).run(S + 2000);
    const c = cellWith(s, S + 1206);
    expect(c.gap!).toBeGreaterThan(180); expect(c.gap!).toBeLessThan(202);
    expect(c.total!).toBeLessThan(12);
  });
  it("時間戳繞回：不會冒出很大的間隔或延遲", () => {
    const tr = new LatencyTrace();
    tr.begin(0, FPS);
    let us = 0;
    for (let i = 0; i < 200; i++) {
      const t = i * T;
      const raw = (2 ** 32 - 1_000_000 + Math.round(t * 1000)) % 2 ** 32;
      us = Math.round(t * 1000);
      tr.arrived(t + 5, raw, us, false);
      tr.decoded(t + 8, us); tr.painted(t + 9, us);
      tr.server(t + 9, info({ frames: [[raw, t + 1, t + 2]] }));
    }
    const cells = tr.cells(200 * T, 14).filter((c) => c.total !== null);
    expect(cells.length).toBeGreaterThan(10);
    for (const c of cells) { expect(c.total!).toBeLessThan(10); expect(c.gap!).toBeLessThan(0.1); }
  });
  it("時間戳不連續：重新起算，不當成卡住", () => {
    const tr = new LatencyTrace();
    tr.begin(0, FPS);
    let us = 0;
    for (let i = 0; i < 240; i++) {
      const t = i * T;
      const jump = i === 120;
      us += i ? T * 1000 : 0;                     // 不連續時只往前加一個畫格，會帶小數
      const raw = Math.round(t * 1000) + (i >= 120 ? 3_000_000_000 : 0);
      tr.arrived(t + 5, raw, us, jump);
      tr.decoded(t + 8, Math.trunc(us)); tr.painted(t + 9, Math.trunc(us));
      tr.server(t + 9, info({ frames: [[raw, t + 1, t + 2]] }));
    }
    for (const c of tr.cells(240 * T, 16)) { expect(c.gap ?? 0).toBeLessThan(1); expect(c.total ?? 0).toBeLessThan(12); }
    expect(tr.snapshot(240 * T).seg[4].now).toBeCloseTo(3, 0);     // 帶小數的時間也對得到解碼完成的那一張
  });
  it("trace 比畫格先到也對得起來；2 秒還沒到就放棄", () => {
    const tr = new LatencyTrace();
    tr.begin(0, FPS);
    tr.arrived(5, 1000, 0, false);
    tr.server(6, info({ frames: [[1000, 1, 2], [2000, 21, 31], [3000, 41, 42]] }));
    tr.arrived(35, 2000, 1000, false);
    expect(tr.cells(35, 1)[0].seg[1]).toBe(10);
    tr.arrived(2100, 3000, 2000, false);
    expect(tr.cells(2100, 1)[0].seg[1]).toBeNull();
  });
  it("同一個時間戳出現兩次：先進先出", () => {
    const tr = new LatencyTrace();
    tr.begin(0, FPS);
    tr.arrived(10, 500, 0, false);
    tr.arrived(300, 500, 0, false);
    tr.server(400, info({ frames: [[500, 5, 6], [500, 290, 297]] }));
    const [a, b] = tr.cells(300, 2);
    expect([a.seg[1], b.seg[1]]).toEqual([1, 7]);
    tr.decoded(302, 0);      // 第一張的解碼結果
    expect(tr.cells(300, 2)[0].seg[3]).toBe(292);
  });
  it("沒有 trace（舊的後端）：自己量得到的還是有，不會一直說順暢以外的話", () => {
    const s = new Sim().moving(S, S + 5000).pulses(S + 5000).run(S + 5000);
    const n = s.tr.snapshot(S + 5000);
    expect(n.seg[4].now).toBeCloseTo(4, 0);
    expect(n.seg[1].now).toBeNull();
    expect(n.rates).toMatchObject({ pc: null, server: null });
    expect(n.rates.browser!).toBeGreaterThan(55);
    expect(last(s)).toBe("smooth");
  });
});

describe("每秒張數", () => {
  it("四站一路比較：在解碼之後少掉的，只有顯示那一站變少", () => {
    let n = 0;
    const s = new Sim().moving(S, S + 6000, () => ({ paint: n++ % 2 ? null : 1 })).traces(S + 6000).run(S + 6000);
    const r = s.tr.snapshot(S + 6000).rates;
    for (const v of [r.pc, r.server, r.browser]) { expect(v!).toBeGreaterThanOrEqual(58); expect(v!).toBeLessThanOrEqual(62); }
    expect(r.shown!).toBeGreaterThanOrEqual(29); expect(r.shown!).toBeLessThanOrEqual(31);
  });
  it("畫面突然整個停住、trace 也斷了：PC 與伺服器那兩站不可以停在舊的數字", () => {
    const s = new Sim().moving(S, S + 5000).traces(S + 5000).run(S + 7000);
    expect(s.tr.snapshot(S + 7000).rates).toEqual({ pc: null, server: null, browser: 0, shown: 0 });
  });
});

describe("結論", () => {
  it("剛連線的前 3 秒是正在收集，之後順暢", () => {
    const s = new Sim().moving(S, S + 6000).traces(S + 6000).pulses(S + 6000).run(S + 6000);
    expect(s.verdicts(S, S + 2999)).toEqual(["collecting"]);
    expect(s.verdicts(S + 3000)).toEqual(["smooth"]);
  });
  it.each<[Verdict, Partial<Shot>, TraceOpt]>([
    ["decode", { decode: 40 }, {}],
    ["paint", { paint: 40 }, {}],
    ["server", {}, { lag: 55 }],
    ["network", {}, { rtt: 90 }],
    ["network", { down: 60 }, {}],
    ["network", { srv: 55 }, {}],
    ["pc", {}, { audio: [80, 65] }],
    ["pc", { up: 60 }, {}],
  ])("%s：%o %o", (want, shot, opt) => { expect(last(bad(shot, opt))).toBe(want); });
  it.each<[Partial<Shot>, TraceOpt]>([
    [{ decode: 30 }, {}], [{ paint: 32 }, {}], [{}, { lag: 45 }], [{}, { rtt: 70 }], [{ down: 45 }, {}], [{ srv: 45 }, {}],
    [{ up: 45 }, {}], [{}, { audio: [90, 55] }],
  ])("差一點點不算：%o %o", (shot, opt) => { expect(last(bad(shot, opt))).toBe("smooth"); });

  it("這台電腦的瀏覽器：計時器晚了", () => {
    const s = new Sim().moving(S, S + 6000).traces(S + 6000).pulses(S + 6000, (t) => (t === S + 5000 ? 49.9 + 60 : 0));
    expect(last(s.run(S + 6000))).toBe("browser");
  });
  it("伺服器到 PC 的來回", () => {
    const s = new Sim().moving(S, S + 6000).traces(S + 6000).at(S + 5500, () => s.tr.hostRtt(S + 5500, 45));
    s.run(S + 6000);
    expect(last(s)).toBe("hostNetwork");
    expect(s.tr.snapshot(S + 6000).extra.hostRtt).toEqual({ value: 45, over: true });
  });
  it("T 是一個畫格的間隔：30 fps 時解碼 60 ms 還不算慢", () => {
    const run = (decode: number) => {
      const s = new Sim(S, 30).moving(S, S + 6000, () => ({ decode }), 1000 / 30).traces(S + 6000).run(S + 6000);
      return last(s);
    };
    expect(run(60)).toBe("smooth");
    expect(run(70)).toBe("decode");
  });
  it("解碼器丟畫格算慢在解碼；是因為一次湧到一堆才丟的不算", () => {
    const slow = new Sim().moving(S, S + 5000).traces(S + 6000);
    for (let i = 0; i < 8; i++) {                // 正常速度送來，卻一直沒有解出來
      const t = S + 5000 + i * T;
      slow.frame({ t, decode: null });
      if (i === 7) slow.at(t + 6, () => slow.tr.dropped(t + 6, "decode", 1));
    }
    slow.run(S + 5300);
    expect(last(slow)).toBe("decode");
    expect(slow.tr.snapshot(S + 5300).seg[4].over).toBe(true);

    // PC 停了 300 ms，之後 18 張在幾毫秒內一起到
    const burst = new Sim().moving(S, S + 5000).traces(S + 6000, (t) => (t > S + 5000 ? { audio: [40, 300] } : {}));
    for (let i = 0; i < 18; i++) {
      const t = S + 5000 + i * T;
      burst.frame({ t, up: 300 - i * T + i * 0.2, decode: i < 6 ? 5 + i * 3 : null });
      if (i >= 6) burst.at(S + 5305.4 + i * 0.2, () => burst.tr.dropped(S + 5305.4 + i * 0.2, "decode", 1));
    }
    // 之後照正常速度來，但還在等關鍵畫格，也要一直丟
    for (let i = 18; i < 24; i++) {
      const t = S + 5010 + i * T;
      burst.frame({ t, decode: null });
      burst.at(t + 5.4, () => burst.tr.dropped(t + 5.4, "decode", 1));
    }
    burst.moving(S + 5010 + 24 * T, S + 6500).run(S + 6200);
    expect(burst.verdicts(S + 3000)).toEqual(["smooth", "pc"]);
    expect(burst.tr.snapshot(S + 6200).extra.dropped).toBe(18);
  });
  it("PC 只產生一半的畫面：不算慢", () => {
    const s = new Sim().moving(S, S + 8000, () => ({}), 2 * T).traces(S + 8000).run(S + 8000);
    expect(s.verdicts(S + 3000)).toEqual(["source"]);
    expect(s.tr.snapshot(S + 8000).seg.some((x) => x.over)).toBe(false);
  });

  it("順序：排前面的先算", () => {
    const run = (from: number) => {
      const s = new Sim();
      const has = (n: number) => n >= from;         // 第 n 條的條件成立
      s.moving(S, S + 3000).moving(S + 3000, S + 7000, () => ({
        decode: has(2) ? 40 : 4, paint: has(3) ? 40 : 1,
      }), 2 * T);
      s.traces(S + 7000, (t) => (t < S + 3000 ? {} : { lag: has(4) ? 60 : 0, rtt: has(5) ? 100 : 4, audio: [80, has(7) ? 90 : 6] }));
      if (has(6)) for (let t = S + 3000; t < S + 7000; t += 1000) s.at(t, () => s.tr.hostRtt(t, 50));
      s.pulses(S + 7000, (t) => (has(1) && t % 1000 === 0 ? 49 + 55 : 0));
      return last(s.run(S + 7000));
    };
    // from 之後的每一條都成立，結論必須是最前面那一條
    expect([1, 2, 3, 4, 5, 6, 7, 8].map(run))
      .toEqual(["browser", "decode", "paint", "server", "network", "hostNetwork", "pc", "source"]);
  });
  it("同一個結論至少維持 1 秒才換", () => {
    const tr = new LatencyTrace();
    tr.begin(0, FPS);
    const at = (t: number) => tr.snapshot(t).verdict;
    tr.server(3000, info());                       // 沒有畫格：PC 沒有送
    expect(at(3000)).toBe("source");
    tr.server(3300, info({ lag: 80 }));
    expect(at(3500)).toBe("source");               // 才顯示 0.5 秒
    expect(at(4000)).toBe("server");
    tr.server(4100, info({ rtt: 200 }));
    expect(at(4999)).toBe("server");
  });

  it("靜止的桌面（重送上一張）：不可以說慢，也不可以把重送間隔當成延遲", () => {
    const s = new Sim().moving(S, S + 5000);
    // 每 2 個畫格間隔重送一張，時間戳照排程：比真正送出的時間早一個重送間隔
    let i = 0;
    for (let t = S + 5000; t < S + 40_000; t += 2 * T) s.frame({ t: t - 2 * T, up: 2 * T + [0, 2, 1, 3][i++ % 4] });
    s.traces(S + 40_000).pulses(S + 40_000).run(S + 40_000);
    expect(s.verdicts(S + 3000).filter((v) => v !== "smooth" && v !== "source")).toEqual([]);
    expect(s.verdicts(S + 9000)).toEqual(["source"]);
    const n = s.tr.snapshot(S + 40_000);
    expect(n.seg[1].now!).toBeLessThan(6);
    expect(n.seg.some((x) => x.over)).toBe(false);
  });

  it("實際案例：PC 載入遊戲吃滿 CPU。聲音在 PC 上一分鐘斷 85 次、更新率掉到 37，伺服器與兩邊線路都正常 → 慢在 PC", () => {
    const s = new Sim().moving(S, S + 4000);
    const every = 60_000 / 85;
    let i = 0;
    let t = S + 4000;
    for (const end = S + 64_000; t < end;) {
      // 有時跟得上，有時一停就是 90 ms：平均約 37 張
      const stall = ((t - S) % every) < 100;
      t += stall ? 90 : T * 1.35 + (i % 3);
      s.frame({ t, up: (i * 7) % 5, decode: 5, paint: 2 });
      i++;
    }
    expect(i / 60).toBeGreaterThan(33); expect(i / 60).toBeLessThan(41);
    s.traces(S + 64_000, (at) => (at <= S + 4000 ? {} : { audio: [93, 70 + (at % 7) * 9], rtt: 4.6, lag: 3 + (at % 5) }))
      .pulses(S + 64_000, (x) => x % 3);
    for (let x = S; x < S + 64_000; x += 1000) s.at(x, () => s.tr.hostRtt(x, 3));
    s.run(S + 64_000);
    expect(s.verdicts(S + 6000)).toEqual(["pc"]);
    const n = s.tr.snapshot(S + 64_000);
    expect(n.extra.audio.over).toBe(true);
    expect([n.extra.lag.over, n.extra.rtt.over, n.extra.hostRtt.over, n.extra.late.over]).toEqual([false, false, false, false]);
    // 一直收集：一分鐘前剛開始卡的那一刻還在圖上
    const old = s.tr.cells(S + 64_000, 480).filter((c) => c.audio !== null && c.audio >= 60);
    expect(old[0].key * 250).toBeLessThan(S + 5000);
  });

  /** 30 fps 時一個畫格就是 33 ms，靜止時的重送間隔 67 ms 比 50 ms 的門檻還長 */
  describe("要求 30 fps", () => {
    const T30 = 1000 / 30;
    const at30 = () => new Sim(S, 30);
    it("一直順：順暢", () => {
      const s = at30().moving(S, S + 10_000, () => ({ decode: 12, paint: 8 }), T30).traces(S + 10_000).pulses(S + 10_000).run(S + 10_000);
      expect(s.verdicts(S + 3000)).toEqual(["smooth"]);
      for (const v of Object.values(s.tr.snapshot(S + 10_000).rates)) expect(Math.abs(v! - 30)).toBeLessThanOrEqual(1);
    });
    it.each([
      ["動過之後靜止", 5000, Infinity], ["一連上就是靜止的", 0, Infinity], ["靜止時游標在閃", 5000, 530], ["一秒動一下", 5000, 1000],
    ])("靜止的桌面：%s，不可以說慢", (_n, moving, blink) => {
      const s = at30().moving(S, S + moving, () => ({}), T30);
      const gap = 2 * T30;
      let i = 0;
      let next = S + moving + blink;
      for (let t = S + moving; t < S + 40_000;) {
        const jitter = [0, 2, 1, 3][i++ % 4];
        if (t + gap > next) {                    // 真的擷取一張，之後重新排重送
          t = next;
          next += blink;
          s.frame({ t, up: jitter });
        } else {
          t += gap;
          s.frame({ t: t - gap, up: gap + jitter });
        }
      }
      s.traces(S + 40_000).pulses(S + 40_000).run(S + 40_000);
      expect(s.verdicts(S + 3000).filter((v) => v !== "smooth" && v !== "source")).toEqual([]);
      expect(s.tr.snapshot(S + 40_000).seg.some((x) => x.over)).toBe(false);
    });
    it.each<[Verdict, Partial<Shot>, TraceOpt]>([
      ["decode", { decode: 70 }, {}], ["paint", { paint: 70 }, {}], ["server", {}, { lag: 55 }], ["network", { down: 60 }, {}],
      ["pc", { up: 60 }, {}], ["pc", {}, { audio: [80, 65] }],
      ["smooth", { decode: 60 }, {}], ["smooth", { paint: 60 }, {}], ["smooth", { up: 40 }, {}],
    ])("%s：%o %o", (want, shot, opt) => {
      const s = at30().moving(S, S + 4000, () => ({}), T30).moving(S + 4000, S + 8000, () => shot, T30)
        .traces(S + 8000, (t) => (t > S + 4000 ? opt : {})).pulses(S + 8000).run(S + 8000);
      expect(last(s)).toBe(want);
    });
    it("遊戲跑不到：20 fps 是 PC 只產生這麼多，27 fps 還算順", () => {
      const run = (fps: number) => at30().moving(S, S + 8000, () => ({}), 1000 / fps).traces(S + 8000).run(S + 8000).verdicts(S + 3000);
      expect(run(20)).toEqual(["source"]);
      expect(run(27)).toEqual(["smooth"]);
    });
    it("PC 太忙、每 0.7 秒停一下：慢在 PC", () => {
      const s = at30().moving(S, S + 4000, () => ({}), T30);
      for (let t = S + 4000; t < S + 20_000; t += t % 700 < 120 ? 120 : T30) s.frame({ t });
      s.traces(S + 20_000, (t) => (t > S + 4000 ? { audio: [90, 95], lag: 4 } : {})).pulses(S + 20_000).run(S + 20_000);
      expect(s.verdicts(S + 6000)).toEqual(["pc"]);
    });
  });

  /**
   * 來回時間與「伺服器到瀏覽器」都要等瀏覽器排到時間才量得到：瀏覽器被占住時兩個會一起變大，那不是網路慢。
   * 反過來，網路真的慢時，瀏覽器偶爾忙一下也不可以蓋掉它。
   */
  describe("瀏覽器忙碌與網路慢要分得開（30 fps）", () => {
    const T30 = 1000 / 30;
    type Block = [from: number, ms: number];
    /** 這個時間到的工作，實際上什麼時候才輪得到 */
    const waits = (blocks: Block[]) => (t: number) => {
      const b = blocks.find(([from, ms]) => t >= from && t < from + ms);
      return b ? b[0] + b[1] : t;
    };
    /** 瀏覽器在 blocks 期間完全沒有反應；net 是那一刻線路單程多花的時間 */
    const run = (to: number, blocks: Block[], net: (t: number) => number = () => 0, up = net) => {
      const s = new Sim(S, 30);
      const free = waits(blocks);
      s.moving(S, to, (t) => { const got = t + 5.3 + net(t); return { down: free(got) - t - 5.3, decode: 10, paint: 8 }; }, T30);
      // 每 100 ms 一次探測，算在回到伺服器的那一段
      const back: { at: number; rtt: number }[] = [];
      for (let p = S; p < to; p += 100) { const at = free(p + 2 + net(p)) + 2 + up(p); back.push({ at, rtt: at - p }); }
      for (let a = S + 500; a <= to; a += 500) {
        const mine = back.filter((b) => b.at > a - 500 && b.at <= a).map((b) => b.rtt);
        s.trace(a, free(a + 3 + net(a)), { rtt: mine.length ? Math.max(...mine) : null });
      }
      const fired = new Set<number>();
      for (let t = S; t < to; t += 50) fired.add(free(t));
      for (const t of fired) s.at(t, () => s.tr.pulse(t));
      return s.run(to);
    };
    const worst = (s: Sim, k: "rtt" | "late") => Math.max(...s.tr.cells(S + 20_000, 80).map((c) => c[k] ?? 0));

    it("實測第一張快照：忙碌 117、來回 150、伺服器到瀏覽器 30 → 瀏覽器", () => {
      const s = new Sim(S, 30).moving(S, S + 4000, () => ({}), T30)
        .moving(S + 4000, S + 8000, () => ({ down: 28, decode: 10, paint: 21 }), T30)
        .traces(S + 8000, (t) => (t > S + 4000 ? { rtt: 150, lag: 14, audio: [100, 29] } : {}))
        .pulses(S + 8000, (t) => (t > S + 4000 && t % 500 === 300 ? 117 : 0)).run(S + 8000);
      const e = s.tr.snapshot(S + 8000).extra;
      expect([e.late.value, e.rtt.value]).toEqual([117, 150]);
      expect(s.verdicts(S + 4500)).toEqual(["browser"]);
    });
    it("實測第二張快照：忙碌 133、來回 185、伺服器到瀏覽器 82、解碼 57、顯示 62 → 瀏覽器", () => {
      const s = new Sim(S, 30).moving(S, S + 4000, () => ({}), T30)
        .moving(S + 4000, S + 8000, () => ({ down: 80, decode: 57, paint: 62 }), 4 * T30)
        .traces(S + 8000, (t) => (t > S + 4000 ? { rtt: 185, lag: 13, audio: [100, 29] } : {}))
        .pulses(S + 8000, (t) => (t > S + 4000 && t % 500 === 300 ? 133 : 0)).run(S + 8000);
      const n = s.tr.snapshot(S + 8000);
      expect([n.extra.late.value, n.extra.rtt.value]).toEqual([133, 185]);
      expect(n.seg.map((x) => Math.round(x.now!)).slice(3)).toEqual([82, 57, 62]);
      expect(s.verdicts(S + 4500)).toEqual(["browser"]);
    });
    it.each([183, 90, 300, 700])("瀏覽器停 %i ms 之後又順了：從頭到尾不可以說是網路", (ms) => {
      // 停住的時刻對上 trace 的不同位置都要成立
      let rtt = 0;
      for (let k = 0; k < 10; k++) {
        const s = run(S + 12_000, [[S + 6000 + k * 37, ms]]);
        rtt = Math.max(rtt, worst(s, "rtt"));
        expect(s.verdicts(S + 3000), `第 ${k} 種`).not.toContain("network");
      }
      expect(rtt).toBeGreaterThan(80);           // 真的有量到很長的來回
    });
    it("一陣一陣地忙：不可以在瀏覽器與網路之間來回跳", () => {
      for (const every of [700, 1500, 2300, 2700]) {
        const blocks: Block[] = [];
        for (let t = S + 4000; t < S + 20_000; t += every) blocks.push([t + 7, 183], [t + 200, 120]);
        const s = run(S + 20_000, blocks);
        expect(worst(s, "late")).toBeGreaterThan(100);
        expect(s.verdicts(S + 3000), `每 ${every} ms`).not.toContain("network");
        expect(s.verdicts(S + 6000)).toContain("browser");
      }
    });
    it("trace 因為瀏覽器停住而晚到：不算線路斷掉", () => {
      expect(run(S + 12_000, [[S + 6000, 1600]]).verdicts(S + 3000)).not.toContain("network");
    });

    it.each([60, 150, 400])("網路單程多 %i ms、瀏覽器不忙：是網路", (net) => {
      const s = run(S + 14_000, [], (t) => (t > S + 5000 ? net : 0));
      expect(s.verdicts(S + 8000)).toEqual(["network"]);
    });
    it.each([60, 150, 400])("網路單程一直多 %i ms、瀏覽器偶爾忙一下：還是網路，不來回跳", (net) => {
      const blocks: Block[] = [];
      for (let t = S + 9000; t < S + 20_000; t += 3100) blocks.push([t + 7, 130]);
      const s = run(S + 20_000, blocks, (t) => (t > S + 5000 ? net : 0));
      expect(worst(s, "late")).toBeGreaterThan(50);
      expect(s.verdicts(S + 8000)).toEqual(["network"]);
    });
    it.each([100, 200])("網路單程多 %i ms、瀏覽器一直有零碎的小忙：零碎的時間不可以加起來當成理由", (net) => {
      const blocks: Block[] = [];
      // 真的瀏覽器軟體解碼時就是這樣：計時器常常晚 20 到 40 ms，幾秒才有一次比較長的
      for (let t = S + 3000, i = 0; t < S + 20_000; t += 90, i++) blocks.push([t + 7, i % 35 ? 60 + (i * 7) % 20 : 85]);
      const s = run(S + 20_000, blocks, (t) => (t > S + 5000 ? net : 0));
      expect(s.verdicts(S + 8000)).toEqual(["network"]);
    });
    it("只有伺服器到瀏覽器這個方向慢 60 ms、瀏覽器偶爾忙一下：還是網路", () => {
      const s = run(S + 20_000, [[S + 11_007, 130], [S + 15_007, 130]], (t) => (t > S + 5000 ? 60 : 0), () => 0);
      expect(s.verdicts(S + 8000)).toEqual(["network"]);
    });
    it("網路慢與瀏覽器忙輪流出現：結論不會一直換", () => {
      const blocks: Block[] = [];
      for (let t = S + 4000; t < S + 24_000; t += 2000) blocks.push([t + 7, 183], [t + 400, 183]);
      const s = run(S + 24_000, blocks, (t) => ((t - S) % 2000 > 1000 && t > S + 4000 ? 100 : 0));
      const seen = s.seen.filter((x) => x.at >= S + 6000).map((x) => x.v);
      expect(seen.filter((v, i) => i > 0 && v !== seen[i - 1]).length).toBeLessThanOrEqual(1);
    });
  });

  it("線路整個斷住、什麼都沒收到：是網路，不是順暢", () => {
    const s = new Sim().moving(S, S + 5000).traces(S + 5000).pulses(S + 8000).run(S + 8000);
    expect(last(s)).toBe("network");
  });
});

describe("分頁在背景", () => {
  it("那段時間不算卡頓，回來之後先收集再判斷", () => {
    const s = new Sim().moving(S, S + 5000)
      .at(S + 5000, () => s.tr.visible(S + 5000, false))
      .moving(S + 5000, S + 9000, () => ({ paint: null }))
      // 背景時手上那一張，回到前景才畫出來
      .frame({ t: S + 9000, paint: 1500 })
      .moving(S + 9000 + T, S + 10_390, () => ({ paint: null }))
      .moving(S + 10_400, S + 15_000)
      .traces(S + 15_000);
    s.at(S + 10_400, () => s.tr.visible(S + 10_400, true));
    for (let t = S; t < S + 15_000; t += t > S + 5000 && t < S + 10_400 ? 1000 : 50) s.at(t, () => s.tr.pulse(t));
    for (let i = 0; i < 200; i++) s.at(S + 5010 + i * 20, () => s.tr.dropped(S + 5010 + i * 20, "paint", 1));
    s.run(S + 15_000);
    expect(s.verdicts(S + 5000, S + 12_300)).toEqual(["collecting"]);
    expect(s.verdicts(S + 13_000)).toEqual(["smooth"]);
    expect(s.tr.snapshot(S + 15_000).extra.dropped).toBe(0);
    const away = s.tr.cells(S + 15_000, 60).filter((c) => c.key * 250 > S + 5250 && c.key * 250 < S + 10_000);
    expect(away.length).toBeGreaterThan(10);
    for (const c of away) { expect(c.hidden).toBe(true); expect(c.total).toBeNull(); }
    expect(Math.max(...s.tr.cells(S + 15_000, 60).map((c) => c.total ?? 0))).toBeLessThan(20);
  });
});

describe("時間軸的格子", () => {
  it("丟棄記在發生的那一格，分成解碼與顯示", () => {
    const tr = new LatencyTrace();
    tr.begin(0, FPS);
    tr.dropped(1000, "decode", 2); tr.dropped(1010, "paint", 3); tr.dropped(1300, "paint", 1);
    expect(tr.cells(1300, 2).map((c) => [c.lostDecode, c.lostPaint])).toEqual([[2, 3], [0, 1]]);
    expect(tr.snapshot(1300).extra.dropped).toBe(6);
  });
  it("120 秒的圖把 4 格併成一格，留最慢的那一張；分組固定，不會隨時間跳動", () => {
    const tr = new LatencyTrace();
    tr.begin(0, FPS);
    for (let i = 0; i < 40; i++) {
      tr.arrived(i * 100, i * 1000, i * 1000, false);
      tr.decoded(i * 100 + (i === 13 ? 90 : 5), i * 1000);
    }
    const a = mergeCells(tr.cells(3999, 16), 4);
    expect(a.map((c) => c.key)).toEqual([0, 1, 2, 3]);
    expect(a[1].seg[3]).toBe(90);
    expect(mergeCells(tr.cells(4260, 16), 4).find((c) => c.key === 1)!.seg[3]).toBe(90);
  });
  it("拿到的是當時的副本：暫停之後不會再變", () => {
    const tr = new LatencyTrace();
    tr.begin(0, FPS);
    tr.arrived(10, 1, 0, false);
    const c = tr.cells(20, 1);
    tr.decoded(200, 0);
    expect(c[0].total).toBeNull();
    expect(tr.cells(20, 1)[0].total).toBe(190);
  });
  it("重新連線之後，先前的時間軸還在", () => {
    const s = new Sim().moving(S, S + 3000).traces(S + 3000).run(S + 3000);
    s.tr.begin(S + 5000, 30);
    expect(s.tr.snapshot(S + 5000).verdict).toBe("collecting");
    expect(s.tr.cells(S + 5000, 20).filter((c) => c.total !== null).length).toBeGreaterThan(8);
  });
});

describe("記憶體", () => {
  /** 物件裡總共留了幾個值 */
  const held = (root: unknown) => {
    const seen = new Set<unknown>();
    let n = 0;
    const walk = (v: unknown) => {
      if (v === null || typeof v !== "object") { n++; return; }
      if (seen.has(v)) return;
      seen.add(v);
      Object.values(v).forEach(walk);
    };
    walk(root);
    return n;
  };
  it("播 10 分鐘、對不到的畫格一直來，留下的資料也有固定上限", () => {
    const tr = new LatencyTrace();
    tr.begin(0, 120);
    const sizes: number[] = [];
    for (let i = 0; i < 120 * 600; i++) {
      const t = i * 1000 / 120;
      tr.arrived(t, i, i * 8333, false);
      if (i % 3) tr.decoded(t + 2, i * 8333);
      if (i % 3 === 1) tr.painted(t + 3, i * 8333);
      if (i % 60 === 0) tr.server(t, info({ frames: Array.from({ length: 60 }, (_, k) => [i * 7 + k + 1e8, t + k, t + k + 1]) }));
      if (i % 6 === 0) tr.pulse(t);
      if (i % (120 * 60) === 0) sizes.push(held(tr));
    }
    expect(Math.max(...sizes.slice(3))).toBeLessThan(sizes[3] * 1.1);
    expect(Math.max(...sizes)).toBeLessThan(40_000);
    expect(tr.cells(600_000, 10_000).length).toBe(HISTORY_MS / 250);
  });
});
