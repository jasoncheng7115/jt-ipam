import { describe, expect, it } from "vitest";
import type { CfService, CfTunnel } from "@/api/cloudflare";
import { filterTunnels, tunnelWarnings } from "@/utils/cloudflareTunnels";

const svc = (o: Partial<CfService> = {}): CfService => ({
  hostname: "wiki.example.com", path: null, service: "http://192.0.2.10:8080", scheme: "http", host: "192.0.2.10", port: 8080,
  serves: true, no_tls_verify: false, access_required: false, open_to_all: null, login: null, published: true, names: ["wiki.example.com"],
  resolved_by: "address", target: { ip_id: "i1", ip: "192.0.2.10", hostname: "wiki01", subnet_id: "s", device_id: null }, target_hidden: false, ...o });
const tun = (o: Partial<CfTunnel> = {}): CfTunnel => ({
  id: "t1", tunnel_id: "11111111-2222-4333-8444-555555555555", name: "hq-main", status: "healthy", up: true, server_id: "s1",
  server: "Cloudflare", account: null, config_source: "cloudflare", config_ok: true, active_at: null, inactive_at: null,
  last_seen_at: null, host: null, host_hidden: false, host_by: null, connectors: [], services: [svc()], routes: [], names: [], ...o });

describe("tunnelWarnings", () => {
  it("正常的 tunnel 沒有要注意的事", () => {
    expect(tunnelWarnings(tun({ names: [{ name: "wiki.example.com", served: true }] }))).toEqual([]);
  });
  it("不認得的連線位址、沒有對應服務的名稱、不驗證來源站憑證都要標出來", () => {
    const c = { id: "c", version: null, arch: null, origin_ip: "198.51.100.9", colos: [], since: null, firewall: null, foreign: true };
    expect(tunnelWarnings(tun({ connectors: [c], names: [{ name: "x.example.com", served: false }],
                                services: [svc({ no_tls_verify: true })] }))).toEqual(["foreign", "unserved", "no_tls_verify"]);
  });
  it("服務清單讀不到（served 是 null）不能說成沒有服務", () => {
    expect(tunnelWarnings(tun({ config_ok: false, services: [], names: [{ name: "x.example.com", served: null }] }))).toEqual([]);
  });
  it("沒有人連得到的服務不必提醒憑證", () => {
    expect(tunnelWarnings(tun({ services: [svc({ no_tls_verify: true, published: false }),
                                           svc({ no_tls_verify: true, scheme: "http_status", serves: false })] }))).toEqual([]);
  });
});

describe("filterTunnels", () => {
  const list = [tun({ routes: [{ network: "10.99.0.0/24", comment: null, virtual_network: null }] }), tun({ id: "t2", name: "branch", services: [] })];
  it("用服務名稱、內部位址、主機名稱、網段都找得到", () => {
    for (const q of ["WIKI", "192.0.2.10", "wiki01", "10.99.0"]) expect(filterTunnels(list, q).map((x) => x.id)).toEqual(["t1"]);
  });
  it("沒有輸入就是全部；名稱是空的也不會出錯", () => {
    expect(filterTunnels(list, " ")).toHaveLength(2);
    expect(filterTunnels(list, "zzz")).toEqual([]);
  });
});
