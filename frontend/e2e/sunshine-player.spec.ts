/**
 * 遠端畫面播放器（docs/SPEC_SUNSHINE_PLAYER_zh-TW.md 9.2）：不需要後端，也不需要真的主機。
 *
 * API 全部攔下，WebSocket 由 routeWebSocket 扮演後端。影像與聲音是頁面自己用 VideoEncoder／AudioEncoder 產生的
 * 真資料（Chromium 測試版沒有 H.264，所以用 AV1），所以走的是真正的解碼、畫布與 AudioWorklet。
 * 要留截圖來看版面時給 SUN_SHOTS=<目錄>。
 */
import { expect, test, type Browser, type Page, type WebSocketRoute } from "@playwright/test";
import { audioMsg, decodeClient, hex, rumbleMsg, videoMsg, type ClientMsg } from "../src/sunweb/__tests__/wire";

const W = 1280;
const H = 720;
const FPS = 30;
const SHOTS = process.env.SUN_SHOTS;
const URL_OK = "/sunshine/a1?profile=p1&ip=192.0.2.10";
const LOCALES = ["zh-TW", "en-US", "ja-JP"] as const;
type Locale = (typeof LOCALES)[number];

interface Clip { video: { key: boolean; ts: number; data: Uint8Array }[]; audio: Uint8Array[] }
let clip: Clip;

test.setTimeout(120_000);

/** 在頁面裡畫一段假桌面（四個角落固定顏色，中間有字與會動的方塊）編成 AV1，另外編一段 440 Hz 的 Opus */
async function encodeClip(browser: Browser, baseURL: string): Promise<Clip | null> {
  const page = await browser.newPage();
  try {
    await page.route("**/*", (r) => r.fulfill({ contentType: "text/html", body: "<title>x</title>" }));
    await page.goto(baseURL);
    const raw = await page.evaluate(async ({ W, H, FPS }) => {
      const cfg = { codec: "av01.0.08M.08", width: W, height: H, framerate: FPS, bitrate: 3_000_000, latencyMode: "realtime" as const };
      if (typeof VideoEncoder === "undefined" || !(await VideoEncoder.isConfigSupported(cfg)).supported) return null;
      const b64 = (u: Uint8Array) => { let s = ""; for (const b of u) s += String.fromCharCode(b); return btoa(s); };
      const video: { key: boolean; ts: number; data: string }[] = [];
      const enc = new VideoEncoder({
        output: (c) => { const u = new Uint8Array(c.byteLength); c.copyTo(u); video.push({ key: c.type === "key", ts: c.timestamp, data: b64(u) }); },
        error: (e) => { throw e; },
      });
      enc.configure(cfg);
      const g = new OffscreenCanvas(W, H).getContext("2d")!;
      for (let i = 0; i < FPS; i++) {
        const bg = g.createLinearGradient(0, 0, W, H);
        bg.addColorStop(0, "#1d4e89"); bg.addColorStop(1, "#3b1d60");
        g.fillStyle = bg; g.fillRect(0, 0, W, H);
        [["#ff0000", 0, 0], ["#00ff00", W - 80, 0], ["#0000ff", 0, H - 80], ["#ffff00", W - 80, H - 80]]
          .forEach(([c, x, y]) => { g.fillStyle = c as string; g.fillRect(x as number, y as number, 80, 80); });
        g.fillStyle = "#f4f6fb"; g.fillRect(300, 160, 680, 380);
        g.fillStyle = "#2b3245"; g.fillRect(300, 160, 680, 34);
        g.font = "20px sans-serif"; g.fillStyle = "#fff"; g.fillText("Remote desktop test", 316, 184);
        g.fillStyle = "#222"; g.font = "40px sans-serif"; g.fillText("1280 x 720", 520, 330);
        g.fillStyle = "#ff7a00"; g.fillRect(320 + i * 20, 420, 60, 60);
        const f = new VideoFrame(g.canvas, { timestamp: Math.round((i * 1e6) / FPS) });
        enc.encode(f, { keyFrame: i === 0 });
        f.close();
      }
      await enc.flush();

      const audio: string[] = [];
      const w = window as unknown as Record<string, new (o: unknown) => {
        configure(c: unknown): void; encode(d: unknown): void; flush(): Promise<void>;
      }>;
      if (w.AudioEncoder) {
        const ae = new w.AudioEncoder({
          output: (c: EncodedVideoChunk) => { const u = new Uint8Array(c.byteLength); c.copyTo(u); audio.push(b64(u)); },
          error: () => { /* 沒有 Opus 編碼器時不測聲音 */ },
        });
        ae.configure({ codec: "opus", sampleRate: 48000, numberOfChannels: 2, bitrate: 96000, opus: { frameDuration: 10_000 } });
        const n = 48000;
        const d = new Float32Array(n * 2);
        for (let i = 0; i < n; i++) d[i] = d[n + i] = 0.2 * Math.sin((2 * Math.PI * 440 * i) / 48000);
        ae.encode(new w.AudioData({ format: "f32-planar", sampleRate: 48000, numberOfFrames: n, numberOfChannels: 2, timestamp: 0, data: d }));
        await ae.flush();
      }
      return { video, audio };
    }, { W, H, FPS });
    if (!raw) return null;
    const un = (s: string) => new Uint8Array(Buffer.from(s, "base64"));
    return { video: raw.video.map((v) => ({ ...v, data: un(v.data) })), audio: raw.audio.map(un) };
  } finally { await page.close(); }
}

/** 扮演後端：記下播放器送來的內容，順著播放器要求播放影像 */
class Host {
  text: Record<string, unknown>[] = [];
  bin: ClientMsg[] = [];
  raw: string[] = [];
  /** 後端不接受的內容：真的後端會直接中斷 */
  bad: string[] = [];
  ws: WebSocketRoute | null = null;
  connections = 0;
  tickets = 0;
  /** 票券回應裡的作業系統 */
  hostOs: string | null = null;
  /** 收到 start 之後做什麼。預設：進度 → ready → 開始播 */
  onStart: (h: Host) => void = (h) => h.play();
  ready: Record<string, unknown> = {};
  /**
   * 有給就是「量時間」的測試：影像的時間照 clock 走，每張固定往前一個畫格，每 0.5 秒送一則 trace。
   * 回傳的欄位蓋過 trace 的預設值，用來扮演「PC 太忙」等情況
   */
  trace: (() => { audio?: [number, number | null]; rtt?: number; lag?: number }) | null = null;
  clock = 1000;
  /** 這一刻 PC 停住，不送畫面 */
  stalled: () => boolean = () => false;
  private frames: [number, number, number][] = [];
  private traceAt = 500;
  private timer: ReturnType<typeof setInterval> | null = null;
  private i = 0;
  private a = 0;
  private ts = 0;

  attach(ws: WebSocketRoute) {
    this.stop();
    this.ws = ws;
    this.connections++;
    ws.onMessage((m) => {
      if (typeof m === "string") {
        const j = JSON.parse(m) as Record<string, unknown>;
        this.text.push(j);
        if (j.t === "start") this.onStart(this);
        if (j.t === "leave" || j.t === "quit") { this.json({ t: "ended", reason: "user", resumable: j.t === "leave" }); this.stop(); void ws.close({ code: 1000 }); }
        return;
      }
      try {
        const d = decodeClient(new Uint8Array(m));
        if (d.t === "keyframe") this.i = 0;
        this.bin.push(d);
        this.raw.push(hex(new Uint8Array(m)));
      } catch (e) { this.bad.push(String(e)); }
    });
    ws.onClose(() => { this.stop(); });
  }
  json(m: unknown) { this.ws?.send(JSON.stringify(m)); }
  bytes(u: Uint8Array) { this.ws?.send(Buffer.from(u)); }
  play() {
    this.json({ t: "stage", stage: "host" });
    this.json({
      t: "ready", codec: "av1", width: W, height: H, fps: FPS, bitrate_kbps: 6000,
      audio: clip.audio.length ? { sample_rate: 48000, channels: 2, samples_per_frame: 480 } : null,
      app: "Desktop", end_mode: "keep", keep_seconds: 0, ...this.ready,
    });
    this.stop();
    this.i = 0;
    this.timer = setInterval(() => {
      if (this.trace && !this.tick(this.trace())) return;
      const f = clip.video[this.i];
      this.bytes(videoMsg(f.key, this.ts, f.data));
      this.ts += Math.round(1e6 / FPS);
      this.i = (this.i + 1) % clip.video.length;
      for (let n = 0; n < 3 && clip.audio.length; n++) this.bytes(audioMsg(clip.audio[this.a++ % clip.audio.length]));
      this.bytes(new Uint8Array([0x10, 0x01, this.i]));
    }, this.trace ? 70 : 1000 / FPS);
  }
  /** 時間往前一個畫格；這一刻要送畫面時回傳 true */
  private tick(o: ReturnType<NonNullable<Host["trace"]>>): boolean {
    this.clock += 1000 / FPS;
    if (this.clock - this.traceAt >= 500) {
      this.json({ t: "trace", span: Math.round(this.clock - this.traceAt), frames: this.frames, audio: [100, 6.2], rtt: 3.1, lag: 0.8, ...o });
      this.json({ t: "rtt", ms: 2.4, var_ms: 0.3 });
      this.traceAt = this.clock;
      this.frames = [];
    }
    if (this.stalled()) return false;
    this.ts = Math.round(this.clock * 1000);
    this.frames.push([this.ts, this.clock + 2, this.clock + 2.4]);
    return true;
  }
  stop() { if (this.timer) clearInterval(this.timer); this.timer = null; }
  input(...kinds: ClientMsg["t"][]): ClientMsg[] { return this.bin.filter((m) => kinds.includes(m.t)); }
  clear() { this.bin = []; this.raw = []; }
}

let current: Host | null = null;
async function setup(page: Page, locale: Locale = "zh-TW", theme = "light"): Promise<Host> {
  const host = new Host();
  current = host;
  await page.addInitScript(({ locale, theme }) => {
    sessionStorage.setItem("access_token", "e2e");
    localStorage.setItem("locale", locale);
    localStorage.setItem("theme", theme);
    // 「自動」畫質在忙碌的測試機上會判斷成線路壅塞而調降重連，那不是這裡要測的
    if (!localStorage.getItem("jt-ipam.sunweb.prefs")) localStorage.setItem("jt-ipam.sunweb.prefs", JSON.stringify({ quality: "balanced" }));
  }, { locale, theme });
  await page.route((u) => u.pathname.startsWith("/api/"), async (r) => {
    const path = new URL(r.request().url()).pathname;
    if (path === "/api/v1/auth/me") {
      return r.fulfill({ json: {
        id: "u1", username: "amy", email: "amy@example.com", display_name: null, auth_provider: "local", is_active: true,
        is_admin: false, has_visibility: true, visible_types: ["ip"], last_login_at: null, created_at: "2026-01-01T00:00:00Z",
      } });
    }
    if (path === "/api/v1/addresses/a1/sunshine/sessions") {
      host.tickets++;
      return r.fulfill({ json: { session_id: "s", ticket: `T${host.tickets}`, expires_at: "2099-01-01T00:00:00Z", ws_path: "/api/v1/sunshine/ws", host_os: host.hostOs } });
    }
    return r.fulfill({ json: {} });
  });
  await page.routeWebSocket(/\/api\/v1\/sunshine\/ws$/, (ws) => host.attach(ws));
  return host;
}

/**
 * 量時間的測試。測試機同時跑很多東西，用真的時鐘量到的是測試機有多忙，每次都不一樣；
 * 所以頁面的時鐘跟著收到的影像走（讀出時間戳的那一刻），每讀一次再往前一點點，當成處理花掉的時間；
 * 解碼器也換成立刻吐出畫面的，真的解碼在別的測試裡測。
 */
async function setupTraced(page: Page, locale: Locale = "zh-TW", theme = "light"): Promise<Host> {
  await page.addInitScript(() => {
    let now = 0;
    performance.now = () => (now += 0.5);
    const read = DataView.prototype.getUint32;
    DataView.prototype.getUint32 = function (at: number, little?: boolean) {
      const v = read.call(this, at, little);
      if (at === 2 && !little) now = Math.max(now, v / 1000 + 5);
      return v;
    };
    // 瀏覽器忙碌是用計時器晚了多少來量，時鐘是假的就沒有意義；那一條在單元測試裡測
    const g = new OffscreenCanvas(1280, 720).getContext("2d")!;
    const bg = g.createLinearGradient(0, 0, 1280, 720);
    bg.addColorStop(0, "#f7d774"); bg.addColorStop(0.5, "#2f7d4f"); bg.addColorStop(1, "#1b2350");
    g.fillStyle = bg; g.fillRect(0, 0, 1280, 720);
    g.fillStyle = "#fff"; g.font = "44px sans-serif";
    for (let y = 60; y < 720; y += 90) g.fillText("Remote game test  1280 x 720", 40 + y / 3, y);
    window.VideoDecoder = class {
      static isConfigSupported = async (config: VideoDecoderConfig) => ({ supported: true, config });
      state = "configured";
      decodeQueueSize = 0;
      constructor(private readonly init: VideoDecoderInit) {}
      configure() {}
      reset() {}
      close() { this.state = "closed"; }
      decode(c: EncodedVideoChunk) { this.init.output(new VideoFrame(g.canvas, { timestamp: c.timestamp })); }
    } as unknown as typeof VideoDecoder;
    const real = window.setInterval.bind(window) as (f: TimerHandler, ms?: number) => number;
    window.setInterval = ((f: TimerHandler, ms?: number) => real(ms === 50 ? () => {} : f, ms)) as typeof window.setInterval;
  });
  const host = await setup(page, locale, theme);
  host.trace = () => ({});
  return host;
}

const id = (page: Page, name: string) => page.locator(`[data-testid="${name}"]`);
const phase = (page: Page, v: string) => expect(id(page, "sun-status")).toHaveAttribute("data-state", v, { timeout: 30_000 });
async function shot(page: Page, name: string) {
  if (!SHOTS) return;
  await page.waitForTimeout(400);     // 選單與對話框的進場動畫
  await page.screenshot({ path: `${SHOTS}/${name}.png` });
}
/** 影像座標（0 到 1）換成頁面座標 */
async function at(page: Page, fx: number, fy: number): Promise<[number, number]> {
  const b = (await id(page, "sun-canvas").boundingBox())!;
  const s = Math.min(b.width / W, b.height / H);
  return [b.x + (b.width - W * s) / 2 + fx * W * s, b.y + (b.height - H * s) / 2 + fy * H * s];
}
const noSideways = (page: Page) => page.evaluate(() =>
  [document.documentElement.scrollWidth - innerWidth, document.body.scrollWidth - innerWidth, scrollX]);

test.beforeAll(async ({ browser, baseURL }) => {
  const c = await encodeClip(browser, baseURL!);
  test.skip(!c, "這個 Chromium 沒有 AV1 編碼器");
  clip = c!;
});

let errors: string[];
test.beforeEach(({ page }) => {
  errors = [];
  page.on("pageerror", (e) => { errors.push(e.message); });
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
});
test.afterEach(() => {
  current?.stop();     // 分頁關了 WebSocketRoute 不一定收得到 close；不停下來的話計時器會一路累積，拖慢後面的測試
  expect(errors).toEqual([]);
});

test("畫面真的畫出來，start 與 first_frame 正確，壅塞探測原樣送回", async ({ page }) => {
  const host = await setup(page);
  await page.goto(URL_OK);
  await phase(page, "live");
  await expect(id(page, "sun-codec")).toHaveText("AV1");
  expect(host.text[0]).toMatchObject({ t: "start", ticket: "T1", width: 1920, height: 1080, fps: 60 });
  expect(host.text[0].codecs).toContain("av1");
  expect(host.text.filter((m) => m.t === "first_frame")).toHaveLength(1);
  // 四個角落的顏色：有解碼、方向沒有顛倒、沒有裁切
  const px = await id(page, "sun-canvas").evaluate((c: HTMLCanvasElement) => {
    const g = c.getContext("2d")!;
    const p = (x: number, y: number) => Array.from(g.getImageData(x, y, 1, 1).data.slice(0, 3)).map((v) => (v > 128 ? 1 : 0)).join("");
    return { w: c.width, h: c.height, c: [p(30, 30), p(c.width - 30, 30), p(30, c.height - 30), p(c.width - 30, c.height - 30)] };
  });
  expect(px).toEqual({ w: W, h: H, c: ["100", "010", "001", "110"] });
  await expect.poll(() => host.raw.filter((r) => r.startsWith("10 01")).length).toBeGreaterThan(10);
  expect(page.url()).not.toContain("T1");
  expect(host.bad).toEqual([]);
});

test("點擊、拖曳、按鍵、滾輪送出正確的位元組，失去焦點時全部放開", async ({ page }) => {
  const host = await setup(page);
  await page.goto(URL_OK);
  await phase(page, "live");
  await page.waitForTimeout(300);
  host.clear();
  const [x, y] = await at(page, 0.25, 0.75);
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.up();
  await expect.poll(() => host.input("button").length).toBe(2);
  const pos = host.input("abs");
  const last = pos[pos.length - 1] as { x: number; y: number; w: number; h: number };
  expect(last.x / (last.w + 1)).toBeCloseTo(0.25, 2);
  expect(last.y / (last.h + 1)).toBeCloseTo(0.75, 2);
  // 按下之前一定先送過位置
  expect(host.bin.findIndex((m) => m.t === "abs")).toBeLessThan(host.bin.findIndex((m) => m.t === "button"));
  expect(host.raw).toContain("00 06 02 09 00 00 00 00 05 08 00 00 00 01");
  expect(host.raw).toContain("00 06 02 09 00 00 00 00 05 09 00 00 00 01");

  host.clear();
  await page.keyboard.down("Control");
  await page.keyboard.down("a");
  await page.keyboard.up("a");
  await page.keyboard.up("Control");
  await expect.poll(() => host.input("key").length).toBe(4);
  expect(host.raw).toContain("00 06 02 0e 00 00 00 00 0a 03 00 00 00 00 41 00 02 00 00");
  expect(host.input("key").map((k) => (k as { down: boolean; vk: number }))
    .map((k) => `${k.down ? "+" : "-"}${k.vk.toString(16)}`)).toEqual(["+a2", "+41", "-41", "-a2"]);

  host.clear();
  await page.mouse.wheel(0, 100);
  await expect.poll(() => host.input("wheel").length).toBeGreaterThan(0);
  expect((host.input("wheel")[0] as { v: number }).v).toBeLessThan(0);

  // 拖曳出界後放開、切走分頁時鍵沒有放開
  host.clear();
  await page.mouse.down();
  await page.mouse.move(-1, 5);
  await page.mouse.up();
  await expect.poll(() => host.input("button").map((m) => (m as { down: boolean }).down)).toEqual([true, false]);
  await page.keyboard.down("Shift");
  await page.evaluate(() => window.dispatchEvent(new Event("blur")));
  await expect.poll(() => host.input("key").map((m) => (m as { down: boolean }).down)).toEqual([true, false]);
  await page.keyboard.up("Shift");
  expect(host.bad).toEqual([]);
});

test("遊戲控制器：接上、狀態、震動、拔掉", async ({ page }) => {
  await page.addInitScript(() => {
    const w = window as unknown as Record<string, unknown>;
    const played: unknown[] = w.__played = [];
    const pad = w.__pad = {
      index: 0, id: "Xbox Wireless Controller (STANDARD GAMEPAD Vendor: 045e Product: 0b13)", mapping: "standard", connected: true,
      timestamp: 1, axes: [0, 0, 0, 0], buttons: Array.from({ length: 17 }, () => ({ pressed: false, touched: false, value: 0 })),
      vibrationActuator: {
        effects: ["dual-rumble"],
        playEffect: (t: string, o: unknown) => { played.push([t, o]); return Promise.resolve("complete"); },
        reset: () => Promise.resolve("complete"),
      },
    };
    w.__on = false;
    navigator.getGamepads = () => (w.__on ? [pad] : []) as unknown as Gamepad[];
  });
  const host = await setup(page);
  await page.goto(URL_OK);
  await phase(page, "live");
  await id(page, "sun-pads").click();
  await expect(id(page, "sun-pads-panel")).toContainText("請按一下遊戲控制器上的任一按鍵");
  await page.keyboard.press("Escape");
  await id(page, "sun-canvas").focus();
  await page.evaluate(() => {
    (window as unknown as Record<string, unknown>).__on = true;
    window.dispatchEvent(new Event("gamepadconnected"));
  });
  await expect.poll(() => host.input("arrival").length).toBe(1);
  await page.evaluate(() => {
    const p = (window as unknown as { __pad: { axes: number[]; buttons: unknown[]; timestamp: number } }).__pad;
    p.buttons[0] = { pressed: true, touched: true, value: 1 };
    p.axes[1] = -1;                    // 左搖桿往上
    p.timestamp++;
  });
  await expect.poll(() => host.input("pad").some((m) => {
    const p = m as unknown as { buttons: number; ly: number; mask: number };
    return p.buttons === 0x1000 && p.ly === 32767 && p.mask === 1;
  })).toBe(true);
  host.bytes(rumbleMsg(0, 65535, 32768));
  await expect.poll(() => page.evaluate(() => (window as unknown as { __played: unknown[] }).__played.length)).toBeGreaterThan(0);
  await id(page, "sun-pads").click();
  await expect(id(page, "sun-pads-panel")).toContainText("Xbox Wireless Controller");
  await shot(page, "desktop-zh-TW-pads");
  await page.keyboard.press("Escape");
  await page.evaluate(() => {
    (window as unknown as Record<string, unknown>).__on = false;
    window.dispatchEvent(new Event("gamepaddisconnected"));
  });
  await expect.poll(() => (host.input("pad").slice(-1)[0] as unknown as { mask: number }).mask).toBe(0);
  expect(host.bad).toEqual([]);
});

test("聲音：獨立檔案的 AudioWorklet 載得起來，點過畫面之後在播", async ({ page }) => {
  test.skip(!clip.audio.length, "這個 Chromium 沒有 Opus 編碼器");
  await page.addInitScript(() => {
    const w = window as unknown as { __ctx: AudioContext[]; __urls: string[] };
    w.__ctx = [];
    w.__urls = [];
    const add = Worklet.prototype.addModule;
    Worklet.prototype.addModule = function (u, o) { w.__urls.push(String(u)); return add.call(this, u, o); };
    const Real = window.AudioContext;
    window.AudioContext = class extends Real { constructor(o?: AudioContextOptions) { super(o); w.__ctx.push(this); } };
  });
  await setup(page);
  await page.goto(URL_OK);
  await phase(page, "live");
  await page.mouse.click(...await at(page, 0.5, 0.1));
  await expect.poll(() => page.evaluate(() => (window as unknown as { __ctx: AudioContext[] }).__ctx.map((c) => c.state))).toEqual(["running"]);
  await expect(id(page, "sun-enable-sound")).toBeHidden();
  await expect(id(page, "sun-audio-none")).toBeHidden();
  // 正式環境的 CSP 不允許 data: 與 blob: 的程式
  const urls = await page.evaluate(() => (window as unknown as { __urls: string[] }).__urls.map((u) => new URL(u, location.href).protocol));
  expect(urls.length).toBeGreaterThan(0);
  expect(new Set(urls)).toEqual(new Set([new URL(page.url()).protocol]));
});

test("斷線：倒數後自動重連並換新票券；被伺服器結束時不重連", async ({ page }) => {
  const host = await setup(page);
  await page.goto(URL_OK);
  await phase(page, "live");
  host.stop();
  await host.ws!.close({ code: 1011 });
  await phase(page, "retrying");
  await phase(page, "live");
  expect(host.tickets).toBe(2);
  expect(host.text.filter((m) => m.t === "start").map((m) => m.ticket)).toEqual(["T1", "T2"]);
  host.json({ t: "ended", reason: "superseded" });
  host.stop();
  await phase(page, "ended");
  await page.waitForTimeout(2500);
  expect(host.tickets).toBe(2);
  await id(page, "sun-reconnect").click();
  await phase(page, "live");
  expect(host.tickets).toBe(3);
});

test("改解析度：先 leave 再用新票券連", async ({ page }) => {
  const host = await setup(page);
  await page.goto(URL_OK);
  await phase(page, "live");
  await id(page, "sun-picture").click();
  await page.locator(".n-dropdown-option-body", { hasText: "720p" }).click();
  await expect.poll(() => host.connections).toBe(2);
  await phase(page, "live");
  expect(host.text.filter((m) => m.t === "start").map((m) => [m.ticket, m.height])).toEqual([["T1", 1080], ["T2", 720]]);
});

test("傳送文字：中文、換行、表情符號", async ({ page }) => {
  const host = await setup(page);
  await page.goto(URL_OK);
  await phase(page, "live");
  await id(page, "sun-send-text").click();
  const box = id(page, "sun-text-input").locator("textarea");
  await box.fill("你好，世界\n😀 ok");
  await shot(page, "desktop-zh-TW-text-unicode");
  host.clear();
  await id(page, "sun-text-submit").click();
  await expect(box).toBeHidden();
  expect(host.input("text").map((m) => (m as { text: string }).text).join("")).toBe("你好，世界😀 ok");
  expect(host.input("key").map((m) => (m as { vk: number }).vk)).toEqual([0x0d, 0x0d]);
  await expect(id(page, "sun-canvas")).toBeFocused();
});

test("傳送文字用按鍵：Linux 主機預設開，修飾鍵正確，沒有留下按著的鍵；關掉之後記得", async ({ page }) => {
  const host = await setup(page);
  host.hostOs = "linux";
  await page.goto(URL_OK);
  await phase(page, "live");
  await id(page, "sun-send-text").click();
  await expect(id(page, "sun-text-keys")).toHaveAttribute("aria-checked", "true");
  await expect(id(page, "sun-text-linux")).toBeVisible();
  await id(page, "sun-text-input").locator("textarea").fill("echo \"Hi\" | 中\n");
  host.clear();
  await id(page, "sun-text-submit").click();
  await expect(id(page, "sun-text-input")).toBeHidden();
  // 把按鍵照美式鍵盤打回文字
  const keys: Record<number, [string, string]> = { 0x20: [" ", " "], 0xde: ["'", "\""], 0xdc: ["\\", "|"], 0x0d: ["\n", "\n"] };
  let typed = "";
  const held = new Set<number>();
  for (const m of host.input("key", "text") as unknown as { t: string; text: string; down: boolean; vk: number; mods: number }[]) {
    if (m.t === "text") { expect(held.size).toBe(0); typed += m.text; continue; }
    if (m.down) held.add(m.vk); else held.delete(m.vk);
    expect(m.mods).toBe(held.has(0xa0) ? 1 : 0);
    if (!m.down || m.vk === 0xa0) continue;
    const c = String.fromCharCode(m.vk);
    typed += keys[m.vk]?.[m.mods] ?? (m.mods ? c : c.toLowerCase());
  }
  expect(typed).toBe("echo \"Hi\" | 中\n");
  expect(held.size).toBe(0);
  expect(host.bad).toEqual([]);

  await id(page, "sun-send-text").click();
  await id(page, "sun-text-keys").click();
  await expect(id(page, "sun-text-keys")).toHaveAttribute("aria-checked", "false");      // 先確定切過去了再重新整理（很忙時會搶在前面）
  await page.reload();
  await phase(page, "live");
  await id(page, "sun-send-text").click();
  await expect(id(page, "sun-text-keys")).toHaveAttribute("aria-checked", "false");
});

test("遊戲滑鼠與全螢幕：送相對位移，快速鍵離開", async ({ page }) => {
  const host = await setup(page);
  await page.goto(URL_OK);
  await phase(page, "live");
  await id(page, "sun-mouse").click();
  await shot(page, "desktop-zh-TW-mouse");
  await id(page, "sun-mouse-toggle").click();
  await expect.poll(() => page.evaluate(() => document.pointerLockElement?.getAttribute("data-testid"))).toBe("sun-canvas");
  await page.waitForTimeout(300);
  host.clear();
  // 無頭模式鎖定之後位移一律是 0（瀏覽器不斷把游標拉回原點），所以位移用合成事件給
  await id(page, "sun-canvas").evaluate((c) => {
    c.dispatchEvent(new PointerEvent("pointermove", { pointerType: "mouse", movementX: 30, movementY: -10, bubbles: true }));
  });
  await expect.poll(() => host.input("rel")).toEqual([{ t: "rel", dx: 30, dy: -10 }]);
  expect(host.input("abs")).toHaveLength(0);
  await page.keyboard.press("Control+Alt+Shift+KeyM");
  await expect.poll(() => page.evaluate(() => document.pointerLockElement)).toBeNull();

  await id(page, "sun-fullscreen").click();
  await expect.poll(() => page.evaluate(() => !!document.fullscreenElement)).toBe(true);
  await expect(id(page, "sun-top")).toBeHidden();
  await shot(page, "desktop-zh-TW-fullscreen");
  await page.mouse.move(600, 0);
  await expect(id(page, "sun-top")).toBeVisible();
  await shot(page, "desktop-zh-TW-fullscreen-bar");
  await id(page, "sun-fullscreen").click();
  await expect.poll(() => page.evaluate(() => !!document.fullscreenElement)).toBe(false);
  expect(host.bad).toEqual([]);
});

test("本地游標：預設顯示，舊的偏好也一樣；自己關掉之後會記得", async ({ page }) => {
  await setup(page);
  await page.addInitScript(() => {                                 // 以前存的偏好：全部欄位都在，沒有人特地選過
    if (!localStorage.getItem("jt-ipam.sunweb.prefs"))
      localStorage.setItem("jt-ipam.sunweb.prefs", JSON.stringify({ localCursor: false, volume: 0.5 }));
  });
  const cursor = () => id(page, "sun-canvas").evaluate((c) => getComputedStyle(c).cursor);
  const hover = async () => { await phase(page, "live"); await id(page, "sun-canvas").hover(); };
  await page.goto(URL_OK);
  await hover();
  await expect.poll(cursor).not.toBe("none");
  await id(page, "sun-mouse").click();
  await id(page, "sun-local-cursor").click();
  await page.keyboard.press("Escape");
  await hover();
  await expect.poll(cursor).toBe("none");
  await page.reload();
  await hover();
  await expect.poll(cursor).toBe("none");
});

for (const locale of LOCALES) {
  for (const [size, vp] of [["desktop", { width: 1440, height: 900 }], ["phone", { width: 390, height: 844 }]] as const) {
    test(`版面：${locale} ${size}`, async ({ page }) => {
      await page.setViewportSize(vp);
      const host = await setup(page, locale, size === "phone" ? "dark" : "light");
      host.hostOs = "linux";
      host.onStart = (h) => h.json({ t: "stage", stage: "gateway" });
      const name = `${size}-${locale}`;
      await page.goto(URL_OK);
      await expect(id(page, "sun-wait")).toBeVisible();
      await shot(page, `${name}-connecting`);
      host.onStart = (h) => h.play();
      host.play();
      await phase(page, "live");
      host.json({ t: "rtt", ms: 12, var_ms: 2 });
      host.json({ t: "notice", code: "sun_idle_soon", params: { seconds: 60 } });
      host.json({ t: "notice", code: "sun_max_soon", params: { seconds: 300 } });
      await expect(id(page, "sun-max-soon")).toBeVisible();
      await page.waitForTimeout(1200);
      await shot(page, `${name}-live`);
      expect(await noSideways(page)).toEqual([0, 0, 0]);
      // 工具列每一顆按鈕都在畫面裡、按得到
      const out = await id(page, "sun-top").locator("button").evaluateAll((bs) => bs.filter((b) => {
        const r = b.getBoundingClientRect();
        return r.left < 0 || r.right > innerWidth || r.top < 0 || r.bottom > innerHeight;
      }).map((b) => b.textContent));
      expect(out).toEqual([]);
      // 畫面不可以被工具列與提示擠到看不見
      expect((await id(page, "sun-canvas").boundingBox())!.width).toBeGreaterThan(vp.width * 0.6);
      for (const m of ["quality", "picture", "sound", "keys", "mouse", "pads", "end"]) {
        await id(page, `sun-${m}`).click();
        const pop = page.locator(".n-dropdown-menu:visible, .n-popover:visible").last();
        await expect(pop).toBeVisible();
        await page.waitForTimeout(250);
        const b = (await pop.boundingBox())!;
        expect(b.x, `${m} 選單超出左邊`).toBeGreaterThanOrEqual(0);
        expect(b.x + b.width, `${m} 選單超出右邊`).toBeLessThanOrEqual(vp.width);
        await shot(page, `${name}-menu-${m}`);
        await id(page, `sun-${m}`).click();
        await expect(pop).toBeHidden();
      }
      await id(page, "sun-send-text").click();
      const card = id(page, "sun-text-modal");
      await expect(id(page, "sun-text-linux")).toBeVisible();
      await page.waitForTimeout(400);
      const c = (await card.boundingBox())!;
      expect(c.x).toBeGreaterThanOrEqual(0);
      expect(c.x + c.width).toBeLessThanOrEqual(vp.width);
      expect(c.y + c.height).toBeLessThanOrEqual(vp.height);
      await shot(page, `${name}-text`);
      await page.keyboard.press("Escape");
      await expect(card).toBeHidden();
      host.stop();
      host.json({ t: "ended", reason: "idle" });
      await phase(page, "ended");
      await shot(page, `${name}-ended`);
      host.onStart = (h) => h.json({ t: "error", code: "sun_start_failed", detail: "HTTP 503 from host" });
      await id(page, "sun-reconnect").click();
      await phase(page, "error");
      await shot(page, `${name}-error`);
      expect(await noSideways(page)).toEqual([0, 0, 0]);
    });
  }
}

test("慢在哪一段：順的時候說順暢，PC 太忙時指出是 PC；開著時照樣操作遠端", async ({ page }) => {
  const host = await setupTraced(page);
  await page.goto(URL_OK);
  await phase(page, "live");
  const verdict = (v: string) => expect(id(page, "sun-trace-verdict")).toHaveAttribute("data-verdict", v, { timeout: 40_000 });
  await expect(id(page, "sun-rate")).toHaveAttribute("aria-expanded", "false");
  await id(page, "sun-rate").click();
  await expect(id(page, "sun-canvas")).toBeFocused();
  await verdict("smooth");

  // PC 太忙：每 0.6 秒停 0.25 秒，聲音也跟著斷
  host.stalled = () => host.clock % 600 < 250;
  host.trace = () => ({ audio: [58, 240] });
  await verdict("pc");
  await expect(id(page, "sun-trace-x-audio")).toContainText("240 ms");
  await expect(id(page, "sun-trace-x-audio").getByLabel("偏慢")).toBeVisible();
  await expect.poll(async () => Number(/\d+/.exec(await id(page, "sun-trace-rates").locator("li").first().innerText())![0])).toBeLessThan(26);

  // 時間軸真的有畫東西；點最近的一格看得到數字
  const chart = id(page, "sun-trace-chart");
  const inks = await chart.evaluate((c: HTMLCanvasElement) => {
    const d = c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data;
    const seen = new Set<string>();
    for (let i = 0; i < d.length; i += 4) if (d[i + 3] === 255) seen.add(`${d[i]},${d[i + 1]},${d[i + 2]}`);
    return seen.size;
  });
  expect(inks).toBeGreaterThan(4);
  const b = (await chart.boundingBox())!;
  await page.mouse.click(b.x + b.width - 24, b.y + 40);
  await expect(id(page, "sun-trace-pick")).toBeVisible();

  // 點過面板之後鍵盤仍然送到 PC，面板以外的滑鼠也是
  host.clear();
  await page.keyboard.press("a");
  await expect.poll(() => host.input("key").length).toBe(2);
  await page.mouse.click(...await at(page, 0.9, 0.8));
  await expect.poll(() => host.input("button").length).toBe(2);

  // 全螢幕：工具列收起，面板留著
  await id(page, "sun-fullscreen").click();
  await expect(id(page, "sun-top")).toBeHidden();
  await expect(id(page, "sun-trace")).toBeVisible();
  await page.mouse.move(700, 0);
  await id(page, "sun-fullscreen").click();
  await id(page, "sun-trace-close").click();
  await expect(id(page, "sun-trace")).toBeHidden();
  expect(host.bad).toEqual([]);
});

for (const [locale, size, theme] of [
  ["zh-TW", "desktop", "light"], ["zh-TW", "desktop", "dark"], ["zh-TW", "phone", "dark"], ["zh-TW", "phone", "light"],
  ["en-US", "desktop", "light"], ["en-US", "phone", "dark"], ["ja-JP", "desktop", "dark"], ["ja-JP", "phone", "light"],
] as const) {
  test(`慢在哪一段的版面：${locale} ${size} ${theme}`, async ({ page }) => {
    const vp = size === "desktop" ? { width: 1440, height: 900 } : { width: 390, height: 844 };
    await page.setViewportSize(vp);
    const host = await setupTraced(page, locale, theme);
    await page.goto(URL_OK);
    await phase(page, "live");
    await id(page, "sun-rate").click();
    await expect(id(page, "sun-trace-verdict")).toHaveAttribute("data-verdict", "smooth", { timeout: 40_000 });
    await shot(page, `trace-${size}-${locale}-${theme}-smooth`);
    host.stalled = () => host.clock % 600 < 250;
    host.trace = () => ({ audio: [58, 240] });
    await expect(id(page, "sun-trace-verdict")).toHaveAttribute("data-verdict", "pc", { timeout: 40_000 });
    await page.waitForTimeout(2500);
    const b = (await id(page, "sun-trace-chart").boundingBox())!;
    await page.mouse.click(b.x + b.width - 24, b.y + 40);
    await shot(page, `trace-${size}-${locale}-${theme}-pc`);
    const panel = (await id(page, "sun-trace").boundingBox())!;
    expect(panel.x).toBeGreaterThanOrEqual(0);
    expect(panel.x + panel.width).toBeLessThanOrEqual(vp.width);
    if (size === "phone") expect(panel.width).toBeGreaterThan(vp.width * 0.85);
    expect(panel.y + panel.height).toBeLessThanOrEqual(vp.height);
    // 沒有文字超出面板，也不會左右捲動
    const cut = await id(page, "sun-trace").evaluate((el) => [...el.querySelectorAll<HTMLElement>("span, th, td, dt, dd, div, button")]
      .filter((x) => x.scrollWidth > x.clientWidth + 1 && getComputedStyle(x).display !== "inline").map((x) => x.className + x.textContent));
    expect(cut).toEqual([]);
    expect(await id(page, "sun-trace").evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(0);
    expect(await noSideways(page)).toEqual([0, 0, 0]);
    await id(page, "sun-trace").evaluate((el) => el.scrollTo(0, el.scrollHeight));
    if (size === "phone") await shot(page, `trace-${size}-${locale}-${theme}-end`);
  });
}

test("網址沒有帶項目：說明要從哪裡開，不連線", async ({ page }) => {
  const host = await setup(page);
  await page.goto("/sunshine/a1");
  await expect(page.locator(".n-result")).toBeVisible();
  expect(host.tickets).toBe(0);
});
