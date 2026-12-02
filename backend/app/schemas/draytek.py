"""DrayTek Vigor 整合 schemas（SSH 直連路由器、VigorACS 3）。回應一律不含密碼。"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import Field, HttpUrl

from app.schemas.base import StrictModel

_Host = Annotated[str, Field(min_length=1, max_length=255, pattern=r"^[A-Za-z0-9.:\-\[\]]+$")]
#: 一行 OpenSSH 公鑰（`ssh-ed25519 AAAA…`），來自 POST /draytek/host-key 的 known_host
_KnownHost = Annotated[str, Field(min_length=16, max_length=4096, pattern=r"^[a-z0-9@.\-]+ [A-Za-z0-9+/=]+$")]


class HostKeyRequest(StrictModel):
    host: _Host
    port: Annotated[int, Field(ge=1, le=65535)] = 22


class DrayTekRouterBase(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=128)]
    host: _Host
    port: Annotated[int, Field(ge=1, le=65535)] = 22
    username: Annotated[str, Field(min_length=1, max_length=128)]
    enabled: bool = True
    sync_ports: bool = True
    sync_vlans: bool = True
    sync_nat: bool = True
    sync_arp: bool = True
    sync_dhcp: bool = True
    sync_vpn: bool = True
    sync_interval_seconds: Annotated[int, Field(ge=300, le=86400)] = 900
    description: Annotated[str | None, Field(max_length=2048)] = None
    scope_subnet_ids: list[uuid.UUID] | None = None


class DrayTekRouterCreate(DrayTekRouterBase):
    password: Annotated[str, Field(min_length=1, max_length=256)]
    #: 管理員已核對的主機金鑰；沒帶就先存設定、核對前不採集
    host_key: _KnownHost | None = None
    #: 必須為 true：確認過 SSH 警語（帳號不一定唯讀）
    acknowledge_warning: bool = False


class DrayTekRouterUpdate(StrictModel):
    name: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    host: _Host | None = None
    port: Annotated[int | None, Field(ge=1, le=65535)] = None
    username: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    #: 留空＝不修改
    password: Annotated[str | None, Field(min_length=1, max_length=256)] = None
    host_key: _KnownHost | None = None
    #: 換帳號、密碼、位址，或重新啟用時必須為 true
    acknowledge_warning: bool = False
    enabled: bool | None = None
    sync_ports: bool | None = None
    sync_vlans: bool | None = None
    sync_nat: bool | None = None
    sync_arp: bool | None = None
    sync_dhcp: bool | None = None
    sync_vpn: bool | None = None
    sync_interval_seconds: Annotated[int | None, Field(ge=300, le=86400)] = None
    description: Annotated[str | None, Field(max_length=2048)] = None
    scope_subnet_ids: list[uuid.UUID] | None = None


class DrayTekRouterRead(StrictModel):
    id: uuid.UUID
    name: str
    host: str
    port: int
    username: str
    enabled: bool
    host_key_fingerprint: str | None = None
    ssh_ack_by: str | None = None
    ssh_ack_at: datetime | None = None
    ssh_ack_version: int | None = None
    #: 目前的警語版本；ssh_ack_version 比它小＝要重新確認
    warning_version: int = 0
    #: 為什麼不採集（host_key_unverified／warning_not_acknowledged／denied／host_key_changed）；None＝可以採集
    blocked_reason: str | None = None
    model: str | None = None
    firmware: str | None = None
    serial: str | None = None
    sync_ports: bool
    sync_vlans: bool
    sync_nat: bool
    sync_arp: bool
    sync_dhcp: bool
    sync_vpn: bool
    sync_interval_seconds: int
    description: str | None = None
    scope_subnet_ids: list[uuid.UUID] | None = None
    dataset_status: dict[str, Any] | None = None
    wan_status: list[Any] | None = None
    last_sync_at: datetime | None = None
    last_error: str | None = None
    created_at: datetime
    updated_at: datetime


class DrayTekACSBase(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=128)]
    #: 例：https://acs.example.com:8443（REST 在 /RestfulWebService/rest 底下）
    base_url: HttpUrl
    username: Annotated[str, Field(min_length=1, max_length=128)]
    verify_tls: bool = True
    group_name: Annotated[str | None, Field(max_length=128)] = None
    tree_type: Annotated[int, Field(ge=1, le=2)] = 1
    read_parameters: bool = False
    enabled: bool = True
    sync_interval_seconds: Annotated[int, Field(ge=300, le=86400)] = 900
    description: Annotated[str | None, Field(max_length=2048)] = None


class DrayTekACSCreate(DrayTekACSBase):
    password: Annotated[str, Field(min_length=1, max_length=256)]


class DrayTekACSUpdate(StrictModel):
    name: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    base_url: HttpUrl | None = None
    username: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    password: Annotated[str | None, Field(min_length=1, max_length=256)] = None
    verify_tls: bool | None = None
    group_name: Annotated[str | None, Field(max_length=128)] = None
    tree_type: Annotated[int | None, Field(ge=1, le=2)] = None
    read_parameters: bool | None = None
    enabled: bool | None = None
    sync_interval_seconds: Annotated[int | None, Field(ge=300, le=86400)] = None
    description: Annotated[str | None, Field(max_length=2048)] = None


class DrayTekACSRead(StrictModel):
    id: uuid.UUID
    name: str
    base_url: str
    username: str
    verify_tls: bool
    group_name: str | None = None
    tree_type: int
    read_parameters: bool
    enabled: bool
    sync_interval_seconds: int
    description: str | None = None
    dataset_status: dict[str, Any] | None = None
    last_sync_at: datetime | None = None
    last_error: str | None = None
    created_at: datetime
    updated_at: datetime
