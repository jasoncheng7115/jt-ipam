import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AudioRing } from "../ring";
import { AudioPlayer, type AudioState } from "../audio";

const RATE = 48_000;
const ms = (n: number) => n * RATE / 1000;

/** 每個取樣是遞增的編號，才看得出丟了哪一段 */
class Feeder {
  n = 1;
  constructor(private readonly ring: AudioRing) {}
  push(msec: number): void {
    const a = new Float32Array(ms(msec));
    for (let i = 0; i < a.length; i++) a[i] = this.n++;
    this.ring.push([a, a.map((x) => -x)]);
  }
}
function pull(ring: AudioRing, frames: number): [Float32Array, Float32Array] {
  const out: [Float32Array, Float32Array] = [new Float32Array(frames), new Float32Array(frames)];
  ring.pull(out);
  return out;
}

describe("6.5 播放緩衝", () => {
  let ring: AudioRing;
  let feed: Feeder;
  beforeEach(() => { ring = new AudioRing(2, RATE); feed = new Feeder(ring); });

  it("累積到 40 ms 才開始播；開始時淡入", () => {
    feed.push(35);
    expect(pull(ring, 128)[0].every((x) => x === 0)).toBe(true);
    feed.push(5);
    const [l, r] = pull(ring, ms(10));
    expect(l[0]).toBeLessThan(0.1);
    expect(l[ms(5)]).toBe(ms(5) + 1);
    expect(r[ms(5)]).toBe(-(ms(5) + 1));
    expect(ring.bufferedMs).toBe(30);
  });
  it("用完：剩下的補靜音，重新累積到目標才再出聲", () => {
    feed.push(40);
    pull(ring, ms(38));
    const [l] = pull(ring, ms(4));
    expect(l[ms(2) - 1]).toBe(ms(40));
    expect(l.slice(ms(2)).every((x) => x === 0)).toBe(true);
    feed.push(20);
    expect(pull(ring, 128)[0].every((x) => x === 0)).toBe(true);
    feed.push(20);
    expect(pull(ring, ms(10))[0][ms(6)]).toBeGreaterThan(0);
  });
  it("10 秒內用完 3 次就把目標提高 20 ms，最多 100", () => {
    const underrun = () => { feed.push(ring.targetMs); pull(ring, ms(ring.targetMs + 5)); };
    expect(ring.targetMs).toBe(40);
    underrun(); underrun();
    expect(ring.targetMs).toBe(40);
    underrun();
    expect(ring.targetMs).toBe(60);
    for (let i = 0; i < 30; i++) underrun();
    expect(ring.targetMs).toBe(100);
  });
  it("分散在 10 秒以外的不算", () => {
    for (let i = 0; i < 6; i++) {
      feed.push(40);
      pull(ring, ms(45));
      for (let k = 0; k < 60; k++) pull(ring, ms(100));      // 6 秒沒有聲音
    }
    expect(ring.targetMs).toBe(40);
  });
  it("超過目標加 80 ms：丟掉最舊的回到目標，再淡入", () => {
    feed.push(40);
    pull(ring, ms(10));
    feed.push(90);
    expect(ring.bufferedMs).toBe(120);
    feed.push(5);
    expect(ring.bufferedMs).toBe(40);
    const [l] = pull(ring, ms(10));
    const first = feed.n - ms(40);
    expect(Math.abs(l[0])).toBeLessThan(first * 0.01);
    expect(l[ms(6)]).toBe(first + ms(6));
  });
  it("一次塞進比容量還大的也不會壞", () => {
    feed.push(3000);
    expect(ring.bufferedMs).toBe(40);
    expect(pull(ring, ms(10))[0][ms(8)]).toBe(feed.n - ms(40) + ms(8));
  });
  it("來源是單聲道時兩邊都有聲音；輸出聲道比較少也可以", () => {
    ring = new AudioRing(1, RATE);
    ring.push([new Float32Array(ms(40)).fill(0.5)]);
    const [l, r] = pull(ring, ms(10));
    expect([l[ms(8)], r[ms(8)]]).toEqual([0.5, 0.5]);
  });
});

describe("6.5 解碼與播放", () => {
  let ctxs: FakeCtx[];
  let decs: FakeAudioDecoder[];
  let states: AudioState[];
  let initial: AudioContextState;
  let moduleOk: boolean;
  class FakeNode {
    port = { postMessage: vi.fn() };
    connect = vi.fn(); disconnect = vi.fn();
    constructor(_c: unknown, readonly name: string, readonly opts: AudioWorkletNodeOptions) { ctxs[ctxs.length - 1].node = this; }
  }
  class FakeCtx {
    state: AudioContextState = initial;
    onstatechange: (() => void) | null = null;
    node: FakeNode | null = null;
    gain = { gain: { value: 1 }, connect: vi.fn(), disconnect: vi.fn() };
    destination = {};
    audioWorklet = { addModule: vi.fn(async () => { if (!moduleOk) throw new Error("blocked"); }) };
    constructor(readonly opts: AudioContextOptions) { ctxs.push(this); }
    createGain() { return this.gain; }
    set(s: AudioContextState) { this.state = s; this.onstatechange?.(); }
    resume = vi.fn(async () => { this.set("running"); });
    close = vi.fn(async () => { this.set("closed"); });
  }
  class FakeAudioDecoder {
    static isConfigSupported = vi.fn(async () => ({ supported: true }));
    state = "unconfigured"; chunks: { timestamp: number; type: string }[] = []; config: unknown;
    constructor(readonly init: { output(d: unknown): void; error(e: unknown): void }) { decs.push(this); }
    configure(c: unknown) { this.config = c; this.state = "configured"; }
    decode(c: { timestamp: number; type: string }) { this.chunks.push(c); }
    close() { this.state = "closed"; }
  }
  const P = { sampleRate: 48_000, channels: 2, samplesPerFrame: 240 };
  const flush = async () => { for (let i = 0; i < 8; i++) await Promise.resolve(); };
  const make = (o: Partial<{ volume: number; muted: boolean }> = {}) =>
    new AudioPlayer(P, { volume: 1, muted: false, ...o, changed: (s) => { states.push(s); } });
  const audioData = () => ({
    numberOfFrames: 240, numberOfChannels: 2, close: vi.fn(),
    copyTo: vi.fn((a: Float32Array, o: { planeIndex: number }) => { a.fill(o.planeIndex + 1); }),
  });

  beforeEach(() => {
    ctxs = []; decs = []; states = []; initial = "running"; moduleOk = true;
    vi.stubGlobal("AudioContext", FakeCtx);
    vi.stubGlobal("AudioWorkletNode", FakeNode);
    vi.stubGlobal("AudioDecoder", FakeAudioDecoder);
    vi.stubGlobal("EncodedAudioChunk", class { constructor(o: object) { Object.assign(this, o); } });
  });
  afterEach(() => { vi.unstubAllGlobals(); });

  it("照 ready.audio 設定；解出來的聲音交給 worklet，用完關閉", async () => {
    const a = make({ volume: 0.5 });
    await flush();
    expect(ctxs[0].opts).toEqual({ sampleRate: 48_000, latencyHint: "interactive" });
    expect(ctxs[0].gain.gain.value).toBe(0.5);
    expect(a.state).toBe("running");
    a.push(new Uint8Array([1, 2])); a.push(new Uint8Array([3]));
    expect(decs[0].config).toMatchObject({ codec: "opus", sampleRate: 48_000, numberOfChannels: 2 });
    expect(decs[0].chunks.map((c) => [c.type, c.timestamp])).toEqual([["key", 0], ["key", 5000]]);
    const d = audioData();
    decs[0].init.output(d);
    expect(d.close).toHaveBeenCalledTimes(1);
    const [msg, transfer] = ctxs[0].node!.port.postMessage.mock.calls[0] as [Float32Array[], unknown[]];
    expect([msg[0][0], msg[1][0]]).toEqual([1, 2]);
    expect(transfer).toHaveLength(2);
    a.close();
    expect(ctxs[0].close).toHaveBeenCalled();
    a.push(new Uint8Array([4]));
    expect(decs).toHaveLength(1);
  });
  it("suspended：丟掉封包，resume 之後才播", async () => {
    initial = "suspended";
    const a = make();
    await flush();
    expect(a.state).toBe("suspended");
    a.push(new Uint8Array([1]));
    expect(decs).toHaveLength(0);
    a.resume();
    expect(a.state).toBe("running");
    a.push(new Uint8Array([1]));
    expect(decs[0].chunks).toHaveLength(1);
  });
  it("靜音與音量", async () => {
    const a = make({ muted: true });
    await flush();
    expect(ctxs[0].gain.gain.value).toBe(0);
    a.setVolume(0.3, false);
    expect(ctxs[0].gain.gain.value).toBe(0.3);
  });
  it("瀏覽器沒有 AudioDecoder：unsupported，其餘照常", () => {
    vi.stubGlobal("AudioDecoder", undefined);
    const a = make();
    expect(a.state).toBe("unsupported");
    expect(() => { a.push(new Uint8Array([1])); a.resume(); a.setVolume(1, false); a.close(); }).not.toThrow();
    expect(ctxs).toHaveLength(0);
  });
  it("worklet 載不進來：failed", async () => {
    moduleOk = false;
    const a = make();
    await flush();
    expect(a.state).toBe("failed");
    expect(ctxs[0].close).toHaveBeenCalled();
  });
  it("解碼出錯就重建，連續 5 次就停", async () => {
    const a = make();
    await flush();
    for (let i = 0; i < 5; i++) {
      a.push(new Uint8Array([1]));
      const d = decs[decs.length - 1];
      d.state = "closed";
      d.init.error(new Error("x"));
    }
    expect(decs).toHaveLength(5);
    expect(a.state).toBe("failed");
    a.push(new Uint8Array([1]));
    expect(decs).toHaveLength(5);
  });
  it("還在載入 worklet 就關閉：不會留下東西", async () => {
    const a = make();
    a.close();
    await flush();
    expect(ctxs[0].node).toBeNull();
    expect(states).not.toContain("running");
  });
});
