"""Sophos Firewall 整合 schemas。"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import Field, HttpUrl

from app.schemas.base import StrictModel


class SophosBase(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=128)]
    #: 例：https://192.0.2.1:4444（WebAdmin 的埠，預設 4444）
    api_url: HttpUrl
    username: Annotated[str, Field(min_length=1, max_length=128)]
    enabled: bool = True
    verify_tls: bool = True
    sync_arp: bool = True
    sync_rules: bool = False
    sync_nat: bool = False
    sync_hosts: bool = False
    sync_vpn: bool = True
    sync_interval_seconds: Annotated[int, Field(ge=30, le=86400)] = 300
    description: Annotated[str | None, Field(max_length=2048)] = None
    scope_subnet_ids: list[uuid.UUID] | None = None


class SophosCreate(SophosBase):
    password: Annotated[str, Field(min_length=1, max_length=1024)]


class SophosUpdate(StrictModel):
    name: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    api_url: HttpUrl | None = None
    username: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    #: 留空＝不修改
    password: Annotated[str | None, Field(min_length=1, max_length=1024)] = None
    enabled: bool | None = None
    verify_tls: bool | None = None
    sync_arp: bool | None = None
    sync_rules: bool | None = None
    sync_nat: bool | None = None
    sync_hosts: bool | None = None
    sync_vpn: bool | None = None
    sync_interval_seconds: Annotated[int | None, Field(ge=30, le=86400)] = None
    description: Annotated[str | None, Field(max_length=2048)] = None
    scope_subnet_ids: list[uuid.UUID] | None = None


class SophosRead(StrictModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    name: str
    api_url: str
    username: str
    enabled: bool
    verify_tls: bool
    api_version: str | None = None
    sync_arp: bool
    sync_rules: bool
    sync_nat: bool
    sync_hosts: bool
    sync_vpn: bool
    sync_interval_seconds: int
    description: str | None = None
    scope_subnet_ids: list[uuid.UUID] | None = None
    last_sync_at: datetime | None = None
    last_error: str | None = None
    created_at: datetime
    updated_at: datetime
