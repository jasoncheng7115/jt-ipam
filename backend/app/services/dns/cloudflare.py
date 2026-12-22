"""Cloudflare adapter（DNSServer.type = cloudflare）：公開 DNS，唯讀。

需要的 token 權限：`Zone:Read`、`DNS:Read`（可以只給部分 zone）。

- 只收 `status=active` 的 zone：pending（NS 還沒指過來）、moved（NS 已經指走）在 Cloudflare 上有紀錄，
  但網際網路上沒有人看得到。`type=internal` 是帳號內部的 zone，也不是公開 DNS
- 暫停（paused）的 zone 只剩 DNS：紀錄上的代理開關還在，但實際回的是來源站位址 → 一律當成沒有代理
- `ttl=1` 是「自動」，實際對外是 300 秒
- 有代理的紀錄，`content` 是來源站；網際網路查到的是 Cloudflare 的位址
"""
from __future__ import annotations

from typing import Any

from app.services.cloudflare import DEFAULT_API_URL, CloudflareClient, CloudflareError
from app.services.dns.base import DNSAdapter, DNSAdapterError, DNSRecordOp, DNSZoneInfo

ZONE_PAGE = 50
RECORD_PAGE = 5000
AUTO_TTL = 300
#: 存這些類型（公開 DNS 的郵件、驗證、憑證授權都有參考價值；其餘如 HTTPS、TLSA 不存）
RECORD_TYPES = frozenset({"A", "AAAA", "CNAME", "MX", "NS", "SRV", "TXT", "CAA"})
#: 值太長（DKIM、驗證字串）會超過資料庫索引一列的上限
MAX_VALUE = 2000
#: 測試連線時最多逐一確認幾個 zone 讀不讀得到 DNS 紀錄
HEALTH_ZONE_PROBE_MAX = 50


def _name(v: object) -> str:
    return str(v or "").strip().rstrip(".").lower()


def _err(exc: CloudflareError, **extra: object) -> DNSAdapterError:
    return DNSAdapterError(str(exc), code=exc.code, **{**exc.params, **extra})


def record_value(r: dict[str, Any]) -> str:
    """一筆紀錄的值，寫成跟其他 DNS 來源一樣的格式（MX「優先序 主機」、SRV「優先序 權重 埠 主機」）。"""
    typ = str(r.get("type") or "").upper()
    content = str(r.get("content") or "").strip()
    d = r.get("data") if isinstance(r.get("data"), dict) else {}
    if typ in ("CNAME", "NS"):
        return _name(content)
    if typ == "MX":
        host = _name(content) or "."          # 「.」＝這個網域不收信（RFC 7505）
        return f"{r.get('priority', 0) or 0} {host}"
    if typ == "SRV":
        if d.get("target") is not None:
            prio = d.get("priority", r.get("priority"))
            return f"{prio or 0} {d.get('weight') or 0} {d.get('port') or 0} {_name(d['target']) or '.'}"
        parts = content.split()               # 沒有 data 時 content 是「權重 埠 主機」
        return " ".join([str(r.get("priority") or 0), *parts]) if len(parts) == 3 else content
    if typ == "CAA" and d.get("tag"):
        return f'{d.get("flags") or 0} {d["tag"]} "{d.get("value") or ""}"'
    return content[:MAX_VALUE]


class CloudflareDNSAdapter(DNSAdapter):
    type = "cloudflare"

    def __init__(self, *, token: str, api_url: str | None = None) -> None:
        self.client = CloudflareClient(token=token, api_url=api_url or DEFAULT_API_URL)
        self._zones: dict[str, dict[str, Any]] = {}
        self.skipped: list[str] = []
        #: 這些 zone 所屬的帳號（id → 名稱）；Tunnel 等帳號層級的功能用
        self.accounts: dict[str, str] = {}

    @property
    def zone_ids(self) -> dict[str, str]:
        """讀得到、沒有暫停的 zone（名稱 → id）。暫停時 Cloudflare 只當 DNS，邊緣的 TLS 設定不起作用。"""
        return {n: str(z["id"]) for n, z in self._zones.items() if not z.get("paused")}

    async def _load_zones(self) -> None:
        try:
            rows = await self.client.get_all("/zones", per_page=ZONE_PAGE)
        except CloudflareError as exc:
            raise _err(exc) from exc
        self._zones, self.skipped, self.accounts = {}, [], {}
        for z in rows:
            if isinstance(z.get("account"), dict) and z["account"].get("id"):
                self.accounts.setdefault(str(z["account"]["id"]), str(z["account"].get("name") or ""))
            name, zid = _name(z.get("name")), str(z.get("id") or "")
            if not name or not zid:
                continue
            if str(z.get("status") or "").lower() != "active" or str(z.get("type") or "").lower() == "internal":
                self.skipped.append(name)
                continue
            self._zones.setdefault(name, z)     # 同名 zone（跨帳號移轉時）只會有一個是 active
        if not rows:
            # token 有效但看不到任何 zone：多半是建立 token 時沒選到 zone。不講的話同步會「成功、0 筆」
            raise DNSAdapterError("the API token cannot see any zone", code="cloudflare_no_zones")

    async def healthcheck(self) -> dict[str, object]:
        await self._load_zones()
        unreadable: list[str] = []
        names = sorted(self._zones)
        for name in names[:HEALTH_ZONE_PROBE_MAX]:
            try:
                await self.client.get(f"/zones/{self._zones[name]['id']}/dns_records", {"per_page": 5, "page": 1})
            except CloudflareError as exc:
                if exc.code != "cloudflare_denied":
                    raise _err(exc, zone=name) from exc
                unreadable.append(name)
        if unreadable and len(unreadable) == len(names[:HEALTH_ZONE_PROBE_MAX]):
            raise DNSAdapterError("the API token cannot read DNS records (needs DNS:Read)", code="cloudflare_no_dns_read")
        accounts = sorted({str(z["account"].get("name") or "") for z in self._zones.values()
                           if isinstance(z.get("account"), dict)} - {""})
        return {"ok": True, "zones": len(names), "zone_names": names[:10], "skipped_zones": sorted(self.skipped),
                "unreadable_zones": unreadable, "accounts": accounts, "features": await self._probe_features()}

    async def _probe_features(self) -> dict[str, dict[str, object]]:
        """選用的權限給了沒有。讀不到不算測試失敗，但要講得出來 —— 不然要等同步完才知道少了什麼。"""
        async def total(path: str, params: dict[str, Any] | None = None) -> int:
            data = await self.client.get(path, {**(params or {}), "per_page": 1, "page": 1})
            info = data.get("result_info") if isinstance(data.get("result_info"), dict) else {}
            rows = data.get("result") if isinstance(data.get("result"), list) else []
            return int(info.get("total_count") or len(rows))

        out: dict[str, dict[str, object]] = {}
        for key, path, params in (("tunnel", "cfd_tunnel", {"is_deleted": "false"}), ("access", "access/apps", None)):
            count, readable = 0, 0
            for acc in list(self.accounts)[:HEALTH_ZONE_PROBE_MAX]:
                try:
                    count += await total(f"/accounts/{acc}/{path}", params)
                    readable += 1
                except CloudflareError as exc:
                    # 帳號沒開 Zero Trust：讀得到，只是沒有任何應用程式
                    readable += "not_enabled" in str(exc.params.get("reason") or "")
                except (TypeError, ValueError):
                    continue
            out[key] = {"ok": readable > 0, "count": count, "partial": 0 < readable < len(self.accounts)}
        # 網域層級的權限：同一把 token 對每個網域都一樣（除非限定網域），試第一個就夠
        zone = next(iter(self.zone_ids.values()), None)
        for key, path, params in (("zone_settings", "settings/ssl", None),
                                  ("zone_certs", "ssl/certificate_packs", {"per_page": 5, "page": 1})):
            ok = False
            if zone:
                try:
                    await self.client.get(f"/zones/{zone}/{path}", params)
                    ok = True
                except CloudflareError:
                    pass
            out[key] = {"ok": ok}
        return out

    async def list_zones(self) -> list[DNSZoneInfo]:
        await self._load_zones()
        return [DNSZoneInfo(name=n, kind="reverse" if n.endswith((".in-addr.arpa", ".ip6.arpa")) else "forward")
                for n in sorted(self._zones)]

    async def list_records(self, zone_name: str) -> list[DNSRecordOp]:
        name = _name(zone_name)
        if name not in self._zones:
            await self._load_zones()
        zone = self._zones.get(name)
        if zone is None:
            raise DNSAdapterError(f"zone not found: {name}", code="cloudflare_zone_not_found", zone=name)
        try:
            rows = await self.client.get_all(f"/zones/{zone['id']}/dns_records", per_page=RECORD_PAGE)
        except CloudflareError as exc:
            raise _err(exc, zone=name) from exc
        paused = bool(zone.get("paused"))
        out: list[DNSRecordOp] = []
        for r in rows:
            typ = str(r.get("type") or "").upper()
            rec_name, value = _name(r.get("name")), ""
            if typ in RECORD_TYPES and rec_name:
                value = record_value(r)
            if not value:
                continue
            try:
                ttl = int(r.get("ttl") or 1)
            except (TypeError, ValueError):
                ttl = 1
            comment = str(r.get("comment") or "").strip()[:500] or None
            out.append(DNSRecordOp(name=rec_name, type=typ, value=value, ttl=AUTO_TTL if ttl <= 1 else ttl,
                                   proxied=bool(r.get("proxied")) and not paused, comment=comment))
        return out

    async def upsert_record(self, zone_name: str, op: DNSRecordOp) -> None:
        raise DNSAdapterError("Cloudflare is read only in jt-ipam", code="cloudflare_read_only")

    async def delete_record(self, zone_name: str, op: DNSRecordOp) -> None:
        raise DNSAdapterError("Cloudflare is read only in jt-ipam", code="cloudflare_read_only")
