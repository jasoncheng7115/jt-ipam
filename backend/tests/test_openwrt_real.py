"""OpenWrt 真機回歸（給 JTIPAM_TEST_OPENWRT="https://<router>|<帳號>|<密碼檔>" 才跑；沒給就跳過）。

測試靶：openwrt/rootfs 官方容器（/sbin/init）裝 LuCI；帳號建議用 deploy/openwrt/jt-ipam.json 的唯讀 ACL。
只呼叫讀取類方法。確認真機上：登入成功、每一項都讀得到、帳密錯會講登入失敗。
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest

from app.models.openwrt import OpenWrtRouter
from app.services import openwrt as svc

pytestmark = pytest.mark.anyio
TARGET = os.environ.get("JTIPAM_TEST_OPENWRT", "")


@pytest.mark.skipif(not TARGET, reason="JTIPAM_TEST_OPENWRT 沒設")
async def test_real_openwrt_is_fully_readable(monkeypatch) -> None:
    from app.core.config import get_settings
    url, user, pwfile = TARGET.split("|", 2)
    monkeypatch.setattr(get_settings(), "outbound_allow_cidrs", ["0.0.0.0/0"])

    def router(pw: str) -> OpenWrtRouter:
        r = OpenWrtRouter(id=uuid.uuid4(), name="real", api_url=url, username=user, verify_tls=False,
                          password_enc=b"", password_nonce=b"")
        r.password_enc, r.password_nonce = svc.encrypt_password(r.id, pw)
        return r
    d = await svc.diagnose(router(Path(pwfile).read_text().strip()))
    assert d["version"], d
    assert d["ok_count"] == len(d["checks"]), d
    with pytest.raises(svc.OpenWrtError) as ei:
        await svc.diagnose(router("not-the-password"))
    assert ei.value.code == "openwrt_login_failed"
