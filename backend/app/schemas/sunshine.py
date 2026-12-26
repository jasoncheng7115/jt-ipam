"""Sunshine 遠端桌面的 schema。"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.base import StrictModel
from app.services.sunshine import LIMITS


def _limit(name: str) -> Any:
    lo, hi = LIMITS[name]
    return Field(ge=lo, le=hi)


class SunshineSettings(StrictModel):
    enabled: bool = False
    capacity: Annotated[int, _limit("capacity")] = 1
    idle_minutes: Annotated[int, _limit("idle_minutes")] = 15
    max_minutes: Annotated[int, _limit("max_minutes")] = 240
    max_fps: Annotated[int, _limit("max_fps")] = 30


class SunshineGatewayState(BaseModel):
    """這台 jt-ipam 主機上的 Gateway（另外安裝的程式）。"""

    installed: bool
    ok: bool
    detail: str | None = None


class SunshineSettingsRead(SunshineSettings):
    gateway: SunshineGatewayState
    hosts: int = 0                   # 開啟中的 PC 數
    live: int = 0                    # 進行中的連線數


class SunshineAppIn(StrictModel):
    """核准的項目。`id` 是給使用者端用的代號：既有的帶回來，新加的不用帶。"""

    id: Annotated[str | None, Field(pattern=r"^[a-z0-9]{4,32}$")] = None
    app_id: Annotated[int, Field(ge=1, le=2**32 - 1)]
    name: Annotated[str, Field(min_length=1, max_length=255)]
    note: Annotated[str, Field(max_length=500)] = ""
    #: keep＝中斷後保留（遊戲不會被關掉）；quit＝中斷後很快結束（虛擬螢幕這種要還原的）
    end_mode: Literal["keep", "quit"] = "keep"
    #: 中斷之後過多久結束 PC 上的程式（秒）
    keep_seconds: Annotated[int, Field(ge=10, le=86400)] = 1800


class SunshineHostUpdate(StrictModel):
    revision: Annotated[int, Field(ge=0)]                 # 還沒有設定過＝0
    enabled: bool = False
    base_port: Annotated[int, Field(ge=1024, le=65514)] = 47989
    apps: Annotated[list[SunshineAppIn], Field(max_length=32)] = Field(default_factory=list)
    max_width: Annotated[int, Field(ge=640, le=7680)] = 1920
    max_height: Annotated[int, Field(ge=360, le=4320)] = 1080
    max_fps: Annotated[int, Field(ge=30, le=240)] = 30
    max_bitrate_kbps: Annotated[int, Field(ge=1000, le=150_000)] = 20000
    user_ids: Annotated[list[uuid.UUID], Field(max_length=200)] = Field(default_factory=list)
    group_ids: Annotated[list[uuid.UUID], Field(max_length=100)] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_apps(self) -> SunshineHostUpdate:
        ids = [a.app_id for a in self.apps]
        keys = [a.id for a in self.apps if a.id]
        if len(set(ids)) != len(ids) or len(set(keys)) != len(keys):
            raise ValueError("the same application is listed twice")
        return self


class SunshinePrincipal(BaseModel):
    id: uuid.UUID
    name: str
    display_name: str | None = None


class SunshinePrincipals(BaseModel):
    users: list[SunshinePrincipal]
    groups: list[SunshinePrincipal]


class SunshineBusy(BaseModel):
    """這台 PC 目前有人在用，或中斷之後程式還留著。是誰、在用什麼只給能管理的人與本人看。"""

    mine: bool
    live: bool                       # False＝已經中斷，程式保留到 until
    since: datetime | None = None
    until: datetime | None = None
    app: str | None = None
    user: str | None = None


class SunshineConfig(BaseModel):
    """設定內容，只給能管理的人。"""

    revision: int
    enabled: bool
    base_port: int
    apps: list[dict[str, Any]]
    max_width: int
    max_height: int
    max_fps: int
    max_bitrate_kbps: int
    users: list[SunshinePrincipal]
    groups: list[SunshinePrincipal]
    pair_state: str
    frozen_reason: str | None
    host_name: str | None
    host_unique_id: str | None
    paired_address: str | None
    paired_at: datetime | None
    last_check_at: datetime | None
    last_check: dict[str, Any] | None


class SunshineHostRead(BaseModel):
    can_connect: bool
    can_manage: bool
    #: 全站有沒有開（只給能管理的人看；沒開時其他人一律 can_connect=false）
    site_enabled: bool = False
    #: 全站的更新率上限：比這台設定的低時，實際照全站的
    site_max_fps: int = 30
    paired: bool = False
    host_name: str | None = None
    apps: list[dict[str, Any]] = Field(default_factory=list)
    limits: dict[str, int] | None = None
    busy: SunshineBusy | None = None
    config: SunshineConfig | None = None


class SunshinePairingStarted(BaseModel):
    """PIN 只在這個回應出現一次。"""

    pairing_id: uuid.UUID
    pin: str
    host_name: str
    expires_at: datetime


class SunshinePairingRead(BaseModel):
    state: Literal["waiting", "paired", "failed", "cancelled"]
    host_name: str
    expires_at: datetime
    error: str | None = None
    detail: str | None = None


class SunshineSessionIn(StrictModel):
    profile: Annotated[str, Field(min_length=1, max_length=64)]
    request_id: uuid.UUID


class SunshineSessionTicket(BaseModel):
    session_id: uuid.UUID
    ticket: str
    expires_at: datetime
    ws_path: str
    #: 這台 PC 的上限，播放器的選單只列得到的（真正的限制在後端套用）
    limits: dict[str, int]
    #: 這台 PC 的作業系統家族（不知道時 null）：播放器據此選「傳送文字」的送法
    host_os: str | None = None
    #: 改連這個轉送節點（{url, name}）；這時 ws_path 是空的
    relay: dict[str, str] | None = None


class SunshineSessionRead(BaseModel):
    id: uuid.UUID
    address_id: uuid.UUID | None
    address: str
    host_name: str | None
    username: str
    app_name: str
    end_mode: str
    status: str
    created_at: datetime
    started_at: datetime | None
    ended_at: datetime | None
    end_reason: str | None
    stream: dict[str, Any] | None
    stats: dict[str, Any] | None
    app_open: bool
    quit_at: datetime | None
    quit_attempts: int
    quit_error: str | None
    mine: bool
