"""Device — 簡潔設備清單。"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Device(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "devices"

    name: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    fqdn: Mapped[str | None] = mapped_column(Text)   # 完整網域名稱（如 sw1.dc.example.com）
    primary_ip_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ip_addresses.id", ondelete="SET NULL", use_alter=True),
    )
    type: Mapped[str] = mapped_column(String(16), default="other", nullable=False)
    # 類型是誰定的：manual／import／librenms／proxmox／phpipam／auto（自動判斷）；NULL＝沒人定過（舊資料或預設值）。
    # 自動判斷（services/device_type_auto）只碰「other 且沒人定過」或「上次就是自動判斷」的裝置。
    type_source: Mapped[str | None] = mapped_column(String(16))
    vendor: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(Text)
    serial: Mapped[str | None] = mapped_column(Text)
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("locations.id", ondelete="SET NULL"),
    )
    rack_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("racks.id", ondelete="SET NULL"),
    )
    u_position: Mapped[int | None] = mapped_column(Integer)
    u_size: Mapped[int | None] = mapped_column(Integer)
    rack_face: Mapped[str | None] = mapped_column(String(8))   # front / rear（裝在機櫃前面或後面）
    # 一個 U（層架則是一層）的橫向位置：起始格 + 跨幾格，網格共 RACK_SLOTS(60) 格
    # （issue #31 要 1/6、issue #30 的層架要 1/5 —— 60 是 1~6 的最小公倍數）。
    # 取代舊的 full/left/right —— 區間模型才表達得出任意並排。預設 (0, 60) 即整列全寬。
    rack_slot: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    rack_slot_span: Mapped[int] = mapped_column(
        Integer, default=60, server_default="60", nullable=False)
    # 一層**之內**的垂直位置：層架的一層淨空高常常放得下兩三台疊起來，而且不一定放滿。
    # 與橫向同一套區間模型（起始格 + 跨幾格），0 是**貼著層板**的那一側 —— 東西是放在
    # 板上的，所以由下往上長。機櫃類一律 (0, 60)＝整列佔滿，行為與改版前相同。
    rack_vslot: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    rack_vslot_span: Mapped[int] = mapped_column(
        Integer, default=60, server_default="60", nullable=False)
    # 直立裝在機櫃側邊的走線空間（長條 PDU，0282）：不佔 U 位，跟 u_position 二選一。左右從 rack_face 那一面看；
    # side_col 是第幾排（0 靠立柱，往外遞增）、side_u 下緣在第幾 U、side_len 佔幾 U 高、side_flip 電源線那一端朝下
    # top（0283）＝放在機櫃頂端，左右位置用 rack_slot／rack_slot_span，side_col 以下不使用
    side_mount: Mapped[str | None] = mapped_column(String(5))
    side_col: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0", nullable=False)
    side_u: Mapped[int | None] = mapped_column(SmallInteger)
    side_len: Mapped[int | None] = mapped_column(SmallInteger)
    side_flip: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    # 有沒有裝機架耳（安裝托架）：機櫃圖正面要不要畫出蓋在孔位上的耳朵
    #: 桌上型設備（Mac mini、DGX Spark 這類）立起來擺，機櫃圖就轉 90 度畫
    on_edge: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    rack_ears: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    front_bezel: Mapped[bool | None] = mapped_column(Boolean)   # 可拆的前蓋板：True 有裝、False 沒裝、None 照型號預設（隨機附的有、選購的沒有）
    # 硬碟配置（0278）：同一型號有 24×2.5 吋、12×3.5 吋等不同機箱時，這一台是哪一種；None 照型號預設。代號見 frontend/src/faceplate/layouts.txt
    front_layout: Mapped[str | None] = mapped_column(String(40))
    rear_layout: Mapped[str | None] = mapped_column(String(40))
    # 遠端管理介面（iDRAC、iLO、IPMI、Intel vPro…，0279）：IP、主機名稱或網址，人填；見 services/mgmt_link.py
    mgmt_address: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="SET NULL"),
        index=True,
    )
    custom_fields: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # 裝置型號（0269）：連到這個站台的型號；vendor／model 文字照舊保留（整合會寫，寫的可能是作業系統名稱）
    device_model_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("device_models.id", ondelete="SET NULL"), index=True)
    # 裝置群組（堆疊／HA／叢集，0241）：在哪一組、角色、堆疊序號。見 models/device_group.py
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("device_groups.id", ondelete="SET NULL"), index=True)
    group_role: Mapped[str | None] = mapped_column(String(16))
    group_order: Mapped[int | None] = mapped_column(Integer)
    # 資產生命週期（0273）：planned 規劃中／active 使用中／stock 庫存／retired 已除役。由人維護，整合不寫。
    # 保固到期與停止支援到期前由 services/device_lifecycle 提醒管理員
    lifecycle: Mapped[str] = mapped_column(String(16), default="active", server_default="active", nullable=False)
    asset_tag: Mapped[str | None] = mapped_column(Text)
    purchased_on: Mapped[date | None] = mapped_column(Date)
    warranty_until: Mapped[date | None] = mapped_column(Date)
    support_until: Mapped[date | None] = mapped_column(Date)
    # 到期日與幾個月更換一次（0284）：UPS 電池、濾網、零食包這類要定期換的
    expires_on: Mapped[date | None] = mapped_column(Date)
    replace_months: Mapped[int | None] = mapped_column(SmallInteger)

    __table_args__ = (
        CheckConstraint(
            "type IN ('server','switch','router','firewall','ap','storage','ipmi',"
            "'patch_panel','pdu','ups','workstation','other')",
            name="device_type_valid",
        ),
        CheckConstraint("lifecycle IN ('planned','active','stock','retired')", name="device_lifecycle_valid"),
    )
