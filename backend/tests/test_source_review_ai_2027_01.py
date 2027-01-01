"""源碼審查（2027-01，codex）：AI、MCP 與調查的部分。"""
from __future__ import annotations

import io
import json
import sys
import uuid

from app.models.address import IPAddress
from app.models.customer import Customer
from app.models.device import Device
from app.models.librenms import LibreNMSDevice, LibreNMSInstance
from app.models.section import Section
from app.models.subnet import Subnet
from app.models.virt import VirtCluster, VirtualMachine, VMInterface
from app.models.zabbix import ZabbixHost, ZabbixInstance
from app.services.investigate import collect_dossier
from sqlalchemy import select

from tests.test_rbac_dns_objects import _user
from tests.test_source_review_2027_01 import _add, _grant, _n


async def test_investigation_does_not_mix_in_the_same_address_of_another_network(db_session, admin_user) -> None:
    """兩個單位用同樣的網段、同一個 IP：只看得到其中一邊的帳號，調查不會拿到另一邊的監控與虛擬機資料。"""
    sec = await _add(db_session, Section(name=_n("s")))
    mine, theirs, alone = await _add(db_session, Subnet(cidr="10.83.0.0/24", section_id=sec.id), Subnet(cidr="10.83.0.0/24", section_id=sec.id),
                                     Subnet(cidr="10.84.0.0/24", section_id=sec.id))
    await _add(db_session, IPAddress(ip="10.83.0.5", subnet_id=mine.id), IPAddress(ip="10.83.0.5", subnet_id=theirs.id),
               IPAddress(ip="10.84.0.5", subnet_id=alone.id), IPAddress(ip="10.84.0.6", subnet_id=alone.id))
    other = await _add(db_session, Device(name=_n("other"), type="server"))
    ln = await _add(db_session, LibreNMSInstance(name=_n("ln"), api_url="https://librenms.example", api_token_enc=b"x", api_token_nonce=b"x"))
    zb = await _add(db_session, ZabbixInstance(name=_n("zb"), api_url="https://zabbix.example", api_token_enc=b"x", api_token_nonce=b"x"))
    cl = await _add(db_session, VirtCluster(name=_n("pve"), type="proxmox"))
    for i, ip in enumerate(("10.83.0.5", "10.84.0.5", "10.84.0.6")):
        vm = await _add(db_session, VirtualMachine(name=f"vm-{ip}", cluster_id=cl.id))
        await _add(db_session, VMInterface(vm_id=vm.id, name="net0", primary_ip=ip),
                   LibreNMSDevice(instance_id=ln.id, legacy_device_id=900 + i, hostname=f"ln-{ip}", primary_ip=ip,
                                  jt_ipam_device_id=other.id if ip.endswith(".6") else None),
                   ZabbixHost(instance_id=zb.id, hostid=str(900 + i), host=f"zb-{ip}", ip=ip))
    u = await _user(db_session)
    for s in (mine, alone):
        await _grant(db_session, u, "subnet", s.id)
    got = json.dumps(await collect_dossier(db_session, user=u, ip="10.83.0.5"), default=str)
    assert "ln-10.83" not in got and "vm-10.83" not in got and "zb-10.83" not in got
    got = json.dumps(await collect_dossier(db_session, user=u, ip="10.84.0.5"), default=str)
    assert "ln-10.84" in got and "vm-10.84" in got and "zb-10.84" in got      # 分得出是哪一邊的照舊
    got = json.dumps(await collect_dossier(db_session, user=u, ip="10.84.0.6"), default=str)
    assert "ln-10.84.0.6" not in got                                          # LibreNMS 說它是另一台裝置
    got = json.dumps(await collect_dossier(db_session, user=admin_user, ip="10.83.0.5"), default=str)
    assert "ln-10.83" in got


async def test_investigation_uses_the_customer_of_the_address_like_the_address_page(db_session, admin_user) -> None:
    sec = await _add(db_session, Section(name=_n("s")))
    c1, c2 = await _add(db_session, Customer(name=_n("c1")), Customer(name=_n("c2")))
    net = await _add(db_session, Subnet(cidr="10.85.0.0/24", section_id=sec.id, customer_id=c1.id))
    await _add(db_session, IPAddress(ip="10.85.0.5", subnet_id=net.id, customer_id=c2.id))
    cl = await _add(db_session, VirtCluster(name=_n("pve"), type="proxmox", customer_id=c2.id))
    vm = await _add(db_session, VirtualMachine(name="vm-of-c2", cluster_id=cl.id))
    await _add(db_session, VMInterface(vm_id=vm.id, name="net0", primary_ip="10.85.0.5"))
    assert "vm-of-c2" in json.dumps(await collect_dossier(db_session, user=admin_user, ip="10.85.0.5"), default=str)


async def test_an_open_stdio_connection_ends_when_the_token_does(monkeypatch, capsys) -> None:
    from app.mcp import server, stdio_server
    calls = iter([("user", False), ("user", True), (None, False)])
    seen = []

    async def resolve(_token):  # type: ignore[no-untyped-def]
        return next(calls)

    async def process(body, user, *, readonly, origin):  # type: ignore[no-untyped-def]
        seen.append((body["id"], readonly))
        return {"id": body["id"]}
    monkeypatch.setattr(server, "resolve_token", resolve)
    monkeypatch.setattr(server, "process_message", process)
    monkeypatch.setenv("JT_IPAM_MCP_TOKEN", "jt_x_" + uuid.uuid4().hex)
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"id": 1}\n{"id": 2}\n'))
    assert await stdio_server._amain() == 1
    assert seen == [(1, True)] and "revoked" in capsys.readouterr().err


async def test_the_rate_limit_answers_one_request_and_keeps_the_stdio_connection(monkeypatch, capsys) -> None:
    from app.mcp import server, stdio_server
    from fastapi import HTTPException
    n = 0

    async def resolve(_token):  # type: ignore[no-untyped-def]
        nonlocal n
        n += 1
        if n in (2, 4):
            raise HTTPException(429, detail="Too many requests", headers={"Retry-After": "30"})
        return "user", False

    async def process(body, user, *, readonly, origin):  # type: ignore[no-untyped-def]
        return {"id": body["id"], "result": "ok"}
    monkeypatch.setattr(server, "resolve_token", resolve)
    monkeypatch.setattr(server, "process_message", process)
    monkeypatch.setenv("JT_IPAM_MCP_TOKEN", "jt_x_" + uuid.uuid4().hex)
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"id": 1}\n{"id": 2}\n[{"id": 3}, {"method": "notifications/x"}, {"id": 4}]\n'))
    assert await stdio_server._amain() == 0
    first, second, batch = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    assert first["error"]["data"]["retry_after"] == "30" and second == {"id": 2, "result": "ok"}
    assert [x["id"] for x in batch] == [3, 4] and all(x["error"]["code"] == -32000 for x in batch)        # 整批回一個陣列，通知不回


async def test_one_draft_sent_twice_at_the_same_time_makes_one_plan(db_session, admin_user, monkeypatch) -> None:
    import asyncio

    from app.core.db import SessionLocal
    from app.models.change_impact import ChangePlan
    from app.models.user import User
    from app.services.change_impact import plans
    sec = await _add(db_session, Section(name=_n("s")))
    net = await _add(db_session, Subnet(cidr="10.86.0.0/24", section_id=sec.id))
    ip = await _add(db_session, IPAddress(ip="10.86.0.5", subnet_id=net.id, state="active"))
    await db_session.commit()
    args = {"title": "t", "scenario_type": "ip_renumber", "target_type": "ip_address", "target_id": ip.id, "parameters": {"new_ip": "10.86.0.9"},
            "planned_start": None, "planned_end": None, "idempotency_key": "draft:" + uuid.uuid4().hex, "request_hash": None}
    looked = asyncio.Event()
    real = plans.build

    async def build(session, *a, **k):  # type: ignore[no-untyped-def]
        out = await real(session, *a, **k)
        if session is b:
            looked.set()                     # 已經查過「還沒有這個計畫」，接著要寫入
        return out
    async with SessionLocal() as a, SessionLocal() as b:
        monkeypatch.setattr(plans, "build", build)
        ua, ub = await a.get(User, admin_user.id), await b.get(User, admin_user.id)
        one, made = await plans.create_plan(a, ua, **args)
        other = asyncio.create_task(plans.create_plan(b, ub, **args))      # 另一個請求：查的時候還沒有，寫的時候撞到
        await asyncio.wait_for(looked.wait(), 10)
        await a.commit()
        two, again = await other
        await b.commit()
        assert (made, again) == (True, False) and one.id == two.id
    assert len((await db_session.scalars(select(ChangePlan).where(ChangePlan.target_id == ip.id))).all()) == 1
