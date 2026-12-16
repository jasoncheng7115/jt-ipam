/**
 * 本站 SSL 憑證（直接模式，uvicorn 自己終結 HTTPS）：網頁上傳更換，失敗自動換回（2026-12-15）。
 * nginx 模式不提供：憑證歸 nginx 管，走「憑證管理 → 派送代理」。
 */
import { apiClient } from "@/api/client";

export interface CertSummary {
  fingerprint_sha256: string;
  subject: string;
  issuer: string;
  not_before: string;
  not_after: string;
  days_remaining: number;
  domains: string[];
  chain_len: number;
}

export interface CurrentCert extends CertSummary {
  self_signed: boolean;
  host_covered: boolean;
}

export interface CertWarning { code: string; params: Record<string, unknown> }

export interface PreparedCert extends CertSummary {
  stage_id: string;
  chain_completed: boolean;
  key_type: string;
  host: string;
  warnings: CertWarning[];
}

export interface ApplyStep { at: number; step: string; ok: boolean; detail: string }

export type ApplyPhase =
  | "applying" | "awaiting_confirm" | "rolling_back"
  | "confirmed" | "rolled_back" | "rollback_failed" | "refused";

export interface ApplyStatus {
  id?: string;
  kind?: "apply" | "restore";
  phase?: ApplyPhase;
  reason?: string;
  detail?: string;
  started_at?: number;
  finished_at?: number;
  deadline?: number;
  confirm_seconds?: number;
  requested_by?: string;
  new_fingerprint?: string;
  old_fingerprint?: string;
  steps?: ApplyStep[];
}

export interface ServerCertOverview {
  mode: "nginx" | "direct";
  supported: boolean;
  problem: string | null;
  helper_installed: boolean;
  cert_file: string;
  key_file: string;
  port: number;
  public_host: string;
  current: CurrentCert | null;
  cert_readable: boolean;
  served_fingerprint: string | null;
  status: ApplyStatus;
  pending: { id: string; kind: string; age: number } | null;
  helper_stalled: boolean;
  backups: { name: string; at: number; fingerprint: string }[];
  /** 有一份跟目前不同的舊憑證可以還原 */
  restorable: boolean;
  confirm_choices: number[];
  now: number;
}

const BASE = "/api/v1/system/server-cert";

export async function getServerCert(): Promise<ServerCertOverview> {
  const { data } = await apiClient.get<ServerCertOverview>(BASE, { timeout: 15_000 });
  return data;
}

export interface PrepareInput {
  cert?: File | null; key?: File | null; chain?: File | null; keyPassword?: string;
  pfx?: File | null; pfxPassword?: string;
  certificateId?: string | null;
}

export async function prepareServerCert(p: PrepareInput): Promise<PreparedCert> {
  const fd = new FormData();
  if (p.certificateId) {
    fd.append("certificate_id", p.certificateId);
  } else if (p.pfx) {
    fd.append("pfx_file", p.pfx);
    if (p.pfxPassword) fd.append("pfx_password", p.pfxPassword);
    if (p.chain) fd.append("chain_file", p.chain);
  } else {
    if (p.cert) fd.append("cert_file", p.cert);
    if (p.key) fd.append("key_file", p.key);
    if (p.chain) fd.append("chain_file", p.chain);
    if (p.keyPassword) fd.append("key_password", p.keyPassword);
  }
  const { data } = await apiClient.post<PreparedCert>(`${BASE}/prepare`, fd);
  return data;
}

export async function discardServerCert(stageId: string): Promise<void> {
  await apiClient.delete(`${BASE}/prepare/${stageId}`);
}

export async function applyServerCert(stageId: string, confirmSeconds: number): Promise<{ id: string }> {
  const { data } = await apiClient.post(`${BASE}/apply`, { stage_id: stageId, confirm_seconds: confirmSeconds });
  return data;
}

export async function restoreServerCert(confirmSeconds: number): Promise<{ id: string }> {
  const { data } = await apiClient.post(`${BASE}/restore`, { confirm_seconds: confirmSeconds });
  return data;
}

export async function confirmServerCert(id: string): Promise<void> {
  await apiClient.post(`${BASE}/confirm`, { id });
}

export async function rollbackServerCert(id: string): Promise<void> {
  await apiClient.post(`${BASE}/rollback`, { id });
}

export async function cancelServerCert(): Promise<void> {
  await apiClient.post(`${BASE}/cancel`);
}
