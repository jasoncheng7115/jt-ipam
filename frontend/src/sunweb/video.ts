/**
 * 影像解碼（規格 3.2），用瀏覽器的 WebCodecs。
 *
 * - 開始時、重新設定後、解碼出錯後：丟掉非關鍵畫格，直到收到關鍵畫格。主機平常不會定期送，所以要主動要求
 * - 落後（decodeQueueSize 超過 5）：丟到下一個關鍵畫格並要求一張。不為了平順而排隊
 * - 要求關鍵畫格最多每秒一次；要求之後遲遲沒來，由 tick() 補要
 * - 解碼器出錯就重建，10 秒內 5 次就放棄
 * - 解出來的 VideoFrame 交給 sink.frame 之後由對方負責 close()；沒有交出去的這裡一定關掉
 */
import { codecString, decoderConfig, h264StringFromKeyframe } from "./codecs";
import type { CodecName } from "./protocol";

const BACKLOG_LIMIT = 5;
const KEYFRAME_GAP_MS = 1000;
const ERROR_LIMIT = 5;
const ERROR_WINDOW_MS = 10_000;

export interface VideoSetup { codec: CodecName; width: number; height: number; fps: number }

export interface VideoSink {
  /** 新的一張畫面，呼叫端用完要 close */
  frame(frame: VideoFrame): void;
  /** 送出 0x0302 */
  requestKeyframe(): void;
  /** 連續解碼失敗，不再嘗試 */
  failed(): void;
  /** 一張的解碼時間（毫秒） */
  decoded?(ms: number): void;
}

export class VideoPipeline {
  private decoder: VideoDecoder | null = null;
  private codec: string;
  private needKey = true;
  private lastRequest = Number.NEGATIVE_INFINITY;
  private errors: number[] = [];
  private closed = false;
  /** timestamp → 呼叫 decode() 的時間 */
  private readonly started = new Map<number, number>();
  /** 這條管線自己丟掉的畫格數（5.1） */
  dropped = 0;

  constructor(
    private readonly setup: VideoSetup,
    private readonly sink: VideoSink,
    private readonly now: () => number = () => performance.now(),
  ) {
    this.codec = codecString(setup.codec, setup.width, setup.height, setup.fps);
  }

  /** 一個完整的畫格。us 是還原過的連續時間（2.1） */
  push(key: boolean, us: number, data: Uint8Array): void {
    if (this.closed) return;
    if (!key) {
      if (this.needKey) { this.drop(); return; }
      if ((this.decoder?.decodeQueueSize ?? 0) > BACKLOG_LIMIT) {
        this.needKey = true;
        this.drop();
        return;
      }
    } else if (!this.prepareForKey(data)) {
      return;
    }
    this.started.set(us, this.now());
    try {
      this.decoder!.decode(new EncodedVideoChunk({ type: key ? "key" : "delta", timestamp: us, data }));
      if (key) this.needKey = false;
    } catch {
      this.fail(this.decoder);
    }
  }

  /** 每秒呼叫一次左右：還在等關鍵畫格就再要一次（畫面靜止時不會有下一則訊息來觸發） */
  tick(): void {
    if (!this.closed && this.needKey && this.lastRequest !== Number.NEGATIVE_INFINITY) this.ask();
  }

  close(): void {
    this.closed = true;
    this.discardDecoder();
  }

  private drop(): void {
    this.dropped++;
    this.ask();
  }

  private ask(): void {
    const t = this.now();
    if (t - this.lastRequest < KEYFRAME_GAP_MS) return;
    this.lastRequest = t;
    this.sink.requestKeyframe();
  }

  /** 關鍵畫格要送進解碼器之前：沒有解碼器就建、SPS 變了就重新設定、還在排隊就清掉舊的 */
  private prepareForKey(data: Uint8Array): boolean {
    const wanted = (this.setup.codec === "h264" && h264StringFromKeyframe(data)) || this.codec;
    try {
      if (!this.decoder) {
        this.decoder = this.create();
        this.decoder.configure(this.config(wanted));
      } else if (this.decoder.decodeQueueSize > BACKLOG_LIMIT) {
        this.dropped += this.decoder.decodeQueueSize;
        this.decoder.reset();
        this.started.clear();
        this.decoder.configure(this.config(wanted));
      } else if (wanted !== this.codec) {
        this.decoder.configure(this.config(wanted));
      }
      this.codec = wanted;
      return true;
    } catch {
      this.fail(this.decoder);
      return false;
    }
  }

  private config(codec: string): VideoDecoderConfig {
    return decoderConfig(codec, this.setup.width, this.setup.height);
  }

  private create(): VideoDecoder {
    const dec: VideoDecoder = new VideoDecoder({
      output: (frame) => {
        const t0 = this.started.get(frame.timestamp);
        this.started.delete(frame.timestamp);
        // 已經換掉的解碼器還可能吐出最後幾張：不要讓舊畫面蓋過新的
        if (this.closed || dec !== this.decoder) { frame.close(); return; }
        if (t0 !== undefined) this.sink.decoded?.(this.now() - t0);
        this.sink.frame(frame);
      },
      error: () => this.fail(dec),
    });
    return dec;
  }

  private fail(dec: VideoDecoder | null): void {
    if (this.closed || dec !== this.decoder) return;
    this.discardDecoder();
    this.needKey = true;
    const t = this.now();
    this.errors = this.errors.filter((e) => t - e < ERROR_WINDOW_MS);
    this.errors.push(t);
    if (this.errors.length >= ERROR_LIMIT) {
      this.closed = true;
      this.sink.failed();
      return;
    }
    this.ask();
  }

  private discardDecoder(): void {
    const dec = this.decoder;
    this.decoder = null;
    this.started.clear();
    try {
      if (dec && dec.state !== "closed") dec.close();
    } catch { /* 已經關了 */ }
  }
}
