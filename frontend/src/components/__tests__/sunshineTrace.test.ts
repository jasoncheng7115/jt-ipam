/** 「慢在哪一段」的面板（規格 5.4）：數字、結論、暫停、點選、切換長度。計算本身在 src/sunweb/ 有自己的測試。 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mount, type VueWrapper } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import zhTW from "@/i18n/zh-TW.json";
import { LatencyTrace } from "@/sunweb/trace";
import { CHART } from "@/sunweb/traceChart";
import SunshineTrace from "../SunshineTrace.vue";

const WIDTH = CHART.gutter + 360;       // 30 秒 120 格，一格 3 px

describe("SunshineTrace", () => {
  let w: VueWrapper;
  let tr: LatencyTrace;
  let fills: number;
  let raw = 0;
  const by = (id: string) => w.find(`[data-testid="${id}"]`);
  const row = (k: string) => by(`sun-trace-seg-${k}`).findAll("td").map((c) => c.text());

  /** 播 ms 毫秒，每張解碼花 decode */
  function play(ms: number, decode = 4, audio = 6) {
    for (let t = 0; t < ms; t += 1000 / 60) {
      const now = performance.now();
      const us = Math.round(raw++ * 1e6 / 60);
      tr.arrived(now, us, us, false);
      tr.decoded(now + decode, us);
      tr.painted(now + decode + 1, us);
      if (raw % 30 === 0) {
        const frames = Array.from({ length: 30 }, (_, i): [number, number, number] => {
          const u = Math.round((raw - 30 + i) * 1e6 / 60);
          return [u, now - (29 - i) * 1000 / 60 - 2, now - (29 - i) * 1000 / 60 - 1];
        });
        tr.server(now, { span: 500, frames, audio: [100, audio], rtt: 3, lag: 1 });
      }
      vi.advanceTimersByTime(1000 / 60);
    }
  }
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "performance", "requestAnimationFrame", "cancelAnimationFrame"] });
    vi.advanceTimersByTime(1000);
    fills = 0;
    raw = 0;
    HTMLCanvasElement.prototype.getContext = (() => new Proxy({}, { get: () => () => { fills++; }, set: () => true })) as never;
    Object.defineProperty(HTMLCanvasElement.prototype, "clientWidth", { configurable: true, get: () => WIDTH });
    HTMLCanvasElement.prototype.getBoundingClientRect = () => ({ left: 0, top: 0, width: WIDTH, height: CHART.height }) as DOMRect;
    tr = new LatencyTrace();
    tr.begin(performance.now(), 60);
  });
  afterEach(() => { w?.unmount(); vi.useRealTimers(); });
  const open = async () => {
    w = mount(SunshineTrace, {
      props: { trace: tr }, attachTo: document.body,
      global: { plugins: [createI18n({ legacy: false, locale: "zh-TW", messages: { "zh-TW": zhTW } as never })] },
    });
    await w.vm.$nextTick();
  };
  const refresh = async () => { play(300); await w.vm.$nextTick(); };
  const point = (type: string, x: number) => by("sun-trace-chart").element.dispatchEvent(new MouseEvent(type, { clientX: x, clientY: 20, bubbles: true, cancelable: true }));

  it("打開就有結論、四站的張數與每一段的數字", async () => {
    play(5000);
    await open();
    expect(by("sun-trace-verdict").text()).toContain("目前順暢");
    expect(by("sun-trace-rates").text()).toMatch(/PC 送出\s*(59|60|61).*到伺服器\s*(59|60|61).*到瀏覽器\s*(59|60|61).*顯示\s*(59|60|61)/s);
    expect(row("decode")).toEqual(["4.0", "4.0", ""]);
    expect(row("server")).toEqual(["1.0", "1.0", ""]);
    expect(by("sun-trace-extra").text()).toContain("3.0 ms");
    expect(fills).toBeGreaterThan(0);
  });
  it("慢的那一段突顯，不只靠顏色；PC 出圖間隔與聲音也看得到", async () => {
    play(5000);
    await open();
    play(2500, 45);
    await refresh();
    expect(by("sun-trace-verdict").text()).toContain("慢在：解碼");
    expect(by("sun-trace-seg-decode").text()).toContain("偏慢");
    expect(by("sun-trace-seg-server").text()).not.toContain("偏慢");
    play(3000, 4, 90);
    await refresh();
    expect(by("sun-trace-verdict").text()).toContain("慢在：PC");
    expect(by("sun-trace-verdict").text()).toContain("來不及擷取或編碼");
    expect(by("sun-trace-x-audio").find('[aria-label="偏慢"]').exists()).toBe(true);
    expect(by("sun-trace-x-lag").find('[aria-label="偏慢"]').exists()).toBe(false);
  });
  it("點一格：顯示那一刻的數字並固定住，再點一次放開；滑過也看得到", async () => {
    play(3000);
    play(250, 70);
    play(2000);
    await open();
    const at = () => CHART.gutter + (Math.floor(4100 / 250) - Math.floor(performance.now() / 250) + 119) * 3 + 1;
    const x = at();
    expect(by("sun-trace-pick").exists()).toBe(false);
    point("pointermove", x); await w.vm.$nextTick();
    expect(row("decode")[2]).toBe("70");
    expect(by("sun-trace-pick").text()).toBe("2 秒前");
    expect(by("sun-trace-moment").text()).toBe("伺服器 ↔ 瀏覽器來回 3.0 ms · 伺服器忙碌 1.0 ms · 聲音最長間隔 6.0 ms");
    point("pointerleave", x); await w.vm.$nextTick();
    expect(by("sun-trace-pick").exists()).toBe(false);
    point("click", x);
    point("pointerleave", x);
    play(1000); await refresh();
    expect(row("decode")[2]).toBe("70");
    expect(by("sun-trace-pick").text()).toBe("3 秒前");      // 圖往左走，選的還是同一刻
    point("click", at()); await w.vm.$nextTick();
    expect(row("decode")[2]).not.toBe("70");
  });
  it("暫停只凍住時間軸：數字繼續更新，暫停之前的 120 秒都還能看；繼續後接上現在", async () => {
    play(4000);
    await open();
    await by("sun-trace-pause").trigger("click");
    expect(by("sun-trace-pause").text()).toContain("繼續");
    play(3000, 45); await refresh();
    expect(by("sun-trace-verdict").text()).toContain("慢在：解碼");
    expect(by("sun-trace-axis").text()).toContain("3 秒前");
    point("click", WIDTH - 5); await w.vm.$nextTick();
    expect(row("decode")[2]).toBe("4.0");
    await by("sun-trace-pause").trigger("click");
    expect(by("sun-trace-axis").text()).toContain("現在");
    point("click", WIDTH - 5); await w.vm.$nextTick();
    expect(row("decode")[2]).toBe("45");
  });
  it("切換 30 秒與 120 秒", async () => {
    play(4000);
    await open();
    expect(by("sun-trace-axis").text()).toContain("30 秒前");
    await by("sun-trace-120").trigger("click");
    expect(by("sun-trace-axis").text()).toContain("120 秒前");
    expect(by("sun-trace-120").attributes("aria-pressed")).toBe("true");
  });
  it("在面板上按滑鼠不搶走焦點；關閉後不再繪圖", async () => {
    play(1000);
    await open();
    const down = new MouseEvent("mousedown", { bubbles: true, cancelable: true });
    by("sun-trace-pause").element.dispatchEvent(down);
    expect(down.defaultPrevented).toBe(true);
    await by("sun-trace-close").trigger("click");
    expect(w.emitted("close")).toHaveLength(1);
    w.unmount();
    fills = 0;
    vi.advanceTimersByTime(2000);
    expect(fills).toBe(0);
    expect(vi.getTimerCount()).toBe(0);
  });
});
