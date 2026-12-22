"""Cloudflare Access：哪些公開名稱要先登入才連得到（使用者 2026-12-22）。

拉取（`sync_access`）：需要 `Access: Apps and Policies Read`，選用。讀不到時舊資料留著，狀況記在
`dns_servers.feature_status["access"]`。

解讀照 Cloudflare 的規則：
- 只有擋在名稱前面的應用程式才算（self_hosted、ssh、vnc、rdp、mcp）；bookmark、saas、warp 不擋任何連線
- 萬用字元只涵蓋一層（`*.example.com` 不含 example.com，也不含 a.b.example.com）；同時符合時，寫得越明確的優先
- 政策：bypass 與服務權杖先看，再依序看 allow／block；都不符合就拒絕。所以「沒有政策」是誰都進不去
- include 是「任一」、require 是「全部」：include 含 everyone、又沒有 require，才是真的對所有人
"""
from __future__ import annotations

import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.cloudflare import CfAccessApp
from app.models.dns import DNSServer
from app.services.cloudflare import (
    CloudflareClient,
    CloudflareError,
    feature_ok,
    is_stale,
    stale_before,
)
from app.services.public_dns import PublicName

PAGE = 500
PROTECTING = frozenset({"self_hosted", "ssh", "vnc", "rdp", "mcp", "mcp_portal"})
#: 還是任何人都連得到（或登入形同虛設）的狀態
OPEN = frozenset({"none", "partial", "bypass", "everyone"})
#: 由寬到嚴：一條服務有好幾個名稱時，取最寬的那個
_ORDER = ("none", "bypass", "partial", "everyone", "service", "login")


def _everyone(policy: dict[str, Any]) -> bool:
    inc = policy.get("include") if isinstance(policy.get("include"), list) else []
    return not policy.get("require") and any(isinstance(r, dict) and "everyone" in r for r in inc)


def _policies(rows: Any) -> list[dict[str, Any]]:
    out = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []

    def order(r: dict[str, Any]) -> int:
        return r["precedence"] if isinstance(r.get("precedence"), int) else 10**6
    return [{"name": str(r.get("name") or "").strip()[:200], "decision": str(r.get("decision") or "").lower()[:16],
             "everyone": _everyone(r)} for r in sorted(out, key=order)]


def classify(policies: list[dict[str, Any]]) -> str:
    """一個應用程式的政策合起來是什麼：bypass（對所有人放行）／everyone（登入就行，不管是誰）／service（只收服務權杖）／login。"""
    if any(p["decision"] == "bypass" and p["everyone"] for p in policies):
        return "bypass"
    for p in policies:
        if p["decision"] == "deny" and p["everyone"]:
            break                              # 後面的 allow 輪不到
        if p["decision"] == "allow" and p["everyone"]:
            return "everyone"
    if policies and all(p["decision"] == "non_identity" for p in policies):
        return "service"
    return "login"


def _hosts(app: dict[str, Any]) -> list[str]:
    raw = [app.get("domain"), *(app["self_hosted_domains"] if isinstance(app.get("self_hosted_domains"), list) else [])]
    for d in app["destinations"] if isinstance(app.get("destinations"), list) else []:
        if isinstance(d, dict) and str(d.get("type") or "public") == "public":
            raw.append(d.get("uri"))
    out: list[str] = []
    for v in raw:
        host, sep, path = str(v or "").strip().partition("://")[2 if "://" in str(v or "") else 0].partition("/")
        host = host.lower().rstrip(".").partition(":")[0]
        text = (host + (sep + path if path else ""))[:500]
        if host and text not in out:
            out.append(text)
    return out


async def sync_access(session: AsyncSession, server: DNSServer, client: CloudflareClient,
                      known_accounts: dict[str, str]) -> dict[str, Any]:
    """拉每個帳號的 Access 應用程式。回傳狀況（feature_status["access"]）；讀取失敗不丟例外。"""
    from app.services.cloudflare_tunnel import _accounts, _text
    now = datetime.now(UTC)
    status: dict[str, Any] = {"ok": False, "checked_at": now.isoformat(), "apps": 0, "problems": []}
    denied: list[str] = []
    try:
        accounts, listed, failed = await _accounts(client, known_accounts)
    except CloudflareError as exc:
        return {**status, "code": exc.code, "problems": [{"what": "accounts", "code": exc.code, **exc.params}]}
    if failed is not None:
        status.update(partial=True, code=failed.code)
        status["problems"].append({"what": "accounts", "code": failed.code, **failed.params})
    local = {a.app_id: a for a in (await session.execute(
        select(CfAccessApp).where(CfAccessApp.server_id == server.id))).scalars()}
    for aid, a in list(local.items()) if listed else []:
        if a.account_id not in accounts:              # token 換了、或那個帳號不再給它看
            await session.delete(a)
            del local[aid]
    for acc, acc_name in accounts.items():
        rows: list[dict[str, Any]] = []
        try:
            rows = await client.get_all(f"/accounts/{acc}/access/apps", per_page=PAGE)
        except CloudflareError as exc:
            # 帳號沒有開 Zero Trust：等於沒有任何應用程式，不是缺權限
            if "not_enabled" not in str(exc.params.get("reason") or ""):
                status["partial"] = True
                if exc.code == "cloudflare_denied":
                    denied.append(acc_name or acc)
                else:
                    status["problems"].append({"what": (acc_name or acc)[:200], "code": exc.code, **exc.params})
                    status.setdefault("code", exc.code)
                continue
        status["ok"] = True
        seen = set()
        for r in rows:
            aid, typ = str(r.get("id") or ""), str(r.get("type") or "").lower()
            if not aid or typ not in PROTECTING:
                continue
            seen.add(aid)
            a = local.get(aid)
            if a is None:
                a = local[aid] = CfAccessApp(server_id=server.id, app_id=aid, account_id=acc, name="", type=typ,
                                             protection="login", hosts=[], policies=[])
                session.add(a)
            a.account_id, a.type, a.name = acc, typ[:32], _text(r.get("name")) or aid
            a.hosts, a.policies = _hosts(r), _policies(r.get("policies"))
            a.protection = classify(a.policies)
            a.session_duration, a.last_seen_at = _text(r.get("session_duration"), 32), now
        for aid, a in list(local.items()):
            if a.account_id == acc and aid not in seen:
                await session.delete(a)
                del local[aid]
        await session.flush()
    if denied:
        status["denied_accounts"] = sorted(denied)
        if not status["ok"]:
            status["code"] = "cloudflare_denied"
    status["apps"] = len(local)
    status["problems"] = status["problems"][:20]
    return status


# ── 解讀 ─────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class App:
    app_id: str
    name: str
    protection: str
    hosts: tuple[str, ...]
    policies: tuple[dict[str, Any], ...]
    server: str


@dataclass(frozen=True)
class Login:
    """連到一個名稱要不要先登入。`kind`：login／service／everyone／bypass／partial（只有部分路徑）／none；
    dns_only＝有應用程式，但名稱沒有經過 Cloudflare，擋不到。"""
    kind: str
    app: str | None = None
    #: 跟整個名稱不一樣的路徑：((路徑, kind, 應用程式), ...)
    paths: tuple[tuple[str, str, str], ...] = ()
    #: 名稱可以重複，要認是哪一個應用程式時用這個
    app_id: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "app": self.app,
                "paths": [{"path": p, "kind": k, "app": a} for p, k, a in self.paths]}


def host_match(pattern: str, name: str) -> bool:
    """`*` 不跨點：`*.example.com` 只涵蓋一層。"""
    a, b = pattern.split("."), name.split(".")
    return len(a) == len(b) and all(
        x == y or ("*" in x and re.fullmatch(".*".join(re.escape(s) for s in x.split("*")), y) is not None)
        for x, y in zip(a, b, strict=True))


def _specific(host: str) -> tuple[bool, int]:
    return "*" not in host, len(host.replace("*", ""))


def _literal_path(path: str | None) -> str | None:
    """cloudflared 的 path 是正規表示式；只有看得出固定路徑的才拿來比。"""
    p = (path or "").strip().removeprefix("^").rstrip("$")
    return "/" + p.strip("/") if re.fullmatch(r"/?[\w\-/]+", p) else None


def effective(names: Iterable[Login | None]) -> Login | None:
    """好幾個名稱通到同一個服務：看保護最弱的那個。有任何一個不知道、其餘都有保護 → 不知道。"""
    got = list(names)
    have = [x for x in got if x is not None]
    if not have:
        return None
    worst = min(have, key=lambda x: _ORDER.index(x.kind))
    return None if len(have) < len(got) and worst.kind not in OPEN else worst


@dataclass
class AccessIndex:
    apps: list[App] = field(default_factory=list)
    #: 讀得到完整 Access 清單的整合；不在裡面的只能說「有」，不能說「沒有」
    known: frozenset[uuid.UUID] = frozenset()

    @classmethod
    async def load(cls, session: AsyncSession) -> AccessIndex:
        servers = {s.id: s for s in (await session.execute(select(DNSServer).where(
            DNSServer.type == "cloudflare", DNSServer.enabled.is_(True)))).scalars()}
        known = {i for i, s in servers.items() if feature_ok(s, "access", whole=True)}
        apps: dict[str, App] = {}
        for a in (await session.execute(select(CfAccessApp).order_by(
                CfAccessApp.last_seen_at.desc().nulls_last(), CfAccessApp.id))).scalars() if servers else []:
            # 兩個 token 看到同一個時用最近讀到的；太久沒讀到的不算（Cloudflare 上可能早就拿掉了，說它有保護會誤導）
            if (s := servers.get(a.server_id)) and not is_stale(a.last_seen_at, stale_before(s)):
                apps.setdefault(a.app_id, App(a.app_id, a.name, a.protection, tuple(a.hosts), tuple(a.policies), s.name))
        return cls(sorted(apps.values(), key=lambda a: (a.name.lower(), a.app_id)), frozenset(known))

    def of(self, name: str, server_id: uuid.UUID | None, path: str | None = None) -> Login | None:
        """None＝不知道（token 讀不到 Access）。"""
        name = name.lower().rstrip(".")
        whole: list[tuple[tuple[bool, int], App]] = []
        part: list[tuple[tuple[bool, int], str, App]] = []
        for a in self.apps:
            for h in a.hosts:
                host, _, p = h.partition("/")
                if not host_match(host, name):
                    continue
                if p in ("", "*"):
                    whole.append((_specific(host), a))
                else:
                    part.append((_specific(host), "/" + p, a))
        base = max(whole, key=lambda x: x[0], default=None)
        kind, app = (base[1].protection, base[1].name) if base else ("none", None)
        paths = sorted({(p, a.protection, a.name) for s, p, a in part
                        if a.protection != kind and (base is None or s >= base[0])})
        want = _literal_path(path)
        if want:
            for p, k, a in sorted(paths, key=lambda x: -len(x[0])):
                root = p.removesuffix("*").rstrip("/")
                if "*" not in root and (want == root or want.startswith(root + "/")):
                    return Login(k, a)
        if base is None:
            if paths and any(k not in OPEN for _p, k, _a in paths):
                return Login("partial", None, tuple(paths))
            if server_id not in self.known:
                return None
        return Login(kind, app, tuple(paths), base[1].app_id if base else None)

    def for_name(self, n: PublicName) -> Login | None:
        """公開 DNS 上的一個名稱。沒有經過代理的名稱不會走到 Access：有應用程式也擋不了（`dns_only`）。"""
        got = self.of(n.name, n.records[0].server_id)
        if n.proxied:
            return got
        if got is None or got.kind == "none":
            return None
        return Login("dns_only", got.app or got.paths[0][2])
