import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { initialState, SunPlayer, type PlayerState } from "../player";
import { DEFAULT_PREFS, type StreamLimits, type SunPrefs } from "../quality";
import { FakeDecoder, FakeFrame, FakeRaf, installWebCodecs } from "./fakes";
import { FakeSocket, READY } from "./fakeSunshine";
import { hostEndMsg, unhex } from "./wire";

const flush = async () => { for (let i = 0; i < 12; i++) await Promise.resolve(); };

describe("播放器的流程", () => {
  let canvas: HTMLCanvasElement;
  let state: PlayerState;
  let prefs: SunPrefs;
  let limits: StreamLimits | undefined;
  let p: SunPlayer;
  let tickets: number;
  let failTicket: unknown[];
  let ended: string[];
  let connected: number;
  let drawn: number;
  const raf = new FakeRaf();
  const ws = () => FakeSocket.last;
  const start = () => ws().text[0] as Record<string, unknown>;

  beforeEach(async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "performance"] });
    installWebCodecs();
    FakeSocket.all = [];
    vi.stubGlobal("WebSocket", FakeSocket);
    canvas = document.createElement("canvas");
    canvas.tabIndex = 0;
    document.body.append(canvas);
    canvas.getBoundingClientRect = () => ({ left: 0, top: 0, width: 1920, height: 1080 }) as DOMRect;
    drawn = 0;
    canvas.getContext = (() => ({ drawImage: () => { drawn++; } })) as unknown as typeof canvas.getContext;
    state = initialState();
    prefs = { ...DEFAULT_PREFS };
    limits = undefined;
    tickets = 0; failTicket = []; ended = []; connected = 0;
    p = new SunPlayer({
      canvas, mac: false, prefs: () => prefs, limits: () => limits, windowSize: () => ({ width: 801, height: 601, dpr: 2 }),
      requestTicket: async () => {
        tickets++;
        const f = failTicket.shift();
        if (f) throw f;
        return { ticket: `T${tickets}`, wsUrl: "wss://x/ws" };
      },
      update: (s) => { state = { ...state, ...s }; },
      connected: () => { connected++; }, ended: (r) => { ended.push(r); },
      hotkey: () => {}, getGamepads: () => [], raf: raf.request, caf: raf.cancel,
    });
    p.start();
    await flush();
  });
  afterEach(() => { p.dispose(); canvas.remove(); vi.useRealTimers(); vi.unstubAllGlobals(); expect(FakeFrame.open).toBe(0); });

  let ts = 0;
  const frame = (key: boolean) => { ts += 1500; ws().video(key, ts); };
  const goLive = async (r = READY) => {
    ws().open(); ws().json(r);
    frame(true);
    FakeDecoder.last.output(1);
    raf.tick();
    await flush();
  };
  /** 過 n 秒，期間持續有探測（線路是好的） */
  const pass = async (sec: number, each?: (i: number) => void) => {
    for (let i = 0; i < sec; i++) {
      if (ws().readyState === 1) ws().bytes(unhex("10 01"));
      each?.(i);
      vi.advanceTimersByTime(1000);
      await flush();
    }
  };
  const key = (type: "keydown" | "keyup") =>
    canvas.dispatchEvent(new KeyboardEvent(type, { code: "KeyA", key: "a", bubbles: true, cancelable: true }));

  it("一路到出現畫面：階段、first_frame、connected 只通知一次", async () => {
    expect(state.stage).toBe("check");
    ws().open();
    expect(start()).toEqual({ t: "start", ticket: "T1", width: 1920, height: 1080, fps: 60, bitrate_kbps: 15000, codecs: ["h264", "hevc", "av1"] });
    ws().json({ t: "stage", stage: "host" });
    expect(state.stage).toBe("host");
    ws().json(READY);
    expect(state.stage).toBe("frame");
    expect(state.audio).toBe("unsupported");       // jsdom 沒有 AudioDecoder：畫面照常
    frame(true);
    expect(state.phase).toBe("connecting");
    FakeDecoder.last.output(1, 1280, 720);
    expect(state).toMatchObject({ phase: "live", hasFrame: true, video: { width: 1280, height: 720 } });
    expect([canvas.width, canvas.height, drawn, connected]).toEqual([1280, 720, 1, 1]);
    expect(ws().text[1]).toMatchObject({ t: "first_frame" });
  });

  it("設定換成 start 的內容：指定編碼、符合視窗、上限", async () => {
    prefs = { ...prefs, codec: "av1", resolution: "window", fps: 120, quality: "sharp" };
    limits = { maxWidth: 1280, maxHeight: 720, maxFps: 60, maxBitrateKbps: 6000 };
    p.start();
    await flush();
    ws().open();
    expect(start()).toMatchObject({ width: 958, height: 720, fps: 60, bitrate_kbps: expect.any(Number), prefer: "av1" });
    expect(start().bitrate_kbps as number).toBeLessThanOrEqual(6000);
  });
  it("沒有 WebCodecs：不拿票券，直接說明", async () => {
    vi.stubGlobal("VideoDecoder", undefined);
    const n = tickets;
    p.start();
    await flush();
    expect(state).toMatchObject({ phase: "error", error: { code: "sun_no_decoder" } });
    expect(tickets).toBe(n);
    expect(ended).toEqual(["sun_no_decoder"]);
  });
  it("指定的編碼解不了：改用自動並提示", async () => {
    vi.spyOn(FakeDecoder, "isConfigSupported").mockImplementation(async (c) => ({ supported: !c.codec.startsWith("hev"), config: c }));
    prefs = { ...prefs, codec: "hevc" };
    p.start();
    await flush();
    ws().open();
    expect(state.unsupported).toBe("hevc");
    expect(start()).toMatchObject({ codecs: ["h264", "av1"] });
    expect(start()).not.toHaveProperty("prefer");
    vi.restoreAllMocks();
  });

  it.each([60, 30])("時間戳不連續之後，解碼時間照樣更新（%i fps）", async (fps) => {
    await goLive({ ...READY, fps });
    vi.advanceTimersByTime(3000);
    await flush();
    const decode = (raw: number, ms: number) => {
      ws().video(false, raw);
      vi.advanceTimersByTime(ms);
      const c = FakeDecoder.last.chunks;
      FakeDecoder.last.output(c[c.length - 1].timestamp);
      raf.tick();
    };
    decode(ts + 3_000_000_000, 7);             // 主機重新開始計時
    decode(ts + 3_000_020_000, 7);
    vi.advanceTimersByTime(1000 - 14);
    expect(state.stats.decodeMs).toBe(7);
  });

  describe("慢在哪一段（5.4）", () => {
    const cell = () => p.trace.cells(performance.now(), 1)[0];
    it("收到、解碼、畫出、後端的 trace 都接上；重新連線後時間軸還在", async () => {
      await goLive();
      vi.advanceTimersByTime(1000);
      ws().video(false, ts + 30_000);
      vi.advanceTimersByTime(7);
      FakeDecoder.last.output(30_000);          // 第一張是 0
      expect(cell().seg[4]).toBe(0);
      expect(cell().seg[3]).toBe(7);
      ws().json({ t: "trace", span: 500, frames: [[ts + 30_000, 10, 13]], audio: [100, 70], rtt: 6, lag: 2 });
      ws().json({ t: "rtt", ms: 9, var_ms: 1 });
      expect(cell()).toMatchObject({ audio: 70, rtt: 6, lag: 2, hostRtt: 9 });
      expect(cell().seg.slice(0, 3)).toEqual([0, 3, 3]);
      ws().drop();
      vi.advanceTimersByTime(1000);
      await flush();
      ws().open(); ws().json(READY);
      expect(p.trace.cells(performance.now(), 8).some((c) => c.audio === 70)).toBe(true);
    });
    it("丟掉的畫格分得出是解碼還是顯示", async () => {
      await goLive();
      FakeDecoder.last.output(5); FakeDecoder.last.output(6); FakeDecoder.last.output(7);   // 同一個影格內：中間那張被取代
      FakeDecoder.last.decodeQueueSize = 9;
      frame(false); frame(false);
      expect(cell()).toMatchObject({ lostPaint: 1, lostDecode: 2 });
      raf.tick();
    });
    it("瀏覽器被占住時記下晚了多久；斷線之後停下來", async () => {
      await goLive();
      vi.advanceTimersByTime(500);
      expect(cell().late).toBe(0);
      ws().drop();
      const n = vi.getTimerCount();
      vi.advanceTimersByTime(50);
      expect(vi.getTimerCount()).toBe(n);
      expect(p.trace.snapshot(performance.now()).extra.late.over).toBe(false);
    });
    it("分頁轉到背景：不記，也不下結論", async () => {
      await goLive();
      vi.advanceTimersByTime(4000);
      expect(p.trace.snapshot(performance.now()).verdict).not.toBe("collecting");
      const v = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
      document.dispatchEvent(new Event("visibilitychange"));
      expect(p.trace.snapshot(performance.now()).verdict).toBe("collecting");
      v.mockRestore();
      document.dispatchEvent(new Event("visibilitychange"));
      vi.advanceTimersByTime(3000);
      expect(p.trace.snapshot(performance.now()).verdict).not.toBe("collecting");
    });
  });

  describe("自動重連（6.3）", () => {
    it("間隔 1、2、4、8 秒共 4 次，每次都是新票券；用完就停", async () => {
      await goLive();
      const waits: number[] = [];
      ws().drop();
      while (state.phase === "retrying") {
        expect(state.hasFrame).toBe(true);
        waits.push(state.retry!.seconds);
        expect(state.retry).toMatchObject({ attempt: waits.length, total: 4 });
        vi.advanceTimersByTime(state.retry!.seconds * 1000);
        await flush();
        ws().open(); ws().drop();
      }
      expect(waits).toEqual([1, 2, 4, 8]);
      expect(FakeSocket.all.map((w) => w.text[0].ticket)).toEqual(["T1", "T2", "T3", "T4", "T5"]);
      expect(state).toMatchObject({ phase: "error", error: { code: "sun_disconnected" }, retry: null });
      expect(ended).toEqual(["sun_disconnected"]);
    });
    it("重連期間不送輸入，也不補送；連上之後照常", async () => {
      await goLive();
      canvas.focus();
      key("keydown");
      expect(ws().input).toHaveLength(1);
      const old = ws();
      old.drop();
      key("keyup"); key("keydown"); key("keyup");
      vi.advanceTimersByTime(1000);
      await flush();
      key("keydown"); key("keyup");
      ws().open(); ws().json(READY);
      key("keydown"); key("keyup");
      expect(old.input).toHaveLength(1);
      expect(ws().input).toEqual([]);
      frame(true); FakeDecoder.last.output(1); raf.tick();
      expect(ws().input).toEqual([]);
      key("keydown");
      expect(ws().input).toHaveLength(1);
    });
    it("不可重試的代碼、每一種 ended：都不重連", async () => {
      for (const code of ["sun_not_permitted", "sun_busy", "sun_capacity", "sun_not_paired", "sun_start_failed", "sun_protocol", "brand_new"]) {
        p.start(); await flush();
        ws().open(); ws().json({ t: "error", code, params: {}, detail: "x" });
        expect(state).toMatchObject({ phase: "error", error: { code, detail: "x" } });
      }
      for (const reason of ["user", "idle", "revoked", "admin", "expired", "host_closed", "superseded", "brand_new"]) {
        p.start(); await flush();
        await goLive();
        ws().json({ t: "ended", reason, resumable: true });
        expect(state).toMatchObject({ phase: "ended", endedReason: reason });
      }
      const n = tickets;
      vi.advanceTimersByTime(60_000); await flush();
      expect(tickets).toBe(n);
    });
    it("主機結束不重連，編碼器失敗才重連", async () => {
      await goLive();
      ws().bytes(hostEndMsg(0x80030023));
      expect(state).toMatchObject({ phase: "error", error: { code: "sun_host_ended" } });
      p.start(); await flush(); await goLive();
      ws().bytes(hostEndMsg(0x800e9403));
      expect(state.phase).toBe("retrying");
    });
    it("票券過期只換一次", async () => {
      for (let i = 0; i < 2; i++) {
        ws().open(); ws().json({ t: "error", code: "sun_ticket_invalid", params: {} });
        vi.advanceTimersByTime(1000); await flush();
      }
      expect(state).toMatchObject({ phase: "error", error: { code: "sun_ticket_invalid" } });
      expect(tickets).toBe(2);
    });
    it("拿票券失敗：4xx 停下來並保留原始錯誤，連不上與 5xx 才重試", async () => {
      const deny = { response: { status: 403, data: { detail: "no", detail_code: "sun_not_permitted" } } };
      failTicket = [deny];
      p.start(); await flush();
      expect(state).toMatchObject({ phase: "error", ticketError: deny, error: null });
      failTicket = [new Error("network"), { response: { status: 503 } }, { response: { status: 422 } }];
      p.start(); await flush();
      expect(state.phase).toBe("retrying");
      vi.advanceTimersByTime(1000); await flush();
      expect(state).toMatchObject({ phase: "retrying", retry: { attempt: 2 } });
      vi.advanceTimersByTime(2000); await flush();
      expect(state.phase).toBe("error");
    });
    it("立即重連、取消", async () => {
      await goLive();
      ws().drop();
      p.reconnectNow(); await flush();
      expect(tickets).toBe(2);
      ws().open(); ws().drop();
      expect(state.retry).toMatchObject({ attempt: 2 });
      p.cancelRetry();
      vi.advanceTimersByTime(60_000); await flush();
      expect(tickets).toBe(2);
      expect(state).toMatchObject({ phase: "ended", endedReason: "user" });
    });
    it("連續解碼失敗：停下來建議換編碼", async () => {
      await goLive();
      for (let i = 0; i < 5; i++) { FakeDecoder.last.fail(); if (state.phase === "live") frame(true); }
      expect(state).toMatchObject({ phase: "error", error: { code: "sun_decode_failed" } });
      expect(ws().closedByPlayer).toBe(true);
    });
  });

  describe("改設定（5.3）", () => {
    it("先 leave 等 ended，再用新票券與新設定連線；不算重試", async () => {
      await goLive();
      prefs = { ...prefs, quality: "custom", customKbps: 4000 };
      const done = p.applySettings();
      expect(state).toMatchObject({ phase: "switching", hasFrame: true });
      expect(ws().text[ws().text.length - 1]).toEqual({ t: "leave" });
      expect(tickets).toBe(1);
      ws().json({ t: "ended", reason: "user" });
      await done; await flush();
      ws().open();
      expect(start()).toMatchObject({ ticket: "T2", bitrate_kbps: 4000 });
      expect(ended).toEqual([]);
    });
    it("按下時正按著的鍵先放開", async () => {
      await goLive();
      canvas.focus();
      key("keydown");
      void p.applySettings();
      expect(ws().input.map((m) => m.t === "key" && m.down)).toEqual([true, false]);
    });
    it("連改兩次只連一次，用最後的設定", async () => {
      await goLive();
      const first = ws();
      prefs = { ...prefs, fps: 30 }; void p.applySettings();
      prefs = { ...prefs, fps: 120 }; void p.applySettings();
      first.json({ t: "ended", reason: "user" });
      await flush();
      ws().open();
      expect(FakeSocket.all).toHaveLength(2);
      expect(start()).toMatchObject({ fps: 120 });
    });
    it("等待時被別人中斷：不可以再連回去", async () => {
      await goLive();
      const done = p.applySettings();
      ws().json({ t: "ended", reason: "superseded" });
      await done; await flush();
      expect(state).toMatchObject({ phase: "ended", endedReason: "superseded" });
      expect(tickets).toBe(1);
    });
    it("已經結束時不會自己連上", async () => {
      await goLive();
      ws().json({ t: "ended", reason: "idle" });
      await p.applySettings(); await flush();
      expect(tickets).toBe(1);
    });
  });

  describe("壅塞（5.2、5.3）", () => {
    /** Gateway 丟過畫格：不是自己要的關鍵畫格 */
    const congested = () => pass(12, (i) => { if (i > 4) frame(true); });
    /** 調降之後：等舊的連線結束，再用新的連線看到畫面 */
    const relive = async () => { ws().json({ t: "ended", reason: "user" }); await flush(); await goLive(); };
    it("自動：以 0.6 倍重連，不自動調高，按恢復才回來", async () => {
      await goLive();
      await congested();
      expect(state).toMatchObject({ phase: "switching", loweredTo: 9000 });
      ws().json({ t: "ended", reason: "user" }); await flush();
      ws().open();
      expect(start()).toMatchObject({ bitrate_kbps: 9000 });
      void p.restoreQuality(); await flush();
      ws().drop(); await flush();
      ws().open();
      expect(state.loweredTo).toBeNull();
      expect(start()).toMatchObject({ bitrate_kbps: 15000 });
    });
    it("調降重連後 60 秒內又壅塞：只提示不再重連，按恢復才會再調", async () => {
      await goLive();
      await congested();
      await relive();
      const n = tickets;
      await congested();
      expect(state).toMatchObject({ phase: "live", congested: true, loweredTo: 9000 });
      await pass(100, () => frame(true));
      expect(state.phase).toBe("live");
      expect(tickets).toBe(n);
      void p.restoreQuality(); await flush();
      await relive();
      await congested();
      expect(state).toMatchObject({ phase: "switching", loweredTo: 9000 });
    });
    it("隔得夠久可以再調一次，但最多兩次，之後只提示", async () => {
      await goLive();
      await congested(); await relive();
      await pass(61);
      await congested();
      expect(state).toMatchObject({ phase: "switching", loweredTo: 9000 });
      await relive();
      await pass(61);
      await congested();
      expect(state).toMatchObject({ phase: "live", congested: true });
    });
    it("不是自動：只提示，可以關掉", async () => {
      prefs = { ...prefs, quality: "sharp" };
      await goLive();
      await congested();
      expect(state).toMatchObject({ phase: "live", congested: true });
      p.dismissCongestion();
      await pass(2);
      expect(state).toMatchObject({ phase: "live", congested: false });
    });
    it("靜止的桌面：沒有新畫格也不提示", async () => {
      await goLive();
      await pass(40);
      expect(state).toMatchObject({ phase: "live", congested: false, loweredTo: null });
      expect(state.stats.fps).toBe(0);
    });
  });

  describe("即將中斷的提示", () => {
    it("沒有操作：倒數，一操作就收起來；時間上限不會因為操作收起來", async () => {
      await goLive();
      ws().json({ t: "notice", code: "sun_idle_soon", params: { seconds: 60 } });
      ws().json({ t: "notice", code: "sun_max_soon", params: { seconds: 300 } });
      ws().json({ t: "notice", code: "something_else", params: { seconds: 1 } });
      expect(state).toMatchObject({ idleSoon: 60, maxSoon: 300 });
      await pass(3);
      expect(state).toMatchObject({ idleSoon: 57, maxSoon: 297 });
      canvas.focus();
      key("keydown");
      expect(state).toMatchObject({ idleSoon: null, maxSoon: 297 });
      await pass(1);
      expect(state.idleSoon).toBeNull();
    });
  });

  describe("中斷與結束", () => {
    it("放開按鍵 → leave → 等 ended", async () => {
      await goLive();
      canvas.focus();
      key("keydown");
      void p.leave("leave");
      expect(state).toMatchObject({ phase: "leaving", leaving: "leave" });
      expect(ws().input).toHaveLength(2);
      ws().json({ t: "ended", reason: "user" }); await flush();
      expect(state).toMatchObject({ phase: "ended", endedReason: "user", leaving: null });
      expect(ended).toEqual(["user"]);
    });
    it("5 秒沒有回應也會結束", async () => {
      await goLive();
      void p.leave("quit");
      expect(ws().text[ws().text.length - 1]).toEqual({ t: "quit" });
      vi.advanceTimersByTime(5000); await flush();
      expect(state.phase).toBe("ended");
      expect(ws().closedByPlayer).toBe(true);
    });
    it("還在拿票券就中斷：之後的票券不會再連上", async () => {
      p.start();
      await p.leave("leave");
      await flush();
      expect(state.phase).toBe("ended");
      expect(FakeSocket.all).toHaveLength(1);
    });
    it("卸載：先送放開再關閉，之後什麼都不做", async () => {
      await goLive();
      canvas.focus();
      key("keydown");
      const w = ws();
      p.dispose();
      expect(w.input).toHaveLength(2);
      expect(w.closedByPlayer).toBe(true);
      vi.advanceTimersByTime(60_000); await flush();
      expect(tickets).toBe(1);
      expect(ended).toEqual([]);
    });
  });

  it("特殊按鍵與傳送文字經過同一條連線", async () => {
    await goLive();
    const run = p.specialKey("altTab");
    for (let i = 0; i < 6; i++) { vi.advanceTimersByTime(20); await flush(); }
    await run;
    expect(ws().input.map((m) => (m.t === "key" ? [m.vk, m.down] : null))).toEqual([[0xa4, true], [9, true], [9, false], [0xa4, false]]);
    const r = p.sendText("嗨", "unicode", new AbortController().signal, () => {});
    await flush();
    expect(await r).toBe("done");
    expect(ws().input).toHaveLength(5);
  });

  it("傳送文字途中斷線：停下來，重連之後不會有接著打的字或按著的鍵", async () => {
    await goLive();
    const r = p.sendText("A".repeat(50), "keys", new AbortController().signal, () => {});
    for (let i = 0; i < 5; i++) { vi.advanceTimersByTime(4); await flush(); }
    ws().drop(); await flush();
    for (let i = 0; i < 5; i++) { vi.advanceTimersByTime(4); await flush(); }
    expect(await r).toBe("disconnected");
    p.reconnectNow(); await flush();
    await goLive();
    canvas.focus();
    key("keydown");
    expect(ws().input).toMatchObject([{ t: "key", vk: 0x41, down: true, mods: 0 }]);
  });

  it("偵測到的編碼會告訴畫面，選單才能把解不了的反灰", () => {
    ws().open();
    expect(state.codecs?.length).toBeGreaterThan(0);
    expect(state.codecs).toEqual((start() as { codecs: string[] }).codecs);
  });
});
