/**
 * 經由轉送節點的連線：票證回應帶 `relay` 時，瀏覽器改連那台節點，票證放在第一則訊息（不進網址）。
 *
 * 連線頁的 CSP 由後端列出啟用中的節點。頁面若是在節點啟用之前就開著，瀏覽器會擋下這次連線，
 * 重新載入一次拿到新的 CSP 就好；重新載入過還是被擋，就是反向代理沒有把連線頁交給後端。
 */
import { i18n } from "@/i18n";

export interface RelayOffer { url: string; name: string }
export interface ConsoleTicket { ticket: string; ws_path?: string; relay?: RelayOffer | null }

export function consoleEndpoint(t: ConsoleTicket, sameOrigin: (path: string, ticket: string) => string):
  { url: string; hello: Record<string, unknown>; relay: string } {
  return t.relay
    ? { url: t.relay.url, hello: { ticket: t.ticket }, relay: t.relay.name }
    : { url: sameOrigin(t.ws_path ?? "", t.ticket), hello: {}, relay: "" };
}

const RELOADED = "jt-relay-reloaded";

/** 這個網址被本頁的 CSP 擋下時呼叫 onBlocked；回傳取消監聽的函式 */
export function watchCsp(url: string, onBlocked: () => void): () => void {
  const origin = new URL(url).origin;
  const on = (e: SecurityPolicyViolationEvent) => {
    if (e.effectiveDirective === "connect-src" && String(e.blockedURI).startsWith(origin)) onBlocked();
  };
  document.addEventListener("securitypolicyviolation", on);
  return () => document.removeEventListener("securitypolicyviolation", on);
}

/** 重新載入一次；一分鐘內已經重新載入過就回 false，由呼叫端說明原因 */
export function reloadOnce(reload: () => void = () => location.reload()): boolean {
  try {
    if (Date.now() - Number(sessionStorage.getItem(RELOADED) || 0) < 60_000) return false;
    sessionStorage.setItem(RELOADED, String(Date.now()));
  } catch { return false; }
  reload();
  return true;
}

export function relayUnreachable(name: string, url: string, blocked: boolean): string {
  const t = (i18n.global as any).t;
  return t(blocked ? "relayNodes.err_blocked" : "relayNodes.err_unreachable", { name, host: new URL(url).host });
}
