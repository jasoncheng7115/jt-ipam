/**
 * 遠端遊戲桌面（Sunshine）播放器：線上格式（規格第 1、2、4 節）。只有純函式與常數，不碰 DOM、不碰網路。
 *
 * 唯一依據是 docs/SPEC_SUNSHINE_PLAYER_zh-TW.md。
 * - text 訊息是 jt-ipam 自己的控制 JSON `{"t": …}`；binary 訊息第 1 個 byte 是頻道編號
 * - 位元組順序是混的，照 4.1 逐欄寫死：控制外層 little-endian、輸入的長度 big-endian、種類碼 little-endian，
 *   滑鼠與滾輪 big-endian、按鍵碼與手把 little-endian
 * - 解析一律不丟例外：看不懂或被截斷的訊息回傳 null，由呼叫端計數後忽略（第 2 節）
 */

export const Channel = { Control: 0x00, Video: 0x01, Audio: 0x02, Probe: 0x10 } as const;

const CTRL_HOST_END = 0x0109;
const CTRL_RUMBLE = 0x010b;
const CTRL_TRIGGER_RUMBLE = 0x5500;
const CTRL_KEYFRAME = 0x0302;
const CTRL_INPUT = 0x0206;

const InputKind = {
  KeyDown: 0x03, KeyUp: 0x04, MouseAbs: 0x05, MouseRel: 0x07, ButtonDown: 0x08, ButtonUp: 0x09,
  Wheel: 0x0a, PadState: 0x0c, Text: 0x17, HWheel: 0x55000001, PadArrival: 0x55000004,
} as const;

/** 4.1：修飾鍵的位元旗標（填的是「這個事件發生後」仍按著的） */
export const Mod = { Shift: 1, Ctrl: 2, Alt: 4, Meta: 8 } as const;
/** 4.1：滑鼠按鍵編號 */
export const Button = { Left: 1, Middle: 2, Right: 3, Back: 4, Forward: 5 } as const;
/** 4.7：手把類型與能力 */
export const GamepadType = { Unknown: 0, Xbox: 1, PlayStation: 2, Nintendo: 3 } as const;
export const GamepadCap = { AnalogTriggers: 1, Rumble: 2, TriggerRumble: 4 } as const;

/** 2.3：主機結束串流的原因碼 */
export const HostEnd = { Normal: 0x80030023, EncoderFailed: 0x800e9403, Protected: 0x800e9302 } as const;

export const MAX_TEXT_BYTES = 32;

export type CodecName = "h264" | "hevc" | "av1";
export type StageName = "check" | "gateway" | "host";
export type EndMode = "keep" | "quit";

export interface AudioParams { sampleRate: number; channels: number; samplesPerFrame: number }

export interface ReadyInfo {
  codec: CodecName;
  width: number;
  height: number;
  fps: number;
  bitrateKbps: number;
  audio: AudioParams | null;
  app: string;
  endMode: EndMode;
  keepSeconds: number;
}

/** 5.4：伺服器這一端每 0.5 秒的量測。時間都是伺服器時鐘的毫秒，起點不明，只能相減 */
export interface TraceInfo {
  span: number;
  /** [線上的時間戳原值, 收到, 交出] */
  frames: [number, number, number][];
  /** [封包數, 最長間隔] */
  audio: [number, number | null];
  rtt: number | null;
  lag: number;
}

export type ServerText =
  | { t: "stage"; stage: StageName }
  | ({ t: "ready" } & ReadyInfo)
  | { t: "rtt"; ms: number; varMs: number }
  | ({ t: "trace" } & TraceInfo)
  | { t: "notice"; code: string; params: Record<string, unknown> }
  | { t: "error"; code: string; params: Record<string, unknown>; detail: string }
  | { t: "ended"; reason: string; resumable: boolean };

export type ServerBinary =
  | { kind: "video"; key: boolean; ts: number; data: Uint8Array }
  | { kind: "audio"; data: Uint8Array }
  | { kind: "probe" }
  | { kind: "hostEnd"; reason: number }
  | { kind: "rumble"; id: number; low: number; high: number }
  | { kind: "triggerRumble"; id: number; left: number; right: number }
  /** 格式正確、只是這個播放器用不到的控制封包（HDR 狀態、燈號等） */
  | { kind: "ignored" };

/** 2.4：探測要在 message 事件裡原樣送回，所以單獨一個最便宜的判斷 */
export function isProbe(buf: ArrayBuffer): boolean {
  return buf.byteLength > 0 && new Uint8Array(buf, 0, 1)[0] === Channel.Probe;
}

/** binary 訊息；不認得的頻道、長度不足的回傳 null。影像與聲音的資料是同一塊緩衝區的視圖，不複製 */
export function parseBinary(buf: ArrayBuffer): ServerBinary | null {
  const n = buf.byteLength;
  if (n < 1) return null;
  const v = new DataView(buf);
  switch (v.getUint8(0)) {
    case Channel.Video:
      return n > 6
        ? { kind: "video", key: v.getUint8(1) === 1, ts: v.getUint32(2, false), data: new Uint8Array(buf, 6) }
        : null;
    case Channel.Audio:
      return n > 1 ? { kind: "audio", data: new Uint8Array(buf, 1) } : null;
    case Channel.Probe:
      return { kind: "probe" };
    case Channel.Control:
      return parseControl(v, n);
    default:
      return null;
  }
}

function parseControl(v: DataView, n: number): ServerBinary | null {
  if (n < 5) return null;
  const type = v.getUint16(1, true);
  const len = v.getUint16(3, true);
  if (n < 5 + len) return null;
  switch (type) {
    case CTRL_HOST_END:
      if (len >= 4) return { kind: "hostEnd", reason: v.getUint32(5, false) };
      return len >= 2 ? { kind: "hostEnd", reason: v.getUint16(5, false) } : null;
    case CTRL_RUMBLE:
      return len >= 10
        ? { kind: "rumble", id: v.getUint16(9, true), low: v.getUint16(11, true), high: v.getUint16(13, true) }
        : null;
    case CTRL_TRIGGER_RUMBLE:
      return len >= 6
        ? { kind: "triggerRumble", id: v.getUint16(5, true), left: v.getUint16(7, true), right: v.getUint16(9, true) }
        : null;
    default:
      return { kind: "ignored" };
  }
}

// ── text 訊息 ──

function num(v: unknown): number {
  return typeof v === "number" && Number.isFinite(v) ? v : 0;
}
function str(v: unknown): string {
  return typeof v === "string" ? v : "";
}
function obj(v: unknown): Record<string, unknown> {
  return v !== null && typeof v === "object" && !Array.isArray(v) ? v as Record<string, unknown> : {};
}
const isMs = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v) && v >= 0;

/** 少了欄位或型別不對就整則不要：半套的數字會讓結論指到錯的地方 */
function parseTrace(m: Record<string, unknown>): TraceInfo | null {
  const { span, frames, audio, rtt, lag } = m;
  if (!isMs(span) || !isMs(lag) || !(rtt === null || isMs(rtt))) return null;
  if (!Array.isArray(audio) || !isMs(audio[0]) || !(audio[1] === null || isMs(audio[1]))) return null;
  if (!Array.isArray(frames)) return null;
  const rows: TraceInfo["frames"] = [];
  for (const f of frames as unknown[]) {
    if (!Array.isArray(f) || !isMs(f[0]) || !isMs(f[1]) || !isMs(f[2])) return null;
    rows.push([f[0], f[1], f[2]]);
  }
  return { span, frames: rows, audio: [audio[0], audio[1]], rtt, lag };
}
export function isCodecName(v: unknown): v is CodecName {
  return v === "h264" || v === "hevc" || v === "av1";
}

/** 1.2：不認得的種類、不是 JSON 的內容回傳 null（忽略，不當成錯誤） */
export function parseText(raw: string): ServerText | null {
  let m: Record<string, unknown>;
  try { m = obj(JSON.parse(raw)); } catch { return null; }
  switch (m.t) {
    case "stage":
      return m.stage === "check" || m.stage === "gateway" || m.stage === "host" ? { t: "stage", stage: m.stage } : null;
    case "ready": {
      if (!isCodecName(m.codec)) return null;
      const a = obj(m.audio);
      const audio = num(a.sample_rate) > 0 && num(a.channels) > 0
        ? { sampleRate: num(a.sample_rate), channels: num(a.channels), samplesPerFrame: num(a.samples_per_frame) }
        : null;
      return {
        t: "ready", codec: m.codec, width: num(m.width), height: num(m.height), fps: num(m.fps),
        bitrateKbps: num(m.bitrate_kbps), audio, app: str(m.app),
        endMode: m.end_mode === "keep" ? "keep" : "quit", keepSeconds: num(m.keep_seconds),
      };
    }
    case "rtt": return { t: "rtt", ms: num(m.ms), varMs: num(m.var_ms) };
    case "trace": { const v = parseTrace(m); return v && { t: "trace", ...v }; }
    case "notice": return { t: "notice", code: str(m.code), params: obj(m.params) };
    case "error": return { t: "error", code: str(m.code), params: obj(m.params), detail: str(m.detail) };
    case "ended": return { t: "ended", reason: str(m.reason), resumable: m.resumable === true };
    default: return null;
  }
}

export interface StartOptions {
  ticket: string;
  width: number;
  height: number;
  fps: number;
  bitrateKbps: number;
  codecs: CodecName[];
  /** 使用者指定的編碼；「自動」不帶 */
  prefer?: CodecName;
}

/** 1.1：連上之後的第一則訊息 */
export function startMessage(o: StartOptions): string {
  return JSON.stringify({
    t: "start", ticket: o.ticket, width: Math.round(o.width), height: Math.round(o.height), fps: Math.round(o.fps),
    bitrate_kbps: Math.round(o.bitrateKbps), codecs: o.codecs, ...(o.prefer ? { prefer: o.prefer } : {}),
  });
}

export interface StatsSummary { fps: number; decodeMs: number; delayMs: number; dropped: number; kbps: number }

/** 1.3：只有這五個數字，不含任何畫面、聲音、按鍵或文字內容 */
export function statsMessage(s: StatsSummary): string {
  const whole = (v: number) => Math.max(0, Math.round(Number.isFinite(v) ? v : 0));
  const one = (v: number) => Math.max(0, Math.round((Number.isFinite(v) ? v : 0) * 10) / 10);
  return JSON.stringify({
    t: "stats", fps: whole(s.fps), decode_ms: one(s.decodeMs), delay_ms: one(s.delayMs),
    dropped: whole(s.dropped), kbps: whole(s.kbps),
  });
}

// ── 播放器 → 主機 ──

type Bytes = Uint8Array;

/** 2.3：要求關鍵畫格 */
export function buildKeyframeRequest(): Bytes {
  const out = new Uint8Array(7);
  const v = new DataView(out.buffer);
  v.setUint16(1, CTRL_KEYFRAME, true);
  v.setUint16(3, 2, true);
  return out;
}

const HEAD = 13;

/** 4.1 的外層：頻道、控制型別與長度（LE）、輸入長度（BE）、種類碼（LE）；資料由呼叫端從位移 13 開始寫 */
function input(kind: number, size: number): { out: Bytes; v: DataView } {
  const out = new Uint8Array(HEAD + size);
  const v = new DataView(out.buffer);
  v.setUint16(1, CTRL_INPUT, true);
  v.setUint16(3, 8 + size, true);
  v.setUint32(5, 4 + size, false);
  v.setUint32(9, kind, true);
  return { out, v };
}

/** 夾在有號 16 位元內：直接截斷的話，一次很大的位移會變成往反方向 */
function i16(n: number): number {
  return Math.max(-32768, Math.min(32767, Math.round(n)));
}

export function buildKey(vk: number, down: boolean, mods: number): Bytes {
  const { out, v } = input(down ? InputKind.KeyDown : InputKind.KeyUp, 6);
  v.setUint16(HEAD + 1, vk, true);
  v.setUint8(HEAD + 3, mods);
  return out;
}

export function buildAbsMouse(x: number, y: number, refW: number, refH: number): Bytes {
  const { out, v } = input(InputKind.MouseAbs, 10);
  v.setInt16(HEAD, i16(x), false);
  v.setInt16(HEAD + 2, i16(y), false);
  v.setInt16(HEAD + 6, i16(refW), false);
  v.setInt16(HEAD + 8, i16(refH), false);
  return out;
}

export function buildRelMouse(dx: number, dy: number): Bytes {
  const { out, v } = input(InputKind.MouseRel, 4);
  v.setInt16(HEAD, i16(dx), false);
  v.setInt16(HEAD + 2, i16(dy), false);
  return out;
}

export function buildMouseButton(button: number, down: boolean): Bytes {
  const { out, v } = input(down ? InputKind.ButtonDown : InputKind.ButtonUp, 1);
  v.setUint8(HEAD, button);
  return out;
}

export function buildWheel(amount: number): Bytes {
  const { out, v } = input(InputKind.Wheel, 6);
  v.setInt16(HEAD, i16(amount), false);
  v.setInt16(HEAD + 2, i16(amount), false);
  return out;
}

export function buildHWheel(amount: number): Bytes {
  const { out, v } = input(InputKind.HWheel, 2);
  v.setInt16(HEAD, i16(amount), false);
  return out;
}

/** 4.6：一則最多 32 bytes；切段在 text.ts，這裡只擋住呼叫端的錯誤 */
export function buildText(utf8: Uint8Array): Bytes {
  if (utf8.length < 1 || utf8.length > MAX_TEXT_BYTES) throw new RangeError(`text chunk ${utf8.length} bytes`);
  const { out } = input(InputKind.Text, utf8.length);
  out.set(utf8, HEAD);
  return out;
}

export interface PadArrival { id: number; type: number; caps: number; buttons: number }

export function buildGamepadArrival(a: PadArrival): Bytes {
  const { out, v } = input(InputKind.PadArrival, 8);
  v.setUint8(HEAD, a.id);
  v.setUint8(HEAD + 1, a.type);
  v.setUint16(HEAD + 2, a.caps, true);
  v.setUint32(HEAD + 4, a.buttons, true);
  return out;
}

export interface PadReport {
  id: number;
  /** 目前接著的所有手把（第 0 支是 1，第 1 支是 2） */
  mask: number;
  buttons: number;
  lt: number;
  rt: number;
  lx: number;
  ly: number;
  rx: number;
  ry: number;
}

export function buildGamepadState(s: PadReport): Bytes {
  const { out, v } = input(InputKind.PadState, 26);
  let at = HEAD;
  const u16 = (n: number) => { v.setUint16(at, n & 0xffff, true); at += 2; };
  const s16 = (n: number) => { v.setInt16(at, i16(n), true); at += 2; };
  u16(0x001a);
  u16(s.id);
  u16(s.mask);
  u16(0x0014);
  u16(s.buttons);
  v.setUint8(at++, s.lt);
  v.setUint8(at++, s.rt);
  s16(s.lx); s16(s.ly); s16(s.rx); s16(s.ry);
  u16(0x009c);
  u16(s.buttons >>> 16);
  u16(0x0055);
  return out;
}
