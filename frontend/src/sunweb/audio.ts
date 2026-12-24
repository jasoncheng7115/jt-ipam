/**
 * 聲音（規格 6.5）：Opus 用 WebCodecs 解碼，交給 AudioWorklet 播放（緩衝的規則在 ring.ts）。
 *
 * 聲音出任何問題都只關掉聲音，不影響畫面。瀏覽器還不准播放（suspended）時收到的封包直接丟掉：
 * 留著的話，使用者點一下之後會先聽到一大段舊的。
 */
import type { AudioParams } from "./protocol";
import workletUrl from "./player.worklet.ts?worker&url";

// 目前的 TypeScript 版本只有影像那半的 WebCodecs 型別，聲音這半只宣告用得到的
interface AudioData {
  readonly numberOfFrames: number;
  readonly numberOfChannels: number;
  copyTo(dest: Float32Array, o: { planeIndex: number; format: "f32-planar" }): void;
  close(): void;
}
declare class EncodedAudioChunk {
  constructor(o: { type: "key" | "delta"; timestamp: number; data: Uint8Array });
}
declare class AudioDecoder {
  constructor(o: { output: (d: AudioData) => void; error: (e: unknown) => void });
  readonly state: "unconfigured" | "configured" | "closed";
  configure(c: { codec: string; sampleRate: number; numberOfChannels: number }): void;
  decode(c: EncodedAudioChunk): void;
  close(): void;
}

export type AudioState = "starting" | "suspended" | "running" | "unsupported" | "failed";

const ERROR_LIMIT = 5;
const ERROR_SPAN_MS = 10_000;

export interface AudioOptions {
  volume: number;
  muted: boolean;
  changed?(s: AudioState): void;
}

export class AudioPlayer {
  state: AudioState = "starting";
  private ctx: AudioContext | null = null;
  private gain: GainNode | null = null;
  private node: AudioWorkletNode | null = null;
  private decoder: AudioDecoder | null = null;
  private closed = false;
  private us = 0;
  private errors: number[] = [];

  constructor(private readonly params: AudioParams, private readonly opts: AudioOptions) {
    if (typeof AudioDecoder === "undefined" || typeof AudioWorkletNode === "undefined") {
      this.set("unsupported");
      return;
    }
    void this.init();
  }

  /** 一個 Opus 封包 */
  push(data: Uint8Array): void {
    const ts = this.us;
    this.us += this.params.samplesPerFrame / this.params.sampleRate * 1e6;
    if (this.closed || this.state !== "running") return;
    try {
      this.decoder ??= this.create();
      this.decoder.decode(new EncodedAudioChunk({ type: "key", timestamp: ts, data }));
    } catch {
      this.fail(this.decoder);
    }
  }

  /** 使用者點了畫面或按了鍵：瀏覽器這時才准播放 */
  resume(): void {
    if (this.state === "suspended") this.ctx?.resume().catch(() => { /* 還是不准，等下一次 */ });
  }

  setVolume(volume: number, muted: boolean): void {
    this.opts.volume = volume;
    this.opts.muted = muted;
    if (this.gain) this.gain.gain.value = muted ? 0 : volume;
  }

  close(): void {
    this.closed = true;
    this.teardown();
  }

  private async init(): Promise<void> {
    try {
      const ctx = new AudioContext({ sampleRate: this.params.sampleRate, latencyHint: "interactive" });
      this.ctx = ctx;
      await ctx.audioWorklet.addModule(workletUrl);
      if (this.closed) return;
      const channels = Math.max(1, Math.min(2, this.params.channels));
      this.node = new AudioWorkletNode(ctx, "sun-player", {
        numberOfInputs: 0, outputChannelCount: [2], processorOptions: { channels },
      });
      this.gain = ctx.createGain();
      this.setVolume(this.opts.volume, this.opts.muted);
      this.node.connect(this.gain);
      this.gain.connect(ctx.destination);
      ctx.onstatechange = () => this.follow();
      this.follow();
    } catch {
      this.stop();
    }
  }

  private follow(): void {
    if (this.closed || this.state === "failed") return;
    this.set(this.ctx?.state === "running" ? "running" : "suspended");
  }

  private create(): AudioDecoder {
    const dec: AudioDecoder = new AudioDecoder({
      output: (d) => { if (dec === this.decoder) this.play(d); d.close(); },
      error: () => this.fail(dec),
    });
    dec.configure({ codec: "opus", sampleRate: this.params.sampleRate, numberOfChannels: this.params.channels });
    return dec;
  }

  private play(d: AudioData): void {
    const chans: Float32Array[] = [];
    for (let i = 0; i < Math.min(2, d.numberOfChannels); i++) {
      const a = new Float32Array(d.numberOfFrames);
      d.copyTo(a, { planeIndex: i, format: "f32-planar" });
      chans.push(a);
    }
    this.node?.port.postMessage(chans, chans.map((a) => a.buffer));
  }

  private fail(dec: AudioDecoder | null): void {
    if (this.closed || dec !== this.decoder) return;
    this.dropDecoder();
    const t = performance.now();
    this.errors = this.errors.filter((e) => t - e < ERROR_SPAN_MS);
    this.errors.push(t);
    if (this.errors.length >= ERROR_LIMIT) this.stop();
  }

  private stop(): void {
    if (this.closed) return;
    this.set("failed");
    this.teardown();
  }

  private dropDecoder(): void {
    const dec = this.decoder;
    this.decoder = null;
    try { if (dec && dec.state !== "closed") dec.close(); } catch { /* 已經關了 */ }
  }

  private teardown(): void {
    this.dropDecoder();
    this.node?.disconnect();
    this.gain?.disconnect();
    this.node = null;
    this.gain = null;
    const ctx = this.ctx;
    this.ctx = null;
    if (ctx) {
      ctx.onstatechange = null;
      ctx.close().catch(() => { /* 已經關了 */ });
    }
  }

  private set(s: AudioState): void {
    if (s === this.state) return;
    this.state = s;
    this.opts.changed?.(s);
  }
}
