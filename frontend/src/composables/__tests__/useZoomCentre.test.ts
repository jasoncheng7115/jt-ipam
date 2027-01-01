import { describe, expect, it } from "vitest";
import { anchorAt } from "@/composables/useZoomCentre";

const r = (left: number, top: number, width: number, height: number) => ({ left, top, width, height });
describe("放大縮小時留在原地的那一點", () => {
  it("中心落在哪一個機櫃的哪個比例", () => {
    expect(anchorAt(350, 100, [r(0, 0, 200, 400), r(300, 0, 200, 400)])).toEqual({ index: 1, fx: 0.25, fy: 0.25 });
  });
  it("落在空隙或外面就取最近的邊", () => {
    expect(anchorAt(290, 500, [r(0, 0, 200, 400), r(300, 0, 200, 400)])).toEqual({ index: 1, fx: 0, fy: 1 });
    expect(anchorAt(0, 0, [])).toBeNull();
  });
});
