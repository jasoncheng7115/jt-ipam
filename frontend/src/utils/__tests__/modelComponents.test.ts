import { describe, expect, it } from "vitest";
import { expandName, formatBays, formatPorts, parseBays, parsePorts, parsePower } from "@/utils/modelComponents";

describe("型號的連接埠文字", () => {
  it("範圍展開，保留補零", () => {
    expect(expandName("Gi1/0/[1-3]")).toEqual(["Gi1/0/1", "Gi1/0/2", "Gi1/0/3"]);
    expect(expandName("p[08-10]")).toEqual(["p08", "p09", "p10"]);
    expect(expandName("p[3-1]")).toBeNull();
    expect(expandName("p[1-99999]")).toBeNull();
  });
  it("只寫名稱就是網路埠；配線架前後配對", () => {
    expect(parsePorts("eth[0-1]\n\nCon, console, rj-45")).toEqual({ ok: true, items: [
      { name: "eth0", type: "network" }, { name: "eth1", type: "network" }, { name: "Con", type: "console", media: "rj-45" }] });
    expect(parsePorts("[1-2], front, 8p8c, , R[1-2]")).toEqual({ ok: true, items: [
      { name: "1", type: "front", media: "8p8c", rear: "R1" }, { name: "2", type: "front", media: "8p8c", rear: "R2" }] });
  });
  it("寫錯時指出第幾行", () => {
    expect(parsePorts("a\nb, 光纖")).toEqual({ ok: false, line: 2 });
    expect(parsePorts("[1-3], front, , , R[1-2]")).toEqual({ ok: false, line: 1 });
    expect(parsePower("PSU1, 750W\nPSU2, 很多")).toEqual({ ok: false, line: 2 });
  });
  it("寫出來再讀回來是同一份", () => {
    const ports = [{ name: "1", type: "front", media: "8p8c", rear: "1 (rear)" }, { name: "mgmt", type: "network", label: "MGMT" }];
    expect(parsePorts(formatPorts(ports))).toEqual({ ok: true, items: ports });
    expect(parsePower("PSU[1-2], 750")).toEqual({ ok: true, items: [{ name: "PSU1", max_w: 750 }, { name: "PSU2", max_w: 750 }] });
  });
  it("擴充槽：名稱沒變的留著代號與位置，寫錯時指出第幾行", () => {
    const was = [{ key: "pcie1", name: "PCIe 1", kind: "pcie" as const, position: "PCIE1" }, { key: "psu1", name: "PSU-1", kind: "psu" as const }];
    expect(formatBays([...was, { key: "pcie2", name: "PCIe 2", kind: "pcie", side: "rear", height: "lp" }, "Fan 1"])).toBe("PCIe 1, pcie\nPSU-1, psu\nPCIe 2, pcie, rear, lp\nFan 1");
    expect(parseBays("PCIe [1-2], pcie, rear, lp\nNDC", was)).toEqual({ ok: true, items: [
      { name: "PCIe 1", key: "pcie1", position: "PCIE1", kind: "pcie", side: "rear", height: "lp" }, { name: "PCIe 2", kind: "pcie", side: "rear", height: "lp" }, { name: "NDC" }] });
    expect(parseBays("a\nb, usb")).toEqual({ ok: false, line: 2 }); expect(parseBays("a, pcie, left")).toEqual({ ok: false, line: 1 });
  });
});
