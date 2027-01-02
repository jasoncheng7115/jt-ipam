import { mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { describe, expect, it } from "vitest";
import CardPortMap from "@/components/CardPortMap.vue";

const port = (id: string) => ({ id, name: id, mac_address: null, origin: null, cabled: false });

describe("ports with consecutive MAC addresses", () => {
  it("fill the network ports of the board and leave its serial ports alone", async () => {
    const w = mount(CardPortMap, {
      props: { rows: [{ no: 1, default_name: "COM 1", type: "console" }, { no: 2, default_name: "LAN 1", type: "network" }, { no: 3, default_name: "LAN 2", type: "network" }], value: { 1: "ttyS0", 2: null, 3: null }, existing: ["ttyS0", "eno1", "eno2"].map(port), hints: [["eno1", "eno2"].map(port)] },
      global: { plugins: [createI18n({ legacy: false, locale: "en", messages: { en: {} }, missingWarn: false, fallbackWarn: false })] },
    });
    await w.find("[data-testid=card-mac-hint]").trigger("click");
    expect(w.emitted("update:value")![0][0]).toEqual({ 1: "ttyS0", 2: "eno1", 3: "eno2" });
  });
});
