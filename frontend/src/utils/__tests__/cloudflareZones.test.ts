import { describe, expect, it } from "vitest";
import type { CfTunnel, CfZone, CfZoneFeature, DnsChange } from "@/api/cloudflare";
import { changeGrid, changeName, daysLeft, featureNotice, filterZones, missingZoneParts, oldTls, proxyChanged, sslText, stateText,
         tunnelGrid, zoneGrid, zoneWarnings } from "@/utils/cloudflareZones";

const t = (k: string, p?: Record<string, unknown>) => (k === "cf_tunnel.list_sep" ? ", " : p ? `${k}:${Object.values(p).join("|")}` : k);
const zone = (o: Partial<CfZone> = {}): CfZone => ({
  zone: "example.com", server: "Cloudflare", ssl_mode: "strict", min_tls_version: "1.2", always_use_https: true, settings_at: "x", certs_at: "x",
  certs: [], names: 3, origin_names: 2, expires_at: null, expiring: [], uncovered: [], ...o });
const change = (o: Partial<DnsChange> = {}): DnsChange => ({
  id: "1", at: "2026-01-01T00:00:00Z", server: "Cloudflare", zone: "example.com", name: "www.example.com", type: "A", change: "changed",
  before: { values: ["198.51.100.1"], proxied: true }, after: { values: ["198.51.100.2"], proxied: true }, ...o });

describe("zoneWarnings", () => {
  it("加密模式讀不到不能當成沒有加密；沒有名稱連到來源站時也不必提醒", () => {
    expect(zoneWarnings(zone())).toEqual([]);
    expect(zoneWarnings(zone({ ssl_mode: null }))).toEqual([]);
    expect(zoneWarnings(zone({ ssl_mode: "flexible", origin_names: 0 }))).toEqual([]);
    expect(zoneWarnings(zone({ ssl_mode: "flexible" }))).toEqual(["plaintext"]);
    expect(zoneWarnings(zone({ ssl_mode: "off", origin_names: 0 }))).toEqual(["off"]);
    expect(zoneWarnings(zone({ ssl_mode: "off", names: 0, origin_names: 0 }))).toEqual([]);
  });
  it("沒有憑證與快到期的名稱都要標", () => {
    expect(zoneWarnings(zone({ uncovered: ["a.b.example.com"], expiring: ["www.example.com"] }))).toEqual(["uncovered", "expiring"]);
  });
  it("舊的 TLS 版本", () => {
    expect([null, "1.0", "1.1", "1.2", "1.3"].map((v) => oldTls(zone({ min_tls_version: v })))).toEqual([false, true, true, false, false]);
  });
  it("不認得的加密模式照原文顯示，讀不到才說不知道", () => {
    expect(sslText(zone({ ssl_mode: "brand_new" }), t)).toBe("brand_new");
    expect(sslText(zone({ ssl_mode: null }), t)).toBe("cf_tunnel.unknown");
    expect(sslText(zone(), t)).toBe("cf_zone.ssl_strict");
  });
  it("到期天數往下取整，過期是負數", () => {
    const now = Date.parse("2026-01-10T12:00:00Z");
    expect(daysLeft("2026-01-20T00:00:00Z", now)).toBe(9);
    expect(daysLeft("2026-01-10T11:00:00Z", now)).toBe(-1);
  });
});

describe("filterZones", () => {
  it("網域、有問題的名稱、憑證涵蓋的名稱與簽發單位都找得到", () => {
    const list = [zone({ uncovered: ["a.b.example.com"], certs: [{ type: "universal", status: "active", hosts: ["*.example.com"], issuer: "GoogleTrust", expires_at: null }] }),
                  zone({ zone: "other.test" })];
    for (const q of ["A.B.", "googletrust", "*.example", "example.com"]) expect(filterZones(list, q).map((z) => z.zone)).toEqual(["example.com"]);
    expect(filterZones(list, " ")).toHaveLength(2);
  });
});

describe("讀不到的說明", () => {
  const f = (o: Partial<CfZoneFeature>): CfZoneFeature => ({ ok: true, ...o });
  it("只缺一項權限時要講得出是哪一項", () => {
    expect(missingZoneParts(f({ denied_zones: 2, settings: true, certs: false }))).toEqual(["certs"]);
    expect(missingZoneParts(f({ denied_zones: 0, settings: true, certs: false }))).toEqual([]);
  });
  it("還沒同步、沒有權限、別的原因、部分帳號、部分失敗要分開講；正常就不說", () => {
    expect(featureNotice("CF", null, ", ")?.key).toBe("not_synced");
    expect(featureNotice("CF", { ok: false, code: "cloudflare_denied" }, ", ")?.key).toBe("denied");
    expect(featureNotice("CF", { ok: false, code: "cloudflare_rate_limited" }, ", ")).toMatchObject({ key: "reason", code: "cloudflare_rate_limited" });
    expect(featureNotice("CF", { ok: true, denied_accounts: ["A", "B"] }, ", ")?.params.accounts).toBe("A, B");
    expect(featureNotice("CF", { ok: true, problems: [{ what: "x", code: "y" }] }, ", ")?.key).toBe("partial");
    expect(featureNotice("CF", { ok: true, problems: [] }, ", ")).toBeNull();
  });
});

describe("DNS 異動", () => {
  it("只有代理狀態真的變了才說", () => {
    expect(proxyChanged(change())).toBeNull();
    expect(proxyChanged(change({ after: { values: ["198.51.100.1"], proxied: false } }))).toBe("off");
    expect(proxyChanged(change({ before: { values: ["198.51.100.1"], proxied: false } }))).toBe("on");
    expect(proxyChanged(change({ change: "added", before: null }))).toBeNull();
  });
  it("整個網域移除時講紀錄數，不列成一筆紀錄", () => {
    const z = change({ type: "ZONE", name: "example.com", change: "removed", before: { records: 12 }, after: null });
    expect(changeName(z, t)).toBe("cf_changes.whole_zone:example.com");
    expect([stateText(z.before, t), stateText(z.after, t)]).toEqual(["cf_changes.records:12", ""]);
    expect(changeGrid([z], t, String).rows[0][3]).toBe("");
  });
  it("列不下的值講還有幾個", () => {
    expect(stateText({ values: ["a", "b"], more: 3 }, t)).toBe("a, b, cf_changes.more:3");
  });
});

describe("匯出", () => {
  it("欄數與每一列的格數一樣；有問題的名稱完整列出", () => {
    const z = zoneGrid([zone({ uncovered: ["a.b.example.com", "c.d.example.com"], always_use_https: null })], t, String);
    expect(z.rows[0]).toHaveLength(z.cols.length);
    expect(z.rows[0]).toContain("a.b.example.com, c.d.example.com");
    const c = changeGrid([change({ after: { values: ["198.51.100.2"], proxied: false } })], t, String);
    expect(c.rows[0]).toHaveLength(c.cols.length);
    expect(c.rows[0]).toContain("cf_changes.proxy_off");
  });
  it("沒有服務的 tunnel 也留一列；讀不到設定時不能看起來像沒有服務", () => {
    const base = { name: "hq", status: "healthy", server: "CF", host: null, services: [] } as unknown as CfTunnel;
    const g = tunnelGrid([{ ...base, config_ok: true }, { ...base, config_ok: false }], t);
    expect(g.rows.map((r) => r.length)).toEqual([g.cols.length, g.cols.length]);
    expect(g.rows.map((r) => r[2])).toEqual(["", "cf_tunnel.unknown"]);
  });
});
