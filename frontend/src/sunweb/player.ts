/**
 * 播放器的流程（規格第 5、6 節的規則部分）：偵測編碼 → 拿票券 → 連線 → 解碼與畫面 → 斷線重連、改設定重連、結束。
 * 不依賴 Vue，狀態用 host.update() 往外送，畫面元件照狀態顯示。
 *
 * - 每一次連線都用新的票券。gen 每次加一，舊的那次晚到的回應（票券、解碼、結束）一律不理
 * - 重連期間保留最後一張畫面；不送輸入、不記、不補送
 * - 改畫質等設定是「自己要求的重連」：先 leave 等結束，再用新設定連，不算在重試次數裡
 */
import { AudioPlayer, type AudioState } from "./audio";
import { codecString, pickCodec, probeCodecs } from "./codecs";
import { SUN_ERROR_CODES, sunError, type SunError } from "./errors";
import type { LockState } from "./gameMouse";
import type { PadInfo } from "./gamepad";
import { InputController, type Hotkey } from "./input";
import { pressCombo, SPECIAL_KEYS, type SpecialKey } from "./keyboard";
import { FramePresenter } from "./present";
import type { CodecName, ReadyInfo, StageName } from "./protocol";
import {
  AutoBitrate, MAX_KBPS, MIN_KBPS, resolveSize, targetBitrate, type StreamLimits, type SunPrefs, type WindowSize,
} from "./quality";
import { ReconnectPolicy } from "./reconnect";
import { SunSession, type SessionEnd } from "./session";
import { CongestionDetector, DelayTracker, StreamStats } from "./stats";
import { sendText, type SendTextMode, type SendTextResult } from "./text";
import { TimestampUnwrapper } from "./timestamp";
import { LatencyTrace, PULSE_MS } from "./trace";
import { VideoPipeline } from "./video";

const TICK_MS = 1_000;
/** 提示出現之後，線路恢復正常這麼久才收起來，不要一閃一閃 */
const CONGESTED_HOLD_MS = 30_000;

export type Phase = "connecting" | "live" | "retrying" | "switching" | "leaving" | "ended" | "error";
export type Stage = "ticket" | StageName | "frame";

export interface PlayerStats {
  fps: number; kbps: number; decodeMs: number; delayMs: number; dropped: number; rttMs: number | null;
}

export interface PlayerState {
  phase: Phase;
  /** 正在連線的哪一步；重連時也會更新 */
  stage: Stage;
  /** 已經有畫面留在畫布上 */
  hasFrame: boolean;
  /** 目前（或最近一次）連線核准的參數 */
  ready: ReadyInfo | null;
  /** 影像的寬高，第一張畫面之後才有 */
  video: { width: number; height: number };
  error: SunError | null;
  /** 拿票券失敗的原始錯誤，交給畫面用既有的機制顯示；這時 error 是 null */
  ticketError: unknown;
  endedReason: string | null;
  retry: { attempt: number; total: number; seconds: number } | null;
  /** 正在送出哪一種結束 */
  leaving: "leave" | "quit" | null;
  stats: PlayerStats;
  audio: AudioState | null;
  /** 自動調降之後的位元率 */
  loweredTo: number | null;
  /** 跟不上目前的畫質（線路或這台電腦），提示使用者可以降低畫質 */
  congested: boolean;
  /** 還有幾秒會因為沒有操作、或到達時間上限而中斷 */
  idleSoon: number | null;
  maxSoon: number | null;
  /** 這個瀏覽器在目前解析度下解得了的編碼；還沒偵測過是 null */
  codecs: CodecName[] | null;
  /** 使用者指定、但瀏覽器解不了的編碼（已改用自動） */
  unsupported: CodecName | null;
  lock: LockState;
  pads: PadInfo[];
}

const NO_STATS: PlayerStats = { fps: 0, kbps: 0, decodeMs: 0, delayMs: 0, dropped: 0, rttMs: null };

export function initialState(): PlayerState {
  return {
    phase: "connecting", stage: "ticket", hasFrame: false, ready: null, video: { width: 0, height: 0 }, error: null,
    ticketError: null, endedReason: null, retry: null, leaving: null, stats: { ...NO_STATS }, audio: null,
    loweredTo: null, congested: false, idleSoon: null, maxSoon: null, codecs: null, unsupported: null, lock: "off", pads: [],
  };
}

export interface PlayerHost {
  canvas: HTMLCanvasElement;
  requestTicket(): Promise<{ ticket: string; wsUrl: string }>;
  prefs(): SunPrefs;
  limits(): StreamLimits | undefined;
  /** 「符合視窗」用的大小 */
  windowSize(): WindowSize;
  update(patch: Partial<PlayerState>): void;
  /** 第一次出現畫面 */
  connected(): void;
  /** 結束了，不會再自動重連。reason 是 ended 的原因，或錯誤代碼 */
  ended(reason: string): void;
  hotkey(k: Hotkey): void;
  inside?(v: boolean): void;
  mac: boolean;
  now?(): number;
  getGamepads?(): (Gamepad | null)[];
  raf?(cb: () => void): number;
  caf?(id: number): void;
}

/** 一條連線期間的東西，斷線時整組丟掉 */
interface Stream {
  video: VideoPipeline;
  presenter: FramePresenter;
  audio: AudioPlayer | null;
  stats: StreamStats;
  delay: DelayTracker;
  congestion: CongestionDetector;
  clock: TimestampUnwrapper;
  frameUs: number;
  rttMs: number | null;
  live: boolean;
  /** 量瀏覽器有沒有被占住 */
  pulse: ReturnType<typeof setInterval>;
}

export class SunPlayer {
  readonly input: InputController;
  /** 「慢在哪一段」的資料，一直在收集；重新連線後時間軸接著畫 */
  readonly trace = new LatencyTrace();
  private readonly now: () => number;
  private readonly policy = new ReconnectPolicy();
  private readonly auto = new AutoBitrate();
  private gen = 0;
  private session: SunSession | null = null;
  private stream: Stream | null = null;
  private phase: Phase = "connecting";
  private retry: { at: number; attempt: number; timer: ReturnType<typeof setTimeout> } | null = null;
  private readonly ticker: ReturnType<typeof setInterval>;
  private everLive = false;
  private disposed = false;
  private currentKbps = 0;
  private congestedAt: number | null = null;
  private congestedDismissed = false;
  private idleAt: number | null = null;
  private maxAt: number | null = null;
  private size = { width: 0, height: 0 };

  constructor(private readonly host: PlayerHost) {
    this.now = host.now ?? (() => performance.now());
    this.input = new InputController(host.canvas, {
      send: (b) => this.session?.send(b) ?? false,
      videoSize: () => this.size,
      prefs: () => host.prefs(),
      hotkey: (k) => host.hotkey(k),
      gesture: () => this.stream?.audio?.resume(),
      activity: () => this.active(),
      lockChanged: (lock) => host.update({ lock }),
      padsChanged: () => host.update({ pads: this.input.pads.list() }),
      inside: (v) => host.inside?.(v),
      mac: host.mac, getGamepads: host.getGamepads, raf: host.raf, caf: host.caf,
    });
    this.input.rumble.setEnabled(host.prefs().rumble);
    this.ticker = setInterval(() => this.tick(), TICK_MS);
    document.addEventListener("visibilitychange", this.onVisibility);
  }

  private readonly onVisibility = () => this.trace.visible(this.now(), document.visibilityState !== "hidden");

  /** 開始連線；結束或出錯之後再按「重新連線」也是這一支 */
  start(): void {
    this.policy.reset();
    this.auto.newViewing();
    this.reconnect();
  }

  /** 重連倒數中按「立即重連」：不等，但次數照算 */
  reconnectNow(): void {
    if (this.retry) this.reconnect();
  }

  /** 倒數中不想等了 */
  cancelRetry(): void {
    if (this.retry) this.conclude({ kind: "ended", reason: "user" });
  }

  /** 畫質、編碼、解析度、更新率改了：重新連線（5.3）。已經結束時只存設定，下次連線才用 */
  async applySettings(keepLowered = false): Promise<void> {
    if (!keepLowered) this.restoreRate();
    if (this.phase === "ended" || this.phase === "error" || this.phase === "leaving" || this.disposed) return;
    this.policy.reset();
    const s = this.session;
    const gen = ++this.gen;
    this.clearRetry();
    this.input.suspend();
    this.input.setLive(false);
    this.set({ phase: "switching", retry: null });
    const end = s ? await s.finish("leave") : null;
    if (gen !== this.gen) return;
    // 等待的時候被別的原因結束（權限收回、換到別的分頁）：不可以再連回去
    if (end?.kind === "ended" && end.reason !== "user") { this.conclude(end); return; }
    this.reconnect();
  }

  /** 按「恢復」：取消自動調降 */
  restoreQuality(): Promise<void> { return this.applySettings(); }

  dismissCongestion(): void {
    this.congestedDismissed = true;
    this.host.update({ congested: false });
  }

  /** 目前要求的位元率（後端核准的為準） */
  get bitrateKbps(): number { return this.currentKbps; }

  /** 6.4：中斷連線或結束工作階段 */
  async leave(how: "leave" | "quit"): Promise<void> {
    if (this.phase === "ended" || this.phase === "error" || this.disposed) return;
    const s = this.session;
    if (!s) { this.conclude({ kind: "ended", reason: "user" }); return; }
    // 正在改設定重連時按中斷：讓那一次作廢，這條連線由這裡結束
    const gen = ++this.gen;
    this.input.suspend();
    this.input.setLive(false);
    this.set({ phase: "leaving", leaving: how });
    const end = await s.finish(how);
    if (gen === this.gen) this.conclude(end ?? { kind: "ended", reason: "user" });
  }

  sendText(text: string, mode: SendTextMode, signal: AbortSignal, progress: (sent: number) => void): Promise<SendTextResult> {
    this.input.releaseAll();
    const s = this.session;
    return sendText(text, mode, {
      connected: () => s !== null && this.session === s && this.phase === "live",
      send: (b) => { this.active(); return this.session?.send(b) ?? false; },
      keyboard: this.input.keyboard, signal, progress,
    });
  }

  async specialKey(k: SpecialKey): Promise<void> {
    if (this.phase !== "live") return;
    this.input.releaseAll();
    await pressCombo(this.input.keyboard, SPECIAL_KEYS[k]);
  }

  setVolume(): void {
    const p = this.host.prefs();
    this.stream?.audio?.setVolume(p.volume, p.muted);
  }

  /** 使用者按了「點一下啟用聲音」 */
  resumeAudio(): void { this.stream?.audio?.resume(); }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.gen++;
    // 先送出「全部放開」再關連線
    this.input.dispose();
    clearInterval(this.ticker);
    document.removeEventListener("visibilitychange", this.onVisibility);
    this.clearRetry();
    this.teardown();
  }

  // ── 連線 ──

  private reconnect(): void {
    if (this.disposed) return;
    const gen = ++this.gen;
    this.clearRetry();
    this.teardown();
    this.idleAt = this.maxAt = null;
    this.congestedAt = null;
    this.set({
      phase: "connecting", stage: "ticket", error: null, ticketError: null, endedReason: null, retry: null,
      leaving: null, congested: false, idleSoon: null, maxSoon: null,
    });
    void this.connect(gen);
  }

  private async connect(gen: number): Promise<void> {
    const p = this.host.prefs();
    const limits = this.host.limits();
    const { width, height } = resolveSize(p.resolution, this.host.windowSize(), limits);
    const fps = Math.min(p.fps, limits?.maxFps ?? p.fps);
    const codecs = await probeCodecs(width, height, fps);
    if (gen !== this.gen) return;
    const pick = pickCodec(p.codec, codecs);
    this.host.update({ codecs, unsupported: pick.unsupported && p.codec !== "auto" ? p.codec : null });
    if (!pick.codec) { this.conclude({ kind: "error", error: sunError("sun_no_decoder") }); return; }

    let t: { ticket: string; wsUrl: string };
    try {
      t = await this.host.requestTicket();
    } catch (e) {
      if (gen === this.gen) this.failed(ticketFailure(e), e);
      return;
    }
    if (gen !== this.gen) return;
    const cap = limits?.maxBitrateKbps ?? MAX_KBPS;
    const bitrateKbps = Math.min(this.auto.override ?? targetBitrate(p, pick.codec, width, height, fps, cap), cap);
    this.currentKbps = bitrateKbps;
    this.host.update({ stage: "check" });
    try {
      this.session = this.open(gen, t.wsUrl, { ticket: t.ticket, width, height, fps, bitrateKbps, codecs, prefer: pick.prefer });
    } catch (e) {
      // 網址不合法等；沒有連線可以等它結束
      this.failed("sun_disconnected", null, e instanceof Error ? e.message : "");
    }
  }

  private open(gen: number, url: string, start: ConstructorParameters<typeof SunSession>[1]): SunSession {
    const mine = () => gen === this.gen;
    return new SunSession(url, start, {
      stage: (stage) => { if (mine()) this.host.update({ stage }); },
      ready: (info) => { if (mine()) this.ready(info); },
      video: (key, ts, data) => { if (mine()) this.video(key, ts, data); },
      audio: (data) => { if (mine()) this.stream?.audio?.push(data); },
      rumble: (id, low, high) => { if (mine() && this.stream?.live) this.input.rumble.dual(id, low, high); },
      triggerRumble: (id, l, r) => { if (mine() && this.stream?.live) this.input.rumble.trigger(id, l, r); },
      rtt: (ms) => {
        if (!mine() || !this.stream) return;
        this.stream.rttMs = ms;
        this.trace.hostRtt(this.now(), ms);
      },
      trace: (m) => { if (mine() && this.stream) this.trace.server(this.now(), m); },
      notice: (code, params) => { if (mine()) this.notice(code, params); },
      stats: () => {
        const { fps, kbps, decodeMs, delayMs, dropped } = this.snapshot();
        return { fps, kbps, decodeMs, delayMs, dropped };
      },
      end: (e) => { if (mine()) this.ended(e); },
    }, this.now);
  }

  private ready(info: ReadyInfo): void {
    const now = this.now();
    this.currentKbps = info.bitrateKbps;
    const stats = new StreamStats();
    const congestion = new CongestionDetector(now);
    const presenter = new FramePresenter({
      draw: (f) => this.draw(f),
      resize: (width, height) => {
        this.host.canvas.width = width;
        this.host.canvas.height = height;
        this.size = { width, height };
        this.host.update({ video: this.size });
      },
      raf: this.host.raf, caf: this.host.caf,
    });
    const video = new VideoPipeline(info, {
      frame: (f) => {
        const lost = presenter.dropped;
        this.trace.decoded(this.now(), f.timestamp);
        presenter.push(f);
        this.trace.dropped(this.now(), "paint", presenter.dropped - lost);
      },
      requestKeyframe: () => { if (this.session?.requestKeyframe()) congestion.requested(this.now()); },
      failed: () => this.session?.fail(sunError("sun_decode_failed", codecString(info.codec, info.width, info.height, info.fps))),
      decoded: (ms) => stats.decoded(this.now(), ms),
    }, this.now);
    const p = this.host.prefs();
    let audio: AudioPlayer | null = null;
    if (info.audio) {
      // 建構時就可能通知（瀏覽器不支援），那時 stream 還沒換成這一個；下面會一起送出
      audio = new AudioPlayer(info.audio, {
        volume: p.volume, muted: p.muted,
        changed: (s) => { if (audio && this.stream?.audio === audio) this.host.update({ audio: s }); },
      });
    }
    this.stream = {
      video, presenter, audio, stats, congestion, delay: new DelayTracker(1e6 / info.fps), clock: new TimestampUnwrapper(),
      frameUs: 1e6 / info.fps, rttMs: null, live: false,
      pulse: setInterval(() => this.trace.pulse(this.now()), PULSE_MS),
    };
    this.trace.begin(now, info.fps);
    this.onVisibility();
    this.host.update({ ready: info, stage: "frame", audio: audio?.state ?? null });
  }

  private video(key: boolean, ts: number, data: Uint8Array): void {
    const s = this.stream;
    if (!s) return;
    const now = this.now();
    const { us, discontinuity } = s.clock.push(ts, s.frameUs);
    if (discontinuity) s.delay.reset();
    s.stats.received(now, data.byteLength);
    s.delay.push(now, us);
    if (key) s.congestion.keyframe(now);
    this.trace.arrived(now, ts, us, discontinuity);
    const lost = s.video.dropped;
    s.video.push(key, us, data);
    this.trace.dropped(now, "decode", s.video.dropped - lost);
  }

  private draw(f: VideoFrame): void {
    const ctx = this.host.canvas.getContext("2d", { alpha: false, desynchronized: true });
    if (!ctx) return;
    ctx.drawImage(f, 0, 0);
    const s = this.stream;
    if (!s) return;
    s.stats.painted(this.now());
    this.trace.painted(this.now(), f.timestamp);
    if (!s.live) this.live(s);
  }

  /** 第一張畫面真的出現了 */
  private live(s: Stream): void {
    s.live = true;
    this.session?.firstFrame();
    if (this.phase !== "connecting") return;      // 已經按了中斷，或正在改設定
    this.policy.live(this.now());
    this.auto.live(this.now());
    this.set({ phase: "live", hasFrame: true });
    this.input.setLive(true);
    if (this.everLive) return;
    this.everLive = true;
    this.host.connected();
  }

  // ── 結束與重連 ──

  private ended(e: SessionEnd): void {
    if (e.kind === "ended") this.conclude(e);
    else this.failed(e.error.code, null, e.error.detail, e.error);
  }

  /** 一次連線失敗：能重連就倒數，不能就停在錯誤畫面 */
  private failed(code: string, ticketError: unknown, detail = "", error = sunError(code, detail)): void {
    const plan = this.policy.next(code, this.now());
    if (!plan) {
      this.conclude({ kind: "error", error }, ticketError);
      return;
    }
    this.gen++;
    this.stop();
    this.input.gameMouse.pause();
    this.retry = {
      at: this.now() + plan.delayMs, attempt: plan.attempt,
      timer: setTimeout(() => this.reconnect(), plan.delayMs),
    };
    this.set({ phase: "retrying", error: ticketError ? null : error, ticketError });
    this.countdown();
  }

  /** 不再自動重連 */
  private conclude(e: SessionEnd, ticketError: unknown = null): void {
    this.gen++;
    this.stop();
    this.input.gameMouse.exit();
    const base = { retry: null, leaving: null, congested: false, idleSoon: null, maxSoon: null };
    if (e.kind === "ended") {
      this.set({ ...base, phase: "ended", endedReason: e.reason, error: null, ticketError: null });
      this.host.ended(e.reason);
    } else {
      this.set({ ...base, phase: "error", error: ticketError ? null : e.error, ticketError });
      this.host.ended(e.error.code);
    }
  }

  private stop(): void {
    this.clearRetry();
    this.input.setLive(false);
    this.teardown();
  }

  private teardown(): void {
    this.session?.abort();
    this.session = null;
    const s = this.stream;
    this.stream = null;
    if (!s) return;
    clearInterval(s.pulse);
    s.video.close();
    s.presenter.close();
    s.audio?.close();
    this.host.update({ audio: null });
  }

  private clearRetry(): void {
    if (this.retry) clearTimeout(this.retry.timer);
    this.retry = null;
  }

  // ── 每秒一次 ──

  private tick(): void {
    this.countdown();
    const s = this.stream;
    if (!s) return;
    s.video.tick();
    const stats = this.snapshot();
    this.host.update({ stats, idleSoon: this.left(this.idleAt), maxSoon: this.left(this.maxAt) });
    if (this.phase === "live") this.checkCongestion(s, stats.delayMs);
  }

  private snapshot(): PlayerStats {
    const s = this.stream;
    if (!s) return { ...NO_STATS };
    const now = this.now();
    return {
      ...s.stats.snapshot(now), delayMs: Math.round(s.delay.value(now)),
      dropped: s.video.dropped + s.presenter.dropped, rttMs: s.rttMs,
    };
  }

  private checkCongestion(s: Stream, delayMs: number): void {
    const now = this.now();
    const bad = s.congestion.check(now, delayMs) !== null;
    if (bad && this.host.prefs().quality === "auto" && this.currentKbps > MIN_KBPS) {
      const lowered = this.auto.lower(now, this.currentKbps);
      if (lowered !== null) {
        this.host.update({ loweredTo: lowered });
        void this.applySettings(true);
        return;
      }
    }
    if (bad) this.congestedAt = now;
    else if (this.congestedAt !== null && now - this.congestedAt >= CONGESTED_HOLD_MS) {
      this.congestedAt = null;
      this.congestedDismissed = false;
    }
    this.host.update({ congested: this.congestedAt !== null && !this.congestedDismissed });
  }

  private countdown(): void {
    if (!this.retry) return;
    this.host.update({
      retry: { attempt: this.retry.attempt, total: this.policy.total, seconds: this.left(this.retry.at) ?? 0 },
    });
  }

  private left(at: number | null): number | null {
    return at === null ? null : Math.max(0, Math.ceil((at - this.now()) / 1000));
  }

  private notice(code: string, params: Record<string, unknown>): void {
    const sec = Number(params.seconds);
    const at = this.now() + (Number.isFinite(sec) && sec > 0 ? sec : 0) * 1000;
    if (code === "sun_idle_soon") this.idleAt = at;
    else if (code === "sun_max_soon") this.maxAt = at;
    else return;
    this.host.update({ idleSoon: this.left(this.idleAt), maxSoon: this.left(this.maxAt) });
  }

  /** 使用者又操作了：收起「即將因為沒有操作而中斷」 */
  private active(): void {
    if (this.idleAt === null) return;
    this.idleAt = null;
    this.host.update({ idleSoon: null });
  }

  private restoreRate(): void {
    this.auto.restore();
    this.host.update({ loweredTo: null });
  }

  private set(patch: Partial<PlayerState> & { phase: Phase }): void {
    this.phase = patch.phase;
    this.host.update(patch);
  }
}

/** 拿票券失敗：後端有給代碼就照代碼；連不上或 5xx 當成斷線可以重試；4xx 不重試 */
function ticketFailure(e: unknown): string {
  const r = (e as { response?: { status?: number; data?: { detail_code?: unknown; detail?: { code?: unknown } } } } | null)?.response;
  const code = r?.data?.detail_code ?? r?.data?.detail?.code;
  if (typeof code === "string" && SUN_ERROR_CODES.includes(code)) return code;
  if (r?.status !== undefined && r.status < 500) return "ticket_rejected";
  return "sun_disconnected";
}
