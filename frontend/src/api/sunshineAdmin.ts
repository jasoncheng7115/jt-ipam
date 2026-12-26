import { apiClient } from "./client";
import type { IPAddress, Paginated } from "@/types";

/**
 * Sunshine 遠端桌面的設定與管理（後端 endpoints/sunshine.py）。
 * 開始連線與播放器在 api/sunshine.ts。
 */
export interface SunshineSettings { enabled: boolean; capacity: number; idle_minutes: number; max_minutes: number; max_fps: number }
export interface SunshineSettingsRead extends SunshineSettings {
  gateway: { installed: boolean; ok: boolean; detail: string | null };
  hosts: number;
  live: number;
}
/** 給使用者看的項目（不含 PC 上的代號） */
export interface SunshineItem { id: string; name: string; note: string; end_mode: "keep" | "quit"; keep_seconds: number }
export interface SunshineApp extends Omit<SunshineItem, "id"> { id?: string | null; app_id: number }
export interface SunshinePrincipal { id: string; name: string; display_name?: string | null }
export interface SunshineCheck {
  gateway: boolean; reachable: boolean; paired: boolean; identity: boolean | null; running: boolean | null;
  version: string | null; apps: { app_id: number; name: string }[]; error: string | null; detail: string | null;
}
export interface SunshineConfig {
  revision: number; enabled: boolean; base_port: number; apps: SunshineApp[];
  max_width: number; max_height: number; max_fps: number; max_bitrate_kbps: number;
  users: SunshinePrincipal[]; groups: SunshinePrincipal[];
  pair_state: "unpaired" | "paired" | "frozen"; frozen_reason: string | null;
  host_name: string | null; host_unique_id: string | null; paired_address: string | null; paired_at: string | null;
  last_check_at: string | null; last_check: SunshineCheck | null;
}
export interface SunshineHost {
  can_connect: boolean; can_manage: boolean; site_enabled: boolean; site_max_fps: number; paired: boolean; host_name: string | null;
  apps: SunshineItem[];
  limits: { width: number; height: number; fps: number; bitrate_kbps: number } | null;
  busy: { mine: boolean; live: boolean; since: string | null; until: string | null; app: string | null;
          user: string | null } | null;
  config: SunshineConfig | null;
}
export interface SunshineHostWrite {
  revision: number; enabled: boolean; base_port: number; apps: SunshineApp[];
  max_width: number; max_height: number; max_fps: number; max_bitrate_kbps: number;
  user_ids: string[]; group_ids: string[];
}
export interface SunshinePairingStarted { pairing_id: string; pin: string; host_name: string; expires_at: string }
export interface SunshinePairing {
  state: "waiting" | "paired" | "failed" | "cancelled"; host_name: string; expires_at: string;
  error: string | null; detail: string | null;
}
export interface SunshineSessionRow {
  id: string; address_id: string | null; address: string; host_name: string | null; username: string; app_name: string;
  end_mode: "keep" | "quit"; status: "connecting" | "active" | "closed" | "failed" | "expired";
  created_at: string; started_at: string | null; ended_at: string | null; end_reason: string | null;
  stream: { codec?: string; width?: number; height?: number; fps?: number; bitrate_kbps?: number } | null;
  stats: { fps?: number; kbps?: number; decode_ms?: number; delay_ms?: number; dropped?: number } | null;
  app_open: boolean; quit_at: string | null; quit_attempts: number; quit_error: string | null; mine: boolean;
}

const host = (id: string) => `/api/v1/addresses/${id}/sunshine`;

export const Sunshine = {
  settings: async () => (await apiClient.get<SunshineSettingsRead>("/api/v1/sunshine/settings")).data,
  saveSettings: async (b: SunshineSettings) =>
    (await apiClient.put<SunshineSettingsRead>("/api/v1/sunshine/settings", b)).data,
  host: async (id: string) => (await apiClient.get<SunshineHost>(host(id))).data,
  saveHost: async (id: string, b: SunshineHostWrite) => (await apiClient.put<SunshineHost>(host(id), b)).data,
  check: async (id: string) => (await apiClient.post<SunshineHost>(`${host(id)}/check`)).data,
  unpair: async (id: string) => (await apiClient.delete<SunshineHost>(`${host(id)}/pairing`)).data,
  principals: async (id: string, q: string) =>
    (await apiClient.get<{ users: SunshinePrincipal[]; groups: SunshinePrincipal[] }>(`${host(id)}/principals`,
                                                                                     { params: { q } })).data,
  startPairing: async (id: string) => (await apiClient.post<SunshinePairingStarted>(`${host(id)}/pairings`)).data,
  pairing: async (id: string) => (await apiClient.get<SunshinePairing>(`/api/v1/sunshine/pairings/${id}`)).data,
  cancelPairing: async (id: string) => { await apiClient.delete(`/api/v1/sunshine/pairings/${id}`); },
  sessions: async (params: { state: "open" | "all"; address_id?: string; page?: number; page_size?: number;
                           sort?: string; order?: "asc" | "desc" }) =>
    (await apiClient.get<Paginated<SunshineSessionRow>>("/api/v1/sunshine/sessions", { params })).data,
  stop: async (id: string, mode: "disconnect" | "quit", reason = "") =>
    (await apiClient.delete<SunshineSessionRow>(`/api/v1/sunshine/sessions/${id}`, { params: { mode, reason } })).data,
};

/** 播放器分頁的網址參數：profile＝核准項目的代號，ip 只用來顯示 */
export function sunshineRoute(a: Pick<IPAddress, "id" | "ip">, profile: string) {
  return { name: "sunshine-console", params: { id: a.id }, query: { profile, ip: String(a.ip).split("/")[0] } };
}
