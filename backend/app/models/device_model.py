"""裝置型號（0269）。

- `device_library`：社群型號庫（netbox-community/devicetype-library，CC0）的本機副本，一個型號一列。
  由 services/device_library.py 匯入與自動更新，整批可以重來，使用者不直接改它。
- `device_models`：這個站台用到的型號。從型號庫選用時複製一份過來，也可以自己建立；裝置連的是這一張，
  所以上游改名或刪掉一個型號，不會影響已經在用的裝置。
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, Index, Integer, Numeric, String, Text, false, func
from sqlalchemy.dialects.postgresql import JSONB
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
    #: 其餘規格：full_depth、airflow、weight_kg、powered、ports、power、outlets
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    front_image: Mapped[str | None] = mapped_column(Text)              # 不再使用：型號的圖自己畫，不下載上游的照片
    rear_image: Mapped[str | None] = mapped_column(Text)
    #: 搜尋用：廠牌＋型號＋料號，只留小寫英數字
    search: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (Index("ix_device_library_manufacturer", "manufacturer"),)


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
    #: {ports: [{name, type, media, label, rear}], power: [{name, media, max_w}], outlets: [{name, media}]}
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

