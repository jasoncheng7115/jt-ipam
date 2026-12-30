/** 一次開太多請求被擋（429）：讀取自動等一下再試，寫入不自動重送。 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AxiosError } from "axios";
import { apiClient } from "@/api/client";

const busy = (after?: string) => (config: any) => Promise.reject(new AxiosError("busy", "ERR_BAD_REQUEST", config, null, { status: 429, data: {}, headers: after ? { "retry-after": after } : {}, statusText: "", config } as any));
const ok = (config: any) => Promise.resolve({ status: 200, data: { ok: 1 }, headers: {}, statusText: "", config });
const old = apiClient.defaults.adapter;

describe("429", () => {
  beforeEach(() => { vi.useFakeTimers(); });
  afterEach(() => { vi.useRealTimers(); apiClient.defaults.adapter = old; });
  const run = async (adapter: any, method: "get" | "post") => {
    apiClient.defaults.adapter = adapter;
    const p = apiClient.request({ url: "/x", method }).then((r) => r.status, (e) => e.response?.status);
    await vi.advanceTimersByTimeAsync(30_000);
    return p;
  };
  it("讀取：等一下再試就成功", async () => {
    const a = vi.fn(ok).mockImplementationOnce(busy("60") as any).mockImplementationOnce(busy() as any);
    expect(await run(a, "get")).toBe(200);
    expect(a).toHaveBeenCalledTimes(3);
  });
  it("一直被擋：試幾次就回報錯誤", async () => {
    const a = vi.fn(busy("60"));
    expect(await run(a, "get")).toBe(429);
    expect(a).toHaveBeenCalledTimes(4);
  });
  it("寫入不重送；伺服器要求等很久的也不等", async () => {
    const post = vi.fn(busy("1")), long = vi.fn(busy("300"));
    expect(await run(post, "post")).toBe(429);
    expect(await run(long, "get")).toBe(429);
    expect(post).toHaveBeenCalledTimes(1);
    expect(long).toHaveBeenCalledTimes(1);
  });
});
