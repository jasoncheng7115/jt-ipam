/** Cloudflare Access：從外面連到一個名稱要不要先登入（純函式）。顏色與文字在清單、明細、匯出都一樣。 */
import type { CfLogin, CfService, LoginKind } from "@/api/cloudflare";

type Tr = (key: string, params?: Record<string, unknown>) => string;

/** unknown＝token 讀不到 Access，不等於不用登入 */
export type LoginState = LoginKind | "unknown";

export const LOGIN_TONE: Record<LoginState, "success" | "warning" | "error" | "default"> = {
  login: "success", service: "success", partial: "warning", everyone: "warning", bypass: "error",
  dns_only: "error", none: "default", unknown: "default",
};

/** cloudflared 自己檢查登入的服務，不管讀不讀得到 Access 都一定要登入 */
export function serviceLogin(s: CfService): LoginState {
  if (s.login && s.login.kind !== "none") return s.login.kind;
  return s.access_required ? "login" : s.login?.kind ?? "unknown";
}

export const loginText = (state: LoginState, t: Tr) => t(`cf_access.kind_${state}`);

/** 滑過看的說明：這個狀態是什麼意思、哪個應用程式、哪些路徑不一樣 */
export function loginLines(state: LoginState, login: CfLogin | null | undefined, t: Tr): string[] {
  const out = [t(`cf_access.tip_${state}`)];
  if (login?.app) out.push(t("cf_access.app", { name: login.app }));
  for (const p of login?.paths ?? []) out.push(t("cf_access.path", { path: p.path, state: loginText(p.kind, t), app: p.app }));
  return out;
}
