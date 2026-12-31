/** 設備圖：每一行描述都畫得出來、沒有描述的型號依規格畫、線稿不帶顏色。 */
import { describe, expect, it } from "vitest";
import { shapeNames } from "../shapes";
import { autoSpec, counts, MGMT, portKind, BEZELS, ENTRIES, FACES, SERIES, bezelOf, hasBezel, specOf as signedSpec, isDrawn, plateOf, type PlateModel } from "../index";
import { applySeries } from "../series";
import { finder, keyOf, parseCatalog } from "../catalog";
import { drawPlate } from "../draw";
import { locate, locateSlots } from "../locate";
import { loadLibrary } from "./library";

/** 零件後面的方向記號（~ ^ < >）跟這裡要看的位置與數量無關 */
const specOf = (m: PlateModel) => { const s = signedSpec(m), plain = (x: string) => x.replace(/[~^<>](?=@)/g, ""); return { ...s, front: plain(s.front), rear: plain(s.rear) }; };
const model = (x: Partial<PlateModel>): PlateModel => ({ manufacturer: "Acme", model: "X", u_height: 1, components: { ports: [], power: [], outlets: [] }, ...x });
const ports = (n: number, media: string, type = "network", name = "p") => Array.from({ length: n }, (_, i) => ({ name: `${name}${i + 1}`, type, media }));
const inside = (p: ReturnType<typeof drawPlate>) => {
  const bad = p.shapes.flatMap((s) => (/NaN|undefined|Infinity/.test(s.d) ? [s.d] : [...s.d.matchAll(/M(-?[\d.]+) (-?[\d.]+)/g)]
    .filter((m) => Number(m[1]) < -1 || Number(m[1]) > p.w + 1 || Number(m[2]) < -1 || Number(m[2]) > p.h + 1).map((m) => m[0])));
  expect(bad).toEqual([]);
};

describe("faceplate", () => {
  it("draws removable fan modules in the colour of their frame, and fills the rear with its plate", () => {
    const fills = (rear: string) => drawPlate("1U", "netslate", rear, "rear", "real").shapes.map((s) => s.fill);
    expect(fills("fan4:#a8283a | psu1")).toContain("#a8283a");
    expect(fills("fan4 | psu1")).not.toContain("#a8283a");
    const plate = drawPlate("1U", "netslate", "panel:#5b3f78 _ iec", "rear", "real").shapes.find((s) => s.fill === "#5b3f78")!;
    const ys = [...plate.d.matchAll(/[Mv](?:-?[\d.]+ )?(-?[\d.]+)/g)].map((m) => Number(m[1]));
    expect(Math.max(...ys), plate.d).toBeGreaterThan(25);                               // 整面，不是只有插座那麼高
  });

  it("draws a 20 A outlet with its T-shaped slot and a locking outlet with curved slots", () => {
    const d = (part: string) => drawPlate("2U", "netblack", `at ${part}@10,20,8,60`, "rear", "real").shapes.map((s) => s.d).join("");
    expect(d("nemat").match(/v/g)!.length).toBeGreaterThan(d("nema").match(/v/g)!.length);
    expect(drawPlate("2U", "netblack", "at twist@10,20,8,60", "rear", "real").shapes.filter((s) => s.fill === "none" && /A/i.test(s.d)).length).toBeGreaterThan(0);
    const twenty = model({ manufacturer: "Acme", model: "PDU 20", components: { ports: [], power: [], bays: [], outlets: [{ name: "O1", type: "outlet", media: "nema-5-20r" } as never] } });
    expect(specOf(twenty).front + specOf(twenty).rear).toMatch(/\bnemat/);
  });
  it("shows the drives through the openings of a bezel written with measured positions", () => {
    const behind = [{ d: "M1 1h1v1h-1z", fill: "#123456" }];
    for (const part of ["lattice5@10,5,80,90:#ffffff", "gap12@15,1,70,40", "gapu12@15,60,70,40"]) {
      const p = drawPlate("1U", "netblack,cover", `at ${part}`, "front", "real", true, [], behind);
      expect(p.shapes[0].fill, part).toBe("#123456");
      expect(p.shapes[1].fill, part).toBe("#00000073");
    }
    const hexes = (part: string) => drawPlate("1U", "netblack,cover", `at ${part}@10,5,80,90:#abcdef`, "front", "real").shapes.find((x) => x.stroke === "#abcdef")!.d.match(/z/g)!.length;
    expect(hexes("lattice5")).toBe(5);
  });
  it("draws a fixed power cord as one bent line instead of blocks", () => {
    for (const part of ["cord6", "cordl6"]) {
      const s = drawPlate("2U", "netblack", `at ${part}@50,20,10,70:#2b2e32`, "rear", "real").shapes.filter((x) => x.stroke === "#2b2e32");
      expect(s.length, part).toBe(1); expect(s[0].sw).toBe(6); expect(s[0].d).toContain("Q");
    }
  });
  it("draws a leaning band as one parallelogram", () => {
    const d = (part: string) => drawPlate("4U", "netblack", `at ${part}@50,20,20,60:#abcdef`, "front", "real").shapes.find((x) => x.fill === "#abcdef")!.d;
    expect(d("skew40").match(/L/g)!.length).toBe(3); expect(d("skew40")).not.toBe(d("skewl40"));
  });
  it("draws sockets that sit diagonally in the panel", () => {
    const pins = (part: string) => drawPlate("2U", "netblack", `at ${part}@20,10,8,80`, "rear", "real").shapes.find((x) => x.fill === "#d9dcdf")!.d.match(/M[-\d.]+ [-\d.]+/g)!.map((v) => Number(v.split(" ")[1]));
    const [a, b] = pins("schuko"); expect(a).toBe(b);
    const [c, d] = pins("schukod"); expect(c).not.toBe(d);
  });
  it("finds the same line for a model whether or not the pattern lines are filtered first", () => {
    const plain = (k: string) => ENTRIES.find((e) => !e.match && keyOf(e.name) === k) ?? ENTRIES.find((e) => e.match?.test(k)) ?? null, look = finder(ENTRIES);
    const odd = ["cisco", "Cisco  Catalyst 2960X-48TS-L", "aten pe6216a", "no such maker x1", "ideal ideal-7730b"], some = loadLibrary().filter((_, i) => i % 97 === 0).map((m) => `${m.manufacturer} ${m.model}`);
    for (const n of [...odd, ...some]) expect(look(n)?.name, n).toBe(plain(keyOf(n))?.name);
    expect(look("ideal ideal-7730b")?.name).toBe("IDEAL {IDEAL-7720B,IDEAL-7730B}");
  });
  it("draws every line of models.txt inside its frame", () => {
    expect(ENTRIES.length).toBeGreaterThan(5);
    for (const s of ENTRIES) for (const side of ["front", "rear"] as const) for (const style of ["real", "line"] as const) {
      if (s[side] === "=") continue;                                              // 照規格自動排的那一面
      const p = drawPlate(s.size, s.look, s[side], side, style);
      expect(p.shapes.length).toBeGreaterThan(0);
      inside(p);
    }
  }, 600_000);
  it("matches the model regardless of case", () => {
    expect(isDrawn({ manufacturer: "DELL", model: "poweredge r740" })).toBe(true);
    expect(isDrawn({ manufacturer: "Acme", model: "R740" })).toBe(false);
  });
  it("draws as many drive bays as the specification lists", () => {
    const m = (manufacturer: string, name: string, u: number, n: number) => specOf(model({ manufacturer, model: name, u_height: u, components: { ports: [], power: [], outlets: [], bays: Array.from({ length: n }, (_, i) => `Drive Bay ${i + 1}`) } })).front;
    expect(m("Dell", "PowerStore 500T", 2, 25)).toContain("v25");
    expect(m("Acme", "Storage 18", 2, 18)).toContain("v18");
    expect(m("NetApp", "AFF A800", 4, 48)).toMatch(/v24x2|v24@.*v24@/);
    expect(m("Dell", "Data Domain DS60 Expansion Shelf", 5, 60)).not.toMatch(/v\d/);              // 上開式抽屜，正面看不到硬碟
    expect(m("Dell", "Unity XT 80-drive 2.5in DAE", 3, 80)).not.toMatch(/v\d/);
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
    expect(r740([], ["PSU-1", "PSU-2", "NDC slot 1"])).toMatch(/ocp@[\d.,]+:ocp1(?!=)/);      // 網路子卡是選配：畫成空的插槽
    expect(r740(ports(4, "1000base-t"), [])).toContain(":ocp1=rj4");
    expect(r740(ports(2, "1000base-t"), [])).toContain(":ocp1=rj2");
    expect(r740(ports(2, "10gbase-x-sfpp"), [])).toContain(":ocp1=sfp2");
    expect(specOf({ manufacturer: "Dell", model: "PowerEdge R740", u_height: 2, components: { ports: [], power: [], outlets: [] } }).rear).toContain("rj4");   // 沒有規格可比對
  });
  it("draws the consoles and modules that the specification lists", () => {
    const of = (manufacturer: string, name: string) => specOf(model({ manufacturer, model: name }));
    expect(of("Cisco", "Nexus 9348GC-FXP").rear).not.toContain("stack");
    expect(of("Cisco", "Catalyst 9300-48P").front).not.toContain("sfp");            // 上行模組是選配
    expect(of("HPE", "Aruba 6000-24G-4SFP").front).not.toContain("rj:mgmt");
    expect(of("HPE", "Aruba 6100-24G-4SFP+").front).toMatch(/\busbc\b/);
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
    const m = model({ manufacturer: "APC", model: "AP4499", components: { bays: [], ports: [{ name: "Network", type: "network", media: "100base-tx" } as never],
      power: ["A", "B"].map((name) => ({ name, type: "power", media: "iec-60320-c20" } as never)), outlets: Array.from({ length: 9 }, (_, i) => ({ name: `Outlet ${i + 1}`, type: "outlet", media: i < 8 ? "iec-60320-c13" : "iec-60320-c19" } as never)) } });
    expect(specOf(m).rear).toMatch(/\| iecl:in iecl:in$/);
    expect(specOf(m).rear).not.toMatch(/fan|psu/);
  });
  it("lays out an industrial PC chassis with external bays and vertical slots", () => {
    const n = (pre: string, k: number) => Array.from({ length: k }, (_, i) => `${pre} ${i + 1}`);
    const m = model({ manufacturer: "Advantech", model: "IPC-619", u_height: 4, components: { ports: [], outlets: [], power: [{ name: "PSU 1", type: "power", media: "iec-60320-c14" } as never], bays: [...n('5.25" Bay', 3), ...n('External 3.5" Bay', 1), ...n("PCIe Slot", 15)] } });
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
    expect(specOf(m).front).not.toMatch(/\b[bv]\d+x\d/);
    expect(plateOf(m, "front", "real").bays).toEqual([]);
  });
  it("keeps the ports of switches with server-like names on the front", () => {
    const ports = Array.from({ length: 24 }, (_, i) => ({ name: `1/${i + 1}`, type: "network", media: "10gbase-x-sfpp" }));
    for (const [manufacturer, name] of [["Extreme Networks", "VSP-7254XSQ"], ["SNR", "S2995G-24FX-UPS"], ["A10", "Thunder 4440 ADC"]])
      expect(autoSpec(model({ manufacturer, model: name, components: { ports: name.startsWith("Thunder") ? [...ports, { name: "IPMI", type: "network", media: "1000base-t" }] : ports, outlets: [], power: [] } })).front, name).toContain("sfp12x2");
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
    expect(c.front).toMatch(/\bv24[ @]/);
    expect([c.rear.match(/\bslot1@/g)?.length, c.rear.match(/\biec@/g)?.length]).toEqual([4, 2]);
    expect(specOf(m("Quantum", "QXS-424", 2)).front).toMatch(/^at vent@.*name@/);
    expect(autoSpec(m("Dell", "PowerEdge FX2", 4)).front).toContain("v4x1");         // 這台的刀鋒在正面
  });
  it("draws industrial rail equipment without fans", () => {
    const m = model({ manufacturer: "Rockwell Automation", model: "1783-BMS06SA", u_height: 3, components: { ports: [], bays: [], outlets: [], power: [{ name: "A", type: "power", media: "dc-terminal" } as never, { name: "B", type: "power", media: "dc-terminal" } as never] } });
    expect(autoSpec(m).rear).toBe("_");
    expect(autoSpec(m).front).toContain("dct:in dct:in");
  });
  it("draws rail and desktop equipment that is listed with a height in its real, narrow outline", () => {
    const size = (manufacturer: string, name: string, u: number, shape?: string, n = 5) =>
      autoSpec(model({ manufacturer, model: name, u_height: u, components: { ports: ports(n, "1000base-t"), outlets: [], bays: [], shape, power: [{ name: "P", type: "power", media: "dc-terminal" } as never] } })).size;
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
    for (const [v, n] of [["Fortinet", "FortiGate 90G"], ["Fortinet", "FortiGate 30G"], ["Check Point", "SG2580"], ["Zyxel", "USG FLEX 500H"], ["Ubiquiti", "ER-X"]]) expect(m(v, n).front, n).toMatch(/\brj/);
    expect(m("Fortinet", "FortiGate 50E").front).toContain("usb1");
  });
  it("puts the ports of Cisco ISR routers on the rear and the inlet where the real device has it", () => {
    const m = (name: string, u: number) => specOf(model({ manufacturer: "Cisco", model: name, u_height: u, components: { ports: ports(3, "1000base-t"), outlets: [], bays: [], power: [{ name: "PSU0", type: "power", media: "iec-60320-c14" } as never] } }));
    for (const [n, u] of [["ISR2911", 2], ["2951 ISR", 2], ["ISR3945", 3], ["ISR4351", 2], ["ISR4431", 1]] as const) {
      expect(m(n, u).rear, n).toMatch(/\brj\d*(?:x\d)?@/);
      expect(m(n, u).rear, n).not.toMatch(/iec|psu/);
      expect(m(n, u).front, n).toMatch(/iec|psu/);
    }
    expect(m("ISR4321", 1).rear).toContain("dct");                                  // 外接變壓器
    expect(m("ISR2801", 1).front).toMatch(/\brj/);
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
    expect(ex.rear).toMatch(/:mgmt/); expect(ex.rear).toMatch(/:con\b/); expect(ex.front).not.toMatch(/:mgmt|\brj\S*:con\b/);
    expect(sw("Cisco", "Nexus 3048", [{ name: "mgmt0", type: "network", media: "1000base-t" }]).rear).toMatch(/rj1x2@[\d.,]+:con,mgmt0/);
    expect(sw("Arista", "DCS-7280SR-48C6-F", []).rear).toMatch(/rj1?@[\d.,]+:con/);
    expect(sw("Arista", "DCS-7280SE-72-F", []).rear).not.toMatch(/rj/);
    expect(sw("HPE", "Aruba 2930M-48G", [], ["Uplink", "Stacking Module"]).rear).toMatch(/\b(?:slot1|stack|nm)\d*/);
    expect(sw("Extreme Networks", "5420M-48T-4YE", [{ name: "Mgmt", type: "network", media: "1000base-t" }]).rear).not.toMatch(/rj/);
  });
  it("draws the slots of an enclosure that has nothing else", () => {
    const s = specOf(model({ manufacturer: "FS", model: "FHD-1UZZZ Enclosure", components: { ...model({}).components, ports: [], power: [], bays: ["1", "2", "3", "4"] } }));
    expect(s.front).toBe("name / grip grip grip grip");
  });
  it("puts the ports of appliances on the documented side", () => {
    const rear = [["Riverbed", "CX3070"], ["Thales", "Luna-T7"], ["Meinberg", "Lantime M300"], ["Aten", "KN4116VA"], ["Digi", "CM-16"], ["Netgate", "8200 Max PFSense+ Security Gateway"], ["Cisco", "1721"]];
    for (const [v, n] of rear) { const s = specOf(model({ manufacturer: v, model: n, u_height: 1 })); expect(s.rear, n).toMatch(/rj/); expect(s.front, n).not.toMatch(/\brj/); }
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
    expect(j("QFX5130-48C-AFO", "100gbase-x-sfpdd").rear).toContain("rj:con rj:mgmt");
    expect(m(6, 1)).toContain("fan6"); expect(m(5, 1)).toContain("fan5"); expect(m(1, 1)).toContain("fan1");
  });
  it("knows the management port of the ICX switches by its long name", () => {
    expect(MGMT.test("GigEthernetmgmt1")).toBe(true); expect(MGMT.test("GigabitEthernet1/1")).toBe(false);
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
  /** 指定位置的一面，由左到右有哪些零件（裝飾不算） */
  const kinds = (side: string) => { expect(side).toMatch(/^at /); return side.slice(3).split(" ").map((t) => /^([a-z]+)\d*(?:x\d+)?@([\d.]+)/.exec(t)!).filter((m) => !/^(box|dot|ring|circ|dash|leds?)$/.test(m[1])).sort((a, b) => Number(a[2]) - Number(b[2])).map((m) => m[1]); };
  it("draws FortiGate rears the way the quick start guides show them", () => {
    const c = (n: number, power: string[]) => ({ ports: ports(n, "1000base-t"), power: power.map((name) => ({ name, type: "power", media: /rps/i.test(name) ? "dc-terminal" : "iec-60320-c14" })), outlets: [], bays: [] }) as never;
    const of = (name: string, u = 2, power = ["PS1", "PS2"]) => specOf(model({ manufacturer: "Fortinet", model: name, u_height: u, components: c(18, power) }));
    expect(kinds(of("FortiGate 120G", 1).rear)).toEqual(["iec", "holes", "iec"]);
    expect(kinds(of("FortiGate 1200D").rear)).toEqual(["psu", "psu", "grille", "grille", "grille"]);
    expect(kinds(of("FortiGate 3400E").rear).filter((k) => k !== "glow")).toEqual(["iec", "grid", "grid", "grid", "grid", "iec"]);
    expect(of("FortiGate 1200D").front).toMatch(/^at name@.* rj1@[\d.,]+:con .* sfp4x2@[\d.,]+:port1,/);
    expect(kinds(of("FortiGate 140E-POE", 1, ["PS1", "RPScon"]).rear)).toEqual(["iec", "rps", "holes", "holes"]);
  });
  it("draws FortiSwitch, NetApp and Lenovo storage rears the way the vendor guides show them", () => {
    const con = { name: "Console", type: "console", media: "rj-45" } as never, power = ["PS1", "PS2"].map((name) => ({ name, type: "power", media: "iec-60320-c14" })) as never;
    const of = (manufacturer: string, name: string, u: number, extra: Record<string, unknown> = {}) => specOf(model({ manufacturer, model: name, u_height: u, components: { ports: [...ports(24, "1000base-t"), con], outlets: [], bays: [], power, ...extra } as never }));
    const sw = of("Fortinet", "FortiSwitch 224E", 1);
    expect(kinds(sw.rear)).toEqual(["rj", "iec", "iec"]); expect(sw.front).toMatch(/rj6x2@.* rj6x2@/); expect(sw.front).not.toContain(":con");
    expect(of("Fortinet", "FortiWeb 4000F", 2).front).toMatch(/^at b1x2@/);
    expect(of("NetApp", "AFF A250 Chassis", 2).rear.match(/\biec\d*@/g)).toHaveLength(2);
    expect(of("NetApp", "AFF A220", 2).rear.match(/\biec@/g)).toHaveLength(2);
    expect(of("NetApp", "AFF A70", 4).rear.match(/\biec@/g)).toHaveLength(4);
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
    expect(of("Dell", "PowerVault MD3260", 4).rear).toMatch(/\biec\w*@/);
    expect(of("Dell", "PowerVault ME4084", 5).rear).toMatch(/\brj@.*\biecl@.*\biecl@/);
    expect(of("Dell", "PowerStore 1200T", 2).rear).toMatch(/\biec@.*\bslot1@.*\brj4@/);
    expect(of("IBM", "FlashSystem 7300", 2).rear.match(/\biecl?@/g)).toHaveLength(2);
    expect(of("IBM", "FlashSystem 5045 SFF", 2).rear.match(/\biecl?@/g)).toHaveLength(2);
    expect(of("HPE", "ProLiant DL380p Gen8", 2, 8).rear.match(/\b(?:iec|psu1?)@/g)).toHaveLength(2);
    expect(of("HPE", "ProLiant DL580 Gen7", 4, 8).rear.match(/\b(?:iec|psu1?)@/g)).toHaveLength(4);
    const g6 = of("HPE", "ProLiant DL180 Gen6", 2, 12);
    expect([g6.front.includes("b4x2@"), g6.rear.match(/\biec@/g)?.length]).toEqual([true, 2]);
  });
  it("draws Dell, Lenovo, Cisco and Fujitsu server rears the way the vendor manuals show them", () => {
    const bays = (pci: number) => ["PSU 1", "PSU 2", ...Array.from({ length: pci }, (_, i) => `PCIe slot ${i + 1}`)];
    const of = (manufacturer: string, name: string, u: number, pci = 0) => specOf(model({ manufacturer, model: name, u_height: u, components: { ports: [], outlets: [], power: [], bays: bays(pci) } as never })).rear;
    expect(of("Dell", "PowerEdge R550", 2).match(/\biec@/g)).toHaveLength(2);
    expect(of("Dell", "PowerEdge R750", 2)).toMatch(/:pcie1 .*:pcie8 .*:ocp1 .*:psu1 .*:psu2/);
    expect(of("Dell", "PowerEdge R6715", 1)).toMatch(/\biec@.*vga@.*:mgmt.*\biec@/);
    expect(of("Dell", "PowerEdge C6500", 2).match(/\biec@/g)).toHaveLength(2);
    expect(of("Fujitsu", "PRIMERGY RX2530 M6", 1)).toMatch(/^at .*iec@[\d.]+,.*:psu-1 .*iec@.*:psu-2 /);
    expect(of("Cisco", "UCS-C220-M3", 1).match(/\biec@/g)).toHaveLength(2);
    expect(of("Lenovo", "ThinkSystem SR650 V2", 2, 8)).toMatch(/^at (?=.*:pcie1 )(?=.*:pcie8 )(?=.*:ocp1 )(?=.*\brj@\S+:mgmt )/);   // 插槽位置照背面圖，不重新分配
  });
  it("uses a written rear with the automatic front", () => {
    const s = specOf(model({ manufacturer: "Allied Telesis", model: "x530-52GPXm", u_height: 1, components: { outlets: [], bays: [], power: [{ name: "PSU1", media: "iec-60320-c14" }, { name: "PSU2", media: "iec-60320-c14" }], ports: Array.from({ length: 48 }, (_, i) => ({ name: `port1.0.${i + 1}`, type: "network", media: "1000base-t" })) } as never }));
    expect(s.front).toMatch(/^at /); expect(s.rear.match(/\biec/g)).toHaveLength(2); expect(s.size).toBe("1U");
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
    expect(m(["PSU 1", "PSU 2"]).match(/\biec@|\bpsu2/g)!.length).toBeGreaterThan(0);
  });
  it("draws a socket, not a power supply module, for an external adapter", () => {
    const m = model({ manufacturer: "Synology", model: "RS9422+", components: { ports: [], outlets: [], bays: [], power: [{ name: "External PSU 1", type: "power", media: "dc-terminal" } as never] } });
    expect(specOf(m).rear).toMatch(/\bdc\b/);
  });
  it("draws as many fans and expansion slots as the specification lists", () => {
    const n = (pre: string, k: number) => Array.from({ length: k }, (_, i) => `${pre} ${i + 1}`);
    const rear = (manufacturer: string, name: string, u: number, bays: string[]) => specOf(model({ manufacturer, model: name, u_height: u, components: { ports: [], power: [], outlets: [], bays } })).rear;
    const slots = (s: string) => [...s.matchAll(/\bslotv?(\d*)/g)].reduce((a, x) => a + Number(x[1] || 1), 0);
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
    expect(specOf(model({ manufacturer: "Juniper", model: "EX3400-24T-DC" })).rear).toMatch(/\b(?:psud|dct)/);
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
    const sockets = drawPlate(s.size, s.look, s.rear, "rear", "line").sockets, n = (k: RegExp) => sockets.filter((q) => k.test(q.kind)).length;
    expect([n(/^rj$/) >= 4, n(/^(iec|psu)/)], s.rear).toEqual([true, 2]);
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
    expect(big.size).toBe("4U"); expect(big.front).not.toContain("v24"); expect(big.front).not.toContain("b4x3");
  });
  it("draws one power supply when the specification has only one", () => {
    const nas = (name: string, n: number) => (specOf(model({ manufacturer: "Synology", model: name, u_height: 2, components: { ports: [], outlets: [], power: Array.from({ length: n }, (_, i) => ({ name: `P${i}` })) } })).rear.match(/psu|\biec\d*@/g) ?? []).length;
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
    const heights = new Map<string, Set<string>>();                               // 量過位置的蓋板只在它自己的高度有意義
    for (const x of loadLibrary()) { const e = x.u_height ? bezelOf(x) : null; if (e) (heights.get(e.spec) ?? heights.set(e.spec, new Set()).get(e.spec)!).add(`${Math.ceil(x.u_height!)}U`); }
    for (const b of BEZELS) {
      expect(["included", "optional"], b.name).toContain(b.size);
      for (const u of b.front.startsWith("at ") ? heights.get(b.front) ?? [] : ["1U", "2U", "5U"]) for (const style of ["real", "line"] as const) inside(drawPlate(u, b.look, b.front, "front", style));
    }
  });
  it("shows the drives of the chosen layout through an open bezel", () => {
    const m = (front?: string) => ({ ...model({ manufacturer: "Dell", model: "PowerEdge R740", u_height: 2 }), layout: { front } });
    const shut = (front?: string) => plateOf(m(front), "front", "real", true, true).shapes;
    for (const l of [undefined, "16x2.5"]) {
      const open = plateOf(m(l), "front", "real").shapes;
      expect(shut(l).slice(0, open.length)).toEqual(open);
    }
    expect(JSON.stringify(shut())).not.toBe(JSON.stringify(shut("16x2.5")));
    expect(plateOf(m(), "front", "line", true, true).shapes.length).toBeLessThan(3);      // 線稿只畫蓋板
  });
  it("matches unnamed slots to the specification only when the numbers agree", () => {
    const bays = (n: number, kind = "pcie") => Array.from({ length: n }, (_, i) => ({ key: `${kind}${i + 1}`, name: `${kind} ${i + 1}`, kind }));
    const m = loadLibrary().filter((x) => /^(Dell|HPE|Lenovo)$/.test(x.manufacturer) && (x.components.bays ?? []).some((b) => typeof b !== "string" && b.kind === "pcie")), placed = m.filter((x) => locateSlots(x).some((s) => s.key.startsWith("pcie")));
    expect(placed.length / m.length).toBeGreaterThan(0.8);
    const r = model({ manufacturer: "Acme", model: "Nothing", u_height: 1, components: { ports: [], power: [], outlets: [], bays: bays(2) } as never });
    for (const s of locateSlots(r)) expect(["pcie1", "pcie2"]).toContain(s.key);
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

describe("指定位置的寫法", () => {
  const at = (spec: string, side: "front" | "rear" = "front", ears = true) => drawPlate("1U", "netwhite", spec, side, "real", ears);
  it("照整張圖的百分比擺放，正面含機架耳", () => {
    const p = at("at rj4@50,50 sfp2@10,20,10");
    expect(p.sockets.map((s) => s.kind)).toEqual(["rj", "rj", "rj", "rj", "sfp", "sfp"]);
    expect(p.sockets[0].x).toBeCloseTo(p.w / 2 + 0.4, 0);
    expect(p.sockets[5].x - p.sockets[4].x).toBeCloseTo(p.w * 0.05, 0);
  });
  it("不畫機架耳時，孔仍在機箱上的同一個位置", () => {
    const a = at("at rj1@50,50"), b = at("at rj1@50,50", "front", false);
    expect(a.sockets[0].x - b.sockets[0].x).toBeCloseTo((a.w - b.w) / 2, 0);
  });
  it("座標的數字不會被當成同名的片段代號", () => {
    const [e] = parseCatalog("@24 = rj6x2 rj6x2\nAcme X ; 1U ; netwhite ; at rj1@24,30 vent@24.5,8,5,60 ; @24");
    expect(e.front).toBe("at rj1@24,30 vent@24.5,8,5,60");
    expect(e.rear).toBe("rj6x2 rj6x2");
  });
  it("量過位置的那一面照寫的畫，不依規格增減插槽與風扇", () => {
    const bays = ["PCIe 1", "PCIe 2", "PCIe 3", "Fan 1", "Fan 2"], e = { ...parseCatalog("Acme X ; 1U ; netwhite ; = ; at slot1@40,8,20,30 fan@70,10 vent@24,8,5,60")[0] };
    expect(counts(e, bays).rear).toBe(e.rear);
    expect(counts({ ...e, rear: "slot1 | fan / iec" }, bays).rear).not.toBe("slot1 | fan / iec");      // 排版的寫法照舊依規格補
    expect(() => drawPlate("1U", "netwhite", counts(e, bays).rear, "rear", "real")).not.toThrow();
  });
  it("插孔可以上下顛倒、只顛倒下面那一列、轉 90 度；位置與名稱不變", () => {
    const at = (front: string, style: "real" | "line" = "real") => drawPlate("200x44", "netblack", front, "front", style);
    const plain = at("at rj4x2@10,10,40,80:1,2,3,4 iec@60,10,10,80:a"), turned = at("at rj4x2~@10,10,40,80:1,2,3,4 iec^@60,10,10,80:a");
    expect(turned.sockets).toEqual(plain.sockets);
    expect(turned.shapes).not.toEqual(plain.shapes);
    // 轉 90 度：插孔框是寫的寬高，圖形不超出框
    const [s] = at("at iec>@60,10,8,80:a").sockets, up = at("at iec@60,10,8,80:a").sockets[0];
    expect(s.w).toBeLessThan(s.h);
    expect(s.tag).toBe("a");
    expect(s.x).toBeGreaterThanOrEqual(120 - 0.2); expect(s.x + s.w).toBeLessThanOrEqual(136.2); expect(up.tag).toBe("a");
    for (const t of ["^", "<", ">"]) expect(at(`at rj2${t}@10,20,20,60`, "line").shapes.map((x) => x.d).join("")).not.toMatch(/NaN|undefined/);
    // 轉兩次 90 度跟轉 180 度的筆畫一樣多；寫錯的地方要講
    expect(() => at("at name^@1,1")).toThrow();
    expect(() => at("at rj4~@1,1")).toThrow();
    const ear = (look: string) => drawPlate("1U", look, "name", "front", "real").shapes.find((x) => x.fill === "#e9ebed")?.d.match(/M/g)?.length ?? 0;
    expect(["netblack", "netblack,earholes=2", "netblack,earholes=3", "netblack,earholes=0"].map(ear)).toEqual([2, 4, 6, 0]);
  });
  it("C8 是八字形兩孔、C6 是三葉形三孔，都算電源孔", () => {
    const pins = (k: string) => { const p = drawPlate("200x40", "plain", `at ${k}@10,20,14,50:in`, "rear", "real"); expect(p.sockets).toMatchObject([{ kind: "iec", tag: "in" }]); return p.shapes.filter((s) => s.fill === "#d9dcdf").slice(-1)[0].d.match(/M/g)!.length; };
    expect([pins("iece"), pins("iecc")]).toEqual([2, 3]);
  });
  it("USB、序列埠與 VGA 可以指定顏色", () => {
    for (const k of ["usb1", "usbv", "com1", "vga1"]) {
      const p = drawPlate("200x40", "plain", `at ${k}@10,20,14,50:a#17181a`, "rear", "real");
      expect(p.shapes.some((s) => s.fill === "#17181a"), k).toBe(true); if (!k.startsWith("vga")) expect(p.sockets[0].tag, k).toBe("a");
    }
  });
  it("電源插座維持實物的比例：外框是直的就轉 90 度，太扁或太寬時開口不變形", () => {
    const d = (rear: string) => drawPlate("400x88", "netblack", rear, "rear", "real");
    const upright = d("at iec@10,20,5,60:a");
    expect(upright.shapes).toEqual(d("at iec>@10,20,5,60:a").shapes);
    expect(upright.sockets[0]).toMatchObject({ x: 40, w: expect.any(Number), tag: "a" });
    expect(upright.sockets[0].h).toBeGreaterThan(upright.sockets[0].w);
    const wide = d("at iec@10,20,30,30").shapes.find((x) => x.fill === "#040405")!.d, width = Number(/h([\d.]+)l/.exec(wide)![1]);
    expect(width).toBeLessThan(15);                         // 開口沒有被拉成 120 mm 寬
  });
  it("不畫外殼的可以前後大小不同，天線與上蓋只是畫的、不算插孔，網路孔可以指定顏色", () => {
    const [e] = parseCatalog("Acme X ; 100x150~100x40@open ; netwhite ; at stickl@5,0,8,60 blade2@85,0,5,60 bow@0,70,100,30 lid5@0,55,100,16 dome0@0,55,100,16 petal@10,10,20,20 can@40,5,10,40 louver6@60,5,10,30 rj2@40,80,30,12:lan1,lan2#e5c31d ; at rjv2@20,10,12,70:a,b rocker@60,20");
    const f = drawPlate(e.size, e.look, e.front, "front", "real"), r = drawPlate(e.size, e.look, e.rear, "rear", "real"), mono = drawPlate(e.size, e.look, e.front, "front", "line");
    expect([f.w, f.h, r.w, r.h]).toEqual([100, 150, 100, 40]);
    expect(f.sockets.map((s) => s.tag)).toEqual(["lan1", "lan2"]);
    expect(f.shapes.some((s) => s.fill === "#e5c31d")).toBe(true);
    for (const s of mono.shapes) expect([s.fill, s.stroke]).toEqual(["none", "currentColor"]);
    const [a, b] = r.sockets; expect([a.kind, a.tag, b.tag, r.sockets.length]).toEqual(["rj", "a", "b", 2]);
    expect(b.x).toBe(a.x); expect(b.y).toBeGreaterThanOrEqual(a.y + a.h);
    for (const p of [f, r, mono]) expect(p.shapes.some((s) => s.d.includes("NaN"))).toBe(false);
  });
  it("DrayTek 交換器的單數埠在下排，路由器背面的 LAN 由右往左", () => {
    const spot = (name: string, tag: string, side: "front" | "rear") => { const e = ENTRIES.find((x) => x.name === name)!; return drawPlate(e.size, e.look, e[side], side).sockets.find((s) => s.tag === tag)!; };
    const sw = "DrayTek VigorSwitch G2282x"; expect(spot(sw, "ethernet_1", "front").y).toBeGreaterThan(spot(sw, "ethernet_2", "front").y); expect(spot(sw, "ethernet_1", "front").x).toBe(spot(sw, "ethernet_2", "front").x);
    expect(spot("DrayTek Vigor2133", "ethernet_4", "rear").x).toBeLessThan(spot("DrayTek Vigor2133", "ethernet_1", "rear").x);
  });
  it("插孔名稱照用，寫錯要報錯", () => {
    expect(at("at rj1x2@5,5:lan1,lan2").sockets.map((s) => s.tag)).toEqual(["lan1", "lan2"]);
    expect(() => at("at rj4")).toThrow();
  });
});
describe("桌上型設備的腳墊", () => {
  const draw = (look: string, side: "front" | "rear" = "front", style: "real" | "line" = "real") => drawPlate("200x150", look, "name", side, style);
  const plain = draw("plain"), feet = draw("plain,feet=6.5@10-85@30,foot=#112233"), foot = (p: typeof feet) => p.shapes[0].d.split("z").filter(Boolean).map((d) => Number(/^M([\d.]+)/.exec(d)![1]));
  it("加在機身下面，整台變高，機身的零件不動", () => {
    expect([feet.h, feet.w]).toEqual([plain.h + 6.5, plain.w]);
    expect(feet.shapes.slice(1)).toEqual(plain.shapes);
    expect([feet.shapes[0].fill, foot(feet)]).toEqual(["#112233", [5, 155]]);
  });
  it("背面左右相反；線稿不帶顏色；機架式的不畫", () => {
    expect(foot(draw("plain,feet=6.5@10-85@30", "rear"))).toEqual([165, 15]);
    expect(draw("plain,feet=6@10@30", "front", "line").shapes[0]).toMatchObject({ fill: "none", stroke: "currentColor" });
    expect(drawPlate("1U", "netblack,feet=6@10@30", "name").h).toBe(drawPlate("1U", "netblack", "name").h);
  });
  it("lets a part that is written later cover an outline that is written earlier", () => {
    const fills = (part: string) => drawPlate("4U", "netblack", `at ${part}`, "rear", "real").shapes.map((q) => (q.fill === "#d9dbdd" ? "box" : q.stroke === "#2b2c2e" ? "ring" : ""));
    const crossed = fills("ring@4,39,36,52:#2b2c2e box@6,69,23,29:#d9dbdd");
    expect(crossed.indexOf("box")).toBeGreaterThan(crossed.indexOf("ring"));
    const within = fills("ring@4,10,60,80:#2b2c2e box@10,20,30,30:#d9dbdd");           // 沒有跨過框線的照舊
    expect(within.indexOf("box")).toBeLessThan(within.indexOf("ring"));
  });
  it("draws the knock-out of a serial port and a chamfered plate, upright or lying", () => {
    for (const part of ["ko@4,8,4,30", "ko@4,8,20,10", "cut20@4,40,36,50:#4b4c4f"]) expect(drawPlate("4U", "netblack", `at ${part}`, "rear", "real").shapes.length).toBeGreaterThan(drawPlate("4U", "netblack", "at _@1,1,1,1", "rear", "real").shapes.length);
  });
  it("lets a texture choose its pitch and keeps the usual one for small numbers", () => {
    const paint = (part: string) => drawPlate("80x155", "netblack", `at ${part}@10,10,80,60:#123456`, "rear", "real").shapes.filter((q) => q.fill === "#123456").map((q) => q.d).join("");
    const holes = (part: string) => paint(part).split("z").length;
    for (const kind of ["holes", "grid", "dash"]) { expect(paint(`${kind}9`)).toBe(paint(kind)); expect(holes(`${kind}40`)).toBeGreaterThan(holes(`${kind}80`)); }
    expect(paint("holes63x2")).not.toBe(paint("holes63"));
  });
  it("cuts diagonal stripes off at the edges of their area", () => {
    const d = drawPlate("80x155", "netblack", "at diag60@25,20,50,40:#123456", "rear", "real").shapes.find((q) => q.fill === "#123456")!.d, n = (d.match(/[\d.]+/g) ?? []).map(Number);
    n.forEach((v, i) => { expect(v).toBeGreaterThanOrEqual(i % 2 ? 31 : 20); expect(v).toBeLessThanOrEqual(i % 2 ? 93 : 60); });
    for (const part of ["ramp@10,10,50,30:#123456", "brush@10,10,50,30"]) expect(drawPlate("80x155", "netblack", `at ${part}`, "rear", "real").shapes.length).toBeGreaterThan(1);
  });
  it("draws small and four-pin power jacks that still count as the power inlet", () => {
    const at = (part: string) => drawPlate("80x155", "netblack", `at ${part}@30,20,20,10:in`, "rear", "real").sockets[0];
    expect(at("dc")).toMatchObject({ kind: "dc", w: 10.8 });
    expect(at("dc7")).toMatchObject({ kind: "dc", w: 7, tag: "in" });
    expect(at("din")).toMatchObject({ kind: "dc", tag: "in" });
  });
  it("draws an uplink module cover in its own colour and keeps the slot name", () => {
    const nm = (tag: string) => drawPlate("1U", "netwhite", `at nm@60,5,18,90:${tag}`, "front", "real");
    expect(nm("slot1").shapes.map((q) => q.fill)).toContain("#d0d3d5");
    const own = nm("slot1#f1f2f3");
    expect(own.shapes.map((q) => q.fill)).toContain("#f1f2f3");
    expect(own.shapes.map((q) => q.fill)).not.toContain("#d0d3d5");
    expect(own.slots.map((q) => q.key)).toEqual(["slot1"]);
  });
  it("keeps the pin holes of a narrow DB9 inside the coloured insert", () => {
    for (const w of [10, 14, 26]) {
      const p = drawPlate("100x50", "netblack", `at com@20,20,${w},20:nc#1c4fa8`, "front", "real"), xs = (fill: string, re: RegExp) => [...p.shapes.find((q) => q.fill === fill)!.d.matchAll(re)].map((m) => Number(m[1]));
      const body = /^M([\d.]+) [\d.]+h([\d.]+)/.exec(p.shapes.find((q) => q.fill === "#1c4fa8")!.d)!, pins = xs("#0c0e10", /M([\d.]+) /g), left = Number(body[1]), right = left + Number(body[2]);
      expect(Math.min(...pins)).toBeGreaterThan(left + 1);
      expect(Math.max(...pins)).toBeLessThan(right - 2);
    }
  });
  it("draws round industrial sockets: M12 X-coded for the network, four pins for the power", () => {
    const at = (part: string) => drawPlate("150x66", "netblack", `at ${part}@30,20,20,30:lan_1`, "front", "real");
    const net = at("xcode"), pwr = at("acode");
    expect(net.sockets).toMatchObject([{ kind: "bnc", tag: "lan_1" }]);
    expect(pwr.sockets).toMatchObject([{ kind: "dc", tag: "lan_1" }]);
    const all = net.shapes.map((q) => q.d).join("");
    expect(all).not.toBe(pwr.shapes.map((q) => q.d).join(""));
    expect(all).not.toBe(at("bnc").shapes.map((q) => q.d).join(""));
    expect(at("xcode2").sockets).toHaveLength(2);
  });
});
