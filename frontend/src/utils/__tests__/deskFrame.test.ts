/**
 * 辦公桌（kind＝desk）：形狀與後端同一份、匯出圖與接線圖的骨架、位置寫成「桌下」「桌面」。
 */
import { describe, it, expect } from "vitest";
import { deskShapes } from "@/utils/deskFrame";
import { finishColors, FINISHES } from "@/utils/rackFinish";
import { buildRacksDrawio, buildRacksSvg, deviceBox, openFrameSvg, rowBoxes, sidePx, type ExportDiagram } from "@/utils/rackGraphicsExport";
import { deskRowText, levelMm, rackPickRows, rackRowNames, rackRowsText, rackSpotText, usesLevels } from "@/utils/rackSlots";
import want from "./deskShapes.json";

const K = 250 / 482.6;
const t = (k: string) => k;
const round = (v: number) => Math.round(v * 1000) / 1000;

function desk(height = 730, over: Partial<ExportDiagram> = {}): ExportDiagram {
  const board = 25 * K;
  return {
    name: "DESK", u_height: 2, kind: "desk", open_top: false, leg_type: "adjustable", finish: "walnut_black",
    rowsLabel: "辦公桌", rowNames: { 1: "桌下", 2: "桌面" },
    render_width_px: 1400 * K, render_side_px: 0, render_row_px: (height - 25) * K, render_row_px_list: [(height - 25) * K, 600 * K],
    render_board_px: board, render_board_px_list: [board, 0],
    devices: [{ name: "nas", type: "storage", u_position: 2, u_size: 1, rack_slot: 0, rack_slot_span: 15, rack_vslot: 0, rack_vslot_span: 20 },
              { name: "ups", type: "ups", u_position: 1, u_size: 1, rack_slot: 20, rack_slot_span: 6, rack_vslot: 0, rack_vslot_span: 15 }],
    ...over,
  };
}
const count = (s: string, needle: string) => s.split(needle).length - 1;

describe("辦公桌的形狀", () => {
  it("跟後端 rack_desk.py 畫的一樣（同一份比對檔）", () => {
    const got = want.map(({ case: [w, h, legs, face, casters] }) => ({
      case: [w, h, legs, face, casters],
      shapes: deskShapes(w as number, h as number, 25, legs as string | null, finishColors("desk", "light_white"), face as "front" | "rear", casters as boolean)
        .map((s) => ({ ...s, x: round(s.x), y: round(s.y), w: round(s.w), h: round(s.h), r: round(s.r) })),
    }));
    // 小數第三位的進位兩種語言可能差 0.001，所以比數值不比字串
    expect(got.length).toBe(want.length);
    got.forEach((g, i) => {
      expect(g.shapes.length).toBe(want[i].shapes.length);
      g.shapes.forEach((s, j) => {
        const o = want[i].shapes[j];
        expect([s.k, s.fill, s.line]).toEqual([o.k, o.fill, o.line]);
        for (const k of ["x", "y", "w", "h", "r"] as const) expect(s[k]).toBeCloseTo(o[k], 2);
      });
    });
  });
  it("十二種顏色都有完整配色", () => {
    expect(FINISHES.desk.length).toBe(12);
    for (const f of FINISHES.desk) expect(Object.keys(finishColors("desk", f)).sort()).toEqual(["frame", "grain", "line", "rim", "shade", "wood"]);
  });
});

describe("匯出與接線圖", () => {
  it("列名寫桌下與桌面，不寫 1、2；裝置站在桌面上", () => {
    const d = desk(), svg = buildRacksSvg([d], 0, "left")!.svg;
    expect(svg).toContain(">桌面</text>");
    expect(svg).toContain(">桌下</text>");
    expect(svg).not.toMatch(/>[12]<\/text>/);
    expect(svg).toContain("DESK (辦公桌)");
    expect(count(svg, 'class="desk-tube"')).toBe(6);
    const rows = rowBoxes(d), nas = deviceBox(d, d.devices[0], 1400 * K)!;
    expect(nas.y + nas.h).toBeCloseTo(rows[0].h - rows[0].board, 3);
    const ups = deviceBox(d, d.devices[1], 1400 * K)!;
    expect(ups.y + ups.h).toBeCloseTo(rows[1].y + rows[1].h, 3);          // 放在地板上
  });
  it("正面有手控器、背面有走線槽", () => {
    const front = buildRacksSvg([desk()], 0, "left")!.svg, rear = buildRacksSvg([desk(730, { viewFace: "rear" })], 0, "left")!.svg;
    expect([count(front, "desk-control"), count(front, 'class="desk-tray"')]).toEqual([1, 0]);
    expect([count(rear, "desk-control"), count(rear, 'class="desk-tray"')]).toEqual([0, 1]);
    expect(openFrameSvg(desk())!.under).toContain("desk-control");
    expect(openFrameSvg(desk(), "rear")!.under).toContain("desk-tray");
  });
  it("升高桌子：圖變高、外管不變", () => {
    const tubes = (h: number) => [...openFrameSvg(desk(h))!.under.matchAll(/class="desk-tube"[^>]* height="([\d.]+)"/g)].map((m) => Number(m[1])).slice(0, 3);
    const low = tubes(620), high = tubes(1250);
    expect(low[2]).toBeCloseTo(high[2], 1);
    expect(high[0]).toBeGreaterThan(low[0] + 100);
    expect(high[1]).toBeGreaterThan(low[1] + 100);
  });
  it("draw.io 有桌面的色塊；兩側沒有另外的外框", () => {
    const x = buildRacksDrawio([desk()], 0, "left", "t")!;
    expect(x).toContain(`fillColor=${finishColors("desk", "walnut_black").wood}`);
    expect(x).toContain('value="桌面"');
    expect(sidePx(desk())).toBe(0);
    expect(openFrameSvg(desk())!.edge).toBe(0);
  });
});

describe("位置的寫法", () => {
  it("辦公桌用名字，其他型態照舊", () => {
    expect(usesLevels("desk")).toBe(true);
    expect([deskRowText(1, t), deskRowText(2, t)]).toEqual(["racks.desk_under", "racks.desk_top"]);
    expect(rackRowNames("shelf", t)).toBeUndefined();
    expect([rackRowsText(2, "desk", t), rackRowsText(4, "shelf", t), rackRowsText(42, "rack", t)]).toEqual(["racks.card_desk", "racks.rows_levels", "42U"]);
    expect([rackSpotText("D", "desk", 2, t), rackSpotText("R", "rack", 3, t), rackSpotText("R", null, null, t)]).toEqual(["D racks.desk_top", "R U3", "R"]);
    expect(rackPickRows({ u_height: 2, open_top: false })).toEqual([2, 1]);
  });
  it("桌下的淨空高＝桌面高度扣掉桌面厚度，桌面上方固定", () => {
    expect([levelMm({ kind: "desk", row_height_mm: 1100 }, 1), levelMm({ kind: "desk", row_height_mm: 1100 }, 2), levelMm({ kind: "desk" }, 1)]).toEqual([1075, 600, 705]);
    expect([levelMm({ kind: "shelf", row_height_mm: 400, level_heights: [300] }, 1), levelMm({ kind: "shelf", row_height_mm: 400 }, 2)]).toEqual([300, 400]);
  });
});
