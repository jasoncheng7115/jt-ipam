import { afterEach, describe, expect, it, vi } from "vitest";
import { mount, type VueWrapper } from "@vue/test-utils";
import { nextTick } from "vue";
import { createI18n } from "vue-i18n";
import zhTW from "@/i18n/zh-TW.json";

const route = vi.hoisted(() => ({ params: { id: "a1" }, query: {} as Record<string, string> }));
vi.mock("vue-router", async (orig) => ({ ...(await orig<object>()), useRoute: () => route }));
vi.mock("@/api/sunshine", () => ({
  createSunshineSession: vi.fn(async () => ({ ticket: "SECRET", ws_path: "/api/v1/sun/ws", host_os: "linux",
    limits: { width: 1920, height: 1080, fps: 120, bitrate_kbps: 30000 } })),
  sunshineWsUrl: (p: string) => `ws://x${p}`,
}));
import { createSunshineSession } from "@/api/sunshine";
import SunshineConsole from "../SunshineConsole.vue";

describe("SunshineConsole", () => {
  let w: VueWrapper;
  const open = () => {
    w = mount(SunshineConsole, {
      global: {
        plugins: [createI18n({ legacy: false, locale: "zh-TW", messages: { "zh-TW": zhTW } as never })],
        stubs: { SunshineScreen: { name: "SunshineScreen", props: ["title", "requestTicket", "limits", "hostOs"], template: "<div class='screen' />" } },
      },
    });
  };
  afterEach(() => { w.unmount(); vi.clearAllMocks(); });

  it("網址沒有帶設定檔時說明，不建立連線", () => {
    route.query = { ip: "192.0.2.10" };
    open();
    expect(w.find(".screen").exists()).toBe(false);
    expect(w.text()).toContain(zhTW.sunweb.err_link);
    expect(createSunshineSession).not.toHaveBeenCalled();
  });

  it("帶了設定檔：標題是 IP，票券不進網址", async () => {
    route.query = { ip: "192.0.2.10", profile: "p1" };
    open();
    expect(document.title).toBe("Sunshine · 192.0.2.10");
    const screen = w.findComponent({ name: "SunshineScreen" });
    const r = await (screen.props("requestTicket") as () => Promise<{ ticket: string; wsUrl: string }>)();
    expect(createSunshineSession).toHaveBeenCalledWith("a1", "p1");
    expect(r).toEqual({ ticket: "SECRET", wsUrl: "ws://x/api/v1/sun/ws" });
    await nextTick();
    expect(screen.props("limits")).toEqual({ maxWidth: 1920, maxHeight: 1080, maxFps: 120, maxBitrateKbps: 30000 });
    expect(screen.props("hostOs")).toBe("linux");
  });
});
