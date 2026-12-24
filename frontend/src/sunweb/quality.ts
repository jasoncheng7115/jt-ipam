/**
 * 畫質、解析度、更新率與使用者偏好（規格 5.3、6.2）。只放不碰畫面、不碰網路的邏輯。
 *
 * - 預設位元率照表，其他解析度依像素數內插；fps 為 30 時乘 0.6（90、120 規格沒有寫，照 60 的值）
 * - 自動：偵測到壅塞時以目前位元率 × 0.6 重連，最低 2000，兩次至少間隔 60 秒、一次觀看最多 2 次，不自動調高
 * - 偏好放在 localStorage 一個鍵裡，讀寫失敗都不影響連線；不含票券、位址或任何輸入內容
 */
import { isCodecName, type CodecName } from "./protocol";

export type Quality = "auto" | "smooth" | "balanced" | "sharp" | "custom";
export type CodecPref = "auto" | CodecName;
export type Resolution = "window" | "720p" | "1080p" | "1440p" | "2160p";
export type ScaleMode = "fit" | "native";
/** 傳送文字的送法；auto 依主機的作業系統決定 */
export type TextMode = "auto" | "unicode" | "keys";

export interface StreamLimits { maxWidth: number; maxHeight: number; maxFps: number; maxBitrateKbps: number }

export const MIN_KBPS = 2_000;
export const MAX_KBPS = 80_000;
export const QUALITIES: readonly Quality[] = ["auto", "smooth", "balanced", "sharp", "custom"];
export const CODEC_PREFS: readonly CodecPref[] = ["auto", "h264", "hevc", "av1"];
export const TEXT_MODES: readonly TextMode[] = ["auto", "unicode", "keys"];
export const FPS_CHOICES: readonly number[] = [30, 60, 90, 120];
export const SENSITIVITY_MIN = 0.25;
export const SENSITIVITY_MAX = 4;

const SIZES: Readonly<Record<Exclude<Resolution, "window">, readonly [number, number]>> = {
  "720p": [1280, 720], "1080p": [1920, 1080], "1440p": [2560, 1440], "2160p": [3840, 2160],
};
export const RESOLUTIONS: readonly Resolution[] = ["window", "720p", "1080p", "1440p", "2160p"];

/** [像素數, h264, hevc 與 av1]；前面補一個原點，比 720p 小的才會按比例變小 */
const RATE_TABLE: readonly (readonly [number, number, number])[] = [
  [0, 0, 0],
  [1280 * 720, 8_000, 5_000],
  [1920 * 1080, 15_000, 10_000],
  [2560 * 1440, 25_000, 16_000],
  [3840 * 2160, 45_000, 30_000],
];
const FACTOR: Readonly<Record<Exclude<Quality, "custom">, number>> = { auto: 1, smooth: 0.5, balanced: 1, sharp: 1.6 };

function clamp(v: number, lo: number, hi: number): number {
  return Math.min(hi, Math.max(lo, v));
}

function tableRate(codec: CodecName, px: number): number {
  const col = codec === "h264" ? 1 : 2;
  // 超出最後一列時沿用最後兩列的斜率
  let i = RATE_TABLE.findIndex((r) => px <= r[0]);
  if (i < 0) i = RATE_TABLE.length - 1;
  i = Math.max(1, i);
  const a = RATE_TABLE[i - 1];
  const b = RATE_TABLE[i];
  return a[col] + (px - a[0]) / (b[0] - a[0]) * (b[col] - a[col]);
}

/** 5.3 的預設位元率（kbps） */
export function baseBitrate(codec: CodecName, w: number, h: number, fps: number): number {
  return clamp(Math.round(tableRate(codec, w * h) * (fps <= 30 ? 0.6 : 1)), MIN_KBPS, MAX_KBPS);
}

/** 依畫質選項算出要求的位元率，不超過核准的上限 */
export function targetBitrate(
  s: Pick<SunPrefs, "quality" | "customKbps">, codec: CodecName, w: number, h: number, fps: number, maxKbps = MAX_KBPS,
): number {
  const want = s.quality === "custom"
    ? s.customKbps
    : tableRate(codec, w * h) * (fps <= 30 ? 0.6 : 1) * FACTOR[s.quality];
  return Math.min(clamp(Math.round(want), MIN_KBPS, MAX_KBPS), maxKbps);
}

const LOWER_FACTOR = 0.6;
const LOWER_GAP_MS = 60_000;
const LOWER_MAX = 2;
/** 調降並重新連線之後，這麼久以內又壅塞就是調降沒有用 */
const LOWER_PROVE_MS = 60_000;

/**
 * 「自動」的調降；使用者按「恢復」才回到預設。
 * 調降之後很快又壅塞，表示瓶頸不是頻寬（多半是電腦解碼或伺服器太忙），再降也只是白白中斷，所以停下來只提示。
 */
export class AutoBitrate {
  private lastAt = Number.NEGATIVE_INFINITY;
  private count = 0;
  private useless = false;
  /** 剛調降，等重新連線之後的第一張畫面 */
  private waiting = false;
  private liveAt: number | null = null;
  /** 目前調降後的位元率；null 表示沒有調降 */
  override: number | null = null;

  /** 判定壅塞時呼叫：可以調降就回傳新的位元率，不可以（只提示）回傳 null */
  lower(now: number, currentKbps: number): number | null {
    if (this.liveAt !== null && now - this.liveAt < LOWER_PROVE_MS) this.useless = true;
    if (this.useless || this.count >= LOWER_MAX || now - this.lastAt < LOWER_GAP_MS || currentKbps <= MIN_KBPS) return null;
    this.lastAt = now;
    this.count++;
    this.waiting = true;
    this.liveAt = null;
    this.override = Math.max(MIN_KBPS, Math.round(currentKbps * LOWER_FACTOR));
    return this.override;
  }

  /** 出現畫面了。只有調降之後的第一次算數，一般的斷線重連不算 */
  live(now: number): void {
    if (this.waiting) this.liveAt = now;
    this.waiting = false;
  }

  /** 使用者按「恢復」或改了畫質。次數與間隔是整次觀看的，不重算 */
  restore(): void {
    this.override = null;
    this.useless = false;
    this.waiting = false;
    this.liveAt = null;
  }

  /** 使用者重新開始一次觀看：次數重算，調降後的位元率照舊 */
  newViewing(): void {
    this.count = 0;
    this.useless = false;
    this.waiting = false;
    this.liveAt = null;
  }
}

/** 使用者按「降低畫質」：往下一個選項；已經是最低的就改用自訂位元率 */
export function lowerQuality(s: Pick<SunPrefs, "quality" | "customKbps">, currentKbps: number): Pick<SunPrefs, "quality" | "customKbps"> {
  if (s.quality === "sharp") return { ...s, quality: "balanced" };
  if (s.quality === "balanced") return { ...s, quality: "smooth" };
  const from = s.quality === "custom" ? s.customKbps : currentKbps;
  return { quality: "custom", customKbps: Math.max(MIN_KBPS, Math.round(from * LOWER_FACTOR)) };
}

// ── 解析度與更新率 ──

export function fpsChoices(limits?: StreamLimits): number[] {
  if (!limits) return [...FPS_CHOICES];
  const out = FPS_CHOICES.filter((f) => f <= limits.maxFps);
  return out.length ? out : [limits.maxFps];
}

export function resolutionChoices(limits?: StreamLimits): Resolution[] {
  return RESOLUTIONS.filter((r) => r === "window" || !limits
    || (SIZES[r][0] <= limits.maxWidth && SIZES[r][1] <= limits.maxHeight));
}

export interface WindowSize { width: number; height: number; dpr: number }

/** 要向主機要求的寬高：取偶數，超過上限時等比縮小 */
export function resolveSize(r: Resolution, win: WindowSize, limits?: StreamLimits): { width: number; height: number } {
  let [w, h] = r === "window" ? [win.width * (win.dpr || 1), win.height * (win.dpr || 1)] : SIZES[r];
  if (!(w >= 2 && h >= 2)) [w, h] = SIZES["1080p"];
  if (limits) {
    const s = Math.min(1, limits.maxWidth / w, limits.maxHeight / h);
    w *= s;
    h *= s;
  }
  // 乘除之後的浮點誤差不要讓 1440 變成 1439.999 再被捨去
  const even = (v: number) => Math.max(2, Math.floor((v + 1e-6) / 2) * 2);
  return { width: even(w), height: even(h) };
}

export function codecLabel(c: CodecPref | null | undefined): string {
  return c === "h264" ? "H.264" : c === "hevc" ? "HEVC" : c === "av1" ? "AV1" : "";
}

// ── 偏好 ──

export interface SunPrefs {
  quality: Quality;
  customKbps: number;
  codec: CodecPref;
  resolution: Resolution;
  fps: number;
  scale: ScaleMode;
  /** 0 到 1 */
  volume: number;
  muted: boolean;
  /** 遊戲滑鼠的靈敏度，0.25 到 4 */
  sensitivity: number;
  localCursor: boolean;
  /** 對調手把的 A/B 與 X/Y */
  swapAB: boolean;
  rumble: boolean;
  showStats: boolean;
  textMode: TextMode;
}

export const DEFAULT_PREFS: Readonly<SunPrefs> = {
  quality: "auto", customKbps: 15_000, codec: "auto", resolution: "1080p", fps: 60, scale: "fit",
  volume: 1, muted: false, sensitivity: 1, localCursor: true, swapAB: false, rumble: true, showStats: false,
  textMode: "auto",
};

export const PREFS_STORAGE_KEY = "jt-ipam.sunweb.prefs";

/**
 * 存的時候一起寫進去，不屬於 SunPrefs。沒有這個欄位的是本地游標還預設關的時候存的：那時每次都把全部欄位寫進去，
 * 分不出是不是使用者自己關的，所以那一欄改用新的預設，其他照舊。
 */
const PREFS_REV = 1;

export function loadPrefs(storage?: Storage | null): SunPrefs {
  const out: SunPrefs = { ...DEFAULT_PREFS };
  try {
    const st = storage === undefined ? globalThis.localStorage : storage;
    const v = JSON.parse(st?.getItem(PREFS_STORAGE_KEY) ?? "null") as Record<string, unknown> | null;
    if (!v || typeof v !== "object") return out;
    if (QUALITIES.includes(v.quality as Quality)) out.quality = v.quality as Quality;
    if (v.codec === "auto" || isCodecName(v.codec)) out.codec = v.codec;
    if (RESOLUTIONS.includes(v.resolution as Resolution)) out.resolution = v.resolution as Resolution;
    if (FPS_CHOICES.includes(v.fps as number)) out.fps = v.fps as number;
    if (v.scale === "fit" || v.scale === "native") out.scale = v.scale;
    if (TEXT_MODES.includes(v.textMode as TextMode)) out.textMode = v.textMode as TextMode;
    const num = (k: "customKbps" | "volume" | "sensitivity", lo: number, hi: number) => {
      const n = v[k];
      if (typeof n === "number" && Number.isFinite(n)) out[k] = clamp(n, lo, hi);
    };
    num("customKbps", MIN_KBPS, MAX_KBPS);
    num("volume", 0, 1);
    num("sensitivity", SENSITIVITY_MIN, SENSITIVITY_MAX);
    for (const k of ["muted", "localCursor", "swapAB", "rumble", "showStats"] as const) {
      if (k === "localCursor" && typeof v.rev !== "number") continue;
      if (typeof v[k] === "boolean") out[k] = v[k];
    }
  } catch { /* 讀不到就用預設值 */ }
  return out;
}

export function savePrefs(p: SunPrefs, storage?: Storage | null): boolean {
  try {
    const st = storage === undefined ? globalThis.localStorage : storage;
    if (!st) return false;
    st.setItem(PREFS_STORAGE_KEY, JSON.stringify({ ...p, rev: PREFS_REV }));
    return true;
  } catch {
    return false;
  }
}
