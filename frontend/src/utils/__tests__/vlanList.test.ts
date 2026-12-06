import { describe, expect, it } from "vitest";
import { formatVlanList, hasPortVlan, portVlanSortKey } from "@/utils/vlanList";

describe("formatVlanList", () => {
  it("連續的縮成範圍、去重、排序", () => {
    expect(formatVlanList([20, 1, 2, 3, 10, 21, 3])).toBe("1-3, 10, 20-21");
    expect(formatVlanList([30])).toBe("30");
    expect(formatVlanList([])).toBe("");
    expect(formatVlanList(null)).toBe("");
  });
  it("一百個連續的 VLAN 只佔一段", () => {
    expect(formatVlanList(Array.from({ length: 100 }, (_, i) => i + 100))).toBe("100-199");
  });
});

describe("port VLAN helpers", () => {
  it("沒有任何資料就是沒有", () => {
    expect(hasPortVlan({})).toBe(false);
    expect(hasPortVlan({ pvid: 30 })).toBe(true);
  });
  it("排序：access、trunk、只有 PVID、沒有", () => {
    const keys = [{ vlan_mode: "trunk", pvid: 1 }, {}, { pvid: 5 }, { vlan_mode: "access", pvid: 30 }]
      .map(portVlanSortKey).sort();
    expect(keys).toEqual(["0-0030", "1-0001", "2-0005", "3-0000"]);
  });
});
