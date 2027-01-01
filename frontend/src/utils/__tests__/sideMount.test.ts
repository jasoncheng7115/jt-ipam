import { describe, expect, it } from "vitest";
import { hasSideChannel, sideBoxes, type SideMount } from "../sideMount";
import { buildRacksDrawio, buildRacksSvg } from "../rackGraphicsExport";
import { isTall, isUpright, plateOf, uprightUnits } from "@/faceplate";

const pdu = (x: Partial<SideMount> = {}): SideMount => ({ side_mount: "left", side_col: 0, side_u: 1, side_len: 2, side_flip: false, rack_face: "rear", ...x });
const rows = [{ u: 3, y: 0, h: 28, board: 0 }, { u: 2, y: 28, h: 28, board: 0 }, { u: 1, y: 56, h: 68, board: 40 }];
const model = (name: string, u = 0) => ({ manufacturer: "APC", model: name, u_height: u, components: { ports: [], power: [], outlets: [], bays: [] } }) as any;

describe("side mount", () => {
  it("sits next to the post, a second one goes outside it", () => {
    const [a, b] = sideBoxes([pdu(), pdu({ side_col: 1 })], rows, 86, 250, "rear");
    expect(a.x + a.w).toBeCloseTo(86);
    expect(b.x + b.w).toBeCloseTo(a.x);
    expect([a.y, a.h]).toEqual([28, 56]);                     // U1–U2，不蓋到底座
  });
  it("seen from the other face it is on the other side", () => {
    const [a] = sideBoxes([pdu()], rows, 86, 250, "front");
    expect(a.ghost).toBe(true);
    expect(a.x).toBeCloseTo(336);
  });
  it("two in a narrow rack share the width, and a long one stops at the top", () => {
    const [a] = sideBoxes([pdu({ side_len: 41 }), pdu({ side_col: 1 })], rows, 34, 250, "rear");
    expect(a.w).toBeCloseTo(17);
    expect(a.y).toBe(0);
  });
  it("only cabinets have a side channel", () => {
    expect(["rack", "industrial", null].map(hasSideChannel)).toEqual([true, true, true]);
    expect(["shelf", "kallax", "lackrack", "wood_shelf", "desk"].some(hasSideChannel)).toBe(false);
  });
  it("is in the exported pictures", () => {
    const d = { name: "R1", u_height: 3, devices: [], render_side_px: 86, render_width_px: 250, side_devices: [{ ...pdu(), name: "p<1>", type: "pdu", device_id: "x" }] };
    const svg = buildRacksSvg([d], 0, "left")!.svg;
    expect(svg.match(/rack-side-device/g)).toHaveLength(1);
    expect(svg).toContain("p&lt;1&gt;");
    expect(buildRacksDrawio([d], 0, "left", "x")).toContain("p&amp;lt;1&amp;gt;");
    expect(buildRacksSvg([{ ...d, side_devices: [] }], 0, "left")!.svg).toBe(buildRacksSvg([{ ...d, side_devices: undefined }], 0, "left")!.svg);
  });
});

describe("upright models", () => {
  it("long 0U strips stand upright, rack units and small boxes do not", () => {
    expect(isUpright(model("AP8853"))).toBe(true);
    expect(isTall(model("AP8853"))).toBe(true);
    expect(uprightUnits(model("AP8853"))).toBe(41);           // 1791 mm
    expect(isUpright(model("AP7920B", 1))).toBe(false);
    expect(isUpright({ ...model("Raspberry Pi 4 Model B"), manufacturer: "Raspberry Pi" })).toBe(false);
    expect(plateOf(model("AP8853"), "front", "real").w).toBeGreaterThan(1700);
  });
});
