/** 設備圖：每一行描述都畫得出來、沒有描述的型號依規格畫、線稿不帶顏色。 */
import { describe, expect, it } from "vitest";
import { shapeNames } from "../shapes";
import { autoSpec, portKind, BEZELS, ENTRIES, FACES, SERIES, hasBezel, specOf, isDrawn, plateOf, type PlateModel } from "../index";
import { applySeries } from "../series";
import { finder, parseCatalog } from "../catalog";
import { drawPlate } from "../draw";
import { locate } from "../locate";

const model = (x: Partial<PlateModel>): PlateModel => ({ manufacturer: "Acme", model: "X", u_height: 1, components: { ports: [], power: [], outlets: [] }, ...x });
const ports = (n: number, media: string, type = "network", name = "p") => Array.from({ length: n }, (_, i) => ({ name: `${name}${i + 1}`, type, media }));
const inside = (p: ReturnType<typeof drawPlate>) => {
  const bad = p.shapes.flatMap((s) => (/NaN|undefined|Infinity/.test(s.d) ? [s.d] : [...s.d.matchAll(/M(-?[\d.]+) (-?[\d.]+)/g)]
    .filter((m) => Number(m[1]) < -1 || Number(m[1]) > p.w + 1 || Number(m[2]) < -1 || Number(m[2]) > p.h + 1).map((m) => m[0])));
  expect(bad).toEqual([]);
};

describe("faceplate", () => {
  it("draws every line of models.txt inside its frame", () => {
    expect(ENTRIES.length).toBeGreaterThan(5);
    for (const s of ENTRIES) for (const side of ["front", "rear"] as const) for (const style of ["real", "line"] as const) {
      if (s[side] === "=") continue;                                              // 照規格自動排的那一面
      const p = drawPlate(s.size, s.look, s[side], side, style);
      expect(p.shapes.length).toBeGreaterThan(0);
      inside(p);
    }
  });
  it("matches the model regardless of case", () => {
    expect(isDrawn({ manufacturer: "DELL", model: "poweredge r740" })).toBe(true);
    expect(isDrawn({ manufacturer: "Acme", model: "R740" })).toBe(false);
  });
  it("draws as many drive bays as the specification lists", () => {
    const m = (manufacturer: string, name: string, u: number, n: number) => specOf(model({ manufacturer, model: name, u_height: u, components: { ports: [], power: [], outlets: [], bays: Array.from({ length: n }, (_, i) => `Drive Bay ${i + 1}`) } })).front;
    expect(m("Dell", "PowerStore 500T", 2, 25)).toContain("v25");
    expect(m("Acme", "Storage 18", 2, 18)).toContain("v18");
    expect(m("NetApp", "AFF A800", 4, 48)).toContain("v24x2");
    expect(m("Dell", "Data Domain DS60 Expansion Shelf", 5, 60)).toContain("vent");              // 上開式抽屜，正面看不到硬碟
    expect(m("Dell", "Unity XT 80-drive 2.5in DAE", 3, 80)).toContain("vent");
    expect(m("Dell", "Unity XT 15-drive 3.5in DAE", 3, 15)).toContain("v15");
    // 3.5 吋槽占滿正面，2.5 吋槽在別處
    expect(m("QNAP", "TS-h1887XU-RP", 2, 18)).toContain("b4x3");
    expect(m("QNAP", "TS-h2287XU-RP", 3, 22)).toContain("b4x4");
    expect(m("QNAP", "TS-h3087XU-RP", 4, 30)).toContain("b4x6");
    expect(m("QNAP", "TS-h987XU-RP", 1, 9)).toContain("b4x1");
    expect(m("QNAP", "TS-h3077AFU", 2, 30)).toContain("v24");
  });
  it("draws network ports of a server only when the specification lists them", () => {
    const mgmt = [{ name: "iDRAC", type: "network", media: "1000base-t" }, { name: "Serial", type: "console", media: "de-9" }];
    const r740 = (extra: ReturnType<typeof ports>, bays: string[]) => specOf(model({ manufacturer: "Dell", model: "PowerEdge R740", u_height: 2, components: { ports: [...mgmt, ...extra], power: [], outlets: [], bays } })).rear;
    expect(r740([], ["PSU-1", "PSU-2", "NDC slot 1"])).toContain("usb slot1");      // 網路子卡是選配：畫成空的插槽
    expect(r740([], ["PSU-1", "PSU-2", "NDC slot 1"])).not.toContain("rj4");
    expect(r740(ports(4, "1000base-t"), [])).toContain("rj4");
    expect(r740(ports(2, "1000base-t"), [])).toContain("rj2");
    expect(r740(ports(2, "10gbase-x-sfpp"), [])).toContain("sfp2");
    expect(specOf({ manufacturer: "Dell", model: "PowerEdge R740", u_height: 2, components: { ports: [], power: [], outlets: [] } }).rear).toContain("rj4");   // 沒有規格可比對
  });
  it("draws the consoles and modules that the specification lists", () => {
    const of = (manufacturer: string, name: string) => specOf(model({ manufacturer, model: name }));
    expect(of("Cisco", "Nexus 9348GC-FXP").rear).not.toContain("stack");
    expect(of("Cisco", "Catalyst 9300-48P").front).not.toContain("sfp");            // 上行模組是選配
    expect(of("HPE", "Aruba 6000-24G-4SFP").front).not.toContain("rj:mgmt");
    expect(of("HPE", "Aruba 6100-24G-4SFP+").front).toContain("usbc:con");
  });
  it("draws every power supply of a chassis exactly once", () => {
    const s = autoSpec(model({ manufacturer: "Juniper", model: "MX10008", u_height: 13, components: { ports: [], power: [], outlets: [], bays: [...Array.from({ length: 8 }, (_, i) => `FPC ${i}`), ...Array.from({ length: 6 }, (_, i) => `PEM${i}`)] } }));
    expect([...`${s.front} ${s.rear}`.matchAll(/psu(\d)/g)].reduce((a, x) => a + Number(x[1]), 0)).toBe(6);
  });
  it("shows the drives of a multi-node chassis on the front", () => {
    const s = autoSpec(model({ manufacturer: "NetApp", model: "AFF C80 Chassis", u_height: 4, components: { ports: [], power: [], outlets: [], blades: 2, bays: Array.from({ length: 48 }, (_, i) => `Drive ${i}`) } }));
    expect(s.front).toContain("v24x2");
  });
  it("draws each outlet in the shape of its type", () => {
    const m = (kinds: string[]) => model({ manufacturer: "Acme", model: "PDU 1", components: { ports: [], bays: [], power: [], outlets: kinds.map((media, i) => ({ name: `Outlet ${i + 1}`, type: "outlet", media } as never)) } });
    expect(specOf(m(Array(8).fill("iec-60320-c13"))).front).toContain("iec8:");
    expect(specOf(m(Array(8).fill("nema-5-15r"))).front).toContain("nema8:");
    const mixed = m(["iec-60320-c13", "iec-60320-c13", "iec-60320-c19", "ita-f"]);
    expect(specOf(mixed).front).toContain("iec2:out,out iecl1:out schuko1:out");
    expect(locate(mixed).outlets.size).toBe(4);
  });
  it("draws transfer switches with inlets instead of power supplies and fans", () => {
    const m = model({ manufacturer: "APC", model: "AP4423", components: { bays: [], ports: [{ name: "Network", type: "network", media: "100base-tx" } as never],
      power: ["A", "B"].map((name) => ({ name, type: "power", media: "iec-60320-c20" } as never)), outlets: Array.from({ length: 9 }, (_, i) => ({ name: `Outlet ${i + 1}`, type: "outlet", media: i < 8 ? "iec-60320-c13" : "iec-60320-c19" } as never)) } });
    expect(specOf(m).rear).toMatch(/\| iecl:in iecl:in$/);
    expect(specOf(m).rear).not.toMatch(/fan|psu/);
  });
  it("lays out an industrial PC chassis with external bays and vertical slots", () => {
    const n = (pre: string, k: number) => Array.from({ length: k }, (_, i) => `${pre} ${i + 1}`);
    const m = model({ manufacturer: "Advantech", model: "IPC-610-H", u_height: 4, components: { ports: [], outlets: [], power: [{ name: "PSU 1", type: "power", media: "iec-60320-c14" } as never], bays: [...n('5.25" Bay', 3), ...n('External 3.5" Bay', 1), ...n("PCIe Slot", 15)] } });
    expect(specOf(m).front).toMatch(/\| od3 \/ fd1$/);
    expect(specOf(m).rear).toBe("slotv15 | psu1");
    const p = plateOf(m, "front", "real");
    expect(p.bays.map((b) => b.size)).toEqual(["5.25", "5.25", "5.25", "3.5"]);
    // 不能整除的抽取槽數照實際數量畫
    for (const [k, u] of [[6, 4], [10, 4], [2, 1], [5, 3]] as const) {
      const d = model({ manufacturer: "Sliger", model: `CX${k}`, u_height: u, components: { ports: [], outlets: [], power: [], bays: n("Drive Bay", k) } });
      expect(plateOf(d, "front", "real").bays.length, String(k)).toBe(k);
    }
  });
  it("draws tape libraries with magazines on the front and tape drives on the rear", () => {
    const m = model({ manufacturer: "HPE", model: "StoreEver MSL2024", u_height: 2, components: { ports: [], outlets: [], power: [], bays: ["LTO Drive 1", "LTO Drive 2"] } });
    expect(specOf(m).front).toBe("name / vent lcd vent");
    expect(plateOf(m, "front", "real").bays).toEqual([]);
  });
  it("keeps the ports of switches with server-like names on the front", () => {
    const ports = Array.from({ length: 24 }, (_, i) => ({ name: `1/${i + 1}`, type: "network", media: "10gbase-x-sfpp" }));
    for (const [manufacturer, name] of [["Extreme Networks", "VSP-7254XSQ"], ["SNR", "S2995G-24FX-UPS"], ["A10", "Thunder 4440 ADC"]])
      expect(specOf(model({ manufacturer, model: name, components: { ports: name.startsWith("Thunder") ? [...ports, { name: "IPMI", type: "network", media: "1000base-t" }] : ports, outlets: [], power: [] } })).front, name).toContain("sfp12x2");
  });
  it("shows the module slots of a 1U appliance next to its ports", () => {
    const m = (bays: string[]) => model({ manufacturer: "CASwell", model: "CAR-4070", u_height: 1, components: { ports: [{ name: "Ethernet 1", type: "network", media: "1000base-t" }], outlets: [], power: [], bays } });
    expect(autoSpec(m(["Slot 1", "Slot 2", "Slot 3", "Slot 4"])).front).toMatch(/\| slot1 slot1 slot1 slot1$/);
    expect(autoSpec(m(["1/13", "1/14", "Stacking Module"])).front).not.toContain("slot1");
  });
  it("stands the expansion slots of tall servers upright", () => {
    const m = (u: number) => model({ manufacturer: "Acme", model: "Server", device_type: "server", u_height: u, components: { ports: [], outlets: [], power: [], bays: ["PCIe Slot 1", "PCIe Slot 2", "PCIe Slot 3", "PCIe Slot 4", "PSU1"] } } as never);
    expect(specOf(m(4)).rear).toContain("| slotv4 |");
    expect(specOf(m(2)).rear).not.toContain("slotv");
  });
  it("puts the nodes of a four-node chassis on the rear and its drives on the front", () => {
    const m = (manufacturer: string, name: string, blades: number) => model({ manufacturer, model: name, u_height: 2, components: { ports: [], outlets: [], power: [], blades, bays: ["PSU1", "PSU2"] } });
    const c = specOf(m("Dell", "PowerEdge C6400", 4));
    expect(c.front).toContain("v24 ");
    expect(c.rear).toMatch(/slot1 \/ slot1 \| psu1 \/ psu1 \| slot1 \/ slot1/);
    expect(specOf(m("Quantum", "QXS-424", 2)).front).toContain("v24");
    expect(specOf(m("Dell", "PowerEdge FX2", 4)).front).toContain("v4x1");         // 這台的刀鋒在正面
  });
  it("draws industrial rail equipment without fans", () => {
    const m = model({ manufacturer: "Rockwell Automation", model: "1783-BMS06SA", u_height: 3, components: { ports: [], bays: [], outlets: [], power: [{ name: "A", type: "power", media: "dc-terminal" } as never, { name: "B", type: "power", media: "dc-terminal" } as never] } });
    expect(specOf(m).rear).toBe("_");
    expect(specOf(m).front).toContain("dct:in dct:in");
  });
  it("draws rail and desktop equipment that is listed with a height in its real, narrow outline", () => {
    const size = (manufacturer: string, name: string, u: number, shape?: string, n = 5) =>
      specOf(model({ manufacturer, model: name, u_height: u, components: { ports: ports(n, "1000base-t"), outlets: [], bays: [], shape, power: [{ name: "P", type: "power", media: "dc-terminal" } as never] } })).size;
    expect(size("Cisco", "IE-2000-4TS-B", 3)).toMatch(/@din$/);
    expect(size("Cisco", "IE-4000-4GC4GP4G-E", 2)).toMatch(/x88@din$/);           // 不高過它佔的 U 數
    expect(size("Cisco", "IE-4010-4S24P", 1)).toBe("1U");                         // 這款真的是機架式
    expect(size("UGREEN", "DXP4800", 4)).toMatch(/@nas$/);
    expect(size("Apple", "Mac mini (2018)", 1)).toMatch(/x44@mini$/);
    // 後端標成 box 的（很輕、孔不多）：寬度放得下連接埠就好
    expect(size("Ubiquiti", "ER-X", 1, "box")).toBe("160x38");
    expect(size("D-Link", "DES-1024A", 1, "box", 24)).toMatch(/^2\d\dx43$/);
    expect(size("Acme", "Switch 5", 1)).toBe("1U");
  });
  it("puts the ports of desktop firewalls on the side where the real device has them", () => {
    const m = (manufacturer: string, name: string) => specOf(model({ manufacturer, model: name, components: { ports: [...ports(5, "1000base-t"), { name: "USB", type: "console", media: "usb-a" }], outlets: [], bays: [], shape: "box", power: [{ name: "P", type: "power", media: "dc-terminal" } as never] } }));
    for (const [v, n] of [["Fortinet", "FortiGate 40F-3G4G"], ["Check Point", "SG1570"], ["Cisco", "Meraki MX67"], ["Sophos", "XGS 118"], ["Zyxel", "USG FLEX 100H"]]) {
      expect(m(v, n).front, n).not.toContain("rj");
      expect(m(v, n).rear, n).toMatch(/\brj/);
    }
    for (const [v, n] of [["Fortinet", "FortiGate 90G"], ["Fortinet", "FortiGate 30G"], ["Check Point", "SG2580"], ["Zyxel", "USG FLEX 500H"], ["Ubiquiti", "ER-X"]]) expect(m(v, n).front, n).toMatch(/\brj\d/);
    expect(m("Fortinet", "FortiGate 50E").front).toContain("usb1");
  });
  it("puts the ports of Cisco ISR routers on the rear and the inlet where the real device has it", () => {
    const m = (name: string, u: number) => specOf(model({ manufacturer: "Cisco", model: name, u_height: u, components: { ports: ports(3, "1000base-t"), outlets: [], bays: [], power: [{ name: "PSU0", type: "power", media: "iec-60320-c14" } as never] } }));
    for (const [n, u] of [["ISR2911", 2], ["2951 ISR", 2], ["ISR3945", 3], ["ISR4351", 2], ["ISR4431", 1]] as const) {
      expect(m(n, u).rear, n).toMatch(/slot1.*rj|rj.*slot1/);
      expect(m(n, u).rear, n).not.toMatch(/iec|psu/);
      expect(m(n, u).front, n).toMatch(/iec|psu/);
    }
    expect(m("ISR4321", 1).rear).toContain("iec");
    expect(m("ISR2801", 1).front).toMatch(/rj2.*slot1/);
  });
  it("puts the ports of console servers and KVM switches on the documented side", () => {
    const m = (manufacturer: string, name: string) => autoSpec(model({ manufacturer, model: name, components: { ports: ports(16, "rj-45"), outlets: [], bays: [], power: [{ name: "PS1", type: "power", media: "iec-60320-c14" } as never] } }));
    for (const [v, n] of [["Avocent", "ACS 8016 Single-AC"], ["Raritan", "DKX3-116"], ["Lantronix", "SLC80161201S"], ["Opengear", "CM7116-2-SAC"]]) expect(m(v, n).rear, n).toMatch(/rj\d/);
    for (const [v, n] of [["Opengear", "CM8116"], ["Opengear", "IM4216-2"]]) expect(m(v, n).front, n).toMatch(/rj\d/);
  });
  it("puts management, console, stacking ports and module slots of 1U switches on the documented side", () => {
    const rj = Array.from({ length: 48 }, (_, i) => ({ name: `ge-0/0/${i}`, type: "network" as const, media: "1000base-t" })), con = { name: "Console", type: "console" as const, media: "rj-45" };
    const sw = (manufacturer: string, name: string, extra: { name: string; type: "network"; media: string }[], bays: string[] = []) => specOf(model({ manufacturer, model: name, components: { ...model({}).components, ports: [...rj, ...extra, con], bays } }));
    const ex = sw("Juniper", "EX4400-48T", [{ name: "me0", type: "network", media: "1000base-t" }, { name: "et-0/1/0", type: "network", media: "100gbase-x-qsfp28" }], ["Extension module", "PSU0", "PSU1"]);
    expect(ex.rear).toMatch(/rj:mgmt rj:con qsfp1/); expect(ex.front).toMatch(/slot1$/); expect(ex.front).not.toMatch(/qsfp/);
    expect(sw("Cisco", "Nexus 3048", [{ name: "mgmt0", type: "network", media: "1000base-t" }]).rear).toMatch(/rj:mgmt rj:con/);
    expect(sw("Arista", "DCS-7280SR-48C6-F", []).rear).toMatch(/rj:con/);
    expect(sw("Arista", "DCS-7280SE-72-F", []).rear).not.toMatch(/rj/);
    expect(sw("HPE", "Aruba 2930M-48G", [], ["Uplink", "Stacking Module"]).rear).toMatch(/slot1/);
    expect(sw("Extreme Networks", "5420M-48T-4YE", [{ name: "Mgmt", type: "network", media: "1000base-t" }]).rear).not.toMatch(/rj/);
  });
  it("draws the slots of an enclosure that has nothing else", () => {
    const s = specOf(model({ manufacturer: "FS", model: "FHD-1UFCE", components: { ...model({}).components, ports: [], power: [], bays: ["1", "2", "3", "4"] } }));
    expect(s.front).toBe("name / grip grip grip grip");
  });
  it("puts the ports of appliances on the documented side", () => {
    const rear = [["Riverbed", "CX3070"], ["Thales", "Luna-T7"], ["Meinberg", "Lantime M300"], ["Aten", "KN4116VA"], ["Digi", "CM-16"], ["Netgate", "8200 Max PFSense+ Security Gateway"], ["Cisco", "1721"], ["Avaya", "IP Office 500 V2"]];
    for (const [v, n] of rear) { const s = specOf(model({ manufacturer: v, model: n, u_height: v === "Avaya" ? 2 : 1 })); expect(s.rear, n).toMatch(/rj/); expect(s.front, n).not.toMatch(/\brj/); }
    for (const [v, n] of [["Riverbed", "CX570"], ["Eaton", "Tripp Lite B096-048"], ["Yeastar", "P550"]]) expect(specOf(model({ manufacturer: v, model: n })).front, n).toMatch(/rj/);
    const box = (name: string) => autoSpec(model({ manufacturer: "Lantronix", model: name, u_height: 1, components: { shape: "box", outlets: [], power: [{ name: "DC In", media: "dc-terminal" }], ports: [
      ...ports(2, "1000base-t"), { name: "SFP1", type: "network", media: "1000base-x-sfp" }, { name: "Console", type: "console", media: "rj-45" }, { name: "Port-01", type: "console", media: "rj-45" }] } }));
    expect(box("EMG851000S").rear).toMatch(/rj2.*sfp1/); expect(box("EMG851000S").front).toContain("rj2");
    expect(box("EMG751001S").rear).not.toMatch(/rj/);
  });
  it("puts the power supplies of large chassis on the side the vendor documents show", () => {
    const m = (manufacturer: string, name: string, u: number, psus: number) => autoSpec(model({ manufacturer, model: name, u_height: u, components: { ports: [], outlets: [], power: [], bays: [...Array.from({ length: 8 }, (_, i) => `Slot ${i + 1}`), ...Array.from({ length: psus }, (_, i) => `PSU ${i + 1}`)] } }));
    for (const [v, n, u, k] of [["Juniper", "MX960", 16, 4], ["Cisco", "ASR1006", 6, 2], ["HPE", "ProCurve 5412zl", 7, 4], ["Cisco", "N7K-C7010", 21, 3]] as const) {
      expect(m(v, n, u, k).front, n).not.toContain("psu");
      expect(m(v, n, u, k).rear, n).toContain("psu");
    }
    for (const [v, n, u, k] of [["Cisco", "Nexus 9508", 13, 8], ["Cisco", "Catalyst 9410R", 13, 8], ["Cisco", "Catalyst 6509-E", 14, 2], ["Juniper", "MX104", 4, 2]] as const) {
      expect(m(v, n, u, k).front, n).toContain("psu");
      expect(m(v, n, u, k).rear, n).not.toContain("psu");
    }
    expect(m("HPE", "Aruba 6405", 7, 4).rear).toContain("iecl4");            // 模組在正面，電源線插在背面
  });
  it("draws a redundant power connector instead of a second power supply module", () => {
    const m = (name: string) => autoSpec(model({ manufacturer: "HPE", model: name, u_height: 1, components: { outlets: [], bays: [], power: [{ name: "PS1", type: "power", media: "iec-60320-c14" }, { name: "RPS", type: "power", media: "dc-terminal" }], ports: [{ name: "1", type: "network", media: "1000base-t" }] } as never })).rear;
    expect(m("ProCurve 2824")).toMatch(/\| rps iec$/);
  });
  it("draws as many fan modules on 1U switches as the specification has", () => {
    const m = (n: number, u: number) => autoSpec(model({ manufacturer: "Cisco", model: "X", u_height: u, components: { outlets: [], bays: Array.from({ length: n }, (_, i) => `Fan ${i}`), power: [], ports: Array.from({ length: 32 }, (_, i) => ({ name: `${i}`, type: "network", media: "100gbase-x-qsfp28" })) } as never })).rear;
    const j = (name: string, media: string) => autoSpec(model({ manufacturer: "Juniper", model: name, u_height: 1, components: { outlets: [], bays: [], power: [], ports: [{ name: "Console", type: "console", media: "rj-45" }, { name: "re0:mgmt-0", type: "network", media: "1000base-t" }, ...Array.from({ length: 32 }, (_, i) => ({ name: `et-0/0/${i}`, type: "network", media }))] } as never }));
    expect(j("QFX5220-32CD-AFO", "400gbase-x-qsfpdd").rear).toContain("fan6");
    expect(j("QFX5130-48C-AFO", "100gbase-x-sfpdd").rear).toContain("rj:con rj1");
    expect(m(6, 1)).toContain("fan6"); expect(m(5, 1)).toContain("fan5"); expect(m(1, 1)).toContain("fan1");
  });
  it("draws an inlet for the built-in power supply when only slot 2 is removable", () => {
    const m = (bay: string) => autoSpec(model({ manufacturer: "Extreme Networks", model: "5420F-48P-4XE", u_height: 1, components: { outlets: [], bays: [bay], power: [{ name: "C14", media: "iec-60320-c14" }], ports: Array.from({ length: 48 }, (_, i) => ({ name: `${i + 1}`, type: "network", media: "1000base-t" })) } as never })).rear;
    expect(m("PS#2")).toMatch(/fan3 \| iec psu$/); expect(m("PS#1")).toMatch(/fan3 \| psu1$/);
  });
  it("draws the power inlets on the front where the vendor puts them there", () => {
    const m = (name: string) => autoSpec(model({ manufacturer: "Palo Alto Networks", model: name, u_height: 0, components: { shape: "desk", outlets: [], bays: [], power: [{ name: "PS1", media: "dc-terminal" }], ports: Array.from({ length: 9 }, (_, i) => ({ name: `ethernet1/${i + 1}`, type: "network", media: "1000base-t" })) } as never }));
    expect(m("PA-415").front).toContain("dc rj9"); expect(m("PA-415").rear).toBe("_");
    expect(m("PA-440").front).not.toContain("dc"); expect(m("PA-440").rear).toContain("dc");
  });
  it("draws FortiGate rears the way the quick start guides show them", () => {
    const c = (n: number, power: string[]) => ({ ports: ports(n, "1000base-t"), power: power.map((name) => ({ name, type: "power", media: /rps/i.test(name) ? "dc-terminal" : "iec-60320-c14" })), outlets: [], bays: [] }) as never;
    const of = (name: string, u = 2, power = ["PS1", "PS2"]) => specOf(model({ manufacturer: "Fortinet", model: name, u_height: u, components: c(18, power) }));
    expect(of("FortiGate 120G", 1).rear).toBe("iec _ vent _ iec");
    expect(of("FortiGate 1200D").rear).toBe("_ / psu2 | vent vent vent");
    expect(of("FortiGate 3400E").rear).toMatch(/^psu \| vent.*\| psu$/);
    expect(of("FortiGate 1200D").front).toMatch(/^name \/ vent \/ rj/);
    expect(of("FortiGate 140E-POE", 1, ["PS1", "RPScon"]).rear).toBe("iec rps _ vent");
  });
  it("draws FortiSwitch, NetApp and Lenovo storage rears the way the vendor guides show them", () => {
    const con = { name: "Console", type: "console", media: "rj-45" } as never, power = ["PS1", "PS2"].map((name) => ({ name, type: "power", media: "iec-60320-c14" })) as never;
    const of = (manufacturer: string, name: string, u: number, extra: Record<string, unknown> = {}) => specOf(model({ manufacturer, model: name, u_height: u, components: { ports: [...ports(24, "1000base-t"), con], outlets: [], bays: [], power, ...extra } as never }));
    const sw = of("Fortinet", "FortiSwitch 224E", 1);
    expect(sw.rear).toBe("rj:con _ iec iec _"); expect(sw.front).toContain("rj12x2"); expect(sw.front).not.toContain("con");
    expect(of("Fortinet", "FortiWeb 4000F", 2).front).toMatch(/^b1x2/);
    expect(of("NetApp", "AFF A250 Chassis", 2).rear).toMatch(/^psu1 \/ psu1 \|/);
    expect(of("NetApp", "AFF A220", 2).rear).toMatch(/psu vent \| .* psu vent$/);
    expect(of("NetApp", "AFF A70", 4).rear).toMatch(/^slotv4 \/ slotv4 \|.*\| slotv4 \/ slotv4$/);
    for (const [v, n] of [["NetApp", "DS460C"], ["Lenovo", "ThinkSystem DE600S"]]) expect(of(v, n, 4).rear, n).toMatch(/^fan1 \/ fan1 \| psu1 .*\| fan1 \/ fan1$/);
  });
  it("combines a written front and a written rear of the same model", () => {
    const hit = finder(parseCatalog("Acme Box* ; b4x3\nAcme Box One ; = ; psu | rj2 _"))("Acme Box One");
    expect([hit?.front, hit?.rear]).toEqual(["b4x3", "psu | rj2 _"]);
    const twice = finder(parseCatalog("Acme Box ; b4x3\nAcme Box ; = ; psu | rj2 _"))("Acme Box");
    expect([twice?.front, twice?.rear]).toEqual(["b4x3", "psu | rj2 _"]);
    expect(finder(parseCatalog("Acme Box* ; b4x3\nAcme Box One ; 2U ; hpe ; v8 ; psu"))("Acme Box One")).toMatchObject({ size: "2U", front: "v8" });
  });
  it("draws Dell, IBM and HPE rears the way the vendor guides show them", () => {
    const of = (manufacturer: string, name: string, u: number, n = 24) => specOf(model({ manufacturer, model: name, u_height: u, components: { ports: [], outlets: [], power: [], bays: Array.from({ length: n }, (_, i) => `Bay ${i}`) } as never }));
    expect(of("Dell", "PowerVault MD3260", 4).rear).toMatch(/^fan1 \/ fan1 \| iecl /);
    expect(of("Dell", "PowerVault ME4084", 5).rear).toMatch(/^_ rj2 .*\/ fan5 \/ .*iecl/);
    expect(of("Dell", "PowerStore 1200T", 2).rear).toMatch(/^psu1 slot1 slot1 .* psu1$/);
    expect(of("IBM", "FlashSystem 7300", 2).rear).toMatch(/^psu \|.*\| psu$/);
    expect(of("IBM", "FlashSystem 5045 SFF", 2).rear).toContain("/ vent iec |");
    expect(of("HPE", "ProLiant DL380p Gen8", 2, 8).rear).toMatch(/\| psu1 \/ psu1$/);
    expect(of("HPE", "ProLiant DL580 Gen7", 4, 8).rear).toMatch(/^psu1 \/ psu1 \/ psu1 \/ psu1 \|/);
    const g6 = of("HPE", "ProLiant DL180 Gen6", 2, 12);
    expect([g6.front.includes("b4x3"), g6.rear.startsWith("psu1 / psu1 |")]).toEqual([true, true]);
  });
  it("draws Dell, Lenovo, Cisco and Fujitsu server rears the way the vendor manuals show them", () => {
    const bays = (pci: number) => ["PSU 1", "PSU 2", ...Array.from({ length: pci }, (_, i) => `PCIe slot ${i + 1}`)];
    const of = (manufacturer: string, name: string, u: number, pci = 0) => specOf(model({ manufacturer, model: name, u_height: u, components: { ports: [], outlets: [], power: [], bays: bays(pci) } as never })).rear;
    expect(of("Dell", "PowerEdge R550", 2)).toMatch(/vent \/ psu2$/);
    expect(of("Dell", "PowerEdge R750", 2)).toMatch(/^slot2 \/ psu \|.*\| slot2 \/ psu$/);
    expect(of("Dell", "PowerEdge R6715", 1)).toMatch(/^psu \|.*vga usb2 rj:mgmt.*\| psu$/);
    expect(of("Dell", "PowerEdge C6500", 2)).toMatch(/\| psu1 \/ psu1 \|/);
    expect(of("Fujitsu", "PRIMERGY RX2530 M6", 1)).toMatch(/^psu2 \|/);
    expect(of("Cisco", "UCS-C220-M3", 1)).toMatch(/^psu2 \|/);
    expect(of("Lenovo", "ThinkSystem SR650 V2", 2, 8)).toBe("slot3 / slot1 rj:mgmt | slot3 / usb2 vga usb _ | slot2 / psu2");   // 插槽位置照背面圖，不重新分配
  });
  it("uses a written rear with the automatic front", () => {
    const s = specOf(model({ manufacturer: "Allied Telesis", model: "x530-52GPXm", u_height: 1, components: { outlets: [], bays: [], power: [{ name: "PSU1", media: "iec-60320-c14" }, { name: "PSU2", media: "iec-60320-c14" }], ports: Array.from({ length: 48 }, (_, i) => ({ name: `port1.0.${i + 1}`, type: "network", media: "1000base-t" })) } as never }));
    expect(s.front).toContain("rj24x2"); expect(s.rear).toBe("_ vent iec vent iec"); expect(s.size).toBe("1U");
  });
  it("puts the two power supplies at both ends of the rear where the vendor documents show it", () => {
    const m = (manufacturer: string, name: string) => autoSpec(model({ manufacturer, model: name, u_height: 1, components: { outlets: [], bays: [], power: Array.from({ length: 2 }, (_, i) => ({ name: `PSU${i}`, type: "power", media: "iec-60320-c14" })),
      ports: [{ name: "Management1", type: "network", media: "1000base-t" }, { name: "Console", type: "console", media: "rj-45" }, ...Array.from({ length: 48 }, (_, i) => ({ name: `Ethernet${i + 1}`, type: "network", media: "25gbase-x-sfp28" }))] } as never })).rear;
    expect(m("Arista", "DCS-7160-48YC6-F")).toBe("psu rj:mgmt rj:con fan4 psu");
    expect(m("Arista", "DCS-7170-32C")).toBe("psu fan4 psu");
    expect(m("Nokia", "7220 IXR-D2L 25/100GE")).toBe("psu fan6 psu");
    expect(m("Dell", "PowerSwitch S9999")).toMatch(/\| psu2$/);
  });
  it("draws two power supplies when the specification has two bays and the drawing shows one inlet", () => {
    const m = (bays: string[]) => specOf(model({ manufacturer: "Synology", model: "RS822RP+", components: { ports: [], outlets: [], bays, power: [] } })).rear;
    expect(m(["PSU 1", "PSU 2"])).toContain("psu2");
  });
  it("draws a socket, not a power supply module, for an external adapter", () => {
    const m = model({ manufacturer: "Synology", model: "RS422+", components: { ports: [], outlets: [], bays: [], power: [{ name: "External PSU 1", type: "power", media: "dc-terminal" } as never] } });
    expect(specOf(m).rear).toMatch(/\| dc$/);
  });
  it("draws as many fans and expansion slots as the specification lists", () => {
    const n = (pre: string, k: number) => Array.from({ length: k }, (_, i) => `${pre} ${i + 1}`);
    const rear = (manufacturer: string, name: string, u: number, bays: string[]) => specOf(model({ manufacturer, model: name, u_height: u, components: { ports: [], power: [], outlets: [], bays } })).rear;
    const slots = (s: string) => [...s.matchAll(/\bslotv?(\d*)/g)].reduce((a, x) => a + Number(x[1] || 1), 0);
    expect(rear("Cisco", "Nexus 93180YC-EX", 1, n("Fan", 4))).toContain("fan4");
    expect(slots(rear("Dell", "PowerEdge R750", 2, n("PCIe Slot", 8)))).toBe(8);
    expect(slots(rear("Dell", "PowerEdge R740", 2, n("PCIe Slot", 8)))).toBe(8);
    expect(slots(rear("Dell", "PowerEdge R650", 1, n("PCIe Slot", 3)))).toBe(3);
    expect(slots(rear("QNAP", "TS-883XU-RP", 2, n("PCIe", 4)))).toBe(4);
    expect(slots(rear("Synology", "DS1621+", 0, ["PCIe Slot 1"]))).toBe(1);
    expect(slots(rear("Acme", "Server 9000", 2, n("PCIe Slot", 8)))).toBe(8);         // 自動排的
  });
  it("draws one hole for a port that is listed at two speeds", () => {
    const both = ["ge", "xe"].flatMap((s) => Array.from({ length: 4 }, (_, i) => ({ name: `${s}-0/1/${i}`, type: "network", media: "10gbase-x-sfpp" })));
    expect(autoSpec(model({ components: { ports: both, power: [], outlets: [] } })).front).toContain("sfp4 ");
  });
  it("draws the power inlet that the specification lists", () => {
    const of = (name: string, media: string, n = 1) => autoSpec(model({ model: name, components: { ports: ports(8, "1000base-t"), power: Array.from({ length: n }, (_, i) => ({ name: `PS${i}`, media })), outlets: [] } })).rear;
    expect(of("X", "iec-60320-c14")).toContain("iec");
    expect(of("X", "dc-terminal")).toMatch(/\bdc\b/);
    expect(of("X-DC", "dc-terminal")).toContain("dct");                             // 機房直流供電是端子台
    expect(of("X", "dc-terminal", 2)).toContain("psud");
    expect(of("X", "usb-c")).toContain("usbc:in");
    expect(specOf(model({ manufacturer: "Juniper", model: "EX3400-24T-DC" })).rear).toContain("psud");
  });
  it("lays out a 48-port switch in two rows with uplinks beside it", () => {
    const s = autoSpec(model({ components: { ports: [...ports(48, "1000base-t"), ...ports(4, "10gbase-x-sfpp"), ...ports(1, "virtual")], power: [{ name: "a" }, { name: "b" }], outlets: [] } }));
    expect(s.front).toBe("name / rj24x2 sfp2x2 _");
    expect(s.rear).toContain("psu2");
  });
  it("puts the ports of a server on the rear", () => {
    const s = autoSpec(model({ u_height: 2, components: { ports: [...ports(2, "1000base-t"), { name: "iDRAC9", type: "network", media: "1000base-t" }], power: [], outlets: [] } }));
    expect(s.front).toBe("name / vent");
    expect(s.rear).toContain("rj3");
  });
  it("copes with odd models", () => {
    for (const x of [{}, { u_height: 0 }, { u_height: 14, components: { ports: ports(327, "400gbase-x-qsfpdd"), power: Array.from({ length: 6 }, (_, i) => ({ name: String(i) })), outlets: [] } },
      { u_height: 0, device_type: "pdu", components: { ports: [], power: [{ name: "in" }], outlets: Array.from({ length: 42 }, (_, i) => ({ name: String(i) })) } },
      { components: { ports: [...ports(24, "8p8c", "front"), ...ports(24, "110-punch", "rear")], power: [], outlets: [] } }])
      for (const side of ["front", "rear"] as const) inside(plateOf(model(x), side, "real"));
  });
  it("draws the rack ears outside the chassis on the front only", () => {
    const m = model({}), eared = plateOf(m, "front", "real"), bare = plateOf(m, "front", "real", false), rear = plateOf(m, "rear", "real");
    expect([eared.w, bare.w, rear.w]).toEqual([482.6, 440, 440]);
    for (const p of [eared, bare, rear]) inside(p);
    // 兩側的長孔要對到機櫃的孔位（孔距 465.1）
    const holes = eared.shapes.filter((s) => s.fill === "#e9ebed").flatMap((s) => [...s.d.matchAll(/M([\d.]+) /g)].map((x) => Number(x[1]) + 2));
    expect(Math.round(Math.max(...holes) - Math.min(...holes))).toBe(465);
  });
  it("draws every shape of equipment that is not rack mounted, inside its frame", () => {
    for (const shape of shapeNames) for (const n of /^(cam|int|rea)/.test(shape) ? [0, 1, 3] : [0, 1, 6, 30]) for (const outlets of [0, 24]) for (const style of ["real", "line"] as const) for (const side of ["front", "rear"] as const) {
      const p = plateOf(model({ u_height: 0, components: { ports: ports(n, "1000base-t"), power: [{ name: "in", media: "dc-terminal" }], outlets: Array.from({ length: outlets }, (_, i) => ({ name: String(i) })), shape } }), side, style);
      expect(p.shapes.length, shape).toBeGreaterThan(0);
      inside(p);
    }
  });
  it("puts the outlets of a UPS on the back and those of a rack PDU on the front", () => {
    const c = { ports: [], power: [{ name: "in", media: "iec-60320-c14" }], outlets: Array.from({ length: 8 }, (_, i) => ({ name: String(i) })) };
    const ups = autoSpec(model({ manufacturer: "Eaton", model: "9PX1500GRT-L", u_height: 2, components: c }));
    expect(ups.front).not.toContain("iec");
    expect(ups.rear).toContain("iec8:out");
    expect(autoSpec(model({ manufacturer: "Acme", model: "PDU 8", components: c })).front).toContain("iec8:out");
  });
  it("draws 5GBASE-T as a socket and leaves cellular interfaces out", () => {
    expect(portKind("network", "5gbase-t")).toBe("rj");
    expect(portKind("network", "5g")).toBeNull();
  });
  it("shows the slots of a chassis and the blades of an enclosure", () => {
    const bays = [...Array.from({ length: 8 }, (_, i) => `Slot ${i + 1}`), "PSU1", "PSU2", "PSU3", "Fan Tray 1", "Transceiver 1"];
    const s = autoSpec(model({ u_height: 10, components: { ports: [], power: [], outlets: [], bays } }));
    expect(s.front).toContain("card8");
    expect(s.rear).toContain("psu3");
    expect(autoSpec(model({ u_height: 10, components: { ports: [], power: [], outlets: [], blades: 16 } })).front).toContain("v8x2");
  });
  it("uses the drive layout written for a model and takes the rest from its specification", () => {
    expect(FACES.length).toBeGreaterThan(50);
    for (const e of FACES) expect(e.front.replace(/[bv]\d+(x\d+)?|vent|[ /]/g, ""), e.name).toBe("");
    const s = specOf(model({ manufacturer: "Dell", model: "PowerEdge R610", components: { ports: ports(4, "1000base-t"), power: [{ name: "1" }, { name: "2" }], outlets: [] } }));
    expect(s.front).toContain("b3x2");
    expect(s.rear).toContain("rj4");
    expect(s.rear).toContain("psu2");
  });
  it("does not add fans or a power module to a small switch that has none", () => {
    const s = autoSpec(model({ components: { ports: ports(8, "1000base-t"), power: [{ name: "AC", media: "iec-60320-c14" }], outlets: [] } }));
    expect(s.rear).toBe("_ | iec");
  });
  it("does not use a drawing written for another chassis height", () => {
    const shelf = (name: string, u: number, n: number) => model({ manufacturer: "Lenovo", model: name, u_height: u,
      components: { ports: [], power: [], outlets: [], bays: Array.from({ length: n }, (_, i) => `Drive Bay ${i + 1}`) } });
    expect(specOf(shelf("ThinkSystem DE4000H 2U24", 2, 24)).front).toContain("v24");
    expect(specOf(shelf("ThinkSystem DE4000H 2U12", 2, 12)).front).toContain("b4x3");
    const big = specOf(shelf("ThinkSystem DE4000H 4U60", 4, 60));
    expect([big.size, big.front.includes("b1x5")]).toEqual(["4U", true]);
  });
  it("draws one power supply when the specification has only one", () => {
    const nas = (name: string, n: number) => (specOf(model({ manufacturer: "Synology", model: name, u_height: 2, components: { ports: [], outlets: [], power: Array.from({ length: n }, (_, i) => ({ name: `P${i}` })) } })).rear.match(/psu/g) ?? []).length;
    expect([nas("RS2418+", 1), nas("RS2418RP+", 2)]).toEqual([1, 2]);
  });
  it("does not draw a storage array without details as a blank panel", () => {
    expect(specOf(model({ manufacturer: "Lenovo", model: "ThinkSystem DG9900", u_height: 2 })).front).toContain("vent");
    expect(specOf(model({ manufacturer: "Acme", model: "Blank 3U", u_height: 3 })).front).not.toContain("vent");
  });
  it("draws a series from its template with the ports of each model", () => {
    const hp = (n: number, extra: Partial<PlateModel["components"]> = {}) => specOf(model({ manufacturer: "Cisco", model: `Catalyst 2960X-${n}ZZ`, components: { ports: [...ports(n, "1000base-t"), ...ports(4, "1000base-x-sfp", "network", "te"), { name: "con0", type: "console", media: "rj-45" }], power: [{ name: "PS", media: "iec-60320-c14" }], outlets: [], ...extra } }));
    for (const n of [24, 48]) {
      const s = hp(n), rj = [...s.front.matchAll(/\brj(\d+)x2(?!:)/g)].reduce((a, x) => a + 2 * +x[1], 0);
      expect(rj, s.front).toBe(n); expect(s.front).toMatch(/sfp/); expect(s.front).toContain("con"); expect(s.look).toContain("body=");
    }
    // 版型沒寫到的孔不能不見
    const e = parseCatalog("Acme S* ; 1U ; netblack ; name @rj ; =")[0], left = applySeries(e, { holes: [{ kind: "rj", name: "1", role: null }, { kind: "qsfp", name: "2", role: null }], psu: "iec", fans: 0, cards: 0 }, { size: "1U", look: "black", front: "name / rj1 | slot1", rear: "_ | iec" }, 1);
    expect(left.front).toContain("qsfp1"); expect(left.front).toMatch(/slot1$/); expect(left.rear).toBe("_ | iec");
    for (const s of SERIES) expect(s.look, s.name).toBeTruthy();
  });
  it("covers a device with its front bezel only when it is fitted", () => {
    const m = (manufacturer: string, name: string, u_height: number) => model({ manufacturer, model: name, u_height });
    const pure = m("Everpure", "FlashArray//X70 R5", 3), dell = m("Dell", "PowerEdge R760", 2);
    expect([hasBezel(pure), hasBezel(pure, false), hasBezel(dell), hasBezel(dell, true), hasBezel(model({}), true)]).toEqual([true, false, false, true, false]);
    const open = plateOf(pure, "front", "real"), shut = plateOf(pure, "front", "real", true, true);
    expect(shut.shapes.some((s) => s.d.includes("NaN"))).toBe(false); expect(JSON.stringify(shut)).not.toBe(JSON.stringify(open));
    expect(plateOf(pure, "rear", "real", true, true)).toBe(plateOf(pure, "rear", "real"));
    for (const b of BEZELS) {
      expect(["included", "optional"], b.name).toContain(b.size);
      for (const u of ["1U", "2U", "5U"]) for (const style of ["real", "line"] as const) inside(drawPlate(u, b.look, b.front, "front", style));
    }
  });
  it("draws a power inlet on powered rack devices whose specification does not list one", () => {
    for (const [n, u] of [["FlashArray//X70 R5", 3], ["FlashArray//XL130 R5", 5]] as const) expect(specOf(model({ manufacturer: "Everpure", model: n, u_height: u })).rear, n).toMatch(/iec/);
    const c = { ports: ports(8, "1000base-t"), power: [], outlets: [] };
    expect(specOf(model({ components: c })).rear).toMatch(/iec$/);
    expect(specOf(model({ model: "Patch Panel 24", components: c })).rear).not.toMatch(/iec/);
    expect(specOf(model({ components: { ...c, ports: ports(8, "8p8c", "front") } })).rear).not.toMatch(/iec/);
  });
  it("uses one colour in the line style", () => {
    for (const s of plateOf(model({}), "front", "line").shapes) expect([s.fill, s.stroke]).toEqual(["none", "currentColor"]);
  });
});
