/** 平面圖寫的機櫃高度。 */
import { describe, expect, it } from "vitest";
import { rackTallMm } from "../rackSlots";

describe("rack height in millimetres", () => {
  it("adds up rack units, shelf levels with their boards, and the height of a desk", () => {
    expect(rackTallMm({ kind: "rack", u_height: 42 })).toBe(1867);
    expect(rackTallMm({ kind: "wood_shelf", u_height: 4, level_heights: [200, 200, 200, 100], board_mm: 18, floor_mm: 10 })).toBe(800);
    expect(rackTallMm({ kind: "kallax", u_height: 4 })).toBe(1465);                     // IKEA 標示 147 公分
    expect(rackTallMm({ kind: "desk", u_height: 2, row_height_mm: 720 })).toBe(720);
  });
});
