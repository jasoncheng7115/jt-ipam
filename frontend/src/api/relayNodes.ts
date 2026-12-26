import { apiClient } from "./client";

/** 轉送節點（後端 endpoints/relay_nodes.py）：RDP、VNC、Sunshine 改由別台主機處理 */
export type RelayKind = "rdp" | "vnc" | "sunshine";
export interface RelayScope { object_type: "section" | "subnet"; object_id: string; label?: string | null }
export interface RelayCheck { key: string; ok: boolean; code: string; params: Record<string, string> }
export interface RelayNodeInput {
  name: string; description: string | null; public_url: string; kinds: RelayKind[]; max_sessions: number;
  priority: number; all_subnets: boolean; scopes: RelayScope[]; tls_source: "managed" | "file" | "self_signed";
  certificate_id: string | null;
}
export interface RelayNode extends RelayNodeInput {
  id: string; enabled: boolean; certificate_name: string | null; registered: boolean; enroll_expires_at: string | null;
  online: boolean; version: string | null; server_version: string | null; tls_mode: string | null;
  last_seen_at: string | null; last_source_ip: string | null; verified_at: string | null; active_sessions: number;
  checks: RelayCheck[]; created_at: string; updated_at: string;
  status: { system?: { hostname?: string; os?: string; cpus?: number | null; cpu_percent?: number | null; memory_percent?: number | null };
            cert?: { not_after?: string; names?: string[]; issuer?: string } } | null;
}
export interface RelaySession {
  id: string; node_id: string | null; node_name: string; kind: RelayKind; username: string; address_id: string | null;
  address: string; client_ip: string | null; status: string; stop_reason: string | null; started_at: string;
  ended_at: string | null; reason: string | null; stats: { bytes_to_browser?: number; bytes_to_target?: number } | null;
}
export type RelayFallback = "main" | "refuse";

const base = "/api/v1/relay-nodes";
export const Relay = {
  list: async () => (await apiClient.get<{ items: RelayNode[]; settings: { fallback: RelayFallback } }>(base)).data,
  create: async (p: RelayNodeInput) => (await apiClient.post<RelayNode & { enroll_code: string }>(base, p)).data,
  update: async (id: string, p: Partial<RelayNodeInput> & { enabled?: boolean }) =>
    (await apiClient.patch<RelayNode>(`${base}/${id}`, p)).data,
  remove: async (id: string) => { await apiClient.delete(`${base}/${id}`); },
  code: async (id: string) => (await apiClient.post<RelayNode & { enroll_code: string }>(`${base}/${id}/enroll-code`)).data,
  startTest: async (id: string) => (await apiClient.post<{ ticket: string; url: string; page: string }>(`${base}/${id}/test`)).data,
  finishTest: async (id: string, answer: string) =>
    (await apiClient.post<RelayNode>(`${base}/${id}/test/result`, { answer })).data,
  setFallback: async (fallback: RelayFallback) => { await apiClient.put(`${base}/settings`, { fallback }); },
  sessions: async (live: boolean) => (await apiClient.get<RelaySession[]>(`${base}/sessions`, { params: { live } })).data,
  stop: async (id: string) => { await apiClient.post(`${base}/sessions/${id}/stop`); },
  stopAll: async (id: string) => { await apiClient.post(`${base}/${id}/stop-sessions`); },
};
