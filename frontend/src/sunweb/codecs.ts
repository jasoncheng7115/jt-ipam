/**
 * 編碼的選擇（規格 3.1）：各標準的等級上限、WebCodecs 的 codec 字串、從關鍵畫格讀 SPS、偵測瀏覽器解得了哪些。
 *
 * 等級表整理自公開標準：H.264 附錄 A 表 A-1、HEVC 附錄 A 表 A.8／A.9、AV1 附錄 A.3。只看「畫面大小」與「每秒的量」，
 * 不看位元率：我們的上限 80 Mbit/s 對解碼器選擇沒有影響，寫低了會被瀏覽器拒絕，寫高通常沒事。
 */
import type { CodecName } from "./protocol";

/** 「自動」的順序：h264 的硬體解碼最普遍 */
export const CODEC_ORDER: readonly CodecName[] = ["h264", "hevc", "av1"];

/** [level_idc, 每秒巨集區塊上限, 每張巨集區塊上限] */
const H264_LEVELS: readonly (readonly [number, number, number])[] = [
  [10, 1485, 99], [11, 3000, 396], [12, 6000, 396], [13, 11880, 396], [20, 11880, 396], [21, 19800, 792],
  [22, 20250, 1620], [30, 40500, 1620], [31, 108000, 3600], [32, 216000, 5120], [40, 245760, 8192],
  [42, 522240, 8704], [50, 589824, 22080], [51, 983040, 36864], [52, 2073600, 36864],
  [60, 4177920, 139264], [61, 8355840, 139264], [62, 16711680, 139264],
];

/** [等級 × 30, 每張亮度取樣上限, 每秒亮度取樣上限] */
const HEVC_LEVELS: readonly (readonly [number, number, number])[] = [
  [30, 36864, 552960], [60, 122880, 3686400], [63, 245760, 7372800], [90, 552960, 16588800],
  [93, 983040, 33177600], [120, 2228224, 66846720], [123, 2228224, 133693440], [150, 8912896, 267386880],
  [153, 8912896, 534773760], [156, 8912896, 1069547520], [180, 35651584, 1069547520],
  [183, 35651584, 2139095040], [186, 35651584, 4278190080],
];

/** [seq_level_idx, 每張取樣上限, 最大寬, 最大高, 每秒顯示取樣上限] */
const AV1_LEVELS: readonly (readonly [number, number, number, number, number])[] = [
  [0, 147456, 2048, 1152, 4423680], [1, 278784, 2816, 1584, 8363520], [4, 665856, 4352, 2448, 19975680],
  [5, 1065024, 5504, 3096, 31950720], [8, 2359296, 6144, 3456, 70778880], [9, 2359296, 6144, 3456, 141557760],
  [12, 8912896, 8192, 4352, 267386880], [13, 8912896, 8192, 4352, 534773760],
  [14, 8912896, 8192, 4352, 1069547520], [16, 35651584, 16384, 8704, 1069547520],
  [17, 35651584, 16384, 8704, 2139095040], [18, 35651584, 16384, 8704, 4278190080],
  [19, 35651584, 16384, 8704, 4278190080],
];

/** 放得下的最小等級；比表還大就用最高一級，讓瀏覽器自己決定要不要接受 */
export function h264Level(w: number, h: number, fps: number): number {
  const mw = Math.ceil(w / 16);
  const mh = Math.ceil(h / 16);
  const mbs = mw * mh;
  const hit = H264_LEVELS.find(([, perSec, perPic]) =>
    mbs <= perPic && mbs * fps <= perSec && Math.max(mw, mh) <= Math.sqrt(8 * perPic));
  return (hit ?? H264_LEVELS[H264_LEVELS.length - 1])[0];
}

export function hevcLevel(w: number, h: number, fps: number): number {
  // 編碼器以編碼區塊為單位補齊（1080 → 1088）
  const cw = Math.ceil(w / 16) * 16;
  const ch = Math.ceil(h / 16) * 16;
  const px = cw * ch;
  const hit = HEVC_LEVELS.find(([, pic, rate]) =>
    px <= pic && px * fps <= rate && Math.max(cw, ch) <= Math.sqrt(8 * pic));
  return (hit ?? HEVC_LEVELS[HEVC_LEVELS.length - 1])[0];
}

export function av1Level(w: number, h: number, fps: number): number {
  const px = w * h;
  const hit = AV1_LEVELS.find(([, pic, mw, mh, rate]) => px <= pic && w <= mw && h <= mh && px * fps <= rate);
  return (hit ?? AV1_LEVELS[AV1_LEVELS.length - 1])[0];
}

export function codecString(codec: CodecName, w: number, h: number, fps: number): string {
  if (codec === "h264") return `avc1.6400${h264Level(w, h, fps).toString(16).padStart(2, "0")}`;
  if (codec === "hevc") return `hev1.1.6.L${hevcLevel(w, h, fps)}.B0`;
  return `av01.0.${String(av1Level(w, h, fps)).padStart(2, "0")}M.08`;
}

/** 解碼器設定。不帶 description：資料是 Annex B，參數就在關鍵畫格裡（3.1） */
export function decoderConfig(codec: string, w: number, h: number): VideoDecoderConfig {
  return { codec, codedWidth: w, codedHeight: h, optimizeForLatency: true };
}

/** 從 H.264 關鍵畫格（Annex B）的 SPS 取 profile、constraint、level；找不到回傳 null */
export function h264StringFromKeyframe(d: Uint8Array): string | null {
  // 四個 bytes 的起始碼 00 00 00 01 也含有 00 00 01，所以只找三個 bytes 的
  for (let i = 0; i + 6 < d.length; i++) {
    if (d[i] !== 0 || d[i + 1] !== 0 || d[i + 2] !== 1) continue;
    const type = d[i + 3] & 0x1f;
    if (type === 7) {
      return `avc1.${[d[i + 4], d[i + 5], d[i + 6]].map((x) => x.toString(16).padStart(2, "0")).join("")}`;
    }
    // 影像切片之後不會再有參數，不必掃完整張
    if (type === 1 || type === 5) return null;
  }
  return null;
}

/** 這個瀏覽器在這個解析度與更新率下解得了哪些編碼（照 CODEC_ORDER 的順序） */
export async function probeCodecs(w: number, h: number, fps: number): Promise<CodecName[]> {
  if (typeof VideoDecoder === "undefined") return [];
  const ok = await Promise.all(CODEC_ORDER.map(async (c) => {
    try {
      const r = await VideoDecoder.isConfigSupported(decoderConfig(codecString(c, w, h, fps), w, h));
      return r.supported === true;
    } catch {
      return false;
    }
  }));
  return CODEC_ORDER.filter((_, i) => ok[i]);
}

export interface CodecChoice {
  /** 拿來算預設位元率的編碼；null 表示一個都解不了 */
  codec: CodecName | null;
  /** 要放進 start.prefer 的值；自動時沒有 */
  prefer: CodecName | undefined;
  /** 使用者選的編碼這個瀏覽器解不了，已改用自動（畫面要告訴使用者） */
  unsupported: boolean;
}

export function pickCodec(pref: CodecName | "auto", supported: readonly CodecName[]): CodecChoice {
  if (pref !== "auto" && supported.includes(pref)) return { codec: pref, prefer: pref, unsupported: false };
  const codec = CODEC_ORDER.find((c) => supported.includes(c)) ?? null;
  return { codec, prefer: undefined, unsupported: pref !== "auto" && codec !== null };
}
