"""DNS schemas。"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import Field, HttpUrl, field_validator

from app.schemas.base import StrictModel

DNSServerType = Literal["powerdns", "bind9", "unbound_opnsense", "windows_dns", "univention_ucs", "technitium",
                        "cloudflare"]


class DNSServerCreate(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=128)]
    type: DNSServerType
    api_url: HttpUrl | None = None
    server_address: Annotated[str | None, Field(max_length=255)] = None
    extra_config: Annotated[str | None, Field(max_length=4096)] = None  # JSON string
    enabled: bool = True
    sync_interval_seconds: Annotated[int, Field(ge=60, le=86400)] = 300
    scope_subnet_ids: list[str] | None = None
    #: 比對群組（內容應該一致的 DNS 伺服器）
    compare_group_id: uuid.UUID | None = None
    # 機密欄位（不寫進 dns_servers，會分流到 encrypted_secrets）
    api_key: Annotated[str | None, Field(min_length=1, max_length=512)] = None
    api_secret: Annotated[str | None, Field(min_length=1, max_length=512)] = None
    tsig_key: Annotated[str | None, Field(min_length=1, max_length=512)] = None
    password: Annotated[str | None, Field(min_length=1, max_length=512)] = None


class DNSServerUpdate(StrictModel):
    name: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    type: DNSServerType | None = None
    api_url: HttpUrl | None = None
    server_address: Annotated[str | None, Field(max_length=255)] = None
    extra_config: Annotated[str | None, Field(max_length=4096)] = None
    enabled: bool | None = None
    sync_interval_seconds: Annotated[int | None, Field(ge=60, le=86400)] = None
    scope_subnet_ids: list[str] | None = None
    #: 有帶這個欄位才更新（給 null＝移出群組；沒帶＝不動）
    compare_group_id: uuid.UUID | None = None
    api_key: Annotated[str | None, Field(min_length=1, max_length=512)] = None
    api_secret: Annotated[str | None, Field(min_length=1, max_length=512)] = None
    tsig_key: Annotated[str | None, Field(min_length=1, max_length=512)] = None
    password: Annotated[str | None, Field(min_length=1, max_length=512)] = None


class DNSServerRead(StrictModel):
    id: uuid.UUID
    name: str
    type: str
    api_url: str | None
    server_address: str | None
    extra_config: str | None  # JSON：username / verify_tls 等非機密設定（回填編輯用）
    enabled: bool
    sync_interval_seconds: int
    scope_subnet_ids: list[str] | None = None
    compare_group_id: uuid.UUID | None = None
    last_sync_at: datetime | None
    last_error: str | None
    #: 這個來源的各項選用資料讀不讀得到（Cloudflare：tunnel、access、zone_tls）；其他類型為 null
    feature_status: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class DNSZoneRead(StrictModel):
    id: uuid.UUID
    server_id: uuid.UUID
    name: str
    type: str
    managed: bool
    associated_subnet_ids: list[uuid.UUID]
    last_sync_at: datetime | None
    server_name: str | None = None


class DNSRecordRead(StrictModel):
    id: uuid.UUID
    zone_id: uuid.UUID
    name: str
    type: str
    value: str
    ttl: int
    source: str
    consistency_state: str
    ipam_address_id: uuid.UUID | None
    last_seen_at: datetime | None
    # 依「IP 值」實查 ip_addresses 是否有對應位址（A/AAAA）；非 sync 的 hostname 比對結果
    matched_ip_id: uuid.UUID | None = None
    #: 指到的位址有登錄，但這個帳號看不到它是哪一台（不可以說成沒有對應）
    target_hidden: bool = False
    # 此記錄來自哪台整合 DNS 伺服器（來源欄顯示用）
    server_id: uuid.UUID | None = None
    server_name: str | None = None
    # merge=true 時：同一個比對群組裡相同的紀錄合併成這一筆，列出哪幾台都有
    servers: list[str] | None = None
    compare_group_name: str | None = None
    #: 公開 DNS（Cloudflare）：網際網路看到的紀錄，不是內部 DNS
    public: bool = False
    #: 經過 Cloudflare 代理（橘色雲朵）；其他來源為 null
    proxied: bool | None = None
    comment: str | None = None
    #: 公開 DNS 的 A／AAAA 指向我方哪個公網位址（防火牆名稱與介面）；不是我方的為 null
    target_owner: str | None = None


class DNSRecordTypeCount(StrictModel):
    type: str
    count: int


class ConsistencyReportItem(StrictModel):
    state: str
    count: int


class InconsistentRecord(StrictModel):
    zone_id: uuid.UUID
    zone_name: str
    server_name: str
    name: str
    type: str
    value: str
    state: str


# ── 比對群組 ────────────────────────────────────────────────────────────

def _compare_types(v: list[str] | None) -> list[str] | None:
    """比對的紀錄類型：至少一種、只能是 COMPARE_TYPES 裡的；回傳大寫、去重複、固定順序。"""
    if v is None:
        return None
    from app.services.dns_compare import COMPARE_TYPES, normalize_compare_types
    bad = sorted({str(t).strip().upper() for t in v} - set(COMPARE_TYPES))
    if bad:
        raise ValueError(f"unsupported record types: {', '.join(bad)} (allowed: {', '.join(COMPARE_TYPES)})")
    out = normalize_compare_types(v)
    if not out:
        raise ValueError("choose at least one record type to compare")
    return out


class DNSCompareGroupCreate(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=128)]
    description: Annotated[str | None, Field(max_length=1000)] = None
    notify_enabled: bool = True
    grace_minutes: Annotated[int, Field(ge=0, le=1440)] = 30
    #: 成員（DNS 伺服器 id）；原本在別組的會移過來
    server_ids: list[uuid.UUID] = []
    #: 不比對的 zone（主從只複寫部分 zone、或某台另外放自己的 zone）
    excluded_zones: Annotated[list[Annotated[str, Field(max_length=253)]], Field(max_length=500)] = []
    #: 比對哪些紀錄類型（預設 A、AAAA、PTR；可另選 CNAME、MX、TXT、NS、SRV、CAA）
    compare_types: Annotated[list[Annotated[str, Field(max_length=8)]], Field(max_length=20)] = ["A", "AAAA", "PTR"]
    #: 排除 DHCP 範圍（預設不勾）、不比對的 FQDN（可用 *.example.com）、不比對的 IP／CIDR／起-迄
    exclude_dhcp_ranges: bool = False
    excluded_names: Annotated[list[Annotated[str, Field(max_length=255)]], Field(max_length=1000)] = []
    excluded_ips: Annotated[list[Annotated[str, Field(max_length=100)]], Field(max_length=1000)] = []

    @field_validator("compare_types")
    @classmethod
    def _check_types(cls, v: list[str] | None) -> list[str] | None:
        return _compare_types(v)


class DNSCompareGroupUpdate(StrictModel):
    name: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    description: Annotated[str | None, Field(max_length=1000)] = None
    notify_enabled: bool | None = None
    grace_minutes: Annotated[int | None, Field(ge=0, le=1440)] = None
    #: 有帶就整組換成這些成員
    server_ids: list[uuid.UUID] | None = None
    excluded_zones: Annotated[list[Annotated[str, Field(max_length=253)]] | None, Field(max_length=500)] = None
    compare_types: Annotated[list[Annotated[str, Field(max_length=8)]] | None, Field(max_length=20)] = None
    exclude_dhcp_ranges: bool | None = None
    excluded_names: Annotated[list[Annotated[str, Field(max_length=255)]] | None, Field(max_length=1000)] = None
    excluded_ips: Annotated[list[Annotated[str, Field(max_length=100)]] | None, Field(max_length=1000)] = None

    @field_validator("compare_types")
    @classmethod
    def _check_types(cls, v: list[str] | None) -> list[str] | None:
        return _compare_types(v)


class DNSCompareGroupMember(StrictModel):
    id: uuid.UUID
    name: str
    type: str
    enabled: bool
    last_sync_at: datetime | None
    last_error: str | None


class DNSCompareGroupRead(StrictModel):
    id: uuid.UUID
    name: str
    description: str | None
    notify_enabled: bool
    grace_minutes: int
    last_checked_at: datetime | None
    last_status: str | None
    last_message: str | None
    alerted_at: datetime | None
    created_at: datetime
    updated_at: datetime
    members: list[DNSCompareGroupMember] = []
    diff_count: int = 0
    excluded_zones: list[str] = []
    compare_types: list[str] = ["A", "AAAA", "PTR"]
    exclude_dhcp_ranges: bool = False
    excluded_names: list[str] = []
    excluded_ips: list[str] = []
    #: 成員拉回來的 zone（正規化、排序）：給「不比對的 zone」選單用
    zones: list[str] = []


class DNSServerRef(StrictModel):
    id: str
    name: str


class DNSCompareGroupDiffRead(StrictModel):
    id: uuid.UUID
    kind: str
    zone: str
    name: str
    type: str
    value: str
    present_on: list[DNSServerRef]
    missing_on: list[DNSServerRef]
    first_seen_at: datetime
    last_seen_at: datetime
    #: 持續超過寬限時間（已確認、會出現在異常偵測與告警）
    confirmed: bool
