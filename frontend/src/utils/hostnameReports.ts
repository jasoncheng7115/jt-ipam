import type { HostnameReport, ReverseDns } from "@/api/hostname";
import { sourceLabel } from "./sourceLabel";

type T = (key: string, params?: Record<string, unknown>) => string;

/** 回報者的顯示名稱：代理／整合的名字；升級前的舊資料、已刪除的那台不拿 id 去猜 */
export function reporterLabel(t: T, r: HostnameReport): string {
  const base = r.label
    ?? (r.kind === "legacy" ? t("hostnameSrc.reporter_legacy") : t("hostnameSrc.reporter_unknown"));
  return r.detail ? `${base} (${r.detail})` : base;
}

/** 比對用的短名：NetBIOS 給 FILESRV01、DNS 給 filesrv01.example.com，兩者算同一個名字 */
export function shortName(n: string | null | undefined): string {
  return (n ?? "").trim().toLowerCase().split(".")[0];
}

/** 名字是否和目前採用的不同（大小寫、FQDN 與短名的差別不算） */
export function differsFrom(name: string, effective: string | null | undefined): boolean {
  return !!effective && shortName(name) !== shortName(effective);
}

/** 距今幾天（整天，無效時間回 0） */
export function daysSince(iso: string | null | undefined, now: number = Date.now()): number {
  const ts = iso ? Date.parse(iso) : NaN;
  return Number.isFinite(ts) ? Math.max(0, Math.floor((now - ts) / 86_400_000)) : 0;
}

/** 主機名稱來源的叫法：同一台掃描代理會用三種方法查名字（反解、NetBIOS、mDNS），要說得出是哪一種 */
export function hostnameSourceLabel(t: T, source: string): string {
  return source === "scanner" ? t("hostnameSrc.src.scanner") : sourceLabel(t, source);
}

/** 反解名稱對不上的原因，連同那筆紀錄在哪台 DNS（後端 services/reverse_dns.py 判斷） */
export function ptrProblemText(t: T, code: string, params: Record<string, unknown>): string {
  const text = t(`investigate.conflict_${code}`, params);
  if (!params.servers) return text;
  return `${text}${text.endsWith("。") ? "" : " "}${t("hostnameSrc.ptr_where", params)}`;   // 中文、日文的句子之間不空格
}

export function reverseDnsProblem(t: T, name: string, r: ReverseDns | undefined): string {
  if (!r?.problem) return "";
  return ptrProblemText(t, `ptr_${r.problem}`, { name: name.replace(/\.$/, ""), ptr: r.ptr,
    servers: r.servers.join(", "), ips: r.forward_ips.join(", "), now: r.now.join(", ") });
}
