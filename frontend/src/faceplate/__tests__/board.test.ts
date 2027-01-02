import { describe, expect, it } from "vitest";
import { BOARD_H, BOARD_SIZE, BOARD_W, freeSpot, keepIn, nextPortName, overlapping, snapPart, type BoardKind, type BoardPart } from "../board";
import { drawBoard, drawPlate } from "../draw";
import { ENTRIES, plateOf, type PlateModel } from "../index";

const kinds = Object.keys(BOARD_SIZE) as BoardKind[];
const panel: BoardPart[] = [{ k: "com", x: 4, y: 30, n: "COM 1", m: "de-9" }, { k: "rj", x: 40, y: 28, n: "LAN 1", m: "1000base-t" }, { k: "rj", x: 60, y: 28, n: "LAN 2", m: "1000base-t" }, { k: "sfp", x: 80, y: 30, n: "SFP 1", m: "10gbase-x-sfpp" }];
const chassis = (bays: string[], u = 4, manufacturer = "Acme", model = "Box"): PlateModel => ({ manufacturer, model, u_height: u, components: { ports: [], power: [{ name: "PSU 1", media: "iec-60320-c14" }], outlets: [], bays } } as never);
const card = { bay_key: "mb1", ports: [], panel };

describe("motherboard back panels", () => {
  it("draws every kind of part and gives each socket a number", () => {
    for (const k of kinds) expect(drawBoard([{ k, x: 5, y: 5 }]).shapes.length, k).toBeGreaterThan(drawBoard([]).shapes.length);
    const p = drawBoard(panel);
    expect(p.cardSockets.map((s) => [s.no, s.kind])).toEqual([[1, "com"], [2, "rj"], [3, "rj"], [4, "sfp"]]);
    const lan = p.cardSockets[1];
    expect(lan.x).toBeGreaterThan(38); expect(lan.x).toBeLessThan(46);
    expect(p.sockets).toHaveLength(0);
  });
  it("draws a serial console on an RJ45 socket in its own colour, and it takes a cable", () => {
    const d = (k: "rj" | "rjc") => drawBoard([{ k, x: 5, y: 5, n: "COM 1" }]), con = d("rjc"), lan = d("rj");
    expect(con.cardSockets).toEqual(lan.cardSockets); expect(con.cardSockets[0].kind).toBe("rj");
    expect(con.shapes.map((s) => s.fill)).not.toEqual(lan.shapes.map((s) => s.fill));
    expect(nextPortName("rjc", [{ k: "com", x: 1, y: 1, n: "COM 1" }])).toBe("COM 2");
  });
  it("sits inside the opening of a chassis, also when the chassis arranges itself", () => {
    const p = plateOf(chassis(["5.25\" Bay 1", "PCIe Slot 1", "PCIe Slot 2", "PCIe Slot 3", "PCIe Slot 4", "PCIe Slot 5", "PCIe Slot 6", "PCIe Slot 7", "PSU 1", "Motherboard 1"]), "rear", "real", true, false, [card]);
    const s = p.slots.find((x) => x.key === "mb1")!;
    expect(s).toBeTruthy();
    expect(p.cardSockets).toHaveLength(4);
    for (const c of p.cardSockets) { expect(c.x).toBeGreaterThanOrEqual(s.x); expect(c.x + c.w).toBeLessThanOrEqual(s.x + s.w + 0.2); expect(c.y).toBeGreaterThanOrEqual(s.y); expect(c.y + c.h).toBeLessThanOrEqual(s.y + s.h + 0.2); }
  });
  it("turns the board with a chassis that stands up", () => {
    const p = drawPlate("100x300", "black", "at mb@10,5,60,60:mb1", "rear", "real", true, [card]), [com, a, b] = p.cardSockets, s = p.slots[0];
    expect(s.upright).toBe(true);
    expect(com.y).toBeLessThan(a.y); expect(a.y).toBeLessThan(b.y);                  // PS/2 end on top
    expect(com.h).toBeGreaterThan(com.w);
    for (const c of p.cardSockets) { expect(c.x).toBeGreaterThanOrEqual(s.x); expect(c.x + c.w).toBeLessThanOrEqual(s.x + s.w); }
    expect(a.x).toBeLessThan(s.x + s.w / 2);                                          // the motherboard side is on the left
  });
  it("has an opening on the bare chassis we drew", () => {
    expect(ENTRIES.filter((x) => /\bmb@[^ ]+:mb1/.test(x.rear ?? "")).length).toBeGreaterThan(0);
  });
  it("marks the expansion slots that are already drawn, and paints nothing until a card is fitted", () => {
    const draw = (rear: string, cards: { bay_key: string; ports: { name: string; media: string }[] }[] = []) => drawPlate("4U", "black", rear, "rear", "real", true, cards), empty = draw("at box@60,30,30,56"), marked = draw("at box@60,30,30,56 pciv7@60,30,30,56:pcie1,pcie2,pcie3,pcie4,pcie5,pcie6,pcie7 pci1@10,30,20,10:pcie8");
    expect(marked.shapes).toEqual(empty.shapes); expect(marked.slots.map((s) => [s.key, s.upright])).toEqual([...Array.from({ length: 7 }, (_, i) => [`pcie${i + 1}`, true]), ["pcie8", false]]);
    const fitted = draw("at pciv2@60,30,8,56:pcie1,pcie2", [{ bay_key: "pcie2", ports: [{ name: "1", media: "1000base-t" }, { name: "2", media: "1000base-t" }] }]);
    expect(fitted.cardSockets.map((s) => s.bay)).toEqual(["pcie2", "pcie2"]); expect(fitted.shapes.length).toBeGreaterThan(draw("at pciv2@60,30,8,56:pcie1,pcie2").shapes.length);
  });
  it("keeps parts on the panel and finds room for new ones", () => {
    for (const k of kinds) { const p = keepIn(k, 999, -9); expect(p.x + BOARD_SIZE[k][0]).toBeLessThanOrEqual(BOARD_W + 0.1); expect(p.y).toBe(0); expect(p.y + BOARD_SIZE[k][1]).toBeLessThanOrEqual(BOARD_H + 0.1); }
    let parts: BoardPart[] = [];
    for (let i = 0; i < 6; i++) parts = [...parts, { k: "rj", ...freeSpot("rj", parts), n: nextPortName("rj", parts) }];
    expect(overlapping(parts).size).toBe(0);
    expect(parts.map((p) => p.n)).toEqual(["LAN 1", "LAN 2", "LAN 3", "LAN 4", "LAN 5", "LAN 6"]);
    expect([...overlapping([{ k: "rj", x: 1, y: 1 }, { k: "rj", x: 5, y: 5 }, { k: "usb", x: 90, y: 1 }])]).toEqual([0, 1]);
  });
  it("lines a dragged part up with the others, and says with what", () => {
    const usb: BoardPart = { k: "usb2", x: 50, y: 28 }, lan: BoardPart = { k: "rj", x: 90, y: 12, n: "LAN 1" }, far: BoardPart = { k: "audio3", x: 120, y: 10 };
    const at = snapPart("rj", 49.9, 13.1, [usb, lan, far]);                             // above the USB pair, beside LAN 1
    expect([at.x, at.y]).toEqual([49.2, 12]);                                          // same middle as the USB pair, same row as LAN 1
    expect(at.guides).toHaveLength(2); expect(at.guides.find((g) => g.x1 === g.x2)!.x1).toBeCloseTo(57, 5);
    const g = at.guides.find((q) => q.y1 === q.y2)!; expect([g.x1, g.x2]).toEqual([49.2, 105.6]);
    expect(snapPart("rj", 70, 20.2, [usb])).toEqual({ x: 70, y: 20, guides: [] });      // nothing near: the 0.5 mm grid
    expect(snapPart("sfp", 105, 11.6, [far, lan], 3).y).toBe(13.5);                       // a row of sockets comes before the top of the audio jacks
    expect(snapPart("rj", 100, 10.8, [far]).y).toBe(10);                                // a much taller part: its top, too
    for (const k of kinds) { const p = snapPart(k, 999, 999, [{ k: "wifi", x: 149.7, y: 20.4 }]); expect(p.x + BOARD_SIZE[k][0]).toBeLessThanOrEqual(BOARD_W + 0.1); expect(p.y + BOARD_SIZE[k][1]).toBeLessThanOrEqual(BOARD_H + 0.1); }
  });
});
