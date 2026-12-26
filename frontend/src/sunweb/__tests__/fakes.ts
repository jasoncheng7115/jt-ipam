/** 測試用的瀏覽器替身：VideoDecoder、VideoFrame、requestAnimationFrame。 */
import { vi } from "vitest";

export class FakeFrame {
  static open = 0;
  closed = false;
  constructor(readonly timestamp: number, readonly displayWidth = 1920, readonly displayHeight = 1080) {
    FakeFrame.open++;
  }
  close(): void {
    if (this.closed) throw new Error("VideoFrame closed twice");
    this.closed = true;
    FakeFrame.open--;
  }
}

export interface FakeChunk { type: "key" | "delta"; timestamp: number; data: Uint8Array }

export class FakeDecoder {
  static all: FakeDecoder[] = [];
  static get last(): FakeDecoder { return FakeDecoder.all[FakeDecoder.all.length - 1]; }
  state: "unconfigured" | "configured" | "closed" = "unconfigured";
  decodeQueueSize = 0;
  configs: VideoDecoderConfig[] = [];
  chunks: FakeChunk[] = [];
  resets = 0;
  throwOnDecode = false;
  constructor(private readonly init: { output: (f: unknown) => void; error: (e: unknown) => void }) {
    FakeDecoder.all.push(this);
  }
  configure(c: VideoDecoderConfig): void {
    if (this.state === "closed") throw new Error("closed");
    this.state = "configured";
    this.configs.push(c);
  }
  decode(c: FakeChunk): void {
    if (this.state !== "configured") throw new Error(`decode while ${this.state}`);
    if (this.throwOnDecode) throw new Error("bad data");
    this.chunks.push(c);
  }
  reset(): void { this.state = "unconfigured"; this.decodeQueueSize = 0; this.resets++; }
  close(): void { this.state = "closed"; }
  output(ts: number, w?: number, h?: number): FakeFrame {
    const f = new FakeFrame(ts, w, h);
    this.init.output(f);
    return f;
  }
  /** 真的解碼器出錯時會先關掉自己，再呼叫 error */
  fail(): void {
    this.state = "closed";
    this.init.error(new Error("decode error"));
  }
  static isConfigSupported = async (c: VideoDecoderConfig) => ({ supported: true, config: c });
}

export function installWebCodecs(): void {
  FakeDecoder.all = [];
  FakeFrame.open = 0;
  vi.stubGlobal("VideoDecoder", FakeDecoder);
  // 時間戳是整數微秒，瀏覽器會直接去掉小數
  vi.stubGlobal("EncodedVideoChunk", class {
    constructor(o: FakeChunk) { Object.assign(this, o, { timestamp: Math.trunc(o.timestamp) }); }
  });
}

/** 手動推進的 requestAnimationFrame */
export class FakeRaf {
  private next = 1;
  private cbs = new Map<number, () => void>();
  readonly request = (cb: () => void): number => { this.cbs.set(this.next, cb); return this.next++; };
  readonly cancel = (id: number): void => { this.cbs.delete(id); };
  get pending(): number { return this.cbs.size; }
  tick(): void {
    const run = [...this.cbs.values()];
    this.cbs.clear();
    run.forEach((f) => f());
  }
}
