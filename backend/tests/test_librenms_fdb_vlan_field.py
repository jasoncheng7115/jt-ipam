"""GitHub issue #65：LibreNMS 26.11.0 起 FDB API 的 `vlan_id`（指向 vlans 表的內部 row id）換成 `vlan`（直接是
dot1q VLAN 號）。jt-ipam 只讀 `vlan_id` → 新版一律是 None，每組 MAC＋埠都多一筆 VLAN 為空的記錄，跟原本有 VLAN 號的
並存（唯一鍵含 VLAN），之後依 VLAN 篩選的功能就看不到新資料。我們自己接 LibreNMS 26.12.0 的站台也是這樣。
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models.librenms import FDBEntry, LibreNMSDevice, LibreNMSInstance
from app.services import librenms as lnms

pytestmark = pytest.mark.anyio


async def _setup(session):
    inst = LibreNMSInstance(name=f"lnms-fdb65-{uuid.uuid4().hex[:6]}", api_url="http://192.0.2.61",
                            api_token_enc=b"x", api_token_nonce=b"x", enabled=True, sync_fdb=True)
    session.add(inst)
    await session.flush()
    dev = LibreNMSDevice(instance_id=inst.id, legacy_device_id=7, hostname="sw-65")
    session.add(dev)
    await session.flush()
    return inst, dev


def _patch(monkeypatch, fdb_rows, vlans=None):
    async def fake(_inst, path, *, timeout=30.0):
        if path.endswith("/resources/vlans"):
            # 26.11 之後 vlans 資源照舊有內部 vlan_id → vlan_vlan；新的 FDB 不再用它
            return {"vlans": vlans if vlans is not None else [{"vlan_id": 501, "vlan_vlan": 30}]}
        if "/ports" in path:
            return {"ports": [{"port_id": 1, "ifName": "Gi1/0/1"}, {"port_id": 2, "ifName": "Gi1/0/2"}]}
        if path.endswith("/fdb"):
            return {"ports_fdb": fdb_rows}
        raise AssertionError(path)
    monkeypatch.setattr(lnms, "_api_get", fake)


async def _rows(db, dev):
    return sorted((r.mac, r.port_name, r.vlan_id_num) for r in (await db.execute(
        select(FDBEntry).where(FDBEntry.device_id == dev.id))).scalars())


async def test_new_vlan_field_is_the_vlan_number(db_session, monkeypatch) -> None:
    inst, dev = await _setup(db_session)
    _patch(monkeypatch, [
        {"mac_address": "00005e005301", "vlan": 10, "port_id": 1},
        {"mac_address": "00005e005301", "vlan": 20, "port_id": 1},      # 同一個 MAC、同一埠、兩個 VLAN：分開兩筆
        {"mac_address": "00005e005302", "vlan": 30, "port_id": 2},      # 跟某個內部 row id 撞號也不拿去換算
    ])
    await lnms.sync_fdb(db_session, inst)
    await db_session.flush()
    assert await _rows(db_session, dev) == [("00:00:5e:00:53:01", "Gi1/0/1", 10), ("00:00:5e:00:53:01", "Gi1/0/1", 20),
                                            ("00:00:5e:00:53:02", "Gi1/0/2", 30)]


async def test_old_vlan_id_field_still_maps_through_the_vlans_table(db_session, monkeypatch) -> None:
    inst, dev = await _setup(db_session)
    _patch(monkeypatch, [{"mac_address": "00005e005303", "vlan_id": 501, "port_id": 1}])
    await lnms.sync_fdb(db_session, inst)
    await db_session.flush()
    assert await _rows(db_session, dev) == [("00:00:5e:00:53:03", "Gi1/0/1", 30)]


async def test_vlan_zero_or_out_of_range_is_empty(db_session, monkeypatch) -> None:
    inst, dev = await _setup(db_session)
    _patch(monkeypatch, [{"mac_address": "00005e005304", "vlan": 0, "port_id": 1},
                         {"mac_address": "00005e005305", "vlan": 5000, "port_id": 1},
                         {"mac_address": "00005e005306", "vlan": None, "port_id": 1}])
    await lnms.sync_fdb(db_session, inst)
    await db_session.flush()
    assert [r[2] for r in await _rows(db_session, dev)] == [None, None, None]


async def test_empty_vlan_rows_left_by_the_bug_are_removed(db_session, monkeypatch) -> None:
    """升級後那幾輪寫進來的「VLAN 為空」重複記錄：同一個 MAC＋埠這輪有帶 VLAN 號的，就刪掉空的那筆。"""
    inst, dev = await _setup(db_session)
    old = datetime.now(UTC) - timedelta(days=3)
    db_session.add_all([
        FDBEntry(mac="00:00:5e:00:53:01", vlan_id_num=None, instance_id=inst.id, device_id=dev.id,
                 port_name="Gi1/0/1", source="librenms", first_seen_at=old, last_seen_at=old),
        FDBEntry(mac="00:00:5e:00:53:01", vlan_id_num=10, instance_id=inst.id, device_id=dev.id,
                 port_name="Gi1/0/1", source="librenms", first_seen_at=old, last_seen_at=old),
        # 這筆的 MAC＋埠這輪沒有帶 VLAN 號的資料 → 不動（可能本來就沒有 VLAN）
        FDBEntry(mac="00:00:5e:00:53:09", vlan_id_num=None, instance_id=inst.id, device_id=dev.id,
                 port_name="Gi1/0/2", source="librenms", first_seen_at=old, last_seen_at=old),
    ])
    await db_session.flush()
    _patch(monkeypatch, [{"mac_address": "00005e005301", "vlan": 10, "port_id": 1}])
    await lnms.sync_fdb(db_session, inst)
    await db_session.flush()
    assert await _rows(db_session, dev) == [("00:00:5e:00:53:01", "Gi1/0/1", 10), ("00:00:5e:00:53:09", "Gi1/0/2", None)]
    fresh = (await db_session.execute(select(FDBEntry).where(FDBEntry.device_id == dev.id,
                                                             FDBEntry.vlan_id_num == 10))).scalars().one()
    assert fresh.last_seen_at > old + timedelta(days=2)          # 原本有 VLAN 號的那筆又開始更新
