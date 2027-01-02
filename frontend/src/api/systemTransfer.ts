import type { AxiosProgressEvent } from "axios";
import { apiClient } from "@/api/client";
import type { ServerMessage } from "@/utils/wsError";

// 全系統匯出／匯入（跨機搬移）。路徑帶 /api/v1 前綴（baseURL 為 /）。

export interface TransferSchema {
  scopes: string[];
  default_scope: string[];
  counts: Record<string, number>;
  schema_version: string | null;
  app_version: string;
}

export interface AnalyzeResult {
  token: string;
  metadata: {
    format_version: number | null;
    app_version: string | null;
    schema_version: string | null;
    scope: string[];
    exported_at: string | null;
    encrypted: boolean;
  };
  target_schema_version: string | null;
  counts: Record<string, number>;
  central_secrets: number;
  warnings: ServerMessage[];
}

export interface TableCount {
  inserted: number;
  updated: number;
  skipped: number;
  errored: number;
  errors?: string[];
}

export interface ImportReport {
  mode: string;
  dry_run: boolean;
  tables: Record<string, TableCount>;
  central_secrets?: TableCount;
  /** 匯入時先留空、事後補回的往後指外鍵（devices.primary_ip_id 這類） */
  deferred_refs?: { fixed: number; total: number; errors?: string[] };
  /** 取代模式清不掉的表與原因 */
  not_cleared?: string[];
  /** 資料已經匯入，但這次匯入沒有寫進稽核記錄 */
  audit_missing?: boolean;
}

export async function getTransferSchema(): Promise<TransferSchema> {
  const { data } = await apiClient.get<TransferSchema>("/api/v1/system/transfer/schema");
  return data;
}

export async function startExport(scope: string[], passphrase: string): Promise<{ task_id: string }> {
  const { data } = await apiClient.post("/api/v1/system/transfer/export", { scope, passphrase });
  return data;
}

// 預覽要整份解密、逐筆比對；跟 nginx 那一段的等待時間相同
const APPLY_TIMEOUT_MS = 600_000;
// 傳輸中多久沒有任何進展就當成斷了
const STALL_MS = 120_000;

/** 傳輸停住了（不是使用者取消） */
export class TransferStalled extends Error {}

/**
 * 匯出檔可以到 512 MB：傳多久看線路，不能套用全域的 15 秒（逾時計的是整個傳輸，不是等待）。
 * 改成看進展：還在動就一直等，兩分鐘沒有動靜才放棄；`waitMs` 是傳完之後等伺服器處理的時間。
 */
async function whileMoving<T>(signal: AbortSignal | undefined, waitMs: number, send: (c: { signal: AbortSignal; timeout: number; onUploadProgress: (e: AxiosProgressEvent) => void; onDownloadProgress: () => void }) => Promise<T>): Promise<T> {
  const ctl = new AbortController(), stop = () => ctl.abort();
  let timer: ReturnType<typeof setTimeout> | undefined, stalled = false;
  const arm = (ms: number) => { clearTimeout(timer); timer = setTimeout(() => { stalled = true; stop(); }, ms); };
  if (signal?.aborted) stop();
  signal?.addEventListener("abort", stop);
  arm(STALL_MS);
  try {
    return await send({ signal: ctl.signal, timeout: 0, onUploadProgress: (e) => arm(e.total && e.loaded >= e.total ? waitMs : STALL_MS), onDownloadProgress: () => arm(STALL_MS) });
  } catch (e) {
    if (stalled) throw new TransferStalled();
    throw e;
  } finally { clearTimeout(timer); signal?.removeEventListener("abort", stop); }
}

export async function downloadExport(taskId: string, signal?: AbortSignal): Promise<Blob> {
  const { data } = await whileMoving(signal, STALL_MS, (c) => apiClient.get(`/api/v1/system/transfer/export/${taskId}/download`, { responseType: "blob", ...c }));
  return data as Blob;
}

export async function analyzeImport(file: Blob, passphrase: string, signal?: AbortSignal): Promise<AnalyzeResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("passphrase", passphrase);
  const { data } = await whileMoving(signal, APPLY_TIMEOUT_MS, (c) => apiClient.post<AnalyzeResult>("/api/v1/system/transfer/import/analyze", form, {
    headers: { "Content-Type": "multipart/form-data" }, ...c,
  }));
  return data;
}

export async function applyImport(
  token: string,
  passphrase: string,
  mode: "merge" | "replace",
  dryRun: boolean,
): Promise<{ dry_run: boolean; report?: ImportReport; task_id?: string; status?: string }> {
  const { data } = await apiClient.post("/api/v1/system/transfer/import/apply", {
    token,
    passphrase,
    mode,
    dry_run: dryRun,
  }, { timeout: APPLY_TIMEOUT_MS });
  return data;
}
