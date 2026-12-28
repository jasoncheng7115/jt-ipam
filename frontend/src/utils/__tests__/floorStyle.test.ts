import { describe, expect, it } from "vitest";
import { colorize, floorTheme, inkOn, isColorBy, powerBins, type RackStat } from "@/utils/floorStyle";

const st = (o: Partial<RackStat>): RackStat => ({
  id: "a", name: "R01", kind: "rack", rows: 40, unit: "u", used: 10, devices: 3, known_total_w: 500,
  completeness: { known: 3, included: 3 }, offline: 0, alerts: 0, problem_devices: 0, problems: [], ...o });
const T = floorTheme(false);

describe("平面圖上色", () => {
  it("預設是單色，不需要圖例", () => {
    expect(colorize("none", [{ id: "a", kind: "rack" }], new Map(), T)).toMatchObject({ legend: [] });
  });

  it("U 使用率分五級；圖例只有級距，沒有狀態資料的機櫃是灰底", () => {
    const racks = [{ id: "a", kind: "rack" }, { id: "b", kind: "rack" }, { id: "c", kind: "rack" }];
    const c = colorize("usage", racks, new Map([["a", st({})], ["b", st({ id: "b", used: 40 })]]), T);
    expect(c.fill.get("a")).toBe(T.ramp[1]);
    expect(c.fill.get("b")).toBe(T.ramp[4]);
    expect(c.fill.get("c")).toBe(T.unknown);
    expect(c.legend.map((l) => l.range)).toEqual([[0, 25], [25, 50], [50, 75], [75, 90], [90, 100], undefined]);
  });

  it("電力級距取整數；有裝置沒填用電的不當成 0", () => {
    expect(powerBins(3870)).toEqual([1000, 2000, 3000, 4000]);
    expect(powerBins(0)).toEqual([]);
    const c = colorize("power", [{ id: "a", kind: "rack" }, { id: "b", kind: "rack" }],
      new Map([["a", st({ known_total_w: 3870 })], ["b", st({ id: "b", known_total_w: 0, completeness: { known: 0, included: 4 } })]]), T);
    expect(c.fill.get("a")).toBe(T.ramp[4]);
    expect(c.fill.get("b")).toBe(T.unknown);
    expect(c.legend.some((l) => l.key === "unknown")).toBe(true);
  });

  it("有沒有問題：離線比異常優先，空機櫃不說它正常", () => {
    const m = new Map([["a", st({ offline: 1, alerts: 2 })], ["b", st({ id: "b", alerts: 1 })], ["c", st({ id: "c" })], ["d", st({ id: "d", devices: 0 })]]);
    const c = colorize("health", ["a", "b", "c", "d"].map((id) => ({ id, kind: "rack" })), m, T);
    expect(["a", "b", "c", "d"].map((i) => c.fill.get(i))).toEqual([T.bad, T.warn, T.good, T.unknown]);
  });

  it("類型的顏色跟著類型走，不因為這個房間有哪些類型而變", () => {
    const one = colorize("kind", [{ id: "a", kind: "kallax" }], new Map(), T);
    const two = colorize("kind", [{ id: "z", kind: "rack" }, { id: "a", kind: "kallax" }], new Map(), T);
    expect(one.fill.get("a")).toBe(two.fill.get("a"));
    expect(two.legend.map((l) => l.key)).toEqual(["rack", "kallax"]);
  });

  it("底色上的字挑看得清楚的那一種；認不得的上色方式退回預設", () => {
    expect(inkOn("#0e3d7e")).toBe("#ffffff");
    expect(inkOn("#ffffff")).toBe("#0f172a");
    expect([isColorBy("usage"), isColorBy("x")]).toEqual([true, false]);
  });
});
