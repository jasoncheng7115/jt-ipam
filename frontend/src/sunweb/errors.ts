/**
 * 錯誤代碼（規格第 7 節）：哪些可以自動重連、主機結束的原因碼怎麼對應。文字在 i18n 的 errors.sun_*。
 */
import { HostEnd } from "./protocol";

export interface SunError {
  code: string;
  params: Record<string, unknown>;
  /** 底層原文，一律當純文字顯示 */
  detail: string;
}

/** 代碼 → 是否自動重連 */
const RETRY: Readonly<Record<string, boolean>> = {
  sun_not_permitted: false,
  sun_ticket_invalid: true,        // 換新票券，只一次（reconnect.ts）
  sun_busy: false,
  sun_capacity: false,
  sun_not_paired: false,
  sun_host_unreachable: true,
  sun_not_running: true,           // PC 連得到，但 Sunshine 沒有在執行或還在啟動
  sun_gateway_unavailable: true,
  sun_start_failed: false,
  sun_protocol: false,
  sun_host_ended: false,
  sun_encoder_failed: true,
  sun_protected_content: false,
  sun_no_decoder: false,
  sun_decode_failed: false,
  sun_first_frame_timeout: true,
  sun_disconnected: true,
};

export const SUN_ERROR_CODES: readonly string[] = Object.keys(RETRY);

/** 不認得的代碼不重連：不知道原因時重試只會一直碰壁 */
export function isRetryable(code: string): boolean {
  return RETRY[code] === true;
}

export function sunError(code: string, detail = "", params: Record<string, unknown> = {}): SunError {
  return { code, detail, params };
}

/** 2.3：0x0109 的原因碼。不認得的附上十六進位原文 */
export function hostEndError(reason: number): SunError {
  if (reason === HostEnd.EncoderFailed) return sunError("sun_encoder_failed");
  if (reason === HostEnd.Protected) return sunError("sun_protected_content");
  if (reason === HostEnd.Normal) return sunError("sun_host_ended");
  return sunError("sun_host_ended", `0x${(reason >>> 0).toString(16).padStart(8, "0")}`);
}
