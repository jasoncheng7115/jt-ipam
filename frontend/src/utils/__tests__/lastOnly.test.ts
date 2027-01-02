import { flushPromises, mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { NSelect } from "naive-ui";
import { describe, expect, it, vi } from "vitest";
import { lastOnly } from "@/utils/lastOnly";

const waiting: { q: string; done: (v: { id: string; label: string }[]) => void }[] = [];
vi.mock("@/api/changeImpact", () => ({ searchServiceObjects: (_t: string, q: string) => new Promise((done) => waiting.push({ q, done })) }));

describe("search while typing", () => {
  it("only the last request counts", () => {
    const turn = lastOnly(), a = turn();
    expect(a()).toBe(true);
    const b = turn();
    expect([a(), b()]).toEqual([false, true]);
  });
  it("a slow answer to an earlier query does not replace the newer one", async () => {
    vi.useFakeTimers();
    const { default: Select } = await import("@/components/ServiceObjectSelect.vue");
    const w = mount(Select, { props: { type: "device", value: null }, global: { plugins: [createI18n({ legacy: false, locale: "en", messages: { en: {} }, missingWarn: false, fallbackWarn: false })] } });
    const box = w.findComponent(NSelect), ask = (q: string) => { (box.props("onSearch") as unknown as (q: string) => void)(q); vi.advanceTimersByTime(250); };
    ask("sw"); ask("sw1");
    expect(waiting.map((x) => x.q)).toEqual(["sw", "sw1"]);
    waiting[1].done([{ id: "1", label: "sw1" }]); await flushPromises();
    waiting[0].done([{ id: "9", label: "sw9" }]); await flushPromises();
    expect(box.props("options")).toEqual([{ label: "sw1", value: "1" }]);
    expect(box.props("loading")).toBe(false);
    vi.useRealTimers();
  });
});
