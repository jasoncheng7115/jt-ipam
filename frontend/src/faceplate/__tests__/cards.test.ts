/** 插槽裡的擴充卡：孔都在插槽裡、不重疊、照第幾孔排；沒有裝卡時型號自己的插孔不受影響。 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { gunzipSync } from "node:zlib";
import { describe, expect, it } from "vitest";
import { plateOf, type PlateModel } from "../index";
import { cardConnector, crowded, type SlotCard } from "../draw";
import { locate, locateCards, locateSlots } from "../locate";

interface Entry { manufacturer: string; model: string; u_height: number; is_full_depth: boolean; data: Record<string, unknown> }
const RAW = (JSON.parse(gunzipSync(readFileSync(resolve(__dirname, "../../../../backend/app/resources/device_library.json.gz"))).toString()) as { entries: Entry[] }).entries;
const lib = (name: string): PlateModel => {
  const e = RAW.find((m) => `${m.manufacturer} ${m.model}` === name)!;
  const d = e.data as Record<string, never>;
  return { ...e, category: null, components: { ports: d.ports ?? [], power: d.power ?? [], outlets: d.outlets ?? [], bays: d.bays ?? [] } } as unknown as PlateModel;
};
const SLOTS: Record<string, [string, string[]]> = {
  "Dell PowerEdge R640": ["rear", ["pcie1", "pcie2", "pcie3", "ocp1"]],
  "Dell PowerEdge R740": ["rear", ["pcie1", "pcie2", "pcie3", "pcie4", "pcie5", "pcie6", "ocp1", "pcie7", "pcie8"]],
  "Dell PowerEdge R750": ["rear", ["pcie1", "pcie2", "boss1", "pcie4", "pcie5", "pcie3", "pcie6", "ocp1", "pcie7", "pcie8"]],
  "HPE ProLiant DL380 Gen10": ["rear", ["pcie1", "pcie2", "pcie3", "ocp", "pcie4", "pcie5", "pcie6", "pcie7", "pcie8"]],
  "Cisco Catalyst 9300-48P": ["front", ["uplink1"]],
  "Cisco Catalyst 9200-24P": ["front", ["uplink1"]],
};
const card = (bay_key: string, n: number, media: string, type = "network"): SlotCard & { id: string } =>
  ({ id: `c-${bay_key}`, bay_key, ports: Array.from({ length: n }, () => ({ type, media })) });
type Box = { x: number; y: number; w: number; h: number };
const inside = (a: Box, b: Box) => a.x >= b.x - 0.2 && a.y >= b.y - 0.2 && a.x + a.w <= b.x + b.w + 0.2 && a.y + a.h <= b.y + b.h + 0.2;
const apart = (a: Box, b: Box) => a.x + a.w <= b.x + 0.15 || b.x + b.w <= a.x + 0.15 || a.y + a.h <= b.y + 0.15 || b.y + b.h <= a.y + 0.15;

describe("expansion cards in the slots", () => {
  it("draws every named slot once, on the documented side, without overlap", () => {
    for (const [name, [side, keys]] of Object.entries(SLOTS)) {
      const m = lib(name), slots = locateSlots(m), p = plateOf(m, side as "front", "real");
      expect(slots.map((s) => s.key).sort(), name).toEqual([...keys].sort());
      for (const [i, s] of slots.entries()) {
        expect(s.side, name).toBe(side);
        expect(inside(s, { x: 0, y: 0, w: p.w, h: p.h }), `${name} ${s.key}`).toBe(true);
        for (const o of slots.slice(i + 1)) expect(apart(s, o), `${name} ${s.key} ${o.key}`).toBe(true);
      }
    }
  });
  it("keeps every socket of a card inside its slot, in order, for every connector and count", () => {
    const bad: string[] = [];
    for (const [name, [side]] of Object.entries(SLOTS)) {
      const m = lib(name);
      for (const s of locateSlots(m)) for (const media of ["1000base-t", "10gbase-x-sfpp", "100gbase-x-qsfp28", "sff-8644"]) for (const n of [1, 2, 4, 8, 16]) {
        const c = card(s.key, n, media), spots = Object.values(locateCards(m, [c])[c.id]);
        if (spots.length !== n) bad.push(`${name} ${s.key} ${media} ${n}: ${spots.length} sockets`);
        spots.forEach((a, i) => {
          if (a.side !== side || !inside(a, s)) bad.push(`${name} ${s.key} ${media} ${i + 1}/${n} outside`);
          if (spots.slice(i + 1).some((b) => !apart(a, b))) bad.push(`${name} ${s.key} ${media} ${i + 1}/${n} overlaps`);
        });
      }
    }
    expect(bad.slice(0, 20)).toEqual([]);
  }, 30_000);
  it("numbers the sockets of a card from left to right, and of an uplink module top then bottom", () => {
    const a = locateCards(lib("Dell PowerEdge R740"), [card("pcie2", 4, "1000base-t")])["c-pcie2"];
    expect(a[1].x).toBeLessThan(a[2].x); expect(a[2].x).toBeLessThan(a[4].x); expect(a[1].y).toBe(a[4].y);
    const u = locateCards(lib("Cisco Catalyst 9300-48P"), [card("uplink1", 8, "10gbase-x-sfpp")])["c-uplink1"];
    expect(u[2].x).toBe(u[1].x); expect(u[2].y).toBeGreaterThan(u[1].y); expect(u[3].x).toBeGreaterThan(u[1].x); expect(u[3].y).toBe(u[1].y);
    const row = locateCards(lib("Cisco Catalyst 9300-48P"), [card("uplink1", 4, "10gbase-x-sfpp")])["c-uplink1"];
    expect(row[4].y).toBe(row[1].y);
  });
  it("turns the sockets of a card that stands in an upright slot, latch towards the board, near the motherboard end", () => {
    const m = { manufacturer: "GeneSys", model: "MINI-203B", u_height: 0, is_full_depth: true, category: null, components: { ports: [], power: [], outlets: [], bays: [] } } as unknown as PlateModel, slots = locateSlots(m), all = [card("pcie1", 2, "10gbase-x-sfpp"), card("pcie2", 4, "1000base-t")];
    expect(slots.filter((s) => s.key.startsWith("pcie")).every((s) => s.upright)).toBe(true);
    const at = locateCards(m, all);
    for (const [id, n] of [["c-pcie1", 2], ["c-pcie2", 4]] as const) {
      const slot = slots.find((s) => `c-${s.key}` === id)!, spots = Object.values(at[id]);
      expect(spots).toHaveLength(n);
      for (const [i, s] of spots.entries()) { expect(s.h, id).toBeGreaterThan(s.w); expect(inside(s, slot), id).toBe(true); if (i) expect(s.y).toBeGreaterThan(spots[i - 1].y); }
      expect(spots[n - 1].y + spots[n - 1].h).toBeGreaterThan(slot.y + slot.h * 0.7); expect(spots[0].y).toBeGreaterThan(slot.y + slot.h * 0.2);
    }
    // 燈號與卡榫在左（電路板那一側）、接點在右
    const p = plateOf(m, "rear", "real", true, false, [card("pcie2", 1, "1000base-t")]), s = p.cardSockets[0], x = (d: string) => Number(/^M(-?[\d.]+)/.exec(d)![1]);
    const pins = p.shapes.find((q) => q.stroke === "#c79a3a")!, lamp = p.shapes.find((q) => q.fill === "#e6a21c" && q.d.includes("z"))!;
    expect(x(pins.d)).toBeGreaterThan(s.x + s.w / 2); expect(x(lamp.d)).toBeLessThan(s.x + s.w / 2);
  });
  it("leaves the sockets of the model alone, and never mixes card sockets into them", () => {
    const m = lib("Dell PowerEdge R640"), before = [...locate(m).ports];
    expect(before.map(([n]) => n)).toEqual(expect.arrayContaining(["Gig-E 1", "Gig-E 4", "iDRAC9"]));
    locateCards(m, [card("pcie1", 4, "1000base-t")]);
    expect([...locate(m).ports]).toEqual(before);
    const empty = plateOf(m, "rear", "real"), full = plateOf(m, "rear", "real", true, false, [card("pcie1", 4, "1000base-t")]);
    expect(full.sockets).toEqual(empty.sockets); expect(full.cardSockets).toHaveLength(4); expect(empty.cardSockets).toHaveLength(0);
  });
  it("shows a recorded card instead of the usual daughter card", () => {
    const m = lib("Dell PowerEdge R640");
    expect(plateOf(m, "rear", "real").sockets.filter((s) => s.kind === "rj")).toHaveLength(5);
    const p = plateOf(m, "rear", "real", true, false, [card("ocp1", 2, "25gbase-x-sfp28")]);
    expect(p.sockets.filter((s) => s.kind === "rj")).toHaveLength(1); expect(p.cardSockets.map((s) => s.kind)).toEqual(["sfp", "sfp"]);
  });
  it("draws cards without network ports, and ignores cards in slots that are not drawn", () => {
    const m = lib("Dell PowerEdge R750"), p = plateOf(m, "rear", "real", true, false, [card("boss1", 0, ""), card("pcie4", 0, ""), card("pcie99", 4, "1000base-t")]);
    expect(p.cardSockets).toHaveLength(0); expect(p.shapes).not.toEqual(plateOf(m, "rear", "real").shapes);
    const front = plateOf(m, "front", "real");
    expect(plateOf(m, "front", "real", true, false, [card("pcie1", 2, "10gbase-t")])).toEqual(front);
  });
  it("draws the outputs of a graphics card and one bracket over the slots it takes", () => {
    const m = { manufacturer: "GeneSys", model: "MINI-203B", u_height: 0, is_full_depth: true, category: null, components: { ports: [], power: [], outlets: [], bays: [] } } as unknown as PlateModel;
    const gpu = (span: number, panel: SlotCard["panel"]): SlotCard[] => [{ bay_key: "pcie1", ports: [], span, panel }], draw = (c: SlotCard[]) => plateOf(m, "rear", "real", true, false, c);
    const four = draw(gpu(1, ["dp", "dp", "dp", "hdmi"].map((k, x) => ({ k: k as "dp", x, y: 0 })))), none = draw(gpu(1, [])), two = draw(gpu(2, []));
    expect(four.shapes).not.toEqual(none.shapes); expect(two.shapes).not.toEqual(none.shapes);
    for (const p of [four, two]) { expect(p.cardSockets).toHaveLength(0); expect(p.sockets).toEqual(none.sockets); expect(p.slots.map((s) => s.key).sort()).toEqual(none.slots.map((s) => s.key).sort()); }
    // 網路卡改占兩槽：孔只畫一次
    expect(draw([{ ...card("pcie1", 2, "10gbase-t"), span: 2 }]).cardSockets).toHaveLength(2);
    // 伺服器的槽：下一槽不相鄰也畫得出來
    for (const name of ["Dell PowerEdge R740", "HPE ProLiant DL380 Gen10"]) for (const k of ["pcie1", "pcie3", "pcie8"]) expect(() => plateOf(lib(name), "rear", "real", true, false, [{ bay_key: k, ports: [], span: 3, panel: [{ k: "dvi", x: 0, y: 1 }] }])).not.toThrow();
  });
  it("knows the connector of a port, and says when a bracket is too small", () => {
    expect(["1000base-t", "10gbase-x-sfpp", "32gfc-sfp28", "40gbase-x-qsfpp", "sff-8644"].map((media) => cardConnector({ type: "network", media }))).toEqual(["rj", "sfp", "sfp", "qsfp", "sas"]);
    expect(crowded(card("pcie1", 4, "1000base-t"), "lp")).toBe(false); expect(crowded(card("pcie1", 6, "1000base-t"), "lp")).toBe(true); expect(crowded(card("pcie1", 6, "1000base-t"), "fh")).toBe(false);
  });
});
