"""VyOS 真機回歸（給 JTIPAM_TEST_VYOS="https://<router>|<金鑰檔>" 才跑；沒給就跳過）。

測試靶：照 VyOS 官方文件把 rolling ISO 的根檔案系統匯入 docker（privileged、/sbin/init），開 `service https api`。
只呼叫唯讀端點，不改設定。確認真機上：版本讀得到、每一項都讀得到、解析出的筆數跟原始回應一致。
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest

from app.models.vyos import VyOSRouter
from app.services import vyos as svc

pytestmark = pytest.mark.anyio
TARGET = os.environ.get("JTIPAM_TEST_VYOS", "")


@pytest.mark.skipif(not TARGET, reason="JTIPAM_TEST_VYOS 沒設")
async def test_real_vyos_is_fully_readable(monkeypatch) -> None:
    from app.core.config import get_settings
    url, keyfile = TARGET.split("|", 1)
    monkeypatch.setattr(get_settings(), "outbound_allow_cidrs", ["0.0.0.0/0"])
    r = VyOSRouter(id=uuid.uuid4(), name="real", api_url=url, verify_tls=False, api_key_enc=b"", api_key_nonce=b"")
    r.api_key_enc, r.api_key_nonce = svc.encrypt_api_key(r.id, Path(keyfile).read_text().strip())
    d = await svc.diagnose(r)
    assert d["version"], d
    assert d["ok_count"] == len(d["checks"]), d
    fw = await svc.config(r, "firewall")
    assert sum(len(x) for _n, x in svc.iter_rulesets(fw)) == next(
        c["rows"] for c in d["checks"] if c["endpoint"] == "firewall_rules")
    bad = VyOSRouter(id=uuid.uuid4(), name="bad", api_url=url, verify_tls=False, api_key_enc=b"", api_key_nonce=b"")
    bad.api_key_enc, bad.api_key_nonce = svc.encrypt_api_key(bad.id, "not-the-key")
    with pytest.raises(svc.VyOSError) as ei:
        await svc.config(bad, "firewall")
    assert ei.value.code == "vyos_bad_key"
