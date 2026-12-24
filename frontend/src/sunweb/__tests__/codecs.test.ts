import { afterEach, describe, expect, it, vi } from "vitest";
import {
  av1Level, CODEC_ORDER, codecString, h264Level, h264StringFromKeyframe, hevcLevel, pickCodec, probeCodecs,
} from "../codecs";
import { unhex } from "./wire";

describe("3.1 等級表", () => {
  // [寬, 高, fps, H.264, HEVC（等級 × 30）, AV1 編號]
  it.each([
    [1280, 720, 60, 0x20, 120, 8],
    [1920, 1080, 30, 0x28, 120, 8],
    [1920, 1080, 60, 0x2a, 123, 9],
    [1920, 1080, 120, 0x33, 150, 12],
    [2560, 1440, 60, 0x33, 150, 12],
    [3840, 2160, 60, 0x34, 153, 13],
    [3840, 2160, 120, 0x3c, 156, 14],
    [3440, 1440, 60, 0x34, 153, 13],
  ])("%i×%i %i fps", (w, h, fps, avc, hevc, av1) => {
    expect(h264Level(w, h, fps)).toBe(avc);
    expect(hevcLevel(w, h, fps)).toBe(hevc);
    expect(av1Level(w, h, fps)).toBe(av1);
  });
  it("比表還大：用最高一級，不丟例外", () => {
    expect(h264Level(16384, 16384, 240)).toBe(0x3e);
    expect(hevcLevel(16384, 16384, 240)).toBe(186);
    expect(av1Level(16384, 16384, 240)).toBe(19);
  });
});

describe("3.1 codec 字串", () => {
  it("三種編碼的格式", () => {
    expect(codecString("h264", 1920, 1080, 60)).toBe("avc1.64002a");
    expect(codecString("h264", 2560, 1440, 60)).toBe("avc1.640033");
    expect(codecString("hevc", 3840, 2160, 60)).toBe("hev1.1.6.L153.B0");
    expect(codecString("av1", 3840, 2160, 60)).toBe("av01.0.13M.08");
    expect(codecString("av1", 1280, 720, 60)).toBe("av01.0.08M.08");
  });
});

describe("從關鍵畫格的 SPS 取 codec 字串", () => {
  it("三個與四個 bytes 的起始碼", () => {
    expect(h264StringFromKeyframe(unhex("00 00 01 67 64 0c 2a ac"))).toBe("avc1.640c2a");
    expect(h264StringFromKeyframe(unhex("00 00 00 01 67 42 e0 1f ac"))).toBe("avc1.42e01f");
  });
  it("前面有其他 NAL（AUD、填充）也找得到", () => {
    expect(h264StringFromKeyframe(unhex("00 00 00 01 09 f0 00 00 01 0c ff ff 80 00 00 00 01 27 4d 40 33 00")))
      .toBe("avc1.4d4033");
  });
  it("沒有 SPS、被截斷：null", () => {
    expect(h264StringFromKeyframe(unhex("00 00 01 65 88 84"))).toBeNull();
    for (const s of ["", "00", "00 00", "00 00 01", "00 00 01 67", "00 00 01 67 64", "00 00 01 67 64 00"]) {
      expect(h264StringFromKeyframe(unhex(s)), s).toBeNull();
    }
  });
});

describe("能解哪些、選哪一個", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("沒有 WebCodecs：都不支援", async () => {
    vi.stubGlobal("VideoDecoder", undefined);
    expect(await probeCodecs(1920, 1080, 60)).toEqual([]);
  });
  it("用要連線的解析度與低延遲去測；丟例外當成不支援；順序固定", async () => {
    const seen: VideoDecoderConfig[] = [];
    vi.stubGlobal("VideoDecoder", {
      isConfigSupported: async (c: VideoDecoderConfig) => {
        seen.push(c);
        if (c.codec.startsWith("hev1")) throw new TypeError("no");
        return { supported: true, config: c };
      },
    });
    expect(await probeCodecs(2560, 1440, 60)).toEqual(["h264", "av1"]);
    expect(seen).toHaveLength(3);
    for (const c of seen) {
      expect(c).toMatchObject({ codedWidth: 2560, codedHeight: 1440, optimizeForLatency: true });
      expect(c.description).toBeUndefined();
    }
  });
  it("自動照 h264、hevc、av1 的順序；指定的不支援時講清楚，不默默換掉", () => {
    expect(CODEC_ORDER).toEqual(["h264", "hevc", "av1"]);
    expect(pickCodec("auto", ["hevc", "av1"])).toEqual({ codec: "hevc", prefer: undefined, unsupported: false });
    expect(pickCodec("av1", ["h264", "av1"])).toEqual({ codec: "av1", prefer: "av1", unsupported: false });
    expect(pickCodec("hevc", ["h264"])).toEqual({ codec: "h264", prefer: undefined, unsupported: true });
    expect(pickCodec("auto", [])).toEqual({ codec: null, prefer: undefined, unsupported: false });
  });
});
