/**
 * 一條 WebSocket 連線（規格第 1 節、2.4、6.3 的逾時、6.4）。只管外層：送 start、分派訊息、逾時、結束。
 * 重連、解碼與畫面在 player.ts；一條連線結束就丟掉，重連時用新的票券另外建一個。
 *
 * 壅塞探測要在 message 事件裡最先處理並直接送回：Gateway 靠回覆時間判斷線路塞不塞，晚回就會白白丟掉影像。
 */
import { CONSOLE_REVOKED } from "@/utils/wsError";
import { hostEndError, sunError, type SunError } from "./errors";
import {
  buildKeyframeRequest, isProbe, parseBinary, parseText, startMessage, statsMessage,
  type ReadyInfo, type StageName, type StartOptions, type StatsSummary, type TraceInfo,
} from "./protocol";

const OPEN_TIMEOUT_MS = 10_000;
const FIRST_FRAME_TIMEOUT_MS = 15_000;
const SILENCE_MS = 10_000;
const FINISH_TIMEOUT_MS = 5_000;
const STATS_EVERY_MS = 10_000;
const TICK_MS = 1_000;
/** 計時器的間隔超過這麼多，表示分頁被凍結或電腦睡過：這段沒有訊息不代表斷線 */
const FROZEN_MS = 3_000;

/** 一條連線為什麼結束。ended 一律不重連；error 看代碼 */
export type SessionEnd = { kind: "ended"; reason: string } | { kind: "error"; error: SunError };

export interface SessionHandlers {
  stage(s: StageName): void;
  ready(info: ReadyInfo): void;
  video(key: boolean, ts: number, data: Uint8Array): void;
  audio(data: Uint8Array): void;
  rumble(id: number, low: number, high: number): void;
  triggerRumble(id: number, left: number, right: number): void;
  rtt(ms: number): void;
  trace(m: TraceInfo): void;
  notice(code: string, params: Record<string, unknown>): void;
  /** 每 10 秒要送給後端的摘要 */
  stats(): StatsSummary;
  /** 只會呼叫一次，之後不會再有任何通知 */
  end(e: SessionEnd): void;
}

export class SunSession {
  /** 看不懂或被截斷而忽略的訊息數 */
  ignored = 0;
  private readonly ws: WebSocket;
  private ready = false;
  private done = false;
  private finishing: "leave" | "quit" | null = null;
  private startedAt = 0;
  private gotFrame = false;
  private lastMessage = 0;
  private lastTick = 0;
  private suspect = false;
  private lastStats = 0;
  private tickTimer: ReturnType<typeof setInterval> | null = null;
  private deadline: ReturnType<typeof setTimeout> | null = null;
  private last: SessionEnd | null = null;
  private finished: ((e: SessionEnd | null) => void)[] = [];

  constructor(url: string, private readonly start: StartOptions, private readonly on: SessionHandlers,
              private readonly now: () => number = () => performance.now()) {
    this.ws = new WebSocket(url);
    this.ws.binaryType = "arraybuffer";
    this.ws.onopen = () => this.opened();
    this.ws.onmessage = (e: MessageEvent<unknown>) => this.message(e.data);
    this.ws.onclose = (e) => this.closed(e.code, e.reason);
    this.limit(OPEN_TIMEOUT_MS, () => this.fail(sunError("sun_disconnected", "WebSocket open timeout")));
  }

  /** 送輸入或控制封包；還不能送、已經在結束時回傳 false */
  send(bytes: Uint8Array): boolean {
    if (!this.ready || this.finishing || !this.open) return false;
    this.ws.send(bytes);
    return true;
  }

  requestKeyframe(): boolean { return this.send(buildKeyframeRequest()); }

  /** 第一張畫面真的畫到畫布上了 */
  firstFrame(): void {
    if (this.gotFrame || this.done) return;
    this.gotFrame = true;
    if (!this.finishing) this.limit(0);
    this.json({ t: "first_frame", ms: Math.round(this.now() - this.startedAt) });
  }

  /** 6.4：送出 leave 或 quit，等 ended，最多 5 秒。回傳實際的結束原因（可能是別人先中斷的）；這時 end() 已經呼叫過 */
  finish(how: "leave" | "quit"): Promise<SessionEnd | null> {
    if (this.done) return Promise.resolve(this.last);
    const p = new Promise<SessionEnd | null>((r) => { this.finished.push(r); });
    if (!this.open) {
      this.end({ kind: "ended", reason: "user" });
      return p;
    }
    if (this.finishing !== how && this.finishing !== "quit") this.json({ t: how });
    if (!this.finishing) this.limit(FINISH_TIMEOUT_MS, () => this.end({ kind: "ended", reason: "user" }));
    this.finishing = how;
    return p;
  }

  /** 播放器自己判斷不能繼續（例如連續解碼失敗） */
  fail(error: SunError): void {
    this.end(this.finishing ? { kind: "ended", reason: "user" } : { kind: "error", error });
  }

  /** 卸載：關閉，不再通知 */
  abort(): void { this.shut(); }

  private get open(): boolean { return this.ws.readyState === WebSocket.OPEN; }

  private opened(): void {
    if (this.done) return;
    this.startedAt = this.now();
    this.ws.send(startMessage(this.start));
    this.limit(FIRST_FRAME_TIMEOUT_MS, () => this.fail(sunError("sun_first_frame_timeout")));
  }

  private message(d: unknown): void {
    if (d instanceof ArrayBuffer && isProbe(d)) {
      if (this.open) this.ws.send(new Uint8Array(d));
      this.lastMessage = this.now();
      return;
    }
    if (this.done) return;
    this.lastMessage = this.now();
    try {
      if (typeof d === "string") this.text(d);
      else if (d instanceof ArrayBuffer) this.binary(d);
      else this.ignored++;
    } catch (e) {
      // 一則訊息處理失敗不可以讓整個播放器停掉；只記錯誤本身，不記內容
      console.warn("[sunshine] message handler failed", e instanceof Error ? e.name : "");
    }
  }

  private text(raw: string): void {
    const m = parseText(raw);
    if (!m) { this.ignored++; return; }
    switch (m.t) {
      case "stage": this.on.stage(m.stage); break;
      case "ready":
        if (this.ready) break;
        this.ready = true;
        this.lastStats = this.lastTick = this.now();
        this.tickTimer = setInterval(() => this.tick(), TICK_MS);
        this.on.ready(m);
        break;
      case "rtt": this.on.rtt(m.ms); break;
      case "trace": this.on.trace(m); break;
      case "notice": this.on.notice(m.code, m.params); break;
      case "error": this.fail(sunError(m.code, m.detail, m.params)); break;
      case "ended": this.end({ kind: "ended", reason: m.reason }); break;
    }
  }

  private binary(buf: ArrayBuffer): void {
    const m = parseBinary(buf);
    if (!m) { this.ignored++; return; }
    switch (m.kind) {
      case "video": this.on.video(m.key, m.ts, m.data); break;
      case "audio": this.on.audio(m.data); break;
      case "rumble": this.on.rumble(m.id, m.low, m.high); break;
      case "triggerRumble": this.on.triggerRumble(m.id, m.left, m.right); break;
      // 自己要求結束時主機當然會結束：等後端的 ended，不當成錯誤
      case "hostEnd": if (!this.finishing) this.fail(hostEndError(m.reason)); break;
      default: break;
    }
  }

  private closed(code: number, reason: string): void {
    if (code === CONSOLE_REVOKED) this.end({ kind: "ended", reason: "revoked" });
    else this.fail(sunError("sun_disconnected", `WebSocket ${code}${reason ? ` ${reason}` : ""}`));
  }

  private tick(): void {
    const t = this.now();
    const frozen = t - this.lastTick > FROZEN_MS;
    this.lastTick = t;
    if (t - this.lastMessage <= SILENCE_MS) this.suspect = false;
    else if (frozen && !this.suspect) this.suspect = true;
    else { this.fail(sunError("sun_disconnected", "no data for 10 s")); return; }
    if (t - this.lastStats >= STATS_EVERY_MS) {
      this.lastStats = t;
      if (this.open && !this.finishing) this.ws.send(statsMessage(this.on.stats()));
    }
  }

  /** 同一時間只有一個時限：開啟 → 第一張畫面 → 結束 */
  private limit(delay: number, hit?: () => void): void {
    if (this.deadline !== null) clearTimeout(this.deadline);
    this.deadline = hit ? setTimeout(hit, delay) : null;
  }

  private json(m: Record<string, unknown>): void {
    if (this.open) this.ws.send(JSON.stringify(m));
  }

  private end(e: SessionEnd): void {
    if (this.done) return;
    this.last = e;
    this.shut();
    this.on.end(e);
  }

  private shut(): void {
    this.done = true;
    this.limit(0);
    if (this.tickTimer !== null) clearInterval(this.tickTimer);
    this.tickTimer = null;
    this.ws.onclose = null;
    this.ws.onopen = null;
    this.ws.onmessage = null;
    try { this.ws.close(); } catch { /* 已經關了 */ }
    this.finished.splice(0).forEach((f) => f(this.last));
  }
}
