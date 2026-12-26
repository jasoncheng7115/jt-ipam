/** 插孔位置：型號庫裡畫過的型號，每個實體埠、電源、插座都要對得到孔，而且不重疊。資料是倉庫內附的型號庫快照。 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { gunzipSync } from "node:zlib";
import { describe, expect, it } from "vitest";
import { ENTRIES, plateOf, portKind, type PlateModel } from "../index";
import { finder } from "../catalog";
import { locate } from "../locate";

const LIB = loadLibrary();
const lib = (name: string) => LIB.find((m) => `${m.manufacturer} ${m.model}` === name)!;
const find = finder(ENTRIES);

/** 型號庫寫錯，或實機沒有這個孔 */
const KNOWN = ["→ FortiGate 201F", "→ Aruba 2930F-", "→ RS822+"];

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
});

function loadLibrary(): PlateModel[] {
  const raw = JSON.parse(gunzipSync(readFileSync(resolve(process.cwd(), "../backend/app/resources/device_library.json.gz"))).toString());
  return raw.entries.map((e: { manufacturer: string; model: string; u_height: number; data: PlateModel["components"] }) => ({ manufacturer: e.manufacturer, model: e.model, u_height: e.u_height, components: { ports: e.data.ports ?? [], power: e.data.power ?? [], outlets: e.data.outlets ?? [], shape: e.data.shape, bays: e.data.bays, blades: e.data.blades } }));
}
