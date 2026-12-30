import { describe, expect, it } from "vitest";
import { buildRacksDrawio, buildRacksSvg, type ExportDiagram } from "../rackGraphicsExport";
import { topBoxes } from "../sideMount";
import { dueInfo, EXPIRY_SOON_DAYS, nextExpiry } from "../deviceLifecycle";

const bag = { device_id: "b", name: "bag", type: "other", rack_face: "front", rack_slot: 0, rack_slot_span: 20, u_size: 1 };
const rack = (x: Partial<ExportDiagram> = {}): ExportDiagram => ({ name: "R", u_height: 10, devices: [], kind: "rack", render_row_px: 28, render_width_px: 250, render_side_px: 35, render_top_px: 31, render_board_px_list: [...Array(9).fill(0), 47], ...x });

describe("放在機櫃頂端", () => {
  it("知道尺寸就照實際大小、置中在自己的格位", () => {
    const [b] = topBoxes([bag], 240, "front", () => ({ w: 150, h: 205 }));
    expect(b.w).toBeCloseTo(77.7, 0); expect(b.h).toBeCloseTo(129.1, 0);
    expect(b.x + b.w / 2).toBeCloseTo(40);
  });
  it("從另一面看左右對調，看到的是背面", () => {
    const [b] = topBoxes([bag], 240, "rear", () => null);
    expect(b.back).toBe(true); expect(b.x).toBeCloseTo(161);
  });
  it("比格位寬的等比縮小", () => {
    const [b] = topBoxes([{ ...bag, rack_slot_span: 10 }], 240, "front", () => ({ w: 150, h: 205 }));
    expect(b.w).toBeCloseTo(40); expect(b.h).toBeCloseTo(66.5, 0);
  });
  it("匯出的 SVG 在頂板上面留出高度，機櫃本身不變", () => {
    const plain = buildRacksSvg([rack()], 0, "center")!, got = buildRacksSvg([rack({ top_devices: [{ ...bag, u_size: 3 }] })], 0, "center")!;
    expect(got.H).toBe(plain.H + 84);
    const box = got.svg.match(/rack-top-device" x="[\d.]+" y="([\d.]+)" width="[\d.]+" height="([\d.]+)"/)!, roof = got.svg.match(/rack-roof" x="[\d.]+" y="([\d.]+)"/)!;
    expect(Number(box[1]) + Number(box[2])).toBeCloseTo(Number(roof[1]));
    expect(buildRacksDrawio([rack({ top_devices: [bag] })], 0, "center", "x")).toContain('value="bag"');
  });
  it("並排時機櫃的底部還是對齊", () => {
    const { svg } = buildRacksSvg([rack(), rack({ top_devices: [bag] })], 0, "center")!, base = [...svg.matchAll(/rack-base" x="[\d.]+" y="([\d.]+)"/g)].map((m) => Number(m[1]));
    expect(base[0]).toBeCloseTo(base[1]);
  });
});

describe("到期日與更換週期", () => {
  it.each([["2026-12-30", 6, "2027-06-30"], ["2026-08-31", 6, "2027-02-28"], ["2027-01-31", 1, "2027-02-28"], ["2027-03-15", 12, "2028-03-15"]])("%s 加 %i 個月", (from, n, want) => { expect(nextExpiry(n, from)).toBe(want); });
  it("沒給起算日就從今天算", () => { expect(nextExpiry(3, null, new Date(2027, 0, 10))).toBe("2027-04-10"); });
  it("到期日 30 天內才算快到期，保固是 90 天", () => {
    const now = new Date(2027, 0, 1);
    expect(dueInfo("2027-03-01", "active", now, EXPIRY_SOON_DAYS)?.level).toBe("ok");
    expect(dueInfo("2027-03-01", "active", now)?.level).toBe("soon");
    expect(dueInfo("2027-01-31", "active", now, EXPIRY_SOON_DAYS)?.level).toBe("soon");
  });
});
