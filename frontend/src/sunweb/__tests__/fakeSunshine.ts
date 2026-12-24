/**
 * 假的後端（規格第 1、2 節）：攔下 WebSocket，讓測試一步一步推進。收到播放器不該送的內容就丟例外，
 * 跟真的後端一樣不放過（2.3：其他型別會被拒絕並中斷）。
 */
import { decodeClient, videoMsg, type ClientMsg } from "./wire";

export const READY = {
  t: "ready", codec: "h264", width: 1920, height: 1080, fps: 60, bitrate_kbps: 15000,
  audio: { sample_rate: 48000, channels: 2, samples_per_frame: 240 }, app: "Desktop", end_mode: "quit", keep_seconds: 60,
};

export class FakeSocket {
  static all: FakeSocket[] = [];
  static get last(): FakeSocket { return FakeSocket.all[FakeSocket.all.length - 1]; }
  static CONNECTING = 0; static OPEN = 1; static CLOSING = 2; static CLOSED = 3;
  binaryType = "blob";
  readyState = 0;
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: unknown }) => void) | null = null;
  onclose: ((e: { code: number; reason: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  /** 收到的 text（已解析）與 binary（已解碼） */
  text: Record<string, unknown>[] = [];
  bin: ClientMsg[] = [];
  /** 由播放器關閉 */
  closedByPlayer = false;

  constructor(readonly url: string) { FakeSocket.all.push(this); }

  send(d: string | Uint8Array): void {
    if (this.readyState !== 1) throw new Error("send while not open");
    if (typeof d === "string") this.text.push(JSON.parse(d));
    else this.bin.push(decodeClient(d.slice()));
  }
  close(): void {
    if (this.readyState >= 2) return;
    this.readyState = 3;
    this.closedByPlayer = true;
  }

  // ── 測試用 ──
  open(): void { this.readyState = 1; this.onopen?.(); }
  json(m: unknown): void { this.onmessage?.({ data: JSON.stringify(m) }); }
  raw(d: unknown): void { this.onmessage?.({ data: d }); }
  bytes(b: Uint8Array): void { this.raw(b.slice().buffer); }
  video(key: boolean, ts: number, data = new Uint8Array([0, 0, 0, 1, 0x65, 1])): void { this.bytes(videoMsg(key, ts, data)); }
  drop(code = 1006, reason = ""): void { this.readyState = 3; this.onclose?.({ code, reason }); }
  /** 輸入類的訊息（不含探測回覆與關鍵畫格要求） */
  get input(): ClientMsg[] { return this.bin.filter((m) => m.t !== "probe" && m.t !== "keyframe"); }
}
