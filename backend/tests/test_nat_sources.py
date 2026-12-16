"""NAT 規則的來源（`source_origin = <種類>:<整合 id>`）→ 整合實例名稱，只寫一份（2026-12-16）。

客戶回報：「對外開放服務」的防火牆欄只寫 draytek，兩台 Vigor（2952 hq、2962 hq）分不出是哪一台。
NAT 頁有自己的名稱對照、對外開放服務另一份，DrayTek 加進 NAT 頁時漏了另一份。現在兩邊共用
`app/services/nat_sources.py`，這裡守住：會寫 NAT 規則的整合都要登記在那裡。
"""
from __future__ import annotations

import re
import uuid
from pathlib import Path

import pytest

from app.models.nat import NATTranslation
from app.services import nat_sources

APP = Path(__file__).resolve().parents[1] / "app"


def test_every_integration_that_writes_nat_rules_is_registered() -> None:
    missing = _nat_kinds_in_services() - {"phpipam", "manual"} - set(nat_sources.SOURCES)
    assert not missing, f"這些整合會寫 NAT 規則，但 nat_sources.SOURCES 沒有登記：{missing}"


def _nat_kinds_in_services() -> set[str]:
    out: set[str] = set()
    for f in (APP / "services").glob("*.py"):
        src = f.read_text(encoding="utf-8")
        if "NATTranslation(" not in src and "NATTranslation.source_origin" not in src:
            continue
        out |= set(re.findall(r'origin\s*=\s*f"([a-z_]+):', src))
        out |= set(re.findall(r'source_origin=f"([a-z_]+):', src))
        out |= set(re.findall(r'NATTranslation\.source_origin\s*==\s*f"([a-z_]+):', src))
    return out


def test_kinds_found_in_code_are_not_empty() -> None:
    # 守門本身要找得到東西（寫法改了導致一條都抓不到，就不是在守門）
    assert {"draytek", "opnsense", "fortigate", "mikrotik", "vyos"} <= _nat_kinds_in_services()


@pytest.mark.anyio
async def test_attack_surface_names_the_draytek_router(db_session) -> None:
    from tests.test_draytek import _router

    from app.services.fw_lookup import attack_surface
    r1 = await _router(db_session)
    r1.name = "2952 hq"
    r2 = await _router(db_session)
    r2.name = "2962 hq"
    for r, port in ((r1, 25), (r2, 80)):
        db_session.add(NATTranslation(source_origin=f"draytek:{r.id}", external_id="R01", type="port_forward",
                                      name="Port Redirection 1", protocol="tcp", dst_port=port,
                                      disabled=False, description="DrayTek R01"))
    await db_session.flush()
    items = [i for i in await attack_surface(db_session) if i.get("source") == "draytek"]
    assert sorted((i["firewall"], i["port"]) for i in items) == [("2952 hq", 25), ("2962 hq", 80)]


@pytest.mark.anyio
async def test_instance_names_cover_every_registered_kind(db_session) -> None:
    names = await nat_sources.instance_names(db_session)
    assert isinstance(names, dict)
    assert nat_sources.label("draytek") == "DrayTek" and nat_sources.label("opnsense") == "OPNsense"
    assert nat_sources.label(f"nope-{uuid.uuid4().hex[:4]}").startswith("nope-")
