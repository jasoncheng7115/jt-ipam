"""FortiGate SD-WAN（0255，Beta：依 Fortinet 文件實作、尚未實機驗證）。

兩支 GET，每個 VDOM 各讀一次：
- 設定 `cmdb/system/sdwan`（FortiOS 6.4 起；6.2 叫 `cmdb/system/virtual-wan-link`，404 或回網頁時退回去讀）：
  成員（seq-num、介面、區域、閘道、優先序 / 成本）、效能 SLA（health-check：探測目標、協定、成員、SLA 門檻）、
  SD-WAN 規則（service：模式、來源 / 目的、依序的成員、用到的 health-check）。
  欄位名稱照 CLI 參考（`config system sdwan`），REST 的鍵就是 CLI 的設定名稱。
- 即時狀態 `monitor/virtual-wan/health-check`：管理指南「SLA monitoring using the REST API」的格式，
  `results` 是 {health-check 名稱: {介面: {status, latency, jitter, packet_loss, sla_targets_met, …,
  child_intfs: {ADVPN 捷徑: {…}}}}}。

整份取代以 VDOM 為單位：設定讀不到就整段不動（保留上一次）；狀態讀不到只是沒有即時值，設定照樣更新。
"""
from __future__ import annotations

import ipaddress
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fortigate import (
    FortiGateFirewall,
    FortiGateSdwanHealth,
    FortiGateSdwanMember,
    FortiGateSdwanRule,
)
from app.services import fortigate as fgt
from app.services.fortigate import FortiGateError, _names, _valid_ip, vdom_label

EP_SDWAN = "/api/v2/cmdb/system/sdwan"
EP_SDWAN_LEGACY = "/api/v2/cmdb/system/virtual-wan-link"     # FortiOS 6.2
EP_SDWAN_HEALTH = "/api/v2/monitor/virtual-wan/health-check"


def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _float(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return round(f, 3)


def _enabled(v: Any) -> bool:
    return str(v or "enable").strip().lower() != "disable"


def _seq_list(v: Any) -> list[int]:
    """[{"seq-num": 1}, …] 或 "1 2" → [1, 2]"""
    if isinstance(v, list):
        out = [_int(x.get("seq-num") if isinstance(x, dict) else x) for x in v]
    elif isinstance(v, str):
        out = [_int(x) for x in v.split()]
    else:
        out = []
    return [x for x in out if x is not None]


def _name_list(v: Any) -> list[str]:
    s = _names(v)
    return [x.strip() for x in s.split(",") if x.strip()] if s else []


def _addr(v: Any) -> str | None:
    """閘道 / 來源位址；0.0.0.0 與 :: 是「動態 / 未指定」，不是位址。"""
    a = _valid_ip(v)
    return None if a is None or ipaddress.ip_address(a).is_unspecified else a


def _ts(v: Any) -> datetime | None:
    n = _int(v)
    return datetime.fromtimestamp(n, UTC) if n and n > 0 else None


def parse_config(data: Any) -> dict[str, Any] | None:
    """`cmdb/system/sdwan` 的 results（單一物件；有些版本包成一筆的清單）→ 正規化。認不出來回 None。"""
    if isinstance(data, list):
        data = data[0] if len(data) == 1 and isinstance(data[0], dict) else None
    if not isinstance(data, dict):
        return None
    if not any(k in data for k in ("members", "health-check", "service", "status", "zone")):
        return None
    members = []
    for m in data.get("members") or []:
        if not isinstance(m, dict):
            continue
        seq = _int(m.get("seq-num"))
        if seq is None:
            continue
        members.append({
            "seq_num": seq, "interface": _names(m.get("interface")), "zone": _names(m.get("zone")),
            "gateway": _addr(m.get("gateway")), "source": _addr(m.get("source")),
            "priority": _int(m.get("priority")), "cost": _int(m.get("cost")), "weight": _int(m.get("weight")),
            "enabled": _enabled(m.get("status")), "comment": (str(m["comment"]) if m.get("comment") else None),
        })
    iface_of = {m["seq_num"]: m["interface"] for m in members}
    checks = []
    for h in data.get("health-check") or []:
        if not isinstance(h, dict) or not h.get("name"):
            continue
        server = h.get("server")
        if isinstance(server, list):
            server = " ".join(str(x.get("name") if isinstance(x, dict) else x) for x in server)
        checks.append({
            "name": str(h["name"]), "server": (" ".join(str(server).replace('"', " ").split()) or None) if server else None,
            "protocol": (str(h["protocol"]) if h.get("protocol") else None),
            # members 0＝全部成員（CLI 參考：`set members 0`）
            "members": (list(iface_of.values()) if 0 in _seq_list(h.get("members"))
                        else [iface_of.get(s) or str(s) for s in _seq_list(h.get("members"))]),
            "sla": [{"id": _int(x.get("id")), "latency": _int(x.get("latency-threshold")),
                     "jitter": _int(x.get("jitter-threshold")), "packetloss": _int(x.get("packetloss-threshold"))}
                    for x in (h.get("sla") or []) if isinstance(x, dict)],
        })
    rules = []
    for r in data.get("service") or []:
        if not isinstance(r, dict):
            continue
        rid = _int(r.get("id"))
        if rid is None:
            continue
        seqs = _seq_list(r.get("priority-members"))
        zones = _name_list(r.get("priority-zone"))
        rules.append({
            "rule_id": rid, "name": (str(r["name"]) if r.get("name") else None),
            "mode": (str(r["mode"]) if r.get("mode") else None), "enabled": _enabled(r.get("status")),
            "src": _names(r.get("src")), "dst": _names(r.get("dst")) or _names(r.get("internet-service-name")),
            "members": [iface_of.get(s) or str(s) for s in seqs] + zones,
            "health_checks": _name_list(r.get("health-check")),
        })
    return {"enabled": _enabled(data.get("status")) if "status" in data else bool(members),
            "zones": _name_list(data.get("zone")), "members": members, "health_checks": checks, "rules": rules}


def _state(d: dict[str, Any]) -> dict[str, Any]:
    st = d.get("status")
    return {
        "status": str(st).lower()[:16] if st else None, "latency_ms": _float(d.get("latency")),
        "jitter_ms": _float(d.get("jitter")), "packet_loss": _float(d.get("packet_loss")),
        "sla_met": [x for x in (_int(v) for v in (d.get("sla_targets_met") or [])) if x is not None],
        "session_count": _int(d.get("session")), "tx_bandwidth": _int(d.get("tx_bandwidth")),
        "rx_bandwidth": _int(d.get("rx_bandwidth")), "state_changed_at": _ts(d.get("state_changed")),
    }


def parse_health(data: Any) -> list[dict[str, Any]] | None:
    """`monitor/virtual-wan/health-check` 的 results → [{name, interface, parent, 狀態…}]。認不出來回 None。"""
    if data in (None, [], {}):
        return []
    if not isinstance(data, dict):
        return None
    out: list[dict[str, Any]] = []
    for hc, per_if in data.items():
        if not isinstance(per_if, dict):
            return None
        for iface, d in per_if.items():
            if not isinstance(d, dict):
                return None
            out.append({"name": str(hc), "interface": str(iface), "parent": None, **_state(d)})
            for child, cd in (d.get("child_intfs") or {}).items():
                if isinstance(cd, dict):
                    out.append({"name": str(hc), "interface": str(child), "parent": str(iface), **_state(cd)})
    return out


async def _read_config(fw: FortiGateFirewall, vdom: str) -> dict[str, Any]:
    try:
        data = await fgt._api_get(fw, EP_SDWAN, vdom=vdom)
    except FortiGateError as exc:
        old = exc.code == "fgt_not_json" or (exc.code == "fgt_http" and getattr(exc, "params", {}).get("status") == 404)
        if not old:
            raise
        data = await fgt._api_get(fw, EP_SDWAN_LEGACY, vdom=vdom)
    cfg = parse_config(data)
    if cfg is None:
        raise FortiGateError(f"{EP_SDWAN} 的回應格式認不出來，保留既有資料", code="fgt_sdwan_format")
    return cfg


async def sync_sdwan(session: AsyncSession, fw: FortiGateFirewall, vdoms: list[str]) -> dict[str, Any]:
    """SD-WAN 成員、效能 SLA 與規則 → fortigate_sdwan_*（以 VDOM 為單位整份取代）。

    設定任何一個 VDOM 讀不到就整段往外拋（不清資料）；即時狀態讀不到只記在回傳的 notes，設定照樣更新。
    """
    now = datetime.now(UTC)
    configs: dict[str, dict[str, Any]] = {}
    failed: list[str] = []
    for vdom in vdoms:
        try:
            configs[vdom] = await _read_config(fw, vdom)
        except FortiGateError as exc:
            failed.append(f"{vdom_label(vdom)}: {str(exc)[:120]}")
    if failed:
        raise FortiGateError("SD-WAN 設定讀取失敗，保留既有資料：" + "；".join(failed), code="fgt_sdwan_read",
                             reason="；".join(failed)[:200])
    health: dict[str, list[dict[str, Any]] | None] = {}
    notes: list[str] = []
    for vdom, cfg in configs.items():
        if not cfg["members"]:
            health[vdom] = []
            continue
        try:
            health[vdom] = parse_health(await fgt._api_get(fw, EP_SDWAN_HEALTH, vdom=vdom))
            if health[vdom] is None:
                notes.append(f"{vdom_label(vdom)}: health-check format not recognised")
        except FortiGateError as exc:
            health[vdom] = None
            notes.append(f"{vdom_label(vdom)}: {str(exc)[:120]}")

    for model in (FortiGateSdwanMember, FortiGateSdwanRule):
        await session.execute(delete(model).where(model.firewall_id == fw.id))
    # 即時狀態讀不到的 VDOM，保留上一次的狀態列（只換掉讀到的 VDOM）
    fresh = [vdom_label(v)[:64] for v, h in health.items() if h is not None]
    stale_vdoms = {vdom_label(v)[:64] for v, h in health.items() if h is None}
    await session.execute(delete(FortiGateSdwanHealth).where(
        FortiGateSdwanHealth.firewall_id == fw.id, FortiGateSdwanHealth.vdom.not_in(stale_vdoms or {""})))   # bounded: 一台防火牆的 VDOM 數

    counts = {"sdwan_members": 0, "sdwan_health": 0, "sdwan_rules": 0}
    for vdom, cfg in configs.items():
        v = vdom_label(vdom)[:64]
        for m in cfg["members"]:
            session.add(FortiGateSdwanMember(firewall_id=fw.id, vdom=v, last_sync_at=now, **{
                k: (val[:64] if isinstance(val, str) and k in ("interface", "zone", "gateway", "source") else val)
                for k, val in m.items()}))
            counts["sdwan_members"] += 1
        seen_rules: set[int] = set()
        for r in cfg["rules"]:
            if r["rule_id"] in seen_rules:
                continue
            seen_rules.add(r["rule_id"])
            session.add(FortiGateSdwanRule(firewall_id=fw.id, vdom=v, last_sync_at=now,
                                           **{**r, "name": (r["name"] or "")[:255] or None,
                                              "mode": (r["mode"] or "")[:32] or None}))
            counts["sdwan_rules"] += 1
        if v not in fresh:
            continue
        conf = {h["name"]: h for h in cfg["health_checks"]}
        rows: dict[tuple[str, str], dict[str, Any]] = {}
        # 設定裡有、狀態沒回報的成員也列出來（狀態留空＝FortiOS 沒回報，不是 down）
        for h in cfg["health_checks"]:
            for iface in h["members"]:
                rows[(h["name"], iface)] = {"name": h["name"], "interface": iface, "parent": None}
        for st in health[vdom] or []:
            rows[(st["name"], st["interface"])] = st
        for (name, _iface), st in rows.items():
            c = conf.get(name, {})
            session.add(FortiGateSdwanHealth(
                firewall_id=fw.id, vdom=v, name=name[:128], interface=st["interface"][:64],
                parent=(st.get("parent") or None), server=(c.get("server") or None) and c["server"][:512],
                protocol=c.get("protocol"), sla_targets=c.get("sla") or None, last_sync_at=now,
                **{k: st.get(k) for k in ("status", "latency_ms", "jitter_ms", "packet_loss", "sla_met",
                                          "session_count", "tx_bandwidth", "rx_bandwidth", "state_changed_at")}))
            counts["sdwan_health"] += 1
    if notes:
        counts["sdwan_notes"] = notes
    return counts
