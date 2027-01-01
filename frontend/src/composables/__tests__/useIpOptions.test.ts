import { beforeEach, describe, expect, it, vi } from "vitest";

const listAddresses = vi.fn(), getAddress = vi.fn();
vi.mock("@/api/addresses", () => ({ listAddresses: (...a: unknown[]) => listAddresses(...a), getAddress: (...a: unknown[]) => getAddress(...a) }));

import { useIpOptions } from "../useIpOptions";

describe("IP 下拉：已選的一直看得到名稱，結果是最後一次搜尋的", () => {
  beforeEach(() => { listAddresses.mockReset(); getAddress.mockReset(); });

  it("第二次打開同一筆：選項重新載入過，已選的還是要在", async () => {
    listAddresses.mockResolvedValue({ items: [{ id: "i1", ip: "10.0.0.1", hostname: null }] });
    getAddress.mockResolvedValue({ id: "i9", ip: "10.9.0.9", hostname: "far" });
    const o = useIpOptions();
    for (let i = 0; i < 2; i++) { await o.search(); await o.ensure("i9"); }
    expect(o.options.value.map((x) => x.value)).toEqual(["i9", "i1"]);
    expect(o.options.value[0].label).toContain("10.9.0.9");
    expect(getAddress).toHaveBeenCalledTimes(1);
  });

  it("較早的查詢比較晚回來：不可以蓋掉後來的結果", async () => {
    const late: ((v: unknown) => void)[] = [];
    listAddresses.mockImplementation(() => new Promise((ok) => late.push(ok)));
    const o = useIpOptions(), one = o.search("1"), two = o.search("10");
    late[1]({ items: [{ id: "i2", ip: "10.0.0.2" }] }); await two;
    late[0]({ items: [{ id: "i1", ip: "1.0.0.1" }] }); await one;
    expect(o.options.value).toEqual([{ label: "10.0.0.2", value: "i2" }]);
    expect(o.loading.value).toBe(false);
  });
});
