/**
 * 遠端畫面播放器的畫面元件（docs/SPEC_SUNSHINE_PLAYER_zh-TW.md 第 6 節）：狀態、文字、按鈕與選單的接線。
 * 協定與規則本身在 src/sunweb/ 有自己的測試；這裡用同一個假的 WebSocket 與解碼器推進。
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mount, type VueWrapper } from "@vue/test-utils";
import { defineComponent, h, nextTick } from "vue";
import { createI18n } from "vue-i18n";
import { NMessageProvider, NModal, NSlider } from "naive-ui";
import zhTW from "@/i18n/zh-TW.json";
import enUS from "@/i18n/en-US.json";
import { PREFS_STORAGE_KEY } from "@/sunweb/quality";
import { FakeDecoder, FakeFrame, installWebCodecs } from "@/sunweb/__tests__/fakes";
import { FakeSocket, READY } from "@/sunweb/__tests__/fakeSunshine";
import { unhex } from "@/sunweb/__tests__/wire";
import SunshineScreen from "../SunshineScreen.vue";

describe("SunshineScreen", () => {
  let w: VueWrapper;
  let tickets: number;
  let ticketError: unknown;
  let ended: string[];
  let connected: number;
  let locked: Element | null;
  const ws = () => FakeSocket.last;
  const sent = () => ws().text[ws().text.length - 1];
  const flush = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); await nextTick(); };
  const by = (id: string) => w.find(`[data-testid="${id}"]`);
  /** 選單、對話框等掛在 body 底下 */
  const body = () => document.body.textContent ?? "";
  const start = () => ws().text[0] as { codecs: string[]; prefer?: string; width: number; fps: number; bitrate_kbps: number };

  function open(limits?: unknown, locale = "zh-TW", hostOs: string | null = null) {
    const i18n = createI18n({ legacy: false, locale, messages: { "zh-TW": zhTW, "en-US": enUS } as never });
    const Host = defineComponent(() => () => h(NMessageProvider, null, {
      default: () => h(SunshineScreen, {
        title: "192.0.2.10", limits: limits as never, hostOs,
        requestTicket: async () => {
          tickets++;
          if (ticketError) throw ticketError;
          return { ticket: `T${tickets}`, wsUrl: "wss://jt.example/ws" };
        },
        onEnded: (r: string) => { ended.push(r); },
        onConnected: () => { connected++; },
      }),
    }));
    w = mount(Host, { global: { plugins: [i18n] }, attachTo: document.body });
  }
  async function goLive(ready: unknown = { ...READY, audio: null }) {
    ws().open(); ws().json(ready);
    ws().video(true, 1500);
    FakeDecoder.last.output(1);
    await flush();
  }
  const pass = async (sec: number) => {
    for (let i = 0; i < sec; i++) {
      if (ws().readyState === 1) ws().bytes(unhex("10 01"));
      vi.advanceTimersByTime(1000);
      await flush();
    }
  };
  const pick = async (id: string, label: string) => {
    await by(id).trigger("click");
    vi.advanceTimersByTime(200);
    await flush();
    const opt = [...document.querySelectorAll<HTMLElement>(".n-dropdown-option-body")].find((e) => e.textContent?.trim() === label);
    expect(opt, `選單裡要有「${label}」`).toBeTruthy();
    opt!.click();
    vi.advanceTimersByTime(300);
    await flush();
  };

  beforeEach(async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "performance", "requestAnimationFrame", "cancelAnimationFrame"] });
    localStorage.clear();
    installWebCodecs();
    FakeSocket.all = [];
    vi.stubGlobal("WebSocket", FakeSocket);
    HTMLCanvasElement.prototype.getContext = (() => ({ drawImage: () => {} })) as never;
    vi.stubGlobal("matchMedia", (q: string) => ({
      matches: q.includes("fine"), media: q, addEventListener: () => {}, removeEventListener: () => {}, addListener: () => {}, removeListener: () => {},
    }));
    locked = null;
    HTMLElement.prototype.requestPointerLock = (async () => {
      locked = by("sun-canvas").element;
      document.dispatchEvent(new Event("pointerlockchange"));
    }) as never;
    Object.defineProperty(document, "pointerLockElement", { configurable: true, get: () => locked });
    document.exitPointerLock = () => { locked = null; document.dispatchEvent(new Event("pointerlockchange")); };
    tickets = 0; ticketError = null; ended = []; connected = 0;
  });
  afterEach(() => {
    w.unmount();
    vi.useRealTimers();
    vi.unstubAllGlobals();
    document.body.innerHTML = "";
    expect(FakeFrame.open).toBe(0);
  });

  it("進度文字一步一步換，出現畫面後是已連線", async () => {
    open(); await flush();
    expect(by("sun-status").text()).toContain("檢查權限");
    ws().open();
    ws().json({ t: "stage", stage: "gateway" }); await flush();
    expect(by("sun-wait").text()).toContain("連接 Gateway");
    ws().json({ t: "stage", stage: "host" }); await flush();
    expect(by("sun-wait").text()).toContain("PC 正在啟動串流");
    ws().json({ ...READY, audio: null }); await flush();
    expect(by("sun-wait").text()).toContain("等待第一張畫面");
    ws().video(true, 1500); FakeDecoder.last.output(1); await flush();
    expect(by("sun-wait").exists()).toBe(false);
    expect(by("sun-status").attributes("data-state")).toBe("live");
    expect(by("sun-codec").text()).toBe("H.264");
    expect(connected).toBe(1);
    expect(document.activeElement).toBe(by("sun-canvas").element);
  });

  it("中斷連線：送 leave、按鈕反灰，結束後說明 PC 上的工作階段會怎樣", async () => {
    open(); await flush(); await goLive();
    await by("sun-leave").trigger("click"); await flush();
    expect(sent()).toEqual({ t: "leave" });
    expect(by("sun-leave").attributes("disabled")).toBeDefined();
    ws().json({ t: "ended", reason: "user" }); await flush();
    expect(w.text()).toContain("你已中斷這次連線。");
    expect(w.text()).not.toContain("。 ");     // 全形標點後面不空格
    expect(w.text()).toContain("60 秒內沒有連回來");
    expect(ended).toEqual(["user"]);
    await by("sun-reconnect").trigger("click"); await flush();
    expect(tickets).toBe(2);
  });

  it("結束工作階段要先確認，確認之後才送 quit", async () => {
    open(); await flush(); await goLive();
    await by("sun-end").trigger("click"); await pass(1);
    expect(body()).toContain("PC 不會關機，也不會登出");
    expect(ws().text.some((m) => m.t === "quit")).toBe(false);
    document.querySelector<HTMLElement>(".n-popconfirm__action button:last-child")!.click(); await flush();
    expect(sent()).toEqual({ t: "quit" });
    ws().json({ t: "ended", reason: "user" }); await flush();
    expect(w.text()).toContain("工作階段已結束。");
  });

  it.each([
    ["superseded", "另一個分頁"], ["idle", "太久沒有操作"], ["revoked", "權限已被收回"], ["admin", "管理者"],
    ["expired", "時間上限"], ["host_closed", "PC 關閉了"], ["something_new", "這次連線已經結束"],
  ])("ended %s 有自己的說明，而且不自動重連", async (reason, text) => {
    open(); await flush(); await goLive();
    ws().json({ t: "ended", reason }); await flush();
    expect(w.text()).toContain(text);
    await pass(20);
    expect(tickets).toBe(1);
  });

  it("即將因為沒有操作而中斷：顯示倒數，操作之後就收起來；不認得的通知不理", async () => {
    open(); await flush(); await goLive();
    ws().json({ t: "notice", code: "whatever", params: { seconds: 3 } });
    ws().json({ t: "notice", code: "sun_idle_soon", params: { seconds: 60 } });
    ws().json({ t: "notice", code: "sun_max_soon", params: { seconds: 300 } }); await flush();
    expect(by("sun-idle-soon").text()).toContain("60 秒後中斷");
    expect(by("sun-max-soon").text()).toContain("00:05:00");
    await by("sun-canvas").trigger("keydown", { code: "KeyA", key: "a" }); await flush();
    expect(by("sun-idle-soon").exists()).toBe(false);
    expect(by("sun-max-soon").exists()).toBe(true);
  });

  it("斷線：倒數、立即重連、取消", async () => {
    open(); await flush(); await goLive();
    ws().drop(); await flush();
    expect(w.text()).toContain("1 秒後自動重新連線（第 1 次，共 4 次）");
    await by("sun-retry-now").trigger("click"); await flush();
    expect(tickets).toBe(2);
    ws().open(); ws().drop(); await flush();
    await by("sun-retry-cancel").trigger("click"); await pass(20);
    expect(tickets).toBe(2);
    expect(by("sun-reconnect").exists()).toBe(true);
  });

  it("錯誤：有使用者名稱、附上原文、不認得的代碼、票券的錯誤", async () => {
    open(); await flush();
    ws().open(); ws().json({ t: "error", code: "sun_busy", params: { user: "amy" } }); await flush();
    expect(by("sun-error").text()).toContain("amy 正在使用這台 PC。");

    await by("sun-reconnect").trigger("click"); await flush();
    ws().open(); ws().json({ t: "error", code: "sun_start_failed", detail: "<b>503</b>" }); await flush();
    expect(by("sun-detail").text()).toBe("<b>503</b>");

    await by("sun-reconnect").trigger("click"); await flush();
    ws().open(); ws().json({ t: "error", code: "sun_new_thing" }); await flush();
    expect(by("sun-error").text()).toContain("sun_new_thing");

    ticketError = { response: { status: 403, data: { detail: "沒有權限" } } };
    await by("sun-reconnect").trigger("click"); await flush();
    expect(by("sun-error").text()).toContain("沒有權限");
  });

  it("不支援的編碼在選單裡反灰並說明", async () => {
    const all = FakeDecoder.isConfigSupported;
    FakeDecoder.isConfigSupported = async (c) => ({ supported: !c.codec.startsWith("hvc1") && !c.codec.startsWith("hev1"), config: c });
    open(); await flush(); await goLive();
    await by("sun-quality").trigger("click"); vi.advanceTimersByTime(200); await flush();
    FakeDecoder.isConfigSupported = all;
    const opt = [...document.querySelectorAll(".n-dropdown-option-body")].find((e) => e.textContent?.includes("HEVC"))!;
    expect(opt.textContent).toContain("這個瀏覽器不支援");
    expect(opt.className).toContain("disabled");
  });

  it("改更新率：先 leave，再用新票券與新設定連；設定會存起來", async () => {
    open({ maxWidth: 1920, maxHeight: 1080, maxFps: 60, maxBitrateKbps: 20000 }); await flush(); await goLive();
    expect(start().fps).toBe(60);
    await pick("sun-picture", "30 fps");
    const first = ws();
    expect(first.text[first.text.length - 1]).toEqual({ t: "leave" });
    expect(by("sun-status").text()).toContain("套用新設定中");
    first.json({ t: "ended", reason: "user" }); await flush();
    expect(tickets).toBe(2);
    expect(ended).toEqual([]);
    ws().open();
    expect(start().fps).toBe(30);
    expect(JSON.parse(localStorage.getItem(PREFS_STORAGE_KEY)!).fps).toBe(30);
    expect(localStorage.getItem(PREFS_STORAGE_KEY)).not.toMatch(/T1|T2|192\.0/);
  });

  it("自訂位元率：選單留著，滑桿停下來才重連", async () => {
    open(); await flush(); await goLive();
    await pick("sun-quality", "自訂位元率");
    expect(document.querySelector('[data-testid="sun-custom"]')).toBeTruthy();
    // 滑桿的單位是 Mbit/s；只是選了自訂、位元率沒變，不重連
    expect(w.findComponent(NSlider).props("value")).toBe(15);
    (w.findComponent(NSlider).props("onUpdateValue") as (v: number) => void)(8);
    vi.advanceTimersByTime(300);
    (w.findComponent(NSlider).props("onUpdateValue") as (v: number) => void)(9);
    vi.advanceTimersByTime(300); await flush();
    expect(ws().text.some((m) => m.t === "leave")).toBe(false);
    vi.advanceTimersByTime(400); await flush();
    expect(sent()).toEqual({ t: "leave" });
    ws().json({ t: "ended", reason: "user" }); await flush();
    ws().open();
    expect(start().bitrate_kbps).toBe(9000);
  });

  it("特殊按鍵照順序按下、反序放開，之後焦點回到畫面", async () => {
    open(); await flush(); await goLive();
    ws().bin = [];
    await pick("sun-keys", "Alt+F4");
    vi.advanceTimersByTime(200); await flush(); vi.advanceTimersByTime(200); await flush(); vi.advanceTimersByTime(200); await flush();
    const keys = ws().input.filter((m) => m.t === "key") as unknown as { down: boolean; vk: number }[];
    expect(keys.map((k) => [k.down, k.vk])).toEqual([[true, 0xa4], [true, 0x73], [false, 0x73], [false, 0xa4]]);
    expect(document.activeElement).toBe(by("sun-canvas").element);
  });

  it("遊戲滑鼠：進入、被瀏覽器收回時提示點一下、再按一次離開", async () => {
    open(); await flush(); await goLive();
    await by("sun-mouse").trigger("click"); await pass(1);
    expect(body()).toContain("Ctrl+Alt+Shift+M");
    document.querySelector<HTMLElement>('[data-testid="sun-mouse-toggle"]')!.click(); await flush();
    expect(locked).toBe(by("sun-canvas").element);
    document.exitPointerLock(); await flush();
    expect(by("sun-resume").text()).toBe("點一下繼續控制");
    await by("sun-canvas").trigger("keydown", { code: "KeyM", key: "M", ctrlKey: true, altKey: true, shiftKey: true }); await flush();
    expect(by("sun-resume").exists()).toBe(false);
  });

  it("傳送文字：送出 UTF-8，完成後關閉並清空；斷線時視窗關掉", async () => {
    open(); await flush(); await goLive();
    await by("sun-send-text").trigger("click"); await pass(1);
    const box = document.querySelector<HTMLTextAreaElement>('[data-testid="sun-text-input"] textarea')!;
    box.value = "你好\n😀"; box.dispatchEvent(new Event("input")); await flush();
    expect(body()).toContain("4/10000 個字元");
    document.querySelector<HTMLElement>('[data-testid="sun-text-submit"]')!.click();
    for (let i = 0; i < 20; i++) { vi.advanceTimersByTime(100); await flush(); }
    const texts = ws().input.filter((m) => m.t === "text") as unknown as { text: string }[];
    expect(texts.map((m) => m.text).join("|")).toBe("你好|😀");
    // jsdom 不會播完離場動畫，所以看視窗的 show 與內容
    expect(w.findComponent(NModal).props("show")).toBe(false);
    expect(document.querySelector<HTMLTextAreaElement>('[data-testid="sun-text-input"] textarea')?.value ?? "").toBe("");
  });

  it("傳送文字的送法：Linux 預設用按鍵並提醒檢查，其他預設關，改過就照使用者的", async () => {
    const sw = () => document.querySelector<HTMLElement>('[data-testid="sun-text-keys"]')!;
    const show = async (os: string | null) => {
      open(undefined, "zh-TW", os); await flush(); await goLive();
      await by("sun-send-text").trigger("click"); await pass(1);
    };
    const on = () => sw().getAttribute("aria-checked") === "true";
    const mode = () => (JSON.parse(localStorage.getItem(PREFS_STORAGE_KEY) ?? "{}") as { textMode?: string }).textMode;
    const close = () => { w.unmount(); document.body.innerHTML = ""; };

    await show("windows");
    expect(on()).toBe(false);
    expect(document.querySelector('[data-testid="sun-text-linux"]')).toBeNull();
    expect(body()).toContain("美式配置");
    close();

    await show("linux");
    expect(on()).toBe(true);
    expect(document.querySelector('[data-testid="sun-text-linux"]')!.textContent).toContain("指令與密碼");
    expect(mode()).toBeUndefined();              // 沒動過就不要記成使用者的選擇
    const box = document.querySelector<HTMLTextAreaElement>('[data-testid="sun-text-input"] textarea')!;
    box.value = "aB"; box.dispatchEvent(new Event("input")); await flush();
    document.querySelector<HTMLElement>('[data-testid="sun-text-submit"]')!.click();
    for (let i = 0; i < 20; i++) { vi.advanceTimersByTime(4); await flush(); }
    const keys = ws().input.filter((m) => m.t === "key") as unknown as { down: boolean; vk: number }[];
    expect(keys.map((k) => [k.down, k.vk])).toEqual([[true, 0x41], [false, 0x41], [true, 0xa0], [true, 0x42], [false, 0x42], [false, 0xa0]]);
    expect(ws().input.some((m) => m.t === "text")).toBe(false);
    close();

    await show("linux");
    sw().click(); await flush();
    expect(on()).toBe(false);
    expect(mode()).toBe("unicode");
    close();
    await show("linux");
    expect(on()).toBe(false);
    sw().click(); await flush();
    expect(mode()).toBe("keys");
    close();
    await show(null);
    expect(on()).toBe(true);
  });

  it("更新率可以點：打開慢在哪一段，焦點回到畫面；再點一次或按關閉都會收起來", async () => {
    HTMLCanvasElement.prototype.getContext = (() => new Proxy({}, { get: () => () => {}, set: () => true })) as never;
    open(); await flush(); await goLive();
    const rate = by("sun-rate");
    expect(rate.element.tagName).toBe("BUTTON");
    expect(rate.attributes("aria-expanded")).toBe("false");
    expect(by("sun-trace").exists()).toBe(false);
    await rate.trigger("click"); await flush();
    expect(rate.attributes("aria-expanded")).toBe("true");
    expect(by("sun-trace").exists()).toBe(true);
    expect(document.activeElement).toBe(by("sun-canvas").element);
    ws().bin = [];
    await by("sun-canvas").trigger("keydown", { code: "KeyA", key: "a" });
    expect(ws().input.filter((m) => m.t === "key")).toHaveLength(1);
    await rate.trigger("click"); await flush();
    expect(by("sun-trace").exists()).toBe(false);
    await rate.trigger("click"); await flush();
    await by("sun-trace-close").trigger("click"); await flush();
    expect(by("sun-trace").exists()).toBe(false);
    expect(document.activeElement).toBe(by("sun-canvas").element);
  });

  it.each([
    ["zh-TW", "已自動降低畫質（目前 9.0 Mbit/s）。"], ["en-US", "Quality was lowered automatically (now 9.0 Mbit/s)."],
  ])("自動降低畫質的提示（%s）：分不出是線路還是電腦太忙，不可以指名線路", async (locale, text) => {
    open(undefined, locale); await flush(); await goLive();
    await pass(5);
    const old = ws();
    for (let i = 1; i < 12 && !old.text.some((m) => (m as { t: string }).t === "leave"); i++) {
      old.video(true, 1500 * (i + 1));            // 不是自己要的關鍵畫格
      await pass(1);
    }
    old.json({ t: "ended", reason: "user" }); await flush();
    expect(ws()).not.toBe(old);
    await goLive();                               // 調降之後重新連上
    expect(by("sun-lowered").text()).toContain(text);
  });

  it("遊戲控制器：沒有接上時提示按任一鍵", async () => {
    open(undefined, "en-US"); await flush(); await goLive();
    await by("sun-pads").trigger("click"); await pass(1);
    expect(body()).toContain("Press any button on the gamepad");
  });

  it("關閉頁面：放開按著的鍵再關連線，不留下計時器", async () => {
    open(); await flush(); await goLive();
    await by("sun-canvas").trigger("keydown", { code: "KeyA", key: "a" });
    const s = ws();
    w.unmount();
    expect(s.input.filter((m) => m.t === "key").length).toBe(2);
    expect(s.closedByPlayer).toBe(true);
    open(); await flush();          // afterEach 會再卸載一次
  });
});
