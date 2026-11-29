"""OpenWrt 整合 schemas。"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import Field, HttpUrl

from app.schemas.base import StrictModel


class OpenWrtBase(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=128)]
    #: LuCI 的網址（例：https://192.0.2.1）；/ubus 自動加上
    api_url: HttpUrl
    username: Annotated[str, Field(min_length=1, max_length=128)]
    enabled: bool = True
    #: OpenWrt 出廠是自簽憑證（luci-ssl）→ 預設不驗
    verify_tls: bool = False
    sync_arp: bool = True
    sync_dhcp: bool = True
    sync_rules: bool = True
    sync_nat: bool = True
    sync_interval_seconds: Annotated[int, Field(ge=30, le=86400)] = 300
    description: Annotated[str | None, Field(max_length=2048)] = None
    scope_subnet_ids: list[uuid.UUID] | None = None


class OpenWrtCreate(OpenWrtBase):
    password: Annotated[str, Field(min_length=1, max_length=1024)]


class OpenWrtUpdate(StrictModel):
    name: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    api_url: HttpUrl | None = None
    username: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    #: 留空＝不修改
    password: Annotated[str | None, Field(min_length=1, max_length=1024)] = None
    enabled: bool | None = None
    verify_tls: bool | None = None
    sync_arp: bool | None = None
    sync_dhcp: bool | None = None
    sync_rules: bool | None = None
    sync_nat: bool | None = None
    sync_interval_seconds: Annotated[int | None, Field(ge=30, le=86400)] = None
    description: Annotated[str | None, Field(max_length=2048)] = None
    scope_subnet_ids: list[uuid.UUID] | None = None


class OpenWrtRead(StrictModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    name: str
    api_url: str
    username: str
    enabled: bool
    verify_tls: bool
    version: str | None = None
    sync_arp: bool
    sync_dhcp: bool
    sync_rules: bool
    sync_nat: bool
    sync_interval_seconds: int
    description: str | None = None
    scope_subnet_ids: list[uuid.UUID] | None = None
    last_sync_at: datetime | None = None
    last_error: str | None = None
    created_at: datetime
    updated_at: datetime
