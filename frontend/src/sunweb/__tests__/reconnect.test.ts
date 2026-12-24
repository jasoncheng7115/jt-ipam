import { describe, expect, it } from "vitest";
import { hostEndError, isRetryable, SUN_ERROR_CODES } from "../errors";
import { ReconnectPolicy } from "../reconnect";

describe("第 7 節：錯誤代碼", () => {
  it("可以重連的只有這幾個", () => {
    expect(SUN_ERROR_CODES).toHaveLength(17);
    expect(SUN_ERROR_CODES.filter(isRetryable)).toEqual([
      "sun_ticket_invalid", "sun_host_unreachable", "sun_not_running", "sun_gateway_unavailable", "sun_encoder_failed",
      "sun_first_frame_timeout", "sun_disconnected",
    ]);
    expect(isRetryable("sun_future")).toBe(false);
  });
  it("主機結束的原因碼", () => {
    expect(hostEndError(0x80030023)).toMatchObject({ code: "sun_host_ended", detail: "" });
    expect(hostEndError(0x800e9403).code).toBe("sun_encoder_failed");
    expect(hostEndError(0x800e9302).code).toBe("sun_protected_content");
    expect(hostEndError(2)).toMatchObject({ code: "sun_host_ended", detail: "0x00000002" });
  });
});

describe("6.3 重連次數與間隔", () => {
  it("1、2、4、8 秒，共 4 次", () => {
    const p = new ReconnectPolicy();
    expect([1, 2, 3, 4].map(() => p.next("sun_disconnected"))).toEqual([
      { attempt: 1, delayMs: 1000 }, { attempt: 2, delayMs: 2000 }, { attempt: 3, delayMs: 4000 }, { attempt: 4, delayMs: 8000 },
    ]);
    expect(p.next("sun_disconnected")).toBeNull();
    expect(p.total).toBe(4);
  });
  it("不可重試的代碼不重連", () => {
    for (const c of ["sun_busy", "sun_not_permitted", "sun_protocol", "sun_host_ended", "sun_decode_failed", "whatever"]) {
      expect(new ReconnectPolicy().next(c), c).toBeNull();
    }
  });
  it("票券無效只換一次新的", () => {
    const p = new ReconnectPolicy();
    expect(p.next("sun_ticket_invalid")).toEqual({ attempt: 1, delayMs: 1000 });
    expect(p.next("sun_ticket_invalid")).toBeNull();
  });
  it("穩定 10 秒之後才重新起算，連上又馬上斷不會無限重連", () => {
    const p = new ReconnectPolicy();
    p.next("sun_disconnected");
    p.live(0);
    expect(p.next("sun_disconnected", 9_999)?.attempt).toBe(2);
    p.live(20_000);
    expect(p.next("sun_disconnected", 30_000)?.attempt).toBe(1);
    expect(p.next("sun_disconnected", 99_000)?.attempt).toBe(2);
  });
});
