import { beforeEach, describe, expect, it, vi } from "vitest";
import { MouseSender, pointToVideo, WheelAccumulator } from "../mouse";
import { TouchMouse } from "../touch";
import { fitRect } from "../present";
import { FakeRaf } from "./fakes";
import { decodeClient, type ClientMsg } from "./wire";

describe("4.4 座標換算", () => {
  it("黑邊外不送，影像內換成主機座標", () => {
    const r = fitRect(1000, 1000, 1920, 1080);     // y 從 218.75 到 781.25
    expect(pointToVideo(500, 100, r, 1920, 1080)).toBeNull();
    expect(pointToVideo(500, 900, r, 1920, 1080)).toBeNull();
    expect(pointToVideo(0, 218.75, r, 1920, 1080)).toEqual({ x: 0, y: 0, w: 1920, h: 1080 });
    expect(pointToVideo(500, 500, r, 1920, 1080)).toEqual({ x: 960, y: 540, w: 1920, h: 1080 });
    expect(pointToVideo(999.9, 781.2, r, 1920, 1080)).toEqual({ x: 1919, y: 1079, w: 1920, h: 1080 });
    expect(pointToVideo(1000, 500, r, 1920, 1080)).toBeNull();
  });
  it("拖曳中出界：貼齊邊緣", () => {
    const r = { x: 100, y: 50, w: 960, h: 540 };
    expect(pointToVideo(-500, 5000, r, 1920, 1080, true)).toEqual({ x: 0, y: 1079, w: 1920, h: 1080 });
    expect(pointToVideo(5000, -1, r, 1920, 1080, true)).toEqual({ x: 1919, y: 0, w: 1920, h: 1080 });
  });
  it("影像大小改變後用新的大小換算", () => {
    const box = [1280, 720] as const;
    expect(pointToVideo(640, 360, fitRect(...box, 1920, 1080), 1920, 1080)).toMatchObject({ x: 960, y: 540, w: 1920 });
    const r = fitRect(...box, 1024, 768);
    expect(pointToVideo(640, 360, r, 1024, 768)).toEqual({ x: 512, y: 384, w: 1024, h: 768 });
    expect(pointToVideo(10, 360, r, 1024, 768)).toBeNull();
  });
  it("大於 32767 時兩軸等比縮小", () => {
    const r = { x: 0, y: 0, w: 1000, h: 500 };
    expect(pointToVideo(999.999, 499.999, r, 65534, 32767)).toEqual({ x: 32766, y: 16382, w: 32767, h: 16383 });
  });
  it("還沒有影像：不送", () => {
    expect(pointToVideo(1, 1, { x: 0, y: 0, w: 0, h: 0 }, 0, 0)).toBeNull();
  });
});

describe("4.4 滾輪", () => {
  it("像素、行、頁各自的一格；往上與往右為正", () => {
    const w = new WheelAccumulator();
    expect(w.push(0, -100, 0)).toEqual({ v: 120, h: 0 });
    expect(w.push(0, 3, 1)).toEqual({ v: -120, h: 0 });
    expect(w.push(0, 1, 2)).toEqual({ v: -120, h: 0 });
    expect(w.push(100, 0, 0)).toEqual({ v: 0, h: 120 });
  });
  it("零頭累積到下一次，換方向時清掉", () => {
    const w = new WheelAccumulator();
    expect(w.push(0, 1.2, 0)).toEqual({ v: -1, h: 0 });        // 1.44
    expect(w.push(0, 0.5, 0)).toEqual({ v: -1, h: 0 });        // 0.44 + 0.6
    expect(w.push(0, 0.9, 0)).toEqual({ v: -1, h: 0 });        // 0.04 + 1.08
    expect(w.push(0, 0.7, 0)).toEqual({ v: 0, h: 0 });
    expect(w.push(0, -0.9, 0)).toEqual({ v: 1, h: 0 });
  });
  it("單次限制在 ±1200，超過的不留到下一次", () => {
    const w = new WheelAccumulator();
    expect(w.push(-99_999, 99_999, 0)).toEqual({ v: -1200, h: -1200 });
    expect(w.push(0, 100, 0)).toEqual({ v: -120, h: 0 });
  });
});

describe("移動合併與按鍵順序", () => {
  let raf: FakeRaf;
  let sent: ClientMsg[];
  let m: MouseSender;
  const P = (x: number, y: number) => ({ x, y, w: 1920, h: 1080 });
  beforeEach(() => {
    raf = new FakeRaf();
    sent = [];
    m = new MouseSender((b) => { sent.push(decodeClient(b)); }, raf.request, raf.cancel);
  });

  it("每個影格最多一則，送最新的位置；沒有移動不送", () => {
    m.moveTo(P(1, 1)); m.moveTo(P(2, 2)); m.moveTo(P(3, 3));
    expect(sent).toEqual([]);
    raf.tick();
    expect(sent).toEqual([{ t: "abs", x: 3, y: 3, w: 1920, h: 1080 }]);
    raf.tick();
    m.moveTo(P(3, 3));
    raf.tick();
    expect(sent).toHaveLength(1);
  });
  it("按下、放開之前先送位置", () => {
    m.moveTo(P(5, 6));
    m.button(1, true);
    m.moveTo(P(7, 8));
    m.button(1, false);
    expect(sent.map((s) => s.t)).toEqual(["abs", "button", "abs", "button"]);
    expect(sent[2]).toMatchObject({ x: 7, y: 8 });
    raf.tick();
    expect(sent).toHaveLength(4);
  });
  it("重複的按下與放開不送；全部放開", () => {
    m.button(1, true); m.button(1, true); m.button(3, true); m.button(2, false);
    m.releaseAll();
    m.releaseAll();
    expect(sent).toEqual([
      { t: "button", down: true, button: 1 }, { t: "button", down: true, button: 3 },
      { t: "button", down: false, button: 3 }, { t: "button", down: false, button: 1 },
    ]);
    expect(m.anyDown).toBe(false);
  });
  it("遊戲滑鼠：位移 × 靈敏度，同一影格相加，零頭累積", () => {
    m.moveBy(1, 0, 0.3); m.moveBy(1, -1, 0.3);
    raf.tick();
    expect(sent).toEqual([]);
    m.moveBy(2, -3, 0.3);
    raf.tick();
    expect(sent).toEqual([{ t: "rel", dx: 1, dy: -1 }]);
    m.moveBy(3, -3, 0.3);           // 0.2 + 0.9 = 1.1；-0.2 - 0.9 = -1.1
    raf.tick();
    expect(sent[1]).toEqual({ t: "rel", dx: 1, dy: -1 });
  });
  it("遊戲滑鼠：按下前先送位移；一次超過 16 位元會分成幾則", () => {
    m.moveBy(5, 5, 1);
    m.button(1, true);
    expect(sent.map((s) => s.t)).toEqual(["rel", "button"]);
    sent = [];
    m.moveBy(40_000, -40_000, 1);
    raf.tick();
    const rel = sent as { dx: number; dy: number }[];
    expect(rel.reduce((a, r) => a + r.dx, 0)).toBe(40_000);
    expect(rel.reduce((a, r) => a + r.dy, 0)).toBe(-40_000);
    expect(rel).toHaveLength(2);
  });
  it("clear()：不送、手上的位移與按鍵都忘掉", () => {
    m.button(1, true); m.moveBy(9, 9, 1);
    sent = [];
    m.clear();
    raf.tick();
    m.releaseAll();
    expect(sent).toEqual([]);
  });
});

describe("4.5 觸控轉滑鼠", () => {
  let log: string[];
  let t: TouchMouse;
  beforeEach(() => {
    vi.useFakeTimers();
    log = [];
    t = new TouchMouse({
      move: (x, y) => { log.push(`m${x},${y}`); },
      button: (b, d) => { log.push(`${d ? "+" : "-"}${b}`); },
      wheel: (dy) => { log.push(`w${dy}`); },
    });
    return () => { vi.useRealTimers(); };
  });
  it("輕點是左鍵", () => {
    t.down(1, 10, 20); t.move(1, 12, 21); t.up(1);
    expect(log).toEqual(["m10,20", "+1", "-1"]);
    vi.advanceTimersByTime(1000);
    expect(log).toHaveLength(3);
  });
  it("按住 500 ms 是右鍵，放開不再點一次", () => {
    t.down(1, 10, 20);
    vi.advanceTimersByTime(499);
    expect(log).toEqual([]);
    vi.advanceTimersByTime(1);
    t.up(1);
    expect(log).toEqual(["m10,20", "+3", "-3"]);
  });
  it("拖曳：從起點按住左鍵", () => {
    t.down(1, 10, 20); t.move(1, 40, 20); t.move(1, 60, 25); t.up(1);
    expect(log).toEqual(["m10,20", "+1", "m40,20", "m60,25", "-1"]);
  });
  it("雙指滑動是滾輪，手指往下拉等於往上捲", () => {
    t.down(1, 10, 100); t.down(2, 60, 100);
    t.move(1, 10, 120); t.move(2, 60, 120);
    t.up(1); t.up(2);
    expect(log).toEqual(["w-10", "w-10"]);
  });
  it("拖曳中多一根手指：先放開左鍵；取消也要放開", () => {
    t.down(1, 0, 0); t.move(1, 50, 0); t.down(2, 100, 0);
    expect(log).toEqual(["m0,0", "+1", "m50,0", "-1"]);
    t.cancel();
    log.length = 0;
    t.down(3, 0, 0); t.move(3, 50, 0); t.cancel();
    expect(log[log.length - 1]).toBe("-1");
  });
});
