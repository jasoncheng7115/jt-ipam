import { flushPromises, mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { NInput, NModal, NSelect } from "naive-ui";
import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ candidates: vi.fn(), createPlan: vi.fn(), targetSubnets: vi.fn() }));
vi.mock("@/api/changeImpact", async (orig) => ({ ...(await orig<object>()), candidates: api.candidates, createPlan: api.createPlan, targetSubnets: api.targetSubnets, startRun: vi.fn() }));
vi.mock("vue-router", () => ({ useRouter: () => ({ push: vi.fn() }) }));

describe("the address to change", () => {
  beforeEach(() => { vi.clearAllMocks(); });
  it("a record found for the previous address is never submitted for the new one", async () => {
    vi.useFakeTimers();
    api.targetSubnets.mockResolvedValue({ subnets: [{ id: "s1", cidr: "192.0.2.0/24" }], sections: [], customers: [], truncated: false });
    const waiting = new Map<string, (v: unknown) => void>();
    api.candidates.mockImplementation((ip: string) => new Promise((ok) => waiting.set(ip, ok)));
    const { default: Wizard } = await import("@/components/ChangeImpactWizard.vue");
    const w = mount(Wizard, { props: { show: false }, global: { stubs: { teleport: true, transition: false }, plugins: [createI18n({ legacy: false, locale: "en", messages: { en: {} }, missingWarn: false, fallbackWarn: false })] } });
    await w.setProps({ show: true }); await vi.advanceTimersByTimeAsync(50);
    const vm = (w.findComponent(NModal).vm.$parent as unknown as { $: { setupState: Record<string, any> } }).$.setupState;
    const pick = w.findAllComponents(NSelect).find((x) => x.attributes("data-testid") === "cip-wiz-subnet-pick")!;
    pick.vm.$emit("update:value", "s1"); await vi.advanceTimersByTimeAsync(0);
    const type = async (v: string) => { const i = w.findAllComponents(NInput).find((x) => x.attributes("data-testid") === "cip-wiz-old-ip")!; i.vm.$emit("update:value", v); await vi.advanceTimersByTimeAsync(500); };
    await type("192.0.2.10"); waiting.get("192.0.2.10")!([{ id: "ten", ip: "192.0.2.10", subnet: "192.0.2.0/24", hostname: null }]); await vi.advanceTimersByTimeAsync(0);
    expect(vm.targetId).toBe("ten");
    await type("192.0.2.11"); expect(vm.targetId).toBeNull();
    await type("192.0.2.12"); waiting.get("192.0.2.12")!([{ id: "twelve", ip: "192.0.2.12", subnet: "192.0.2.0/24", hostname: null }]); await vi.advanceTimersByTimeAsync(0);
    waiting.get("192.0.2.11")!([{ id: "eleven", ip: "192.0.2.11", subnet: "192.0.2.0/24", hostname: null }]); await vi.advanceTimersByTimeAsync(0);
    expect(vm.targetId).toBe("twelve");
    vm.onScenario("device_decommission"); expect(vm.targetId).toBeNull();
    vi.useRealTimers(); await flushPromises();
  });
  it("overlapping destination subnets can be told apart and are asked again when the new address changes", async () => {
    api.targetSubnets.mockResolvedValue({ subnets: [], sections: [], customers: [], truncated: false });
    api.createPlan.mockRejectedValue({ response: { status: 409, data: { detail_raw: { code: "impact_ambiguous_target", params: { subnets: "192.0.2.0/24, 192.0.2.0/24" }, candidates: ["a", "b"],
      options: [{ id: "b", cidr: "192.0.2.0/24", description: null, section_name: "Lab", customer_name: null }, { id: "a", cidr: "192.0.2.0/24", description: "Office", section_name: "HQ", customer_name: "Example" }] } } } });
    const { default: Wizard } = await import("@/components/ChangeImpactWizard.vue");
    const w = mount(Wizard, { props: { show: false }, global: { stubs: { teleport: true, transition: false }, plugins: [createI18n({ legacy: false, locale: "en", messages: { en: {} }, missingWarn: false, fallbackWarn: false })] } });
    await w.setProps({ show: true, presetTargetId: "ip1" }); await flushPromises();
    const vm = (w.findComponent(NModal).vm.$parent as unknown as { $: { setupState: Record<string, any> } }).$.setupState;
    vm.newIp = "192.0.2.9"; await flushPromises(); await vm.submit(); await flushPromises();
    expect(vm.subnetChoices).toEqual([{ value: "a", label: "192.0.2.0/24 · Office（HQ · Example）" }, { value: "b", label: "192.0.2.0/24（Lab）" }]);
    vm.targetSubnetId = "a"; vm.newIp = "198.51.100.9"; await flushPromises();
    expect(vm.targetSubnetId).toBeNull(); expect(vm.subnetChoices).toEqual([]);
  });
});
