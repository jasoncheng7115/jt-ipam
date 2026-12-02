"""DrayTek Vigor 整合的資料模型（使用者 2026-12-02 交付規格 v1.0；**依原廠文件實作、尚未實機驗證**，Beta）。

兩個彼此獨立的來源，各自設定、測試、同步，不互為隱藏備援：

- **SSH 直連路由器**（DrayTekRouter）：只送 services/draytek.py 的常數指令清單（查詢用），讀型號韌體、
  埠、VLAN、LAN 網段與 DHCP、ARP、NAT 摘要、WAN、LAN-to-LAN VPN 設定檔。
  SSH 帳號本身**不一定是唯讀**：新增、換帳密、啟用排程前都要管理員確認警語（ssh_ack_*）。
  主機金鑰第一次連線取得、管理員核對後釘選；之後金鑰變了就停止採集。
- **VigorACS 3**（DrayTekACS）：REST 讀清冊（裝置、離線清單），選用的 REST 參數讀取（需系統管理員帳號，預設關閉）。
  ACS 回報的裝置不代表 jt-ipam 能直接連到它；也不可以把「不在離線清單」當成在線。

每個資料集的採集結果（成功／部分／未提供／權限不足／格式未知／不完整）記在 dataset_status，
失敗的資料集保留上一次成功的資料與時間（規格第 5 節）。
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    ARRAY,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

#: SSH 警語的版本：文字改了就加一，舊的確認作廢、要重新確認
SSH_WARNING_VERSION = 1


class DrayTekRouter(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """一台用 SSH 讀取的 Vigor 路由器。"""

    __tablename__ = "draytek_routers"

    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    host: Mapped[str] = mapped_column(String(255), nullable=False)        # 管理位址（不要求開 WAN SSH）
    port: Mapped[int] = mapped_column(Integer, default=22, nullable=False)
    username: Mapped[str] = mapped_column(String(128), nullable=False)
    # 密碼（AES-GCM；AAD 綁這一列的 id，見 services/draytek.py）
    password_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    password_nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    #: 已核對的主機金鑰（一行 `ssh-ed25519 AAAA…`，不含主機名稱）與它的 SHA256 指紋；空的＝還沒核對，不採集
    host_key: Mapped[str | None] = mapped_column(Text)
    host_key_fingerprint: Mapped[str | None] = mapped_column(String(128))

    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    #: 管理員確認 SSH 警語（誰、何時、哪一版）。確認不等於通過唯讀驗證
    ssh_ack_by: Mapped[str | None] = mapped_column(String(128))
    ssh_ack_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ssh_ack_version: Mapped[int | None] = mapped_column(Integer)

    #: `sys version` 回報的型號、韌體、序號（序號可能是 None）
    model: Mapped[str | None] = mapped_column(String(64))
    firmware: Mapped[str | None] = mapped_column(String(64))
    serial: Mapped[str | None] = mapped_column(String(128))

    sync_interval_seconds: Mapped[int] = mapped_column(Integer, default=900, nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    #: {資料集: {status, count, at, error, parser}}：ok／partial／not_provided／denied／format_unknown／incomplete／error
    dataset_status: Mapped[dict | None] = mapped_column(JSONB)   # type: ignore[type-arg]
    #: `wan status`：[{name, state, online, ip, gateway, mode}]（NAT 的 WAN 對應顯示用）
    wan_status: Mapped[list | None] = mapped_column(JSONB)   # type: ignore[type-arg]

    #: 允許採集的類別（規格：可以只停某一類）
    sync_ports: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_vlans: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_nat: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_arp: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_dhcp: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_vpn: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    scope_subnet_ids: Mapped[list[uuid.UUID] | None] = mapped_column(ARRAY(UUID(as_uuid=True)), nullable=True)
    description: Mapped[str | None] = mapped_column(Text)


class DrayTekPort(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """`port status` 的一列（手冊沒有輸出範例：只有認得出表頭時才有資料）。原生埠名照抄，不改名。"""

    __tablename__ = "draytek_ports"

    router_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("draytek_routers.id", ondelete="CASCADE"), nullable=False, index=True)
    port: Mapped[str] = mapped_column(String(32), nullable=False)
    link: Mapped[str | None] = mapped_column(String(32))
    speed: Mapped[str | None] = mapped_column(String(32))
    duplex: Mapped[str | None] = mapped_column(String(32))
    raw: Mapped[dict | None] = mapped_column(JSONB)   # type: ignore[type-arg]
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("router_id", "port", name="draytek_port_unique"),)


class DrayTekVLAN(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """`vlan status` 的一列：本機索引、VID、啟用、成員埠、對應的 LAN。全域關閉時每列設定照樣保留。"""

    __tablename__ = "draytek_vlans"

    router_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("draytek_routers.id", ondelete="CASCADE"), nullable=False, index=True)
    vlan_index: Mapped[int] = mapped_column(Integer, nullable=False)
    vid: Mapped[int | None] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    #: 全域 VLAN 開關（`VLAN is Enable/Disable`），跟每列自己的 enabled 分開存
    global_enabled: Mapped[bool | None] = mapped_column(Boolean)
    priority: Mapped[int | None] = mapped_column(Integer)
    #: 成員埠（p1、s1、5gs1…）：只代表成員，**看不出** tagged／untagged 或 PVID
    members: Mapped[list | None] = mapped_column(JSONB)   # type: ignore[type-arg]
    subnet: Mapped[str | None] = mapped_column(String(32))   # LAN1…
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("router_id", "vlan_index", name="draytek_vlan_unique"),)


class DrayTekACS(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """一台 VigorACS 3。REST（Basic Auth over HTTPS，ACS 要開 EnableWebServices、帳號要開 API 服務）。"""

    __tablename__ = "draytek_acs_servers"

    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    base_url: Mapped[str] = mapped_column(Text, nullable=False)           # https://acs.example.com:8443
    username: Mapped[str] = mapped_column(String(128), nullable=False)
    password_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    password_nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    verify_tls: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    #: 限定的群組（路徑 /RestfulWebService/rest/{group}/…）；空的＝帳號本身的範圍（不當成全域授權）
    group_name: Mapped[str | None] = mapped_column(String(128))
    #: 1＝帳號可管理的全部裝置（含停用），2＝只有啟用的
    tree_type: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    #: 用 REST `cpes/parameterValues` 讀型號／韌體／WAN IP（ACS 文件列為系統管理員才能用）→ 預設關閉
    read_parameters: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False,
                                                  server_default=text("false"))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_interval_seconds: Mapped[int] = mapped_column(Integer, default=900, nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    dataset_status: Mapped[dict | None] = mapped_column(JSONB)   # type: ignore[type-arg]
    description: Mapped[str | None] = mapped_column(Text)


class DrayTekACSDevice(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """ACS 清冊裡的一台裝置（路由器、AP、交換器都可能）。"""

    __tablename__ = "draytek_acs_devices"

    acs_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("draytek_acs_servers.id", ondelete="CASCADE"), nullable=False, index=True)
    acs_device_id: Mapped[int] = mapped_column(Integer, nullable=False)    # ACS 自己的 deviceId
    device_name: Mapped[str | None] = mapped_column(String(255))
    serial: Mapped[str | None] = mapped_column(String(128))                # deviceSerialNumber（常是 MAC）
    #: connectionRequestUrl 與它的主機部分（ACS 回報的位址，不代表 jt-ipam 連得到）
    connection_request_url: Mapped[str | None] = mapped_column(Text)
    reported_ip: Mapped[str | None] = mapped_column(String(64))
    #: offline＝在 ACS 的離線清單裡；not_listed_offline＝離線清單有讀到、它不在裡面（**不等於在線**）；
    #: unknown＝離線清單沒讀到
    acs_state: Mapped[str] = mapped_column(String(24), default="unknown", nullable=False)
    #: REST 參數讀取（選用）：型號、韌體、運作時間、WAN 位址，以及它們的讀取時間
    model: Mapped[str | None] = mapped_column(String(64))
    firmware: Mapped[str | None] = mapped_column(String(64))
    wan_ip: Mapped[str | None] = mapped_column(String(64))
    uptime_seconds: Mapped[int | None] = mapped_column(Integer)
    parameters_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: 對應到的 jt-ipam 裝置（同序號或同名，歧義時不自動對應）
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("devices.id", ondelete="SET NULL"), nullable=True, index=True)
    raw: Mapped[dict | None] = mapped_column(JSONB)   # type: ignore[type-arg]
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("acs_id", "acs_device_id", name="draytek_acs_device_unique"),)


__all__: list[Any] = [
    "SSH_WARNING_VERSION",
    "DrayTekACS",
    "DrayTekACSDevice",
    "DrayTekPort",
    "DrayTekRouter",
    "DrayTekVLAN",
]
