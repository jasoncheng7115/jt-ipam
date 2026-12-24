import { beforeEach, describe, expect, it } from "vitest";
import { fitRect, FramePresenter, nativeCssSize, refreshRate } from "../present";
import { FakeFrame, FakeRaf } from "./fakes";

describe("3.3 顯示", () => {
  let raf: FakeRaf;
  let drawn: number[];
  let sizes: string[];
  let p: FramePresenter;
  const push = (ts: number, w?: number, h?: number) => p.push(new FakeFrame(ts, w, h) as unknown as VideoFrame);

  beforeEach(() => {
    FakeFrame.open = 0;
    raf = new FakeRaf();
    drawn = [];
    sizes = [];
    p = new FramePresenter({
      draw: (f) => { drawn.push(f.timestamp); },
      resize: (w, h) => { sizes.push(`${w}x${h}`); },
      raf: raf.request, caf: raf.cancel,
    });
  });

  it("解出來就畫，不等下一個影格", () => {
    push(1);
    expect(drawn).toEqual([1]);
    raf.tick();
    push(2);
    expect(drawn).toEqual([1, 2]);
    expect(FakeFrame.open).toBe(0);
  });
  it("同一個影格內又來的只留最新一張，下一個影格畫", () => {
    push(1); push(2); push(3); push(4);
    expect(drawn).toEqual([1]);
    expect(FakeFrame.open).toBe(1);
    expect(p.dropped).toBe(2);
    raf.tick();
    expect(drawn).toEqual([1, 4]);
    // 這個影格已經畫過了：再來的要等下一個
    push(5);
    expect(drawn).toEqual([1, 4]);
    raf.tick();
    expect(drawn).toEqual([1, 4, 5]);
    raf.tick();
    expect(raf.pending).toBe(0);
  });
  it("在背景（沒有影格）繼續收：手上只有一張，回來立刻畫最新的", () => {
    push(0);
    for (let i = 1; i <= 300; i++) push(i);
    expect(FakeFrame.open).toBe(1);
    raf.tick();
    expect(drawn).toEqual([0, 300]);
  });
  it("大小以畫格為準，中途改變會通知", () => {
    push(1, 1920, 1080); raf.tick();
    push(2, 1920, 1080); raf.tick();
    push(3, 1280, 720);
    expect(sizes).toEqual(["1920x1080", "1280x720"]);
  });
  it("關閉時手上的也要關，之後來的直接關", () => {
    push(1); push(2);
    p.close();
    push(3);
    raf.tick();
    expect(drawn).toEqual([1]);
    expect(FakeFrame.open).toBe(0);
    expect(raf.pending).toBe(0);
  });
  it("畫圖丟例外也要關掉畫格", () => {
    p = new FramePresenter({ draw: () => { throw new Error("lost"); }, resize: () => {}, raf: raf.request, caf: raf.cancel });
    push(1);
    expect(FakeFrame.open).toBe(0);
  });
});

describe("縮放", () => {
  it("符合視窗：保持比例、置中", () => {
    expect(fitRect(1000, 1000, 1920, 1080)).toEqual({ x: 0, y: 218.75, w: 1000, h: 562.5 });
    expect(fitRect(3000, 1080, 1920, 1080)).toEqual({ x: 540, y: 0, w: 1920, h: 1080 });
    expect(fitRect(0, 0, 1920, 1080)).toEqual({ x: 0, y: 0, w: 0, h: 0 });
    expect(fitRect(100, 100, 0, 0)).toEqual({ x: 0, y: 0, w: 0, h: 0 });
  });
  it("原始大小：1 個主機像素對 1 個實體像素", () => {
    expect(nativeCssSize(3840, 2160, 2)).toEqual({ w: 1920, h: 1080 });
    expect(nativeCssSize(1920, 1080, 0)).toEqual({ w: 1920, h: 1080 });
  });
});

describe("螢幕更新率", () => {
  const at = (gaps: number[]) => gaps.reduce((a, g) => [...a, a[a.length - 1] + g], [0]);

  it("60 與 144 Hz", () => {
    expect(refreshRate(at(Array(30).fill(1000 / 60)))).toBe(60);
    expect(refreshRate(at(Array(30).fill(1000 / 144)))).toBe(144);
  });
  it("頁面忙、掉了一半影格也不會低估", () => {
    expect(refreshRate(at(Array.from({ length: 40 }, (_, i) => (i % 2 ? 2 : 1) * 1000 / 60)))).toBe(60);
  });
  it("樣本太少", () => { expect(refreshRate([0, 16])).toBeNull(); });
});
