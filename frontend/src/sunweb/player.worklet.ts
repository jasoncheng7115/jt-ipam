/**
 * 聲音播放的 AudioWorklet（規格 6.5）。由 audio.ts 以 `?worker&url` 引入，建置後是獨立的檔案：
 * 正式環境的 CSP 不允許 blob: 與 data:。
 */
import { AudioRing } from "./ring";

// AudioWorkletGlobalScope 的型別不在 DOM lib 裡，只宣告用得到的
declare const sampleRate: number;
declare function registerProcessor(name: string, ctor: unknown): void;
declare class AudioWorkletProcessor { readonly port: MessagePort }

registerProcessor("sun-player", class extends AudioWorkletProcessor {
  private readonly ring: AudioRing;

  constructor(o: { processorOptions: { channels: number } }) {
    super();
    this.ring = new AudioRing(o.processorOptions.channels, sampleRate);
    this.port.onmessage = (e: MessageEvent<Float32Array[]>) => { this.ring.push(e.data); };
  }

  process(_inputs: Float32Array[][], outputs: Float32Array[][]): boolean {
    this.ring.pull(outputs[0]);
    return true;
  }
});
