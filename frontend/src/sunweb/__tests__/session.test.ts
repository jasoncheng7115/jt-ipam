import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { buildKey } from "../protocol";
import { SunSession, type SessionEnd, type SessionHandlers } from "../session";
import { FakeSocket, READY } from "./fakeSunshine";
import { hostEndMsg, rumbleMsg, unhex } from "./wire";

const START = { ticket: "T1", width: 1920, height: 1080, fps: 60, bitrateKbps: 15000, codecs: ["h264" as const] };

describe("連線（1、2.4、6.3、6.4）", () => {
  let h: { [K in keyof SessionHandlers]: ReturnType<typeof vi.fn> };
  let ends: SessionEnd[];
  let s: SunSession;
  let ws: FakeSocket;
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "performance"] });
    FakeSocket.all = [];
    vi.stubGlobal("WebSocket", FakeSocket);
    ends = [];
    h = {
      stage: vi.fn(), ready: vi.fn(), video: vi.fn(), audio: vi.fn(), rumble: vi.fn(), triggerRumble: vi.fn(),
      rtt: vi.fn(), trace: vi.fn(), notice: vi.fn(), end: vi.fn((e: SessionEnd) => { ends.push(e); }),
      stats: vi.fn(() => ({ fps: 60, decodeMs: 1.25, delayMs: 3, dropped: 0, kbps: 9000 })),
    };
    s = new SunSession("wss://x/ws", START, h as unknown as SessionHandlers);
    ws = FakeSocket.last;
  });
  afterEach(() => { s.abort(); vi.useRealTimers(); vi.unstubAllGlobals(); });
  const go = () => { ws.open(); ws.json(READY); };

  it("第一則是 start，票券不在網址裡", () => {
    expect(ws.binaryType).toBe("arraybuffer");
    ws.open();
    expect(ws.text).toEqual([{ t: "start", ticket: "T1", width: 1920, height: 1080, fps: 60, bitrate_kbps: 15000, codecs: ["h264"] }]);
    expect(ws.url).not.toContain("T1");
  });
  it("階段、ready、rtt、notice；不認得的忽略", () => {
    ws.open();
    ws.json({ t: "stage", stage: "gateway" });
    ws.json({ t: "whatever" });
    ws.raw("{not json");
    ws.json(READY);
    ws.json({ t: "rtt", ms: 3.5, var_ms: 1 });
    ws.json({ t: "notice", code: "sun_idle_soon", params: { seconds: 60 } });
    expect(h.stage).toHaveBeenCalledWith("gateway");
    expect(h.ready).toHaveBeenCalledWith(expect.objectContaining({ codec: "h264", endMode: "quit", keepSeconds: 60 }));
    expect(h.rtt).toHaveBeenCalledWith(3.5);
    ws.json({ t: "trace", span: 500, frames: [[7, 1, 2]], audio: [100, 5], rtt: null, lag: 0 });
    ws.json({ t: "trace", span: 500, frames: "x", audio: [100, 5], rtt: null, lag: 0 });
    expect(h.trace).toHaveBeenCalledTimes(1);
    expect(h.trace).toHaveBeenCalledWith(expect.objectContaining({ frames: [[7, 1, 2]], audio: [100, 5], rtt: null }));
    expect(h.notice).toHaveBeenCalledWith("sun_idle_soon", { seconds: 60 });
    expect(ends).toEqual([]);
  });

  describe("壅塞探測", () => {
    const probe = "10 00 ff 01 02 03 04 05";
    const echoed = () => ws.bin.map((m) => (m.t === "probe" ? Array.from(m.data) : null));
    const want = Array.from(unhex(probe));
    it("同一個事件裡原樣送回，尚未 ready 也一樣", () => {
      ws.open();
      ws.bytes(unhex(probe));
      expect(echoed()).toEqual([want]);
    });
    it("處理影像的程式正在忙、丟例外、分頁在背景都不影響", () => {
      go();
      const v = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
      h.video.mockImplementation(() => { ws.bytes(unhex(probe)); throw new Error("decoder"); });
      expect(() => ws.video(true, 1)).not.toThrow();
      expect(echoed()).toEqual([want]);
      ws.bytes(unhex(probe));
      expect(echoed()).toHaveLength(2);
      v.mockRestore();
    });
    it("正在中斷連線時也照回；最短與最長的都可以", () => {
      go();
      void s.finish("leave");
      ws.bytes(unhex("10"));
      ws.bytes(new Uint8Array(126).fill(0x10));
      expect(echoed().map((x) => x!.length)).toEqual([1, 126]);
    });
  });

  it("影像、聲音、震動；看不懂的只計數", () => {
    go();
    ws.video(true, 5, new Uint8Array([9]));
    ws.bytes(new Uint8Array([2, 7, 8]));
    ws.bytes(rumbleMsg(1, 2, 3));
    ws.bytes(unhex("00 00 55 06 00 01 00 02 00 03 00"));
    expect(h.video).toHaveBeenCalledWith(true, 5, new Uint8Array([9]));
    expect(h.audio).toHaveBeenCalledWith(new Uint8Array([7, 8]));
    expect(h.rumble).toHaveBeenCalledWith(1, 2, 3);
    expect(h.triggerRumble).toHaveBeenCalledWith(1, 2, 3);
    ws.bytes(unhex("77 01")); ws.bytes(unhex("01 01")); ws.bytes(new Uint8Array(0)); ws.raw(new Blob([]));
    expect(s.ignored).toBe(4);
    expect(ends).toEqual([]);
  });

  it("輸入：ready 之前、關閉之後都不送", () => {
    const b = buildKey(0x41, true, 0);
    expect(s.send(b)).toBe(false);
    ws.open();
    expect(s.send(b)).toBe(false);
    ws.json(READY);
    expect(s.send(b)).toBe(true);
    ws.drop();
    expect(s.send(b)).toBe(false);
    expect(ws.input).toHaveLength(1);
  });

  it("first_frame 只送一次，從送出 start 起算；stats 每 10 秒一則", () => {
    ws.open();
    vi.advanceTimersByTime(1234);
    ws.json(READY);
    s.firstFrame(); s.firstFrame();
    expect(ws.text.filter((m) => m.t === "first_frame")).toEqual([{ t: "first_frame", ms: 1234 }]);
    for (let i = 0; i < 25; i++) { vi.advanceTimersByTime(1000); ws.bytes(unhex("10 01")); }
    expect(ws.text.filter((m) => m.t === "stats")).toEqual([
      { t: "stats", fps: 60, decode_ms: 1.3, delay_ms: 3, dropped: 0, kbps: 9000 },
      { t: "stats", fps: 60, decode_ms: 1.3, delay_ms: 3, dropped: 0, kbps: 9000 },
    ]);
  });
  it("15 秒沒有第一張畫面", () => {
    go();
    for (let i = 0; i < 15; i++) { ws.bytes(unhex("10 01")); vi.advanceTimersByTime(1000); }
    expect(ends).toEqual([{ kind: "error", error: { code: "sun_first_frame_timeout", params: {}, detail: "" } }]);
    expect(ws.closedByPlayer).toBe(true);
  });
  it("等主機啟動時後端安靜很久：不算斷線，由第一張畫面的時限管", () => {
    ws.open();
    vi.advanceTimersByTime(14_900);
    expect(ends).toEqual([]);
  });
  it("超過 10 秒沒有任何訊息視為斷線", () => {
    go();
    s.firstFrame();
    vi.advanceTimersByTime(9000);
    ws.bytes(unhex("10 01"));
    vi.advanceTimersByTime(10_000);
    expect(ends).toEqual([]);
    vi.advanceTimersByTime(1500);
    expect(ends).toMatchObject([{ kind: "error", error: { code: "sun_disconnected" } }]);
  });
  it("連不上、或連太久：sun_disconnected，附上底層原文", () => {
    ws.drop(1006, "bad gateway");
    expect(ends).toEqual([{ kind: "error", error: { code: "sun_disconnected", params: {}, detail: "WebSocket 1006 bad gateway" } }]);
    s = new SunSession("wss://x/ws", START, h as unknown as SessionHandlers);
    vi.advanceTimersByTime(10_000);
    expect(ends).toHaveLength(2);
    expect(FakeSocket.last.closedByPlayer).toBe(true);
  });
  it("error 之後隨即關閉：只通知一次，以先到的為準", () => {
    ws.open();
    ws.json({ t: "error", code: "sun_busy", params: { user: "amy" }, detail: "raw" });
    ws.drop(1000);
    ws.json({ t: "ended", reason: "admin" });
    expect(ends).toEqual([{ kind: "error", error: { code: "sun_busy", params: { user: "amy" }, detail: "raw" } }]);
  });
  it("ended：原因原樣交給畫面", () => {
    go();
    ws.json({ t: "ended", reason: "superseded", resumable: true });
    expect(ends).toEqual([{ kind: "ended", reason: "superseded" }]);
  });
  it("主機結束：照原因碼", () => {
    go();
    ws.bytes(hostEndMsg(0x800e9403));
    expect(ends).toMatchObject([{ kind: "error", error: { code: "sun_encoder_failed" } }]);
  });
  it("權限被收回（4403）", () => {
    go();
    ws.drop(4403, "access revoked: permission");
    expect(ends).toEqual([{ kind: "ended", reason: "revoked" }]);
  });

  describe("中斷與結束（6.4）", () => {
    it("送出 leave 之後等 ended", async () => {
      go();
      const p = s.finish("leave");
      expect(ws.text[ws.text.length - 1]).toEqual({ t: "leave" });
      expect(s.send(buildKey(0x41, true, 0))).toBe(false);
      expect(ends).toEqual([]);
      ws.json({ t: "ended", reason: "user", resumable: true });
      await p;
      expect(ends).toEqual([{ kind: "ended", reason: "user" }]);
      expect(ws.closedByPlayer).toBe(true);
    });
    it("5 秒沒有回應就關閉，當成使用者結束", async () => {
      go();
      const p = s.finish("quit");
      expect(ws.text[ws.text.length - 1]).toEqual({ t: "quit" });
      vi.advanceTimersByTime(4900);
      expect(ends).toEqual([]);
      vi.advanceTimersByTime(200);
      await p;
      expect(ends).toEqual([{ kind: "ended", reason: "user" }]);
    });
    it("等待期間主機先結束、或直接斷線：都是使用者自己結束", () => {
      go();
      void s.finish("quit");
      ws.bytes(hostEndMsg(0x80030023));
      expect(ends).toEqual([]);
      ws.drop(1006);
      expect(ends).toEqual([{ kind: "ended", reason: "user" }]);
    });
    it("還沒連上就中斷：直接關閉", async () => {
      await s.finish("leave");
      expect(ends).toEqual([{ kind: "ended", reason: "user" }]);
      expect(ws.closedByPlayer).toBe(true);
    });
    it("先按中斷再按結束：補送 quit", () => {
      go();
      void s.finish("leave"); void s.finish("quit"); void s.finish("quit");
      expect(ws.text.slice(1).map((m) => m.t)).toEqual(["leave", "quit"]);
    });
  });

  it("abort（卸載）：關閉，不再通知任何事", () => {
    go();
    s.abort();
    ws.json({ t: "ended", reason: "user" });
    ws.video(true, 1);
    vi.advanceTimersByTime(60_000);
    expect(ends).toEqual([]);
    expect(h.video).not.toHaveBeenCalled();
    expect(ws.closedByPlayer).toBe(true);
  });
  it("電腦睡醒：計時器停很久之後先跑，也要再確認一次才算斷線", () => {
    let t = 0;
    s.abort();
    s = new SunSession("wss://x/ws", START, h as unknown as SessionHandlers, () => t);
    ws = FakeSocket.last;
    go();
    s.firstFrame();
    t = 1000; vi.advanceTimersByTime(1000);
    t = 3_600_000; vi.advanceTimersByTime(1000);
    expect(ends).toEqual([]);
    ws.bytes(unhex("10 01"));
    t += 1000; vi.advanceTimersByTime(1000);
    expect(ends).toEqual([]);
    t += 3_600_000; vi.advanceTimersByTime(1000);
    t += 1000; vi.advanceTimersByTime(1000);
    expect(ends).toHaveLength(1);
  });
});
