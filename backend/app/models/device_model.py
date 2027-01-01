"""裝置型號（0269）、卡片型號（0276）與裝在裝置上的卡（0277）。

- `device_library`：社群型號庫（netbox-community/devicetype-library，CC0）的本機副本，一個型號一列。
  由 services/device_library.py 匯入與自動更新，整批可以重來，使用者不直接改它。
- `device_models`：這個站台用到的型號。從型號庫選用時複製一份過來，也可以自己建立；裝置連的是這一張，
  所以上游改名或刪掉一個型號，不會影響已經在用的裝置。
- `module_library`：同一個型號庫的擴充卡與電源模組，一個一列，也是整批可以重來的副本。
- `card_models`：這個站台用到的卡。從型號庫、內建的通用卡或自訂規格來，裝的時候才複製一份。
- `device_cards`：哪一台的哪一槽裝了哪張卡；它的連接埠是 `device_ports.card_id`。
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class DeviceLibraryEntry(Base):
    __tablename__ = "device_library"

    slug: Mapped[str] = mapped_column(String(120), primary_key=True)
    path: Mapped[str] = mapped_column(Text, nullable=False)            # 上游檔案路徑（device-types/…）
    blob_sha: Mapped[str] = mapped_column(String(64), nullable=False)  # 上游檔案的 git 雜湊：沒變就不必再下載
    manufacturer: Mapped[str] = mapped_column(String(128), nullable=False)
    model: Mapped[str] = mapped_column(String(255), nullable=False)
    part_number: Mapped[str | None] = mapped_column(String(128))
    u_height: Mapped[Decimal] = mapped_column(Numeric(4, 1), nullable=False)
    #: 其餘規格：full_depth、airflow、weight_kg、powered、ports、power、outlets、shape、blades，
    #: 與插槽 bays（[{key, name, kind, position, side, height}]，見 services/device_bays.py）
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    front_image: Mapped[str | None] = mapped_column(Text)              # 不再使用：型號的圖自己畫，不下載上游的照片
    rear_image: Mapped[str | None] = mapped_column(Text)
    #: 搜尋用：廠牌＋型號＋料號，只留小寫英數字
    search: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (Index("ix_device_library_manufacturer", "manufacturer"),)


class ModuleLibraryEntry(Base):
    __tablename__ = "module_library"

    slug: Mapped[str] = mapped_column(String(160), primary_key=True)
    path: Mapped[str] = mapped_column(Text, nullable=False)            # 上游檔案路徑（module-types/…）
    blob_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    manufacturer: Mapped[str] = mapped_column(String(128), nullable=False)
    model: Mapped[str] = mapped_column(String(255), nullable=False)
    part_number: Mapped[str | None] = mapped_column(String(128))
    kind: Mapped[str] = mapped_column(String(16), nullable=False)      # 裝得進哪一種槽：pcie、ocp、boss、uplink、psu、other
    #: ports（名稱保留 {module} 範本）、power、description、weight_kg、airflow、profile
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    #: 搜尋用：廠牌＋型號＋料號＋說明，只留小寫英數字
    search: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (Index("ix_module_library_kind", "kind"),)


class DeviceModel(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "device_models"

    manufacturer: Mapped[str] = mapped_column(String(128), nullable=False)
    model: Mapped[str] = mapped_column(String(255), nullable=False)
    part_number: Mapped[str | None] = mapped_column(String(128))
    #: 來自型號庫的哪一筆；NULL＝自己建立的
    library_slug: Mapped[str | None] = mapped_column(String(120), unique=True)
    #: 使用者改過規格：型號庫更新時不再覆蓋
    customized: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    device_type: Mapped[str | None] = mapped_column(String(16))        # 建立裝置時預設的類型（server、switch…）
    u_height: Mapped[Decimal] = mapped_column(Numeric(4, 1), default=Decimal(1), server_default="1", nullable=False)
    full_depth: Mapped[bool | None] = mapped_column(Boolean)
    airflow: Mapped[str | None] = mapped_column(String(32))
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    planning_w: Mapped[int | None] = mapped_column(Integer)            # 規劃用電（整台），找空位時預帶
    #: {ports: [{name, type, media, label, rear}], power: [{name, media, max_w}], outlets: [{name, media}], bays: 同上}
    components: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}", nullable=False)
    front_image: Mapped[str | None] = mapped_column(Text)              # 相對 upload_dir 的路徑
    rear_image: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        Index("uq_device_models_name", func.lower(manufacturer), func.lower(model), unique=True),
        CheckConstraint("u_height >= 0", name="ck_device_models_u_height"),
        CheckConstraint("weight_kg IS NULL OR weight_kg >= 0", name="ck_device_models_weight"),
        CheckConstraint("planning_w IS NULL OR planning_w >= 0", name="ck_device_models_planning_w"),
    )


class CardModel(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "card_models"

    manufacturer: Mapped[str] = mapped_column(String(128), default="", server_default="", nullable=False)   # 通用卡沒有廠牌
    model: Mapped[str] = mapped_column(String(255), nullable=False)
    part_number: Mapped[str | None] = mapped_column(String(128))
    kind: Mapped[str] = mapped_column(String(16), nullable=False)      # 裝得進哪一種槽（同插槽的 kind）
    height: Mapped[str | None] = mapped_column(String(2))              # fh 全高、lp 半高；NULL＝不知道或兩種擋板都有
    #: [{name, type, media}]，照第幾孔排；name 保留 {module} 範本
    ports: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    #: 從哪裡來：`library:<slug>`、`builtin:<代號>`、`custom:<規格>`。規格相同的自訂卡共用一筆，靠這個唯一鍵
    library_key: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    #: 自己填的規格，不是型號庫或內建的
    customized: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    #: 5.25 吋、3.5 吋外接槽的配件裝什麼：`6x2.5`、`4xM.2`、`ODD`；NULL＝面板上看不到（內部轉接架），或不是這種配件
    drives: Mapped[str | None] = mapped_column(String(16))
    #: 主機板的背板：[{k, x, y, n, m}]（board_panels）；不是背板的卡是 NULL
    panel: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB(none_as_null=True))
    #: 占連續幾槽（3 顆 3.5 吋的抽取架占兩個 5.25 吋槽）
    span: Mapped[int] = mapped_column(SmallInteger, default=1, server_default="1", nullable=False)

    __table_args__ = (CheckConstraint("height IS NULL OR height IN ('fh','lp')", name="ck_card_models_height"),
                      CheckConstraint("span BETWEEN 1 AND 6", name="ck_card_models_span"))


class DeviceCard(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "device_cards"

    device_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False)
    #: 裝在型號的哪一槽（device_models.components.bays 的 key）
    bay_key: Mapped[str] = mapped_column(String(32), nullable=False)
    card_model_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("card_models.id", ondelete="RESTRICT"), nullable=False, index=True)
    serial: Mapped[str | None] = mapped_column(String(128))
    notes: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (UniqueConstraint("device_id", "bay_key", name="uq_device_cards_slot"),)
