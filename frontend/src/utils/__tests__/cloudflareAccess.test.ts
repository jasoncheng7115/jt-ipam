import { describe, expect, it } from "vitest";
import type { CfLogin, CfService } from "@/api/cloudflare";
import { LOGIN_TONE, loginLines, serviceLogin } from "@/utils/cloudflareAccess";

const login = (o: Partial<CfLogin> = {}): CfLogin => ({ kind: "login", app: "Wiki", paths: [], ...o });
const svc = (l: CfLogin | null, access_required = false) => ({ login: l, access_required }) as CfService;
const t = (k: string, p?: Record<string, unknown>) => (p ? `${k} ${JSON.stringify(p)}` : k);

describe("serviceLogin", () => {
  it("讀不到 Access 不能說成不用登入", () => {
    expect(serviceLogin(svc(null))).toBe("unknown");
    expect(serviceLogin(svc(login({ kind: "none", app: null })))).toBe("none");
  });
  it("cloudflared 自己檢查登入：就算讀不到或沒有應用程式，也一定要登入", () => {
    expect(serviceLogin(svc(null, true))).toBe("login");
    expect(serviceLogin(svc(login({ kind: "none", app: null }), true))).toBe("login");
  });
  it("有應用程式時照應用程式的結果", () => {
    for (const kind of ["login", "service", "everyone", "bypass", "partial", "dns_only"] as const) {
      expect(serviceLogin(svc(login({ kind }), true))).toBe(kind);
    }
  });
});

describe("LOGIN_TONE", () => {
  it("擋不到人的設定標紅色；沒有設定只是現況，不標成錯誤", () => {
    expect([LOGIN_TONE.bypass, LOGIN_TONE.dns_only]).toEqual(["error", "error"]);
    expect([LOGIN_TONE.none, LOGIN_TONE.unknown]).toEqual(["default", "default"]);
  });
});

describe("loginLines", () => {
  it("說明、應用程式、每個路徑各一行", () => {
    const l = login({ kind: "partial", app: null, paths: [{ path: "/hooks", kind: "bypass", app: "Wiki webhook" }] });
    expect(loginLines("partial", l, t)).toEqual(["cf_access.tip_partial",
      'cf_access.path {"path":"/hooks","state":"cf_access.kind_bypass","app":"Wiki webhook"}']);
    expect(loginLines("login", login(), t)[1]).toContain("Wiki");
    expect(loginLines("unknown", null, t)).toEqual(["cf_access.tip_unknown"]);
  });
});
