"""主控台從金庫取已存的帳密（RDP／VNC）。明文只在記憶體。"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import envelope_decrypt
from app.core.ui_error import UiError
from app.models.ssh_credential import SSHCredential


@dataclass(frozen=True)
class Saved:
    id: uuid.UUID
    username: str
    domain: str
    password: str


async def load_saved(session: AsyncSession, credential_id: Any, *, user_id: uuid.UUID, protocol: str,
                     address_id: uuid.UUID) -> Saved:
    """自己的、這種協定的、可以用在這個 IP 的那一筆；不符合就丟 UiError（代碼跟既有畫面的翻譯相同）。"""
    from app.api.v1.endpoints.ssh_credentials import cred_aad

    vnc = protocol == "vnc"                       # VNC 多半只有密碼，畫面上說「已存密碼」
    try:
        cred = await session.get(SSHCredential, uuid.UUID(str(credential_id)))
    except ValueError:
        cred = None
    if (cred is None or cred.owner_user_id != user_id or cred.protocol != protocol
            or (cred.target_ip_id is not None and cred.target_ip_id != address_id)):
        raise UiError("找不到可用的已存密碼" if vnc else "找不到可用的已存帳密",
                      code="console_no_saved_password" if vnc else "console_no_saved_credential")
    try:
        password = envelope_decrypt((cred.secrets_enc or {})["password"], aad=cred_aad(user_id, "password"))
    except Exception as exc:
        raise UiError("已存密碼解密失敗" if vnc else "已存帳密解密失敗",
                      code="console_saved_password_decrypt" if vnc else "console_saved_credential_decrypt") from exc
    cred.last_used_at = datetime.now(UTC)
    return Saved(id=cred.id, username=(cred.username or "").strip(), domain=cred.domain or "", password=password)
