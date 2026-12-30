/** 機櫃頁一次要很多型號：併成少數幾個請求，失敗的下次再試。 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/api/client";
import { cachedDeviceModel, forgetDeviceModel } from "@/api/deviceModels";

const model = (id: string) => ({ id, manufacturer: "Acme", model: id, u_height: 1, components: { ports: [], power: [], outlets: [] } });
const ids = (n: number, tag: string) => Array.from({ length: n }, (_, i) => `${tag}-${i}`);

describe("cachedDeviceModel", () => {
  afterEach(() => { vi.restoreAllMocks(); });

  it("120 種型號只發兩個請求，每一種都拿得到", async () => {
    const get = vi.spyOn(apiClient, "get").mockImplementation(async (_u, c: any) => ({ data: { items: c.params.ids.map(model) } }) as any);
    const all = ids(120, "many"), got = await Promise.all(all.map(cachedDeviceModel));
    expect(got.map((m) => m?.id)).toEqual(all);
    expect(get).toHaveBeenCalledTimes(2);
    for (const [, c] of get.mock.calls) expect((c as any).params.ids.length).toBeLessThanOrEqual(100);
    await cachedDeviceModel(all[3]);
    expect(get).toHaveBeenCalledTimes(2);                                  // 讀過的不再抓
  });
  it("找不到的是 null，不影響同一批的其他型號", async () => {
    vi.spyOn(apiClient, "get").mockImplementation(async () => ({ data: { items: [model("have")] } }) as any);
    expect(await Promise.all(["have", "gone"].map(cachedDeviceModel))).toMatchObject([{ id: "have" }, null]);
  });
  it("這次失敗、下次再問就會重抓", async () => {
    const get = vi.spyOn(apiClient, "get").mockRejectedValueOnce(new Error("429"));
    expect(await cachedDeviceModel("later")).toBeNull();
    get.mockImplementation(async (_u, c: any) => ({ data: { items: c.params.ids.map(model) } }) as any);
    expect((await cachedDeviceModel("later"))?.id).toBe("later");
    forgetDeviceModel("later");
    await cachedDeviceModel("later");
    expect(get).toHaveBeenCalledTimes(3);
  });
});
