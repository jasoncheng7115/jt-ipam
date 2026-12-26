import { describe, expect, it } from "vitest";
import { TimestampUnwrapper } from "../timestamp";

const FRAME = 16_667;

describe("2.1 時間戳還原", () => {
  it("一般遞增：用差值累加，第一個當起點", () => {
    const u = new TimestampUnwrapper();
    expect(u.push(1000, FRAME)).toEqual({ us: 0, discontinuity: false });
    expect(u.push(17_667, FRAME)).toEqual({ us: 16_667, discontinuity: false });
  });
  it("繞回 2^32：繼續往前", () => {
    const u = new TimestampUnwrapper();
    u.push(0xffffff00, FRAME);
    expect(u.push(0x00000100, FRAME)).toEqual({ us: 0x200, discontinuity: false });
    expect(u.push(0x00000100 + FRAME, FRAME).us).toBe(0x200 + FRAME);
  });
  it("往回跳一點（10 秒內）：照差值倒退", () => {
    const u = new TimestampUnwrapper();
    u.push(5_000_000, FRAME);
    u.push(6_000_000, FRAME);
    expect(u.push(5_500_000, FRAME)).toEqual({ us: 500_000, discontinuity: false });
  });
  it("跨過 0 往回跳", () => {
    const u = new TimestampUnwrapper();
    u.push(100, FRAME);
    expect(u.push(0xffffffff - 899, FRAME)).toEqual({ us: -1000, discontinuity: false });
  });
  it("正好 10 秒算連續，超過就是不連續：只加一個畫格並標記", () => {
    const a = new TimestampUnwrapper();
    a.push(0, FRAME);
    expect(a.push(10_000_000, FRAME)).toEqual({ us: 10_000_000, discontinuity: false });
    const b = new TimestampUnwrapper();
    b.push(0, FRAME);
    expect(b.push(10_000_001, FRAME)).toEqual({ us: FRAME, discontinuity: true });
    // 之後以新的值為基準繼續
    expect(b.push(10_000_001 + FRAME, FRAME)).toEqual({ us: 2 * FRAME, discontinuity: false });
  });
  it("一個畫格的間隔除不盡（60、30 fps）：結果仍是整數，解碼器才對得回來", () => {
    for (const fps of [60, 30]) {
      const u = new TimestampUnwrapper();
      u.push(0, 1e6 / fps);
      const { us } = u.push(3_000_000_000, 1e6 / fps);
      expect(us).toBe(Math.round(1e6 / fps));
      expect(u.push(3_000_033_333, 1e6 / fps).us).toBe(us + 33_333);
    }
  });
  it("大幅往回跳也是不連續", () => {
    const u = new TimestampUnwrapper();
    u.push(3_000_000_000, FRAME);
    expect(u.push(1_000, FRAME)).toEqual({ us: FRAME, discontinuity: true });
  });
  it("連續 80 分鐘：跨過繞回點，總長正確", () => {
    const u = new TimestampUnwrapper();
    const step = 1_000_000;
    let raw = 0xf0000000;
    let last = 0;
    for (let i = 0; i < 80 * 60; i++) {
      last = u.push(raw, FRAME).us;
      raw = (raw + step) % 2 ** 32;
    }
    expect(last).toBe((80 * 60 - 1) * step);
  });
});
