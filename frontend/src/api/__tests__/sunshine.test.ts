import { afterEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/api/client";
import { createSunshineSession, sunshineWsUrl } from "../sunshine";

describe("遠端畫面播放器的 API", () => {
  afterEach(() => vi.restoreAllMocks());

  it("每次都用新的 request_id，本文只有 profile 與 request_id", async () => {
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ data: { ticket: "T" } });
    await createSunshineSession("a1", "p1");
    await createSunshineSession("a1", "p1");
    const [first, second] = post.mock.calls;
    expect(first[0]).toBe("/api/v1/addresses/a1/sunshine/sessions");
    expect(first[1]).toEqual({ profile: "p1", request_id: expect.stringMatching(/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/) });
    expect((second[1] as { request_id: string }).request_id).not.toBe((first[1] as { request_id: string }).request_id);
  });

  it("沒有 randomUUID（不是 HTTPS）時仍是合法的 UUID", async () => {
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ data: {} });
    vi.stubGlobal("crypto", { getRandomValues: (b: Uint8Array) => b.fill(0xff) });
    await createSunshineSession("a1", "p1");
    vi.unstubAllGlobals();
    expect((post.mock.calls[0][1] as { request_id: string }).request_id).toBe("ffffffff-ffff-4fff-bfff-ffffffffffff");
  });

  it("WebSocket 網址照目前的主機組成，別的主機不接受", () => {
    expect(sunshineWsUrl("/api/v1/x/ws")).toBe(`ws://${location.host}/api/v1/x/ws`);
    expect(() => sunshineWsUrl("//evil.example/ws")).toThrow();
  });
});
