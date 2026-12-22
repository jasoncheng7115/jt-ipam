#!/usr/bin/env python3
"""Cloudflare API v4 模擬測試靶（只用標準函式庫）。

回應格式照 Cloudflare 公開的 OpenAPI 文件；內容是文件用網域與位址（example.com、203.0.113.0/24），
內部服務在 10.99.77.0/24。`--data` 給一個 JSON 檔時改用它（每次請求重新讀，測試途中可以改內容）。

token 權限用 `--deny` 模擬缺權限：dns、tunnel、access、certs、audit（可重複）。
"""
from __future__ import annotations

import argparse
import copy
import json
import re
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

ACCOUNT = "0123456789abcdef0123456789abcdef"
T_MAIN = "11111111-2222-4333-8444-555555555555"
T_DOWN = "66666666-7777-4888-8999-aaaaaaaaaaaa"
T_GONE = "deadbeef-0000-4000-8000-000000000000"


def _zone(i: int, name: str, **kw: Any) -> dict[str, Any]:
    return {"id": f"{i:032x}", "name": name, "status": "active", "paused": False, "type": "full",
            "account": {"id": ACCOUNT, "name": "Example Inc."}, "name_servers": ["ada.ns.cloudflare.com",
                                                                                 "bob.ns.cloudflare.com"], **kw}


def _rec(name: str, typ: str, content: str, *, proxied: bool = False, ttl: int = 1, **kw: Any) -> dict[str, Any]:
    return {"id": f"{abs(hash((name, typ, content))):032x}"[:32], "name": name, "type": typ, "content": content,
            "proxied": proxied, "proxiable": typ in ("A", "AAAA", "CNAME"), "ttl": ttl, "comment": None, **kw}


def _in_days(n: int) -> str:
    return (datetime.now(UTC) + timedelta(days=n)).strftime("%Y-%m-%dT00:00:00Z")


def _conn(client: str, colo: str, ip: str) -> dict[str, Any]:
    return {"id": f"{client[:8]}-{colo}", "client_id": client, "client_version": "2026.11.0", "colo_name": colo,
            "is_pending_reconnect": False, "opened_at": "2026-12-01T02:03:04Z", "origin_ip": ip, "uuid": client}


_BYPASS = {"id": "p2", "name": "Everyone", "decision": "bypass", "precedence": 1, "include": [{"everyone": {}}],
           "require": [], "exclude": []}

SAMPLE: dict[str, Any] = {
    "zones": [_zone(1, "example.com"), _zone(2, "example.org"), _zone(3, "example.net", status="pending")],
    "records": {
        "example.com": [
            _rec("example.com", "A", "203.0.113.10", proxied=True),
            _rec("www.example.com", "CNAME", "example.com", proxied=True),
            _rec("vpn.example.com", "A", "203.0.113.10", ttl=300, comment="remote access"),
            _rec("wiki.example.com", "CNAME", f"{T_MAIN}.cfargotunnel.com", proxied=True),
            _rec("git.example.com", "CNAME", f"{T_MAIN}.cfargotunnel.com", proxied=True),
            _rec("status.example.com", "CNAME", f"{T_MAIN}.cfargotunnel.com", proxied=True),
            _rec("ssh.example.com", "CNAME", f"{T_MAIN}.cfargotunnel.com", proxied=True),
            _rec("app.dev.example.com", "A", "203.0.113.10", proxied=True),
            _rec("branch.example.com", "CNAME", f"{T_DOWN}.cfargotunnel.com", proxied=True),
            _rec("legacy.example.com", "CNAME", f"{T_GONE}.cfargotunnel.com", proxied=True),
            _rec("printer.example.com", "A", "10.99.77.40"),
            _rec("example.com", "MX", "mail.example.com", priority=10),
            _rec("mail.example.com", "A", "203.0.113.25"),
            _rec("example.com", "TXT", '"v=spf1 mx -all"'),
            _rec("example.com", "CAA", '0 issue "letsencrypt.org"',
                 data={"flags": 0, "tag": "issue", "value": "letsencrypt.org"}),
        ],
        "example.org": [_rec("example.org", "MX", "mail.example.com", priority=10)],
    },
    "tunnels": [
        {"id": T_MAIN, "account_tag": ACCOUNT, "name": "hq-main", "status": "healthy", "tun_type": "cfd_tunnel",
         "config_src": "cloudflare", "remote_config": True, "created_at": "2026-05-01T00:00:00Z", "deleted_at": None,
         "conns_active_at": "2026-12-01T02:03:04Z", "conns_inactive_at": None, "metadata": {},
         "connections": [_conn("aaaaaaaa-0000-4000-8000-000000000001", "tpe01", "203.0.113.10"),
                         _conn("aaaaaaaa-0000-4000-8000-000000000001", "nrt08", "203.0.113.10")]},
        {"id": T_DOWN, "account_tag": ACCOUNT, "name": "branch-office", "status": "down", "tun_type": "cfd_tunnel",
         "config_src": "local", "remote_config": False, "created_at": "2026-06-01T00:00:00Z", "deleted_at": None,
         "conns_active_at": "2026-11-20T00:00:00Z", "conns_inactive_at": "2026-12-20T10:00:00Z", "metadata": {},
         "connections": []},
    ],
    "tunnel_connections": {T_MAIN: [
        {"id": "aaaaaaaa-0000-4000-8000-000000000001", "arch": "linux_amd64", "version": "2026.11.0",
         "run_at": "2026-12-01T02:03:00Z", "config_version": 7, "features": [], "conns": [
             _conn("aaaaaaaa-0000-4000-8000-000000000001", "tpe01", "203.0.113.10"),
             _conn("aaaaaaaa-0000-4000-8000-000000000001", "nrt08", "203.0.113.10")]}]},
    "tunnel_configurations": {
        T_MAIN: {"tunnel_id": T_MAIN, "account_id": ACCOUNT, "version": 7, "source": "cloudflare",
                 "created_at": "2026-12-01T00:00:00Z", "config": {
                     "warp-routing": {"enabled": True},
                     "ingress": [
                         {"hostname": "wiki.example.com", "service": "http://10.99.77.20:8080", "originRequest": {}},
                         {"hostname": "git.example.com", "service": "https://10.99.77.21:8443",
                          "originRequest": {"noTLSVerify": True}},
                         {"hostname": "ssh.example.com", "service": "ssh://10.99.77.22:22"},
                         {"hostname": "status.example.com", "path": "/public", "service": "http://localhost:3001"},
                         {"service": "http_status:404"}]}},
        T_DOWN: {"tunnel_id": T_DOWN, "account_id": ACCOUNT, "version": 0, "source": "local", "config": None},
    },
    "routes": [
        {"id": "r1", "network": "10.99.77.0/24", "tunnel_id": T_MAIN, "tunnel_name": "hq-main", "tun_type": "cfd_tunnel",
         "comment": "office LAN", "created_at": "2026-05-01T00:00:00Z", "deleted_at": None,
         "virtual_network_id": "v1", "virtual_network_name": "default"}],
    "access_apps": [
        {"id": "app1", "name": "Wiki", "type": "self_hosted", "domain": "wiki.example.com",
         "self_hosted_domains": ["wiki.example.com"], "session_duration": "24h",
         "policies": [{"id": "p1", "name": "Staff", "decision": "allow", "precedence": 1,
                       "include": [{"email_domain": {"domain": "example.com"}}], "require": [], "exclude": []}]},
        {"id": "app2", "name": "Wiki webhook", "type": "self_hosted", "domain": "wiki.example.com/hooks",
         "self_hosted_domains": ["wiki.example.com/hooks"], "session_duration": "24h", "policies": [_BYPASS]},
        {"id": "app3", "name": "Git", "type": "self_hosted", "domain": "git.example.com",
         "destinations": [{"type": "public", "uri": "git.example.com"}], "session_duration": "24h", "policies": [_BYPASS]},
        {"id": "app4", "name": "VPN portal", "type": "self_hosted", "domain": "vpn.example.com", "session_duration": "24h",
         "policies": [{"id": "p4", "name": "Staff", "decision": "allow", "precedence": 1,
                       "include": [{"email_domain": {"domain": "example.com"}}]}]},
        {"id": "app5", "name": "Payroll", "type": "bookmark", "domain": "https://payroll.example"}],
    "certificate_packs": {
        "example.com": [{"id": "c1", "type": "universal", "status": "active", "hosts": ["example.com", "*.example.com"],
                         "certificate_authority": "lets_encrypt", "primary_certificate": "1",
                         "certificates": [{"id": "1", "hosts": ["example.com", "*.example.com"], "status": "active",
                                           "issuer": "Let's Encrypt", "expires_on": _in_days(60)}]}]},
    "zone_settings": {"example.com": {"ssl": "flexible", "min_tls_version": "1.0", "always_use_https": "off"},
                      "example.org": {"ssl": "strict", "min_tls_version": "1.2", "always_use_https": "on"}},
    "audit_logs": [],
}

DENY_OF = (("dns", r"/dns_records$"), ("tunnel", r"/cfd_tunnel|/teamnet/|/warp_connector"), ("access", r"/access/"),
           ("certs", r"/ssl/|/settings"), ("audit", r"/audit_logs|/logs/audit"))


class Handler(BaseHTTPRequestHandler):
    token = ""
    deny: set[str] = set()
    data_file: Path | None = None

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"{self.command} {self.path} -> {args[1] if len(args) > 1 else ''}", flush=True)

    def _send(self, status: int, body: dict[str, Any]) -> None:
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _fail(self, status: int, code: int, message: str) -> None:
        self._send(status, {"success": False, "errors": [{"code": code, "message": message}], "messages": [],
                            "result": None})

    def _one(self, result: Any) -> None:
        self._send(200, {"success": True, "errors": [], "messages": [], "result": result})

    def _page(self, rows: list[Any], q: dict[str, list[str]], *, pages: bool = True) -> None:
        """`pages=False`：Tunnel 與私有路由的回應沒有 total_pages（照官方 OpenAPI）。"""
        per, page = int(q.get("per_page", ["20"])[0]), int(q.get("page", ["1"])[0])
        cut = rows[(page - 1) * per:page * per]
        self._send(200, {"success": True, "errors": [], "messages": [], "result": cut, "result_info": {
            "page": page, "per_page": per, "count": len(cut), "total_count": len(rows),
            **({"total_pages": max(1, -(-len(rows) // per))} if pages else {})}})

    def do_GET(self) -> None:
        d = json.loads(self.data_file.read_text()) if self.data_file else copy.deepcopy(SAMPLE)
        u = urlsplit(self.path)
        path, q = u.path.removeprefix("/client/v4"), parse_qs(u.query)
        if self.headers.get("Authorization") != f"Bearer {self.token}":
            return self._fail(403, 9109, "Invalid access token")
        for perm, rx in DENY_OF:
            if perm in self.deny and re.search(rx, path):
                return self._fail(403, 10000, "Authentication error")
        if path == "/zones":
            return self._page(d["zones"], q)
        if m := re.fullmatch(r"/zones/(\w+)/(.+)", path):
            name = next((z["name"] for z in d["zones"] if z["id"] == m[1]), None)
            if name is None:
                return self._fail(404, 7003, "Could not route")
            if m[2] == "dns_records":
                return self._page(d["records"].get(name, []), q)
            if m[2] == "ssl/certificate_packs":
                return self._page(d.get("certificate_packs", {}).get(name, []), q)
            if s := re.fullmatch(r"settings/(\w+)", m[2]):
                val = d.get("zone_settings", {}).get(name, {}).get(s[1])
                return self._fail(404, 1006, "Undefined zone setting") if val is None else \
                    self._one({"id": s[1], "value": val, "editable": True})
        if path == "/accounts":
            return self._page([{"id": ACCOUNT, "name": "Example Inc."}], q)
        if m := re.fullmatch(rf"/accounts/{ACCOUNT}/(.+)", path):
            p = m[1]
            if p == "cfd_tunnel":
                rows = d.get("tunnels", [])
                if q.get("is_deleted", [""])[0] == "false":
                    rows = [t for t in rows if not t.get("deleted_at")]
                return self._page(rows, q, pages=False)
            if t := re.fullmatch(r"cfd_tunnel/([\w-]+)/(connections|configurations)", p):
                src = d.get(f"tunnel_{t[2]}", {}).get(t[1])
                return self._one(src if src is not None else ([] if t[2] == "connections" else {"config": None}))
            if p == "teamnet/routes":
                return self._page(d.get("routes", []), q, pages=False)
            if p == "access/apps":
                return self._page(d.get("access_apps", []), q)
            if p == "audit_logs":
                return self._page(d.get("audit_logs", []), q)
        return self._fail(404, 7003, f"Could not route to {path}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=8788)
    ap.add_argument("--token", required=True, help="只接受這個 token")
    ap.add_argument("--data", type=Path, help="改用這個 JSON 檔的內容")
    ap.add_argument("--deny", action="append", default=[], choices=[k for k, _ in DENY_OF], help="模擬 token 缺這項權限")
    ap.add_argument("--dump", action="store_true", help="印出內建範例的 JSON（當 --data 的底稿）")
    a = ap.parse_args()
    if a.dump:
        print(json.dumps(SAMPLE, ensure_ascii=False, indent=1))
        return
    Handler.token, Handler.deny, Handler.data_file = a.token, set(a.deny), a.data
    print(f"http://127.0.0.1:{a.port}/client/v4", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
