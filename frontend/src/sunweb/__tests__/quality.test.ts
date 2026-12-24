import { describe, expect, it } from "vitest";
import {
  AutoBitrate, baseBitrate, DEFAULT_PREFS, fpsChoices, loadPrefs, PREFS_STORAGE_KEY, resolutionChoices, resolveSize,
  savePrefs, targetBitrate, lowerQuality, type Quality,
} from "../quality";

describe("5.3 預設位元率", () => {
  it.each([
    ["h264", 1280, 720, 60, 8000], ["h264", 1920, 1080, 60, 15000], ["h264", 2560, 1440, 60, 25000],
    ["h264", 3840, 2160, 60, 45000], ["hevc", 1280, 720, 60, 5000], ["av1", 1920, 1080, 60, 10000],
    ["hevc", 2560, 1440, 60, 16000], ["av1", 3840, 2160, 60, 30000], ["h264", 1920, 1080, 30, 9000],
    ["h264", 1920, 1080, 120, 15000],
  ] as const)("%s %i×%i %i fps", (c, w, h, fps, want) => {
    expect(baseBitrate(c, w, h, fps)).toBe(want);
  });
  it("其他解析度依像素數內插", () => {
    // 1600×900：在 720p 與 1080p 之間
    const f = (1600 * 900 - 1280 * 720) / (1920 * 1080 - 1280 * 720);
    expect(baseBitrate("h264", 1600, 900, 60)).toBe(Math.round(8000 + f * 7000));
    expect(baseBitrate("h264", 640, 360, 60)).toBe(2000);
    expect(baseBitrate("h264", 7680, 4320, 60)).toBe(80000);
  });
});

describe("畫質選項", () => {
  const s = (quality: string, customKbps = 12_345) =>
    targetBitrate({ quality: quality as never, customKbps }, "h264", 1920, 1080, 60);
  it("自動、流暢、平衡、清晰、自訂", () => {
    expect(s("auto")).toBe(15000);
    expect(s("smooth")).toBe(7500);
    expect(s("balanced")).toBe(15000);
    expect(s("sharp")).toBe(24000);
    expect(s("custom")).toBe(12_345);
    expect(s("custom", 5)).toBe(2000);
    expect(s("custom", 999_999)).toBe(80_000);
  });
  it("不超過核准的上限", () => {
    expect(targetBitrate({ quality: "sharp", customKbps: 0 }, "h264", 1920, 1080, 60, 20_000)).toBe(20_000);
  });
});

describe("自動調降", () => {
  it("每次 × 0.6，最多 2 次，重新連線後撐過 60 秒才可以再調", () => {
    const a = new AutoBitrate();
    expect(a.lower(0, 15_000)).toBe(9000);
    expect(a.override).toBe(9000);
    a.live(3000);
    expect(a.lower(63_000, 9000)).toBe(5400);
    a.live(65_000);
    expect(a.lower(300_000, 5400)).toBeNull();
    a.restore();
    expect(a.override).toBeNull();
    expect(a.lower(400_000, 15_000)).toBeNull();      // 同一次觀看，按恢復也不重算次數
    a.newViewing();
    expect(a.lower(500_000, 15_000)).toBe(9000);
  });
  it("最低 2000，已經到底就不調", () => {
    const a = new AutoBitrate();
    expect(a.lower(0, 2500)).toBe(2000);
    a.live(1000);
    expect(a.lower(200_000, 2000)).toBeNull();
  });
  it("重新連線後 60 秒內又壅塞：之後都不再調，直到恢復", () => {
    const a = new AutoBitrate();
    a.lower(0, 15_000);
    a.live(5000);
    expect(a.lower(64_999, 9000)).toBeNull();         // 離上次調降超過 60 秒，但離重新連線不到
    expect(a.lower(300_000, 9000)).toBeNull();
    a.restore();
    expect(a.lower(301_000, 15_000)).toBe(9000);
  });
  it("恢復之後，兩次調降還是至少間隔 60 秒", () => {
    const a = new AutoBitrate();
    a.lower(0, 15_000);
    a.live(1000);
    a.restore();
    expect(a.lower(59_999, 15_000)).toBeNull();
    expect(a.lower(60_000, 15_000)).toBe(9000);       // 間隔不夠不算「調降沒有用」
  });
});

describe("解析度與更新率選項", () => {
  const limits = { maxWidth: 2560, maxHeight: 1440, maxFps: 60, maxBitrateKbps: 30000 };
  it("依上限裁切", () => {
    expect(fpsChoices(undefined)).toEqual([30, 60, 90, 120]);
    expect(fpsChoices(limits)).toEqual([30, 60]);
    expect(fpsChoices({ ...limits, maxFps: 24 })).toEqual([24]);
    expect(resolutionChoices(undefined)).toEqual(["window", "720p", "1080p", "1440p", "2160p"]);
    expect(resolutionChoices(limits)).toEqual(["window", "720p", "1080p", "1440p"]);
  });
  it("固定的解析度；超過上限時等比縮到放得下", () => {
    const win = { width: 800, height: 600, dpr: 1 };
    expect(resolveSize("1440p", win)).toEqual({ width: 2560, height: 1440 });
    expect(resolveSize("2160p", win, limits)).toEqual({ width: 2560, height: 1440 });
  });
  it("符合視窗：乘 devicePixelRatio、取偶數、等比縮到上限內", () => {
    expect(resolveSize("window", { width: 1001, height: 701, dpr: 1 })).toEqual({ width: 1000, height: 700 });
    expect(resolveSize("window", { width: 1001, height: 701, dpr: 1.5 })).toEqual({ width: 1500, height: 1050 });
    const r = resolveSize("window", { width: 1720, height: 720, dpr: 2 }, limits);
    expect(r).toEqual({ width: 2560, height: 1070 });
    // 還沒排版（0×0）時不要送出 0
    expect(resolveSize("window", { width: 0, height: 0, dpr: 1 })).toEqual({ width: 1920, height: 1080 });
  });
});

describe("偏好存在 localStorage", () => {
  function store(init: Record<string, string> = {}): Storage {
    const m = new Map(Object.entries(init));
    return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); } } as Storage;
  }
  it("存了讀得回來", () => {
    const st = store();
    const p = { ...DEFAULT_PREFS, quality: "sharp" as const, volume: 0.4, muted: true, swapAB: true, fps: 120, sensitivity: 2.5, textMode: "keys" as const };
    expect(savePrefs(p, st)).toBe(true);
    expect(loadPrefs(st)).toEqual(p);
  });
  it("本地游標預設開；以前存的資料沒有人選過，套用新預設，其他設定照舊", () => {
    expect(DEFAULT_PREFS.localCursor).toBe(true);
    const old = { ...DEFAULT_PREFS, quality: "sharp" as const, fps: 30, volume: 0.3, muted: true, localCursor: false };
    const st = store({ [PREFS_STORAGE_KEY]: JSON.stringify(old) });
    expect(loadPrefs(st)).toEqual({ ...old, localCursor: true });
    expect(loadPrefs(st).localCursor).toBe(true);      // 還沒存過新的，重新整理也一樣
    // 使用者自己關掉之後就一直是關的，改別的設定也不會變回來
    savePrefs({ ...loadPrefs(st), localCursor: false }, st);
    expect(loadPrefs(st)).toEqual(old);
    savePrefs({ ...loadPrefs(st), volume: 0.5 }, st);
    expect(loadPrefs(st)).toEqual({ ...old, volume: 0.5 });
    expect(Object.keys(loadPrefs(st)).sort()).toEqual(Object.keys(DEFAULT_PREFS).sort());
  });
  it("壞掉、不合理的值、讀寫丟例外：用預設值，不丟例外", () => {
    expect(loadPrefs(store({ [PREFS_STORAGE_KEY]: "{" }))).toEqual(DEFAULT_PREFS);
    expect(loadPrefs(store({ [PREFS_STORAGE_KEY]: '"x"' }))).toEqual(DEFAULT_PREFS);
    expect(loadPrefs(store({
      [PREFS_STORAGE_KEY]: JSON.stringify({ quality: "zz", fps: 61, volume: 7, sensitivity: 99, codec: 3, muted: "yes", textMode: "paste" }),
    }))).toEqual({ ...DEFAULT_PREFS, volume: 1, sensitivity: 4 });
    const bad = { getItem: () => { throw new Error("denied"); }, setItem: () => { throw new Error("denied"); } } as unknown as Storage;
    expect(loadPrefs(bad)).toEqual(DEFAULT_PREFS);
    expect(savePrefs(DEFAULT_PREFS, bad)).toBe(false);
    expect(loadPrefs(null)).toEqual(DEFAULT_PREFS);
  });
});

describe("使用者按「降低畫質」", () => {
  const next = (quality: Quality, customKbps = 10_000, now = 15_000) => lowerQuality({ quality, customKbps }, now);
  it("一次往下一個選項，最後改用自訂的位元率，最低 2000", () => {
    expect(next("sharp").quality).toBe("balanced");
    expect(next("balanced").quality).toBe("smooth");
    expect(next("smooth", 10_000, 7500)).toEqual({ quality: "custom", customKbps: 4500 });
    expect(next("custom")).toEqual({ quality: "custom", customKbps: 6000 });
    expect(next("custom", 2500)).toEqual({ quality: "custom", customKbps: 2000 });
  });
});
