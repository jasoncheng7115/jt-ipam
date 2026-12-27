/** 插孔位置：型號庫裡畫過的型號，每個實體埠、電源、插座都要對得到孔，而且不重疊。資料是倉庫內附的型號庫快照。 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { gunzipSync } from "node:zlib";
import { describe, expect, it } from "vitest";
import { bayKind, ENTRIES, plateOf, portKind, specOf, type PlateModel } from "../index";
import { finder } from "../catalog";
import { drawPlate } from "../draw";
import { sideOf } from "../auto";
import { locate, locateDrives } from "../locate";

const LIB = loadLibrary();
const lib = (name: string) => LIB.find((m) => `${m.manufacturer} ${m.model}` === name)!;
const find = finder(ENTRIES);

/** 型號庫寫錯，或實機沒有這個孔 */
const KNOWN = ["→ FortiGate 201F", "→ Aruba 2930F-", "→ RS822+", "→ ICX 6650-64", "→ QM9700", "→ SG3600", "→ DXS-3400-24TC", "→ PA-54"];   // ICX 6650：其中 8 個 SFP+ 是背面兩個 QSFP 拆出來的，沒有自己的孔；QM9700 一個 OSFP 是兩個埠；SG3600 的 lom 原廠照片上沒有；DXS-3400 的光電共用埠在規格裡重複列出；PA-5400 的管理埠規格寫成 SFP+，圖上是 RJ-45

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
    expect(models).toBeGreaterThan(500);
    expect(Object.keys(missing).filter((k) => !KNOWN.some((x) => k.includes(x)))).toEqual([]);
  }, 60_000);
  it("places every physical port of models drawn from their specifications", () => {
    let ports = 0;
    const lost: string[] = [];
    for (const m of LIB.filter((x, i) => i % 5 === 0 && !find(`${x.manufacturer} ${x.model}`))) {
      const s = locate(m);
      for (const p of m.components.ports) if (portKind(p.type, (p.media ?? "").toLowerCase())) { ports++; if (!s.ports.has(p.name)) lost.push(`${m.manufacturer} ${m.model} ${p.name}`); }
      for (const p of m.components.power) if (!s.power.has(p.name)) lost.push(`${m.manufacturer} ${m.model} 電源 ${p.name}`);
    }
    expect(ports).toBeGreaterThan(10000);
    expect(lost.length, lost.slice(0, 20).join("\n")).toBeLessThan(8);                       // 少數型號的規格本來就寫不完整
  }, 60_000);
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
    expect(specOf(m("Fortinet", "FortiGate 90G", 1, lan, [], dc)).rear).toBe("_ | dc dc");
    expect(specOf(m("Juniper", "ACX2100-DC", 1, lan, [], dc)).rear).toContain("psud2");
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
    expect(specOf(m("Hikvision", "DS-7732NI-I4(B)", 1, lan, [], power))).toMatchObject({ front: "name / vent", rear: expect.stringContaining("rj1") });
  });
});

function loadLibrary(): PlateModel[] {
  const raw = JSON.parse(gunzipSync(readFileSync(resolve(process.cwd(), "../backend/app/resources/device_library.json.gz"))).toString());
  return raw.entries.map((e: { manufacturer: string; model: string; u_height: number; data: PlateModel["components"] }) => ({ manufacturer: e.manufacturer, model: e.model, u_height: e.u_height, components: { ports: e.data.ports ?? [], power: e.data.power ?? [], outlets: e.data.outlets ?? [], shape: e.data.shape, bays: e.data.bays, blades: e.data.blades } }));
}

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
    const xd = locateDrives(m("Dell", "PowerEdge R740xd", 2));
    expect(xd.map((d) => d.no)).toEqual(Array.from({ length: 28 }, (_, i) => i));
    expect(xd.filter((d) => d.side === "rear").length).toBe(4);
    expect(xd[0].size).toBe("2.5");
    expect(locateDrives(m("Supermicro", "SuperChassis 847BE1C4-R1K23LPB", 4)).length).toBe(36);          // 正面 24、背面 12
    const named = locateDrives(m("Acme", "Storage 12", 2, Array.from({ length: 12 }, (_, i) => `Drive Bay ${i + 1}`)));
    expect(named.map((d) => d.name).slice(0, 2)).toEqual(["Drive Bay 1", "Drive Bay 2"]);
    expect(named[0].size).toBe("3.5");
  });
  it("draws and lists external bays that can take a mobile rack", () => {
    const p = drawPlate("4U", "black", "name / vent | od3 / fd1");
    expect(p.bays.map((b) => [b.size, b.external])).toEqual([["5.25", true], ["5.25", true], ["5.25", true], ["3.5", true]]);
    expect(p.bays.every((b) => b.x >= 0 && b.x + b.w <= p.w && b.y >= 0 && b.y + b.h <= p.h)).toBe(true);
  });
  it("draws ports and outlets on the side their name states", () => {
    const wrong: string[] = [];
    for (const m of LIB) {
      const c = m.components, named = [["ports", c.ports.filter((p) => p.type !== "rear" && p.type !== "front")], ["power", c.power], ["outlets", c.outlets]] as const;
      if (!m.u_height || !named.some(([, l]) => l.some((p) => sideOf(p.name)))) continue;
      const s = locate(m);
      for (const [g, l] of named) for (const p of l) { const at = s[g].get(p.name), side = sideOf(p.name); if (at && side && at.side !== side) wrong.push(`${m.model} ${p.name}`); }
    }
    expect(wrong).toEqual([]);
  }, 60_000);
});
