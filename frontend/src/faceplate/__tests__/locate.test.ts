/** 插孔位置：型號庫裡畫過的型號，每個實體埠、電源、插座都要對得到孔，而且不重疊。資料是倉庫內附的型號庫快照。 */
import { describe, expect, it } from "vitest";
import { bayKind, ENTRIES, plateOf, portKind, powerOf, specOf, type PlateModel } from "../index";
import { finder } from "../catalog";
import { drawPlate } from "../draw";
import { sideOf } from "../auto";
import { locate, locateDrives } from "../locate";
import { loadLibrary } from "./library";

const LIB = loadLibrary();
const lib = (name: string) => LIB.find((m) => `${m.manufacturer} ${m.model}` === name)!;
const find = finder(ENTRIES);

/** 型號庫寫錯，或實機沒有這個孔 */
/** 原廠照片上沒有、或是另一種接頭的孔：規格多寫一個主控台埠或管理埠、光電共用埠寫兩次、RJ-45 其實是 SFP */
const DIFFERS = ["2016", "PowerEdge XR7620", "VEP4600", "CBox SMC Gen6", "IOLAN SCG18 R", "ATEM Constellation 8K", "ATEM Constellation 1 M/E", "ATEM Constellation 2 M/E 4k", "4500 26 port", "SG3920", "SG5100", "SG5200", "3924-905", "AIR-CT5520-K9", "ASA5505", "ASA5516-X", "ASR-920-", "ASR-9910", "ASR1001-X", "Catalyst 8500L-8S4X", "Nexus N7K-C7004", "N7K-C7010", "Catalyst C4900M", "Catalyst 4948E",
  "DES-1005", "DES-1008C", "DGS-1100-", "DSW100-8P-2G", "PowerConnect 7048P", "PowerEdge FX2", "Aruba 7008", "ProCurve 2650", "ProCurve 2724", "ProCurve 2824", "ProCurve 2848", "Synergy 12000", "AR651W", "PTX10008", "CCR1009-7G-1C-PC", "OM12", "M-100", "M-500",
  "S2995G-12FX", "SN-L-SERIES", "OC200", "UPS 2U (US)", "S9110-32X", "Bold SR 2C", "Gate SR 4C", "SMG1016M", "ToPGATE-4E1-2FG",
  "2226-SFP-Plus", "2816-SFP-Plus", "x550-18XSQ", "DES-1228", "DES-3200-10", "FlexNetwork 7503", "MSR954 JH373A", "M4100-D12G", "CPS1215RM", "8011-12G12X4Y", "Catalyst 2360", "Thunder 4440 ADC", "3C16792C", "PA-455R-5G", "SN4170", "SN4658", "i29 AX3000", "TEG-S50g", "zastava-150", "FRITZ!Box 5530 Fiber (DE)", "FRITZ!Box 6860 5G", "FRITZ!Box 6890 LTE", "FRITZ!Box 7490", "ISR 1127", "Meraki MG52", "DSL-2640U", "GO-SW-5G", "GO-SW-8G", "FiberTwist G2110", "HG8245Hv5", "HT-EM4", "SFA400X3", "PowerEdge C6420", "Primergy BX2560", "Primergy BX924 S4", "D5V6-512G", "FAS2700 Controller 10GBASE-T", "Motherboard C9X299-PG300", "Motherboard H12DST-B", "PowerEdge T310", "Pro 14 Plus PB14250", "TS-1685", "A10-1-6", "A10-3", "Axon M205", "NBB-20VD20-1",
  "1 Gen4", "1 Mini Gen4", "1PM Gen", "1PM Mini Gen", "2PM Gen", "Plus RGBW PM", "SYS-6028TP-HTR", "Wirnet iStation", "Wirnet Station",
  "424", "GS970M/10", "3916-901", "ClearPass C2010", "SuperServer 5018D-MHR7N4P", "IES3110-8TF-R", "KR2000-RM-Li", "Master MPS MCM 10", "Statys-XS-16a", "GS950/8", "3916-900", "Supermicro SSE-X3348TR", "sdwan-ce3000d", "DES-1008D", "5SX1750RAU", "EATS16", "Pulsar STS 16", "Livebox ", "Xcellis Workflow", "SNR-PDU-CM-08A", "SO-DWDM-", "CCM Patchpanel 1HE SLITE", "PDU24004", "Freedom E28Q-L", "SNA-800", "AWN1000 10G", "DCS-7700R4C-38PE-F", "PowerEdge T110", "UPS K802N 2700W", "S5100-24P-EI", "CE5855-48T4S2Q-EI", "S1720-10GW-2P-E", "ACM5003-M-F-E", "819G-4G-V", "BIG-IP 3900", "Lantime M200", "NSG-M 1000", "NSG-M 750", "H-MD-32-9140-9605", "H-MD-40-921-960", "M-3840-LL"];
/** 上游規格寫錯、後端 FIXES 已更正的（這裡讀的是更正前的原檔）：3100G 沒有 IPMI，100D 沒有 RPS，3300E／3301E 沒有 port35、36，548D-FPOE 的主控台是 USB；MS130-12X 與 3850-24S 的埠種類，R750 背面的序列埠是選配 */
const FIXED = ["OfficeConnect 1920S-48G-4SFP-PPoE+", "FortiAnalyzer 3100G", "FortiGate 100D", "FortiGate 3300E", "FortiGate 3301E", "FortiSwitch 548D-FPOE", "PowerEdge R750", "Meraki MS130-12X", "Catalyst 3850-24S", "TL-WR740N/ND v4"].map((n) => `→ ${n}`);
const KNOWN = [...FIXED, "→ ECS4510-28F", "→ G720", "→ Tripp Lite SU3000RTXLCD2U", "→ A5x", "→ 7750 SR-1", "→ PX3TS-51", "→ GXT5-3000IRT2UXL", "→ SKAT-UPS10000-RACK", "→ SKAT-UPS6000-RACK", "→ FortiGate 201F", "→ Aruba 2930F-", "→ RS822+", "→ ICX 6650-64", "→ QM9700", "→ SG3600", "→ DXS-3400-24TC", "→ PA-54", "→ BX1500M", "→ S5735I-S8U4XN-V2", ...DIFFERS.map((n) => `→ ${n}`)];   // G720 一個 SFP-DD 是兩個埠；SU3000RTXLCD2U、A5x、PX3TS、7750 SR-1 規格上多的那個埠，實機照片上看不到；GXT5 的網路埠在選購卡上；ECS4510-28F：最後兩個 SFP+ 在選購的擴充模組上；SKAT-UPS：市電接在護蓋後面的端子，看不到孔；ICX 6650：其中 8 個 SFP+ 是背面兩個 QSFP 拆出來的，沒有自己的孔；QM9700 一個 OSFP 是兩個埠；SG3600 的 lom 原廠照片上沒有；DXS-3400 的光電共用埠在規格裡重複列出；PA-5400 的管理埠規格寫成 SFP+，圖上是 RJ-45；BX1500M 的電源線是固定的；S5735I-S8U4XN-V2 的主控台埠在機身上方

describe("socket positions", () => {
  it("numbers stacked ports top then bottom", () => {
    const { ports } = locate(lib("Cisco Catalyst 9300-48P")), at = (n: number) => ports.get(`GigabitEthernet1/0/${n}`)!;
    expect(at(1).side).toBe("front");
    expect(at(2).x).toBe(at(1).x); expect(at(2).y).toBeGreaterThan(at(1).y);
    expect(at(3).x).toBeGreaterThan(at(1).x); expect(at(3).y).toBe(at(1).y);
    expect(at(48).x).toBeGreaterThan(at(1).x + 300);
    expect(ports.get("con 0")!.side).toBe("rear"); expect(ports.get("GigabitEthernet0/0")!.side).toBe("rear");
  });
  it("puts named ports on their own socket", () => {
    const { ports, power } = locate(lib("Fortinet FortiGate 60F"));
    expect(ports.get("wan1")!.x).toBeLessThan(ports.get("internal5")!.x); expect(ports.get("internal5")!.x).toBeLessThan(ports.get("internal1")!.x);
    expect(power.get("PS1")!.kind).toBe("dc");
  });
  it("places power inlets and outlets", () => {
    const s = locate(lib("APC SMT3000RMI2UC"));
    expect(s.power.size).toBe(1); expect(s.outlets.size).toBeGreaterThanOrEqual(8);
  });
  it("puts both supplies of a DIN rail device on its one terminal block", () => {
    const { power } = locate(lib("Siemens SCALANCE XB216"));
    expect(power.size).toBe(2); for (const p of power.values()) expect(p).toMatchObject({ kind: "dc", side: "front" });
  });
  it("finds outlets by the name in the drawing", () => {
    const s = locate(lib("APC BR1500GI")), at = (n: string) => s.outlets.get(`Power Outlet ${n}`)!;
    expect(at("Battery Backup 1").y).toBeLessThan(at("Battery Backup 5").y); expect(at("Surge Protection 1").x).toBeGreaterThan(at("Battery Backup 1").x);
    expect(s.power.size).toBe(1);
  });
  it("matches tags on rear ports, names that end in a plus sign, and USB-B sockets", () => {
    const r = locate(lib("Blackmagicdesign ATEM Constellation 4 M/E 4k")), c = locate(lib("Check Point SG2580"));
    expect(r.back.get("MADI-OUT-1")!.x).toBeLessThan(r.back.get("SDI-INPUT-1")!.x); expect(r.back.get("SDI-INPUT-1")!.x).toBeLessThan(r.back.get("SDI-OUTPUT-1")!.x);
    expect(c.ports.get("WAN-SFP+")!.kind).toBe("sfp"); expect(c.ports.get("DMZ-SFP+")!.kind).toBe("sfp");
    expect(locate(lib("Blackmagicdesign ATEM Constellation 8K")).ports.get("USB0")!.kind).toBe("usb");
  });
  it("writes the slash in port names as a tilde, for sockets numbered from right to left", () => {
    const a = locate(lib("Cisco ASA5550"));                                                     // 背面由左到右是 3、2、1、0
    expect(a.ports.get("GigabitEthernet0/3")!.x).toBeLessThan(a.ports.get("GigabitEthernet0/0")!.x);
    expect(a.ports.get("Management0/0")!.y).toBeLessThan(a.ports.get("GigabitEthernet0/0")!.y);
  });
  it("gives every physical port of a drawn model a socket of its own", () => {
    const missing: Record<string, string[]> = {};
    let models = 0;
    for (const m of LIB) {
      const e = find(`${m.manufacturer} ${m.model}`);
      if (!e || (m.u_height === 0 && e.size.endsWith("U"))) continue;
      models++;
      const s = locate(m), want = m.components.ports.filter((p) => portKind(p.type, (p.media ?? "").toLowerCase()));
      const lost = [...want.filter((p) => !s.ports.has(p.name) && !(p.media ?? "").startsWith("usb")).map((p) => `${p.name}[${p.media}]`), ...m.components.power.filter((p) => !s.power.has(p.name)).map((p) => `電源 ${p.name}[${p.media}]`)];
      if (lost.length) missing[`${e.name.slice(0, 50)} → ${m.model}`] = lost;
      const seen = new Set([...s.ports.values()].map((p) => `${p.side}${p.x},${p.y}`));
      if (!want.some((p) => /^(xe|mge|et)-/.test(p.name)) && seen.size !== s.ports.size) lost.push("重疊");
      for (const p of [...s.ports.values(), ...s.power.values()]) {
        const plate = plateOf(m, p.side, "line");
        expect(p.x >= 0 && p.y >= 0 && p.x + p.w <= plate.w + 0.5 && p.y + p.h <= plate.h + 0.5, `${m.model} ${JSON.stringify(p)}`).toBe(true);
      }
    }
    if (process.env.FACEPLATE_LIST) console.log(models, Object.entries(missing).map(([k, v]) => `${k}: ${v.length} ${v.slice(0, 4).join(",")}`).join("\n"));
    if (process.env.MISS) console.log(JSON.stringify(Object.entries(missing).filter(([k]) => !KNOWN.some((x) => k.includes(x)))));
    expect(models).toBeGreaterThan(500);
    expect(Object.keys(missing).filter((k) => !KNOWN.some((x) => k.includes(x)))).toEqual([]);
  }, 600_000);
  it("takes coloured fibre couplers as the fibre ports of a passive panel", () => {
    const p = drawPlate("1U", "netwhite", "lc1:network#2459b8 _ lc3x2:#2f9a46 _ lc2:a,b", "front", "real");
    expect(p.sockets.map((s) => s.kind)).toEqual(Array(9).fill("sfp"));
    expect(p.sockets[0].tag).toBe("network"); expect(p.sockets[1].tag).toBeUndefined(); expect(p.sockets.slice(7).map((s) => s.tag)).toEqual(["a", "b"]);
    expect(p.shapes.some((s) => s.fill === "#2459b8")).toBe(true); expect(p.shapes.some((s) => s.fill === "#2f9a46")).toBe(true);
    const { ports } = locate(lib("ghipsystems GS5108-1471-E"));
    expect(ports.get("Network")!.x).toBeLessThan(ports.get("1471")!.x); expect(ports.get("Extension")!.x).toBeGreaterThan(ports.get("1611")!.x);
  });
  it("fills the side nobody has seen with the ports the other side does not have", () => {
    // 正面看過、沒有網路孔；背面沒看過的型號：網路埠都要排在背面
    const net = (m: PlateModel) => m.components.ports.filter((q) => q.type === "network" && portKind(q.type, (q.media ?? "").toLowerCase()) === "rj");
    const unseen = LIB.filter((x) => { const e = find(`${x.manufacturer} ${x.model}`); return e?.rear === "=" && e.front !== "=" && net(x).length > 0 && !plateOf(x, "front", "line").sockets.length; });
    expect(unseen.length).toBeGreaterThan(0);
    expect(unseen.filter((x) => { const s = locate(x); return !net(x).every((q) => !s.ports.has(q.name) || s.ports.get(q.name)!.side === "rear"); }).map((x) => x.model)).toEqual([]);
    const all = LIB.filter((x) => find(`${x.manufacturer} ${x.model}`)?.rear === "=" && x.components.ports.length > 8 && !x.components.ports.some((p) => p.type === "rear")), twice = all.filter((x) => { const n = (side: "front" | "rear") => plateOf(x, side, "line").sockets.filter((k) => k.kind === "rj").length; return n("front") > 4 && n("front") === n("rear"); });
    expect(twice.map((x) => x.model)).toEqual([]);                                                                    // 正面畫齊了，背面不能再畫一次（配線架本來就兩面都有）
  });
  it("places every physical port of models drawn from their specifications", () => {
    let ports = 0;
    const lost: string[] = [];
    for (const m of LIB.filter((x) => !find(`${x.manufacturer} ${x.model}`))) {
      const s = locate(m);
      for (const p of m.components.ports) if (portKind(p.type, (p.media ?? "").toLowerCase())) { ports++; if (!s.ports.has(p.name)) lost.push(`${m.manufacturer} ${m.model} ${p.name}`); }
      for (const p of m.components.power) if (!s.power.has(p.name)) lost.push(`${m.manufacturer} ${m.model} 電源 ${p.name}`);
    }
    expect(ports).toBeGreaterThan(500);                                               // 越畫越多，剩下的越少
    expect(lost.length, lost.slice(0, 20).join("\n")).toBeLessThan(8);                       // 少數型號的規格本來就寫不完整
  }, 600_000);
  it("finds a hole by a port name that contains spaces", () => {
    const ports = [["Console", "rj-45"], ["USB Console", "usb-micro-b"], ["Port 1", "rj-45"], ["USB A", "usb-a"], ["Front Upper USB", "usb-a"]].map(([name, media]) => ({ name, media, type: "console" }));
    const l = locate({ manufacturer: "Opengear", model: "OM2248", u_height: 1, components: { ports, power: [], outlets: [], bays: [] } } as never);
    expect(l.ports.get("Front Upper USB")?.side).toBe("front");
    expect(l.ports.get("USB A")?.side).toBe("rear");
    expect(l.ports.get("Port 1")!.x).toBeLessThan(l.ports.get("Console")!.x);
  });
});

describe("ports the community library lists in other ways", () => {
  const m = (manufacturer: string, name: string, u: number, ports: PlateModel["components"]["ports"], bays: string[] = [], power: PlateModel["components"]["power"] = []) =>
    ({ manufacturer, model: name, u_height: u, components: { ports, power, outlets: [], bays } });
  it("draws transceiver bays as fibre ports and finds them by name", () => {
    const x = m("Extreme Networks", "FabricEngine-7520-48Y-8C", 1, [{ name: "mgmt-oob", type: "network", media: "1000base-t" }], [...Array.from({ length: 56 }, (_, i) => `1/${i + 1}`), "PS#1", "PS#2", "Fan#1", "Fan#2"]);
    const s = locate(x);
    expect([s.ports.get("1/1")?.kind, s.ports.get("1/48")?.kind, s.ports.get("1/49")?.kind, s.ports.get("1/56")?.kind]).toEqual(["sfp", "sfp", "qsfp", "qsfp"]);
    expect(s.ports.get("1/1")?.side).toBe("front");
    expect(specOf(m("Cisco", "Catalyst 9404R", 6, [], ["Slot 1 Line-card", "Slot 4 Line-card"])).front).not.toMatch(/sfp/);
  });
  it("keeps the front and the rear of a patch panel apart when both use the same name", () => {
    const ports = ["front", "rear"].flatMap((type) => Array.from({ length: 24 }, (_, i) => ({ name: `Port ${i + 1}`, type, media: type === "front" ? "8p8c" : "110-punch" })));
    const s = locate(m("Acme", "Patch Panel 24", 1, ports));
    expect([s.ports.get("Port 7")?.side, s.ports.get("Port 7")?.kind, s.back.get("Port 7")?.side, s.back.get("Port 7")?.kind]).toEqual(["front", "rj", "rear", "idc"]);
    expect([s.ports.size, s.back.size]).toEqual([24, 24]);
  });
  it("draws coax as round holes and small devices with two DC jacks without power modules", () => {
    const coax = locate(m("Acme", "Video Switcher", 1, [{ name: "SDI 1", type: "rear", media: "bnc" }], [], [{ name: "PSU", media: "iec-60320-c14" }]));
    expect(coax.ports.get("SDI 1")?.kind).toBe("bnc");
    const dc = [{ name: "DC1", media: "dc-terminal" }, { name: "DC2", media: "dc-terminal" }], lan = Array.from({ length: 10 }, (_, i) => ({ name: `p${i}`, type: "network", media: "1000base-t" }));
    expect(specOf(m("Fortinet", "FortiGate 99G", 1, lan, [], dc)).rear).toBe("_ | dc dc");
    expect(specOf(m("Juniper", "ACX9999-DC", 1, lan, [], dc)).rear).toContain("psud2");
  });
  it("recognises the slot names routers use, and the last two cages of Extreme 5520 as QSFP", () => {
    expect(["PIM 1", "NIM 2", "SM 1", "WIC0", "SPA0", "RP1", "0/PM0", "0/PT0-PM1", "0/FT0", "NVME 3", "AIOM", "L"].map((b) => bayKind(b)))
      .toEqual(["card", "card", "card", "card", "card", "card", "psu", "psu", "fan", "drive", "pcie", "card"]);
    const s = locate(m("Extreme Networks", "FabricEngine-5520-24T", 1, [], ["1/25", "1/26"]));
    expect(["1/25", "1/26"].map((n) => s.ports.get(n)?.kind)).toEqual(["qsfp", "qsfp"]);
    const f = locate(m("UfiSpace", "S9700-23D", 2, [], Array.from({ length: 10 }, (_, i) => `Fabric Transceiver ${i + 1}`)));
    expect([f.ports.size, f.ports.get("Fabric Transceiver 10")?.kind]).toEqual([10, "qsfp"]);
  });
  it("reads the number of drive bays from ASUS names and puts recorder ports on the rear", () => {
    const lan = [{ name: "LAN1", type: "network", media: "1000base-t" }], power = [{ name: "PSU", media: "iec-60320-c14" }];
    expect(specOf(m("ASUS", "RS300-E11-RS4", 1, lan, [], power)).front).toContain("b4x1");
    expect(specOf(m("ASUS", "RS720-E11-RS24U", 2, lan, [], power)).front).toContain("v24");
    expect(specOf(m("Hikvision", "DS-7999NI-Z9", 1, lan, [], power))).toMatchObject({ front: "name / vent", rear: expect.stringContaining("rj1") });
  });
});

describe("removable power supplies", () => {
  const bays = [{ key: "psu1", name: "PSU-1", kind: "psu" as const }, { key: "psu2", name: "PSU-2", kind: "psu" as const }, { key: "pcie1", name: "PCIe slot 1", kind: "pcie" as const }];
  const r740 = (b: PlateModel["components"]["bays"], power: PlateModel["components"]["power"] = []): PlateModel =>
    ({ manufacturer: "Dell", model: "PowerEdge R740", u_height: 2, components: { ports: [], power, outlets: [], bays: b } });
  it("gives every power supply slot a power port when the specification lists none", () => {
    expect(powerOf(r740(bays).components).map((p) => p.name)).toEqual(["PSU-1", "PSU-2"]);
    expect(powerOf(r740(["PSU-1", "Fan 1"]).components).map((p) => p.name)).toEqual(["PSU-1"]);
    expect(powerOf(r740(bays, [{ name: "Main" }]).components).map((p) => p.name)).toEqual(["Main"]);
    const { power } = locate(r740(bays));
    expect([...power.keys()]).toEqual(["PSU-1", "PSU-2"]);
    expect(power.get("PSU-1")).toMatchObject({ side: "rear" });
    expect(power.get("PSU-1")!.x).not.toBe(power.get("PSU-2")!.x);
  });
  it("draws the same whether a slot is stored as a name or with its details", () => {
    const names = bays.map((b) => b.name);
    expect(specOf(r740(bays))).toEqual(specOf(r740(names)));
    const acme = (b: PlateModel["components"]["bays"]) => specOf({ ...r740(b), manufacturer: "Acme", model: "Server 9" });
    const bare = (x: ReturnType<typeof acme>) => JSON.stringify(x).replace(/:(?:pcie|ocp|boss|uplink)[\w,]*/g, "");       // 有代號的多標出是哪一槽
    expect(bare(acme(bays))).toBe(bare(acme(names)));
  });
});

describe("drive bays", () => {
  const m = (manufacturer: string, name: string, u: number, bays: string[] = []) => ({ manufacturer, model: name, u_height: u, components: { ports: [], power: [], outlets: [], bays } });
  const at = (list: ReturnType<typeof locateDrives>, no: number) => list.find((d) => d.no === no)!;
  it("numbers the bays the way each vendor does", () => {
    const dell = locateDrives(m("Dell", "PowerEdge R540", 2));                    // 0 在左上，1 在它下面
    expect(dell.length).toBe(12);
    expect([at(dell, 1).x, at(dell, 1).y > at(dell, 0).y]).toEqual([at(dell, 0).x, true]);
    const syno = locateDrives(m("Synology", "RS2421+", 2));                        // 1 在左上，2 在它右邊
    expect([at(syno, 2).y, at(syno, 2).x > at(syno, 1).x]).toEqual([at(syno, 1).y, true]);
    const smc = locateDrives(m("Supermicro", "SYS-6028TP-CHASSIS", 2));            // 0 在左下，1 在它上面
    expect(at(smc, 1).y).toBeLessThan(at(smc, 0).y);
    expect(at(smc, 2).x).toBe(at(smc, 0).x);
  });
  it("continues the numbers on the rear and keeps the names of the specification", () => {
    const xd = locateDrives(m("Dell", "PowerEdge R740xd2", 2));
    expect(xd.filter((d) => d.side === "rear").length).toBe(2);
    expect(xd.map((d) => d.no)).toEqual(Array.from({ length: xd.length }, (_, i) => i));
    expect(locateDrives(m("Supermicro", "SuperChassis 847BE1C4-R1K23LPB", 4)).length).toBe(38);          // 正面 24、背面 12 顆加 2 顆系統碟
    const named = locateDrives(m("Acme", "Storage 12", 2, Array.from({ length: 12 }, (_, i) => `Drive Bay ${i + 1}`)));
    expect(named.map((d) => d.name).slice(0, 2)).toEqual(["Drive Bay 1", "Drive Bay 2"]);
    expect(named[0].size).toBe("3.5");
  });
  it("draws and lists external bays that can take a mobile rack", () => {
    const p = drawPlate("4U", "black", "name / vent | od3 / fd1");
    expect(p.bays.map((b) => [b.size, b.external])).toEqual([["5.25", true], ["5.25", true], ["5.25", true], ["3.5", true]]);
    expect(p.bays.every((b) => b.x >= 0 && b.x + b.w <= p.w && b.y >= 0 && b.y + b.h <= p.h)).toBe(true);
  });
  it("keeps sockets in proportion on low cases and beside parts that fill the row", () => {
    // GBIC、X2 的孔本來就寬扁（實機約 31×11 與 36×12 mm），照實機量過位置的放寬
    const flat = (q: { kind: string; w: number; h: number }[], f = 0.7) => q.filter((x) => { const r = ({ rj: 13 / 15.6, sfp: 10 / 15, qsfp: 10 / 18.6 } as Record<string, number>)[x.kind]; return r && x.h / x.w < r * f; });
    expect(flat(drawPlate("110x22", "netblack", "_ rj5 _").sockets)).toEqual([]);
    expect(flat(drawPlate("1U", "netblack", "name perf3 / sfp6x2 glowv2 qsfp4x2").sockets)).toEqual([]);
    const bad: string[] = [];
    for (const m of LIB) for (const f of ["front", "rear"] as const) if (flat(plateOf(m, f, "line").sockets, /^\s*at\s/.test(specOf(m)[f]) ? 0.4 : 0.7).length) bad.push(`${m.manufacturer} ${m.model} ${f}`);
    expect(bad).toEqual([]);
  }, 600_000);
  it("draws ports and outlets on the side their name states", () => {
    const wrong: string[] = [];
    for (const m of LIB) {
      const c = m.components, named = [["ports", c.ports.filter((p) => p.type !== "rear" && p.type !== "front")], ["power", c.power], ["outlets", c.outlets]] as const;
      if (!m.u_height || !named.some(([, l]) => l.some((p) => sideOf(p.name)))) continue;
      const s = locate(m);
      for (const [g, l] of named) for (const p of l) { const at = s[g].get(p.name), side = sideOf(p.name); if (at && side && at.side !== side) wrong.push(`${m.model} ${p.name}`); }
    }
    expect(wrong).toEqual([]);
  }, 600_000);
});
