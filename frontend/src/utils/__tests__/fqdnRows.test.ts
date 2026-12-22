import { describe, expect, it } from "vitest";
import type { ExternalDnsName } from "@/api/attackSurface";
import { buildFqdnRows, originText, publishMode, type OpeningLike } from "../fqdnRows";

const open = (o: Partial<OpeningLike>): OpeningLike => ({
  ip: "192.0.2.10", ip_id: "a", registered: true, protocol: "TCP", portText: "443", owner: null, status: "Online",
  online: true, firewall: "fw-1", name: "web", fqdns: [], publicNames: [], ...o });
const ext = (pub: Partial<NonNullable<ExternalDnsName["public"]>> | null, addresses: string[] = []): ExternalDnsName => ({
  status: "proxied", addresses, owners: {}, answers: [], checked_at: null,
  ...(pub ? { public: { server: "cf", zone: "example.com", proxied: false, wildcard: false, tunnel: null, external: null,
                        origin: [], origin_owners: {}, ...pub } } : {}) });

describe("buildFqdnRows", () => {
  it("內部 DNS 與公開 DNS 的同一個名稱合成一列（大小寫、結尾的點不同也算同一個）", () => {
    const rows = buildFqdnRows([open({ fqdns: ["Web.Example.com."], publicNames: [
      { name: "web.example.com", proxied: true, address: "203.0.113.5", ambiguous: true }] })], {}, { withUnmatched: true });
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ fqdn: "web.example.com", targetText: "192.0.2.10", ports: "tcp/443" });
    // 內部 DNS 直接指到這台：不是猜的
    expect(rows[0].targets[0].ambiguous).toBe(false);
  });

  it("一個名稱對到好幾台時全部列出來，不只第一台", () => {
    const n = [{ name: "www.example.com", proxied: false, address: "203.0.113.5", ambiguous: true }];
    const rows = buildFqdnRows([open({ publicNames: n }), open({ ip: "192.0.2.11", ip_id: "b", portText: "80", publicNames: n })],
                               {}, { withUnmatched: true });
    expect(rows[0].targets.map((x) => x.ip)).toEqual(["192.0.2.10", "192.0.2.11"]);
    expect(rows[0].targets.every((x) => x.ambiguous)).toBe(true);
    expect(rows[0].portCount).toBe(2);
  });

  it("公開 DNS 上沒有對到開口的名稱也列；有套用列篩選時不列", () => {
    const names = { "docs.example.com": ext({ external: "example.github.io" }), "in.example.com": ext(null) };
    expect(buildFqdnRows([], names, { withUnmatched: true }).map((r) => r.fqdn)).toEqual(["docs.example.com"]);
    expect(buildFqdnRows([], names, { withUnmatched: false })).toEqual([]);
  });

  it("搜尋吃名稱、來源站與外部位址", () => {
    const names = { "docs.example.com": ext({ external: "example.github.io" }),
                    "app.example.com": ext({ proxied: true, origin: ["203.0.113.9"] }, ["104.16.1.1"]) };
    const find = (search: string) => buildFqdnRows([], names, { withUnmatched: true, search }).map((r) => r.fqdn);
    expect(find("github")).toEqual(["docs.example.com"]);
    expect(find("203.0.113.9")).toEqual(["app.example.com"]);
    expect(find("104.16")).toEqual(["app.example.com"]);
    expect(find("nothing")).toEqual([]);
  });
});

describe("publishMode / originText", () => {
  it("Tunnel 優先於代理；沒有公開 DNS 紀錄＝只在內部", () => {
    expect(publishMode(ext({ proxied: true, tunnel: "c1f0" }))).toBe("tunnel");
    expect(publishMode(ext({ proxied: true, origin: ["203.0.113.9"] }))).toBe("proxied");
    expect(publishMode(ext({ external: "x.example.net" }))).toBe("external");
    expect(publishMode(ext({ origin: ["203.0.113.9"] }))).toBe("direct");
    expect(publishMode(ext(null))).toBe("internal");
    expect(publishMode(undefined)).toBe("internal");
  });
  it("來源站：位址、外部主機名稱、Tunnel", () => {
    expect(originText(ext({ origin: ["203.0.113.9", "203.0.113.10"] }))).toBe("203.0.113.9、203.0.113.10");
    expect(originText(ext({ external: "x.example.net" }))).toBe("x.example.net");
    expect(originText(ext({ tunnel: "c1f0", proxied: true }))).toBe("c1f0");
    expect(originText(undefined)).toBe("");
  });
});
