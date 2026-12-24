import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { VideoPipeline } from "../video";
import { FakeDecoder, FakeFrame, installWebCodecs } from "./fakes";
import { unhex } from "./wire";

const SPS_A = unhex("00 00 00 01 67 64 00 2a ac 00 00 00 01 65 88");
const SPS_B = unhex("00 00 01 67 4d 40 33 ac 00 00 01 65 88");
const DELTA = unhex("00 00 01 41 9a");

describe("3.2 解碼規則", () => {
  let now = 0;
  let frames: FakeFrame[] = [];
  let keyRequests: number[] = [];
  let fatal = 0;
  let decodeMs: number[] = [];

  function make(codec: "h264" | "hevc" | "av1" = "h264"): VideoPipeline {
    return new VideoPipeline({ codec, width: 1920, height: 1080, fps: 60 }, {
      frame: (f) => { frames.push(f as unknown as FakeFrame); f.close(); },
      requestKeyframe: () => { keyRequests.push(now); },
      failed: () => { fatal++; },
      decoded: (ms) => { decodeMs.push(ms); },
    }, () => now);
  }

  beforeEach(() => {
    installWebCodecs();
    now = 1000; frames = []; keyRequests = []; fatal = 0; decodeMs = [];
  });
  afterEach(() => vi.unstubAllGlobals());

  it("開始時丟掉非關鍵畫格，要求關鍵畫格，收到才開始解", () => {
    const p = make();
    p.push(false, 0, DELTA);
    expect(FakeDecoder.all.flatMap((d) => d.chunks)).toHaveLength(0);
    expect(p.dropped).toBe(1);
    expect(keyRequests).toEqual([1000]);
    p.push(true, 10, SPS_A);
    p.push(false, 20, DELTA);
    expect(FakeDecoder.last.chunks.map((c) => [c.type, c.timestamp])).toEqual([["key", 10], ["delta", 20]]);
  });

  it("H.264 用關鍵畫格裡 SPS 的字串設定，不給 description；SPS 變了才重新設定", () => {
    const p = make();
    p.push(true, 0, SPS_A);
    p.push(true, 1, SPS_A);
    expect(FakeDecoder.last.configs.map((c) => c.codec)).toEqual(["avc1.64002a"]);
    expect(FakeDecoder.last.configs[0]).toMatchObject({ optimizeForLatency: true });
    expect(FakeDecoder.last.configs[0].description).toBeUndefined();
    p.push(true, 2, SPS_B);
    expect(FakeDecoder.last.configs.map((c) => c.codec)).toEqual(["avc1.64002a", "avc1.4d4033"]);
    expect(FakeDecoder.last.chunks).toHaveLength(3);
  });

  it("關鍵畫格沒有 SPS 時用算出來的等級；HEVC、AV1 也是", () => {
    make().push(true, 0, unhex("00 00 01 65 88 84 21 a0"));
    expect(FakeDecoder.last.configs[0].codec).toBe("avc1.64002a");
    make("hevc").push(true, 0, unhex("00 00 01 40 01"));
    expect(FakeDecoder.last.configs[0].codec).toBe("hev1.1.6.L123.B0");
    make("av1").push(true, 0, unhex("12 00"));
    expect(FakeDecoder.last.configs[0].codec).toBe("av01.0.09M.08");
  });

  it("排隊超過 5 張：丟到下一個關鍵畫格並要求一次", () => {
    const p = make();
    p.push(true, 0, SPS_A);
    FakeDecoder.last.decodeQueueSize = 5;
    p.push(false, 1, DELTA);
    expect(p.dropped).toBe(0);
    FakeDecoder.last.decodeQueueSize = 6;
    p.push(false, 2, DELTA);
    FakeDecoder.last.decodeQueueSize = 0;
    p.push(false, 3, DELTA);
    expect(p.dropped).toBe(2);
    expect(keyRequests).toHaveLength(1);
    p.push(true, 4, SPS_A);
    p.push(false, 5, DELTA);
    expect(FakeDecoder.last.chunks.map((c) => c.timestamp)).toEqual([0, 1, 4, 5]);
  });

  it("關鍵畫格到了還在排隊：丟掉舊的，直接從新的開始", () => {
    const p = make();
    p.push(true, 0, SPS_A);
    FakeDecoder.last.decodeQueueSize = 8;
    p.push(true, 1, SPS_A);
    expect(FakeDecoder.last.resets).toBe(1);
    expect(p.dropped).toBe(8);
    expect(FakeDecoder.last.state).toBe("configured");
    expect(FakeDecoder.last.chunks.map((c) => c.timestamp)).toEqual([0, 1]);
  });

  it("要求關鍵畫格最多每秒一次；沒有新訊息進來也會再要", () => {
    const p = make();
    for (let i = 0; i < 50; i++) { p.push(false, i, DELTA); now += 10; }
    expect(keyRequests).toHaveLength(1);
    p.tick();
    expect(keyRequests).toHaveLength(1);
    now = 2000;
    p.tick();
    expect(keyRequests).toHaveLength(2);
    p.push(true, 99, SPS_A);
    now = 9000;
    p.tick();
    expect(keyRequests).toHaveLength(2);
  });

  it("解碼器出錯：重建，重新等關鍵畫格", () => {
    const p = make();
    p.push(true, 0, SPS_A);
    FakeDecoder.last.fail();
    p.push(false, 1, DELTA);
    expect(keyRequests).toHaveLength(1);
    p.push(true, 2, SPS_A);
    expect(FakeDecoder.all).toHaveLength(2);
    expect(FakeDecoder.last.chunks.map((c) => c.timestamp)).toEqual([2]);
    expect(fatal).toBe(0);
  });

  it("decode() 直接丟例外也當成出錯", () => {
    const p = make();
    p.push(true, 0, SPS_A);
    FakeDecoder.last.throwOnDecode = true;
    p.push(false, 1, DELTA);
    p.push(true, 2, SPS_A);
    expect(FakeDecoder.all).toHaveLength(2);
    expect(FakeDecoder.all[0].state).toBe("closed");
  });

  it("10 秒內出錯 5 次就停止；間隔拉開的不算", () => {
    const p = make();
    for (let i = 0; i < 8; i++) { p.push(true, i, SPS_A); FakeDecoder.last.fail(); now += 2600; }
    expect(fatal).toBe(0);
    now += 20_000;
    for (let i = 0; i < 5; i++) { p.push(true, 10 + i, SPS_A); FakeDecoder.last.fail(); now += 1000; }
    expect(fatal).toBe(1);
    const n = FakeDecoder.all.length;
    p.push(true, 99, SPS_A);
    expect(FakeDecoder.all).toHaveLength(n);
  });

  it("每個 VideoFrame 都有關：關閉後才吐出來的、舊解碼器吐出來的", () => {
    const p = make();
    p.push(true, 0, SPS_A);
    const old = FakeDecoder.last;
    old.output(0);
    expect(frames).toHaveLength(1);
    old.fail();
    old.output(1);
    expect(frames).toHaveLength(1);
    p.push(true, 2, SPS_A);
    p.close();
    FakeDecoder.last.output(2);
    expect(frames).toHaveLength(1);
    expect(FakeFrame.open).toBe(0);
    expect(FakeDecoder.last.state).toBe("closed");
    expect(() => p.close()).not.toThrow();
  });

  it("解碼時間：decode() 到 output", () => {
    const p = make();
    p.push(true, 5, SPS_A);
    now += 7;
    FakeDecoder.last.output(5);
    expect(decodeMs).toEqual([7]);
  });
});
