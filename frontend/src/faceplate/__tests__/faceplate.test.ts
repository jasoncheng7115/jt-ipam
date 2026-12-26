/** 設備圖：每一行描述都畫得出來、沒有描述的型號依規格畫、線稿不帶顏色。 */
import { describe, expect, it } from "vitest";
import { shapeNames } from "../shapes";
import { autoSpec, portKind, ENTRIES, FACES, specOf, isDrawn, plateOf, type PlateModel } from "../index";
import { drawPlate } from "../draw";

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
      const p = drawPlate(s.size, s.look, s[side], side, style);
      expect(p.shapes.length).toBeGreaterThan(0);
      inside(p);
    }
  });
  it("matches the model regardless of case", () => {
    expect(isDrawn({ manufacturer: "DELL", model: "poweredge r740" })).toBe(true);
    expect(isDrawn({ manufacturer: "Acme", model: "R740" })).toBe(false);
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
    expect(s.front).toContain("psu3");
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
    expect([big.size, big.front.includes("vent")]).toEqual(["4U", true]);
  });
  it("draws one power supply when the specification has only one", () => {
    const nas = (name: string, n: number) => (specOf(model({ manufacturer: "Synology", model: name, u_height: 2, components: { ports: [], outlets: [], power: Array.from({ length: n }, (_, i) => ({ name: `P${i}` })) } })).rear.match(/psu/g) ?? []).length;
    expect([nas("RS2418+", 1), nas("RS2418RP+", 2)]).toEqual([1, 2]);
  });
  it("does not draw a storage array without details as a blank panel", () => {
    expect(specOf(model({ manufacturer: "Everpure", model: "FlashArray//X50 R5", u_height: 3 })).front).toContain("vent");
    expect(specOf(model({ manufacturer: "Acme", model: "Blank 3U", u_height: 3 })).front).not.toContain("vent");
  });
  it("uses one colour in the line style", () => {
    for (const s of plateOf(model({}), "front", "line").shapes) expect([s.fill, s.stroke]).toEqual(["none", "currentColor"]);
  });
});
