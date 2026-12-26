import { apiClient } from "@/api/client";
import type { RelayOffer } from "@/utils/relayWs";

export interface SunshineSession {
  session_id: string;
  ticket: string;
  expires_at: string;
  /** 改連轉送節點（relay）時是空的 */
  ws_path: string;
  relay?: RelayOffer | null;
  /** IP 記錄上的作業系統（linux、windows 等）；不知道時是 null */
  host_os: string | null;
  limits?: { width: number; height: number; fps: number; bitrate_kbps: number };
}

/** 換一張一次性票券。每一次連線（含自動重連）都要重新呼叫，request_id 也是新的。 */
export async function createSunshineSession(addressId: string, profileId: string): Promise<SunshineSession> {
  const { data } = await apiClient.post<SunshineSession>(
    `/api/v1/addresses/${addressId}/sunshine/sessions`, { profile: profileId, request_id: requestId() },
  );
  return data;
}

/** ws_path 是同源路徑，依目前頁面的協定與主機組成完整網址。票券不放進網址，連上之後才在第一則訊息送。 */
export function sunshineWsUrl(wsPath: string): string {
  const u = new URL(wsPath, location.href);
  if (u.host !== location.host) throw new Error("ws_path");
  u.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  return u.href;
}

/** crypto.randomUUID 只在安全的連線（HTTPS）有；沒有時自己組，讓錯誤停在「需要 HTTPS」那一步而不是例外 */
function requestId(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const hex = [...b].map((v) => v.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}
