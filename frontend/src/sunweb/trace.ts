/**
 * 「慢在哪一段」（規格 5.4）：每一張畫格從 PC 到畫布各段花多久、最近 120 秒的時間軸，以及白話的結論。
 *
 * - 時間一律由呼叫端給（毫秒，瀏覽器的時鐘），這裡不讀時鐘
 * - PC、伺服器、瀏覽器三個時鐘的起點都不同，跨機器的那兩段只能算「比最近 30 秒最順的時候多了多少」
 * - 一直在收集，所以每張畫格只做固定的幾步，留下的資料也有固定上限；取中位數等比較花時間的事，面板開著時才做
 */
import type { TraceInfo } from "./protocol";
import { DelayTracker } from "./stats";
import { TimestampUnwrapper } from "./timestamp";

export const CELL_MS = 250;
export const HISTORY_MS = 120_000;
/** 呼叫 pulse() 的間隔；實際晚了多少就是瀏覽器被占住的時間 */
export const PULSE_MS = 50;

const CELLS = HISTORY_MS / CELL_MS;
const SECOND = 1_000;
/** 結論看最近這麼久 */
const WINDOW_MS = 2_000;
const WARMUP_MS = 3_000;
const HOLD_MS = 1_000;
const BASE_SPAN_MS = 30_000;
/** 伺服器說送出了、自己還沒收到的畫格等多久 */
const SERVER_WAIT_MS = 2_000;
/** 自己收到了、等伺服器的那一半等多久。伺服器忙的時候 trace 也會晚到 */
const FRAME_WAIT_MS = 5_000;
const FRAMES_MAX = 512;
/** trace 比預定晚這麼多，就不是正常的抖動 */
const OVERDUE_MS = 500;
/** 計時器晚這麼多以內是正常的抖動 */
const JITTER_MS = 10;
/** 瀏覽器忙過之後這麼久以內，判斷網路要看多數，不只看最慢的一次 */
const BUSY_SPAN_MS = 5_000;
/** 忙過時，多少比例的探測慢才算網路。已經說是網路的，要明顯變少才改口，結論才不會來回跳 */
const NET_SHARE = { enter: 2 / 3, stay: 1 / 3 } as const;

/** 結論的門檻（毫秒） */
const LIMIT = { late: 50, decode: 25, paint: 35, lag: 50, rtt: 80, net: 50, server: 50, hostRtt: 40, audio: 60, pc: 50, sourceRatio: 0.8 } as const;

export type Verdict =
  | "collecting" | "browser" | "decode" | "paint" | "server" | "network" | "hostNetwork" | "pc" | "source" | "smooth";

/** 第 1 到 6 段。第 1 段是間隔，其餘是延遲，不可以相加 */
export const SEGMENTS = ["gap", "pc", "server", "net", "decode", "paint"] as const;
/** 會疊在一起的第 2 到 6 段在 Frame.seg 裡的位置 */
const Seg = { Pc: 0, Server: 1, Net: 2, Decode: 3, Paint: 4 } as const;

export interface SegStat { now: number | null; max: number | null; over: boolean }
export interface ExtraStat { value: number | null; over: boolean }
export interface TraceSnapshot {
  verdict: Verdict;
  /** 順序照 SEGMENTS */
  seg: SegStat[];
  /** 每秒張數；null 是沒有資料可以算 */
  rates: { pc: number | null; server: number | null; browser: number; shown: number };
  extra: { hostRtt: ExtraStat; rtt: ExtraStat; lag: ExtraStat; audio: ExtraStat; late: ExtraStat; dropped: number };
}

/** 時間軸上的一格。seg 是這一格裡總延遲最大的那一張的第 2 到 6 段 */
export interface TraceCell {
  /** 第幾格：開始的時間除以一格的長度 */
  key: number;
  seg: (number | null)[];
  total: number | null;
  gap: number | null;
  audio: number | null;
  rtt: number | null;
  hostRtt: number | null;
  lag: number | null;
  late: number | null;
  lostDecode: number;
  lostPaint: number;
  hidden: boolean;
}

interface Frame {
  raw: number;
  /** 還原後的時間戳，取整數：解碼器會把小數去掉 */
  id: number;
  at: number;
  gap: number;
  seg: (number | null)[];
  total: number;
  /** 第 3、4 段扣掉瀏覽器被占住的時間，剩下的才可能是線路造成的 */
  line: [server: number, net: number] | null;
  decodedAt: number;
  /** 分頁在背景時的畫格不算 */
  skip: boolean;
}
interface Block { from: number; at: number }
interface ServerRow { raw: number; recv: number; sent: number; excess: number; at: number }

/** 等待配對的東西：先進先出，太久或太多就丟掉最舊的 */
class Waiting<V extends { at: number }> {
  readonly items: V[] = [];
  constructor(private readonly spanMs: number) {}
  add(v: V): void {
    this.expire(v.at);
    this.items.push(v);
    if (this.items.length > FRAMES_MAX) this.items.shift();
  }
  /** passed：後面的已經出來了，前面的就不會再出來，一起拿掉 */
  take(hit: (v: V) => boolean, passed: boolean): V | null {
    const i = this.items.findIndex(hit);
    if (i < 0) return null;
    const v = this.items[i];
    this.items.splice(passed ? 0 : i, passed ? i + 1 : 1);
    return v;
  }
  expire(now: number): void {
    let n = 0;
    while (n < this.items.length && now - this.items[n].at > this.spanMs) n++;
    if (n) this.items.splice(0, n);
  }
  clear(): void { this.items.length = 0; }
}

/** 最近 30 秒的最小值。每秒只記一個，不論來多快都是固定的記憶體 */
class RecentMin {
  private readonly slots: { sec: number; v: number }[] = [];
  private readonly n = BASE_SPAN_MS / SECOND;
  add(now: number, v: number): void {
    const sec = Math.floor(now / SECOND);
    const s = this.slots[sec % this.n];
    if (s?.sec === sec) s.v = Math.min(s.v, v);
    else this.slots[sec % this.n] = { sec, v };
  }
  value(now: number): number | null {
    const from = Math.floor(now / SECOND) - this.n;
    let min: number | null = null;
    for (const s of this.slots) if (s && s.sec > from && (min === null || s.v < min)) min = s.v;
    return min;
  }
}

interface Slot extends Omit<TraceCell, "seg" | "total"> {
  worst: Frame | null;
  pc: number;
  server: number;
  browser: number;
  shown: number;
  /** 慢到要丟畫格的證據；一次湧到一堆才丟的不算 */
  tooSlow: boolean;
}
const newSlot = (key: number): Slot => ({
  key, worst: null, gap: null, audio: null, rtt: null, hostRtt: null, lag: null, late: null, lostDecode: 0, lostPaint: 0,
  hidden: false, pc: 0, server: 0, browser: 0, shown: 0, tooSlow: false,
});

type Peak = "gap" | "audio" | "rtt" | "hostRtt" | "lag" | "late";
const higher = (a: number | null, b: number | null) => (a === null ? b : b === null ? a : Math.max(a, b));

function median(v: number[]): number | null {
  if (!v.length) return null;
  const a = v.sort((x, y) => x - y);
  const m = a.length >> 1;
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}

export class LatencyTrace {
  private readonly ring: Slot[] = [];
  private frameMs = SECOND / 60;
  private fps = 60;
  // ── 這一條連線的狀態 ──
  private pcClock = new TimestampUnwrapper();
  private pcDelay = new DelayTracker(0);
  private netBase = new RecentMin();
  private rttBase = new RecentMin();
  private readonly waitTrace = new Waiting<Frame>(FRAME_WAIT_MS);
  private readonly waitDecode = new Waiting<Frame>(FRAME_WAIT_MS);
  private readonly waitPaint = new Waiting<Frame>(FRAME_WAIT_MS);
  private readonly waitFrame = new Waiting<ServerRow>(SERVER_WAIT_MS);
  private readonly recent = new Waiting<Frame>(WINDOW_MS);
  /** 每則 trace 的來回時間，扣掉瀏覽器被占住的時間；more 是比最順的時候多了多少 */
  private readonly probes = new Waiting<{ at: number; ms: number; more: number }>(WINDOW_MS);
  /** 瀏覽器被占住的時段；at 是結束的時間 */
  private readonly blocks = new Waiting<Block>(BUSY_SPAN_MS);
  private lastUs: number | null = null;
  private lastFrame: Frame | null = null;
  private lastLost: Frame | null = null;
  private lostToBurst = false;
  private lastTrace: { at: number; span: number } | null = null;
  private lastPulse: number | null = null;
  private lost = 0;
  private hiddenAt: number | null = null;
  /** 這個時間之前不下結論 */
  private quietUntil = 0;
  private shown: { verdict: Verdict; at: number } = { verdict: "collecting", at: 0 };

  /** 一條新的連線：時鐘與配對重新開始，時間軸接著畫 */
  begin(now: number, fps: number): void {
    this.fps = fps > 0 ? fps : 60;
    this.frameMs = SECOND / this.fps;
    this.pcClock = new TimestampUnwrapper();
    this.pcDelay = new DelayTracker(this.frameMs * 1000);
    this.netBase = new RecentMin();
    this.rttBase = new RecentMin();
    [this.waitTrace, this.waitDecode, this.waitPaint, this.waitFrame, this.recent, this.probes, this.blocks].forEach((w) => w.clear());
    this.lastUs = this.lastFrame = this.lastLost = this.lastTrace = this.lastPulse = null;
    this.lost = 0;
    this.quietUntil = now + WARMUP_MS;
    this.shown = { verdict: "collecting", at: now };
  }

  // ── 收集 ──

  /** 收到一張畫格。raw 是線上的時間戳原值，us 是還原後的連續時間 */
  arrived(now: number, raw: number, us: number, discontinuity: boolean): void {
    const step = this.lastUs === null || discontinuity ? 0 : (us - this.lastUs) / 1000 - this.frameMs;
    this.lastUs = us;
    const f: Frame = {
      raw, id: Math.trunc(us), at: now, gap: Math.max(0, step), seg: [null, null, null, null, null], total: 0, line: null, decodedAt: 0,
      skip: this.hiddenAt !== null,
    };
    this.lastFrame = f;
    this.recent.add(f);
    this.waitDecode.add(f);
    const slot = this.slot(now);
    if (slot) {
      slot.browser++;
      if (f.skip) slot.hidden = true;
      else slot.gap = higher(slot.gap, f.gap);
    }
    this.waitFrame.expire(now);
    const row = this.waitFrame.take((r) => r.raw === raw, false);
    if (row) this.join(now, f, row);
    else this.waitTrace.add(f);
  }

  /** 解碼完成；us 是送進解碼器的時間戳 */
  decoded(now: number, us: number): void {
    const f = this.waitDecode.take((x) => x.id === Math.trunc(us), true);
    if (!f) return;
    f.decodedAt = now;
    this.fill(f, Seg.Decode, now - f.at);
    this.waitPaint.add(f);
  }

  /** 真的畫到畫布上了 */
  painted(now: number, us: number): void {
    const slot = this.slot(now);
    if (slot) slot.shown++;
    const f = this.waitPaint.take((x) => x.id === Math.trunc(us), true);
    if (f) this.fill(f, Seg.Paint, now - f.decodedAt);
  }

  /** 播放器丟掉了畫格：解碼來不及，或還沒畫就有更新的一張 */
  dropped(now: number, where: "decode" | "paint", n: number): void {
    if (this.hiddenAt !== null || n <= 0) return;
    this.lost += n;
    const slot = this.slot(now);
    if (where === "paint") {
      if (slot) slot.lostPaint += n;
      return;
    }
    // 上一張也丟了：還在等同一個關鍵畫格，原因一樣
    if (!this.lastLost || this.lastLost !== this.previous()) this.lostToBurst = this.isBurst();
    this.lastLost = this.lastFrame;
    if (!slot) return;
    slot.lostDecode += n;
    if (!this.lostToBurst) slot.tooSlow = true;
  }

  /** 後端的 trace */
  server(now: number, m: TraceInfo): void {
    this.lastTrace = { at: now, span: m.span };
    if (m.rtt !== null) {
      this.rttBase.add(now, m.rtt);
      // 不知道是這段時間的哪一刻量的，所以用最長的一段；那一段再長，也不會超過這次來回
      const ms = Math.max(0, m.rtt - this.blocked(now, now - m.span - m.rtt, now));
      this.probes.add({ at: now, ms, more: ms - (this.rttBase.value(now) ?? 0) });
    }
    // 這幾個數字涵蓋整段時間，不知道是哪一刻，所以每一格都記
    for (let t = now - Math.min(m.span, WINDOW_MS); t <= now; t += CELL_MS) {
      this.peak(t, "audio", m.audio[1]);
      this.peak(t, "rtt", m.rtt);
      this.peak(t, "lag", m.lag);
    }
    this.waitTrace.expire(now);
    for (const [raw, recv, sent] of m.frames) {
      const { us, discontinuity } = this.pcClock.push(raw, this.frameMs * 1000);
      if (discontinuity) this.pcDelay.reset();
      const row: ServerRow = { raw, recv, sent, excess: this.pcDelay.push(recv, us), at: now };
      const f = this.waitTrace.take((x) => x.raw === raw, false);
      if (f) this.join(now, f, row);
      else this.waitFrame.add(row);
      // 換到瀏覽器的時鐘，四站才能在同一段時間裡比較
      const base = this.netBase.value(now);
      if (base === null) continue;
      const at = this.slot(recv + base);
      if (at) at.server++;
      const left = this.slot(recv + base - row.excess);
      if (left) left.pc++;
    }
  }

  /** Gateway 量到的伺服器與 PC 之間的來回 */
  hostRtt(now: number, ms: number): void { this.peak(now, "hostRtt", ms); }

  /** 每 PULSE_MS 呼叫一次；瀏覽器被占住時會晚到 */
  pulse(now: number): void {
    const b = this.pending(now);
    if (b) this.blocks.add(b);
    if (this.lastPulse !== null && this.hiddenAt === null) this.peak(now, "late", Math.max(0, now - this.lastPulse - PULSE_MS));
    this.lastPulse = now;
  }

  /** 分頁轉到背景或回來。背景時瀏覽器會停止顯示、放慢計時器，那不是卡頓 */
  visible(now: number, on: boolean): void {
    if (on === (this.hiddenAt === null)) return;
    // 手上還沒畫出來的，要等回到前景才會畫，時間也不能算
    for (const f of this.recent.items) if (f.seg[Seg.Paint] === null) f.skip = true;
    if (!on) { this.hiddenAt = now; return; }
    for (let t = Math.max(this.hiddenAt!, now - HISTORY_MS); t <= now; t += CELL_MS) {
      const s = this.slot(t);
      if (s) s.hidden = true;
    }
    this.hiddenAt = this.lastPulse = null;
    this.quietUntil = Math.max(this.quietUntil, now + WINDOW_MS);
  }

  // ── 面板用 ──

  /** 目前的數字與結論 */
  snapshot(now: number): TraceSnapshot {
    this.recent.expire(now);
    const frames = this.recent.items.filter((f) => !f.skip);
    const slots = this.range(now, WINDOW_MS / CELL_MS);
    const peak = (k: Peak) => slots.reduce<number | null>((m, s) => higher(m, s[k]), null);
    const values = (i: number, span: number) => frames.filter((f) => now - f.at < span)
      .map((f) => (i ? f.seg[i - 1] : f.gap)).filter((v): v is number => v !== null);
    const mid = SEGMENTS.map((_, i) => median(values(i, WINDOW_MS)) ?? 0);
    const serverMax = Math.max(0, ...values(1 + Seg.Server, WINDOW_MS));
    const network = this.networkSlow(now, frames);
    const { frameMs: T } = this;

    // 連 trace 都遲遲沒到，表示線路這時就是斷的，等多久就至少有多久
    const overdue = this.lastTrace ? now - this.lastTrace.at - this.lastTrace.span : 0;
    const rtt = overdue > OVERDUE_MS && this.hiddenAt === null ? higher(peak("rtt"), overdue) : peak("rtt");
    const extra = (value: number | null, limit: number): ExtraStat => ({ value, over: value !== null && value >= limit });
    const e: TraceSnapshot["extra"] = {
      hostRtt: extra(peak("hostRtt"), LIMIT.hostRtt), rtt: extra(rtt, LIMIT.rtt), lag: extra(peak("lag"), LIMIT.lag),
      audio: extra(peak("audio"), LIMIT.audio), late: extra(peak("late"), LIMIT.late), dropped: this.lost,
    };
    const over = [
      false, mid[1] >= LIMIT.pc, serverMax >= LIMIT.server, mid[3] >= LIMIT.net,
      mid[4] >= Math.max(2 * T, LIMIT.decode) || slots.some((s) => s.tooSlow), mid[5] >= Math.max(2 * T, LIMIT.paint),
    ];
    const pcFrames = this.count(now, "pc", WINDOW_MS);
    const found: Verdict = now < this.quietUntil || this.hiddenAt !== null ? "collecting"
      : e.late.over && !network ? "browser"
        : over[4] ? "decode"
          : over[5] ? "paint"
            : e.lag.over ? "server"
              : network ? "network"
                : e.hostRtt.over ? "hostNetwork"
                  : e.audio.over || over[1] ? "pc"
                    : pcFrames !== null && pcFrames < this.fps * WINDOW_MS / SECOND * LIMIT.sourceRatio ? "source" : "smooth";
    return {
      verdict: this.settle(now, found),
      seg: SEGMENTS.map((_, i) => {
        const v = values(i, SECOND);
        return { max: v.length ? Math.max(...v) : null, now: median(v), over: over[i] };
      }),
      rates: {
        pc: this.count(now, "pc", SECOND), server: this.count(now, "server", SECOND),
        browser: this.count(now, "browser", SECOND) ?? 0, shown: this.count(now, "shown", SECOND) ?? 0,
      },
      extra: e,
    };
  }

  /** 到 now 為止最近 count 格的副本，由舊到新；之後不會再變 */
  cells(now: number, count: number): TraceCell[] {
    return this.range(now, Math.min(count, CELLS)).map((s) => ({
      key: s.key, seg: s.worst ? [...s.worst.seg] : [null, null, null, null, null], total: s.worst ? s.worst.total : null,
      gap: s.gap, audio: s.audio, rtt: s.rtt, hostRtt: s.hostRtt, lag: s.lag, late: s.late,
      lostDecode: s.lostDecode, lostPaint: s.lostPaint, hidden: s.hidden,
    }));
  }

  // ── 內部 ──

  /** 伺服器的時間接上自己的時間 */
  private join(now: number, f: Frame, row: ServerRow): void {
    const raw = f.at - row.sent;
    this.netBase.add(f.at, raw);
    const base = this.netBase.value(f.at) ?? raw;
    f.seg[Seg.Pc] = row.excess;
    const server = Math.max(0, row.sent - row.recv);
    const net = Math.max(0, raw - base) + (this.rttBase.value(now) ?? 0) / 2;
    const left = f.at - net;                       // 離開伺服器的時間
    f.line = [server - this.blocked(now, left - server, left), net - this.blocked(now, left, f.at)];
    f.seg[Seg.Server] = server;
    this.fill(f, Seg.Net, net);
  }

  // 訊息要等瀏覽器排到時間才會處理，所以它被占住時，來回時間與「伺服器到瀏覽器」會跟著變大，那不是線路慢。
  // 每則訊息在瀏覽器只排一次隊，所以能當理由的是連續的一段，零碎的不可以加起來

  /** 計時器晚了，到 now 為止連續被占住的一段。跟上一段接得起來就是同一段 */
  private pending(now: number): Block | null {
    const last = this.lastPulse;
    if (last === null || this.hiddenAt !== null) return null;
    const late = now - last - PULSE_MS;
    if (late < JITTER_MS) return null;
    const prev = this.blocks.items[this.blocks.items.length - 1];
    // 從上一次計時之後的哪裡開始，只知道一個範圍；晚得越少，越可能是接近預定時間才開始
    return { from: prev?.at === last && late >= PULSE_MS ? prev.from : last + Math.max(0, PULSE_MS - late), at: now };
  }

  /** from 到 to 之間，瀏覽器連續被占住最久的一段 */
  private blocked(now: number, from: number, to: number): number {
    const last = this.pending(now);
    let max = 0;
    for (const b of last ? [...this.blocks.items, last] : this.blocks.items) max = Math.max(max, Math.min(b.at, to) - Math.max(b.from, from));
    return max;
  }

  /** 線路慢不慢，只看瀏覽器忙碌解釋不了的部分 */
  private networkSlow(now: number, frames: readonly Frame[]): boolean {
    // 連 trace 都遲遲沒到，表示線路這時就是斷的
    if (this.lastTrace && this.hiddenAt === null) {
      const due = this.lastTrace.at + this.lastTrace.span;
      if (now - due - this.blocked(now, due, now) > OVERDUE_MS) return true;
    }
    this.probes.expire(now);
    const probes = this.probes.items;
    const busy = this.range(now, BUSY_SPAN_MS / CELL_MS).some((s) => s.late !== null && s.late >= LIMIT.late);
    if (busy && probes.length) {
      // 瀏覽器忙過之後還會消化一陣子，畫格不可靠；探測走同一條連線，線路真的慢它一定也慢
      const slow = probes.filter((p) => p.ms >= LIMIT.rtt || p.more >= LIMIT.net).length;
      return slow / probes.length >= (this.shown.verdict === "network" ? NET_SHARE.stay : NET_SHARE.enter);
    }
    const line = frames.flatMap((f) => (f.line ? [f.line] : []));
    return probes.some((p) => p.ms >= LIMIT.rtt) || line.some(([server]) => server >= LIMIT.server)
      || (median(line.map(([, net]) => net)) ?? 0) >= LIMIT.net;
  }

  private fill(f: Frame, i: number, ms: number): void {
    f.seg[i] = Math.max(0, ms);
    f.total = f.seg.reduce<number>((a, b) => a + (b ?? 0), 0);
    if (f.skip) return;
    const s = this.slot(f.at);
    if (s && (!s.worst || f.total >= s.worst.total)) s.worst = f;
  }

  /**
   * 解碼器前面排著的那些畫格是不是一次湧到的：到達的時間比畫面本身的時間短很多，就是前面哪裡停過、現在一起送來，
   * 不是這台電腦解得慢。
   */
  private isBurst(): boolean {
    const q = this.waitDecode.items;
    if (q.length < 2) return false;
    const a = q[0];
    const b = q[q.length - 1];
    return b.at - a.at < (b.id - a.id) / 1000 / 2;
  }
  private previous(): Frame | null {
    const r = this.recent.items;
    return r.length > 1 ? r[r.length - 2] : null;
  }

  /** 顯示中的結論至少維持 1 秒，避免閃爍 */
  private settle(now: number, found: Verdict): Verdict {
    const was = this.shown;
    const free = found === "collecting" || was.verdict === "collecting" || now - was.at >= HOLD_MS;
    if (found !== was.verdict && free) this.shown = { verdict: found, at: now };
    return this.shown.verdict;
  }

  /**
   * 每秒幾張。只數已經過完的格子。PC 與伺服器的數字要等 trace 才知道，所以四站都看到上一則 trace 為止；
   * trace 太久沒來時，那兩站是不知道，不可以停在舊的數字。
   */
  private count(now: number, k: "pc" | "server" | "browser" | "shown", span: number): number | null {
    const t = this.lastTrace;
    const fresh = t !== null && now - t.at < t.span + OVERDUE_MS;
    if (!fresh && (k === "pc" || k === "server")) return null;
    const n = span / CELL_MS;
    return this.range((fresh ? t.at : now) - CELL_MS, n).reduce((a, s) => a + s[k], 0);
  }

  private peak(t: number, k: Peak, v: number | null): void {
    const s = v === null ? null : this.slot(t);
    if (s) s[k] = higher(s[k], v);
  }

  /** 某個時間的那一格；已經過期的回傳 null */
  private slot(t: number): Slot | null {
    const key = Math.floor(t / CELL_MS);
    if (key < 0) return null;
    const s = this.ring[key % CELLS];
    if (s?.key === key) return s;
    if (s && s.key > key) return null;
    return this.ring[key % CELLS] = newSlot(key);
  }

  private range(now: number, count: number): Slot[] {
    const end = Math.floor(now / CELL_MS);
    return Array.from({ length: count }, (_, i) => {
      const key = end - count + 1 + i;
      const s = key < 0 ? undefined : this.ring[key % CELLS];
      return s?.key === key ? s : newSlot(key);
    });
  }
}

/** 把 n 格併成一格，延遲留最慢的那一張。照編號分組，時間往前走時分法不變，圖才不會跳 */
export function mergeCells(cells: readonly TraceCell[], n: number): TraceCell[] {
  const out: TraceCell[] = [];
  for (const c of cells) {
    const key = Math.floor(c.key / n);
    const g = out[out.length - 1];
    if (g?.key !== key) { out.push({ ...c, key }); continue; }
    if (c.total !== null && c.total >= (g.total ?? 0)) { g.total = c.total; g.seg = c.seg; }
    for (const k of ["gap", "audio", "rtt", "hostRtt", "lag", "late"] as const) g[k] = higher(g[k], c[k]);
    g.lostDecode += c.lostDecode;
    g.lostPaint += c.lostPaint;
    g.hidden ||= c.hidden;
  }
  return out;
}
