"""機櫃空間預留（0269）：先把一段 U 位留給某個用途，到期自動失效。

預留中的位置放不了別的裝置（services/rack.assert_placement_ok），要放請先「放入裝置」或釋放。
`rack_face` 為空＝前後都留（整台深度的設備）。過期的列保留一段時間供查閱，不佔位置。
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class RackReservation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "rack_reservations"

    rack_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("racks.id", ondelete="CASCADE"), nullable=False, index=True)
    u_position: Mapped[int] = mapped_column(Integer, nullable=False)
    u_size: Mapped[int] = mapped_column(Integer, nullable=False)
    rack_face: Mapped[str | None] = mapped_column(String(8))
    name: Mapped[str] = mapped_column(String(128), nullable=False)      # 給誰、什麼用途
    device_model_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("device_models.id", ondelete="SET NULL"), index=True)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), index=True)
    planning_w: Mapped[int | None] = mapped_column(Integer)             # 預計用電：找空位時一起扣掉
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True)

    __table_args__ = (
        CheckConstraint("u_position >= 1 AND u_size >= 1", name="ck_rack_reservations_range"),
        CheckConstraint("rack_face IS NULL OR rack_face IN ('front','rear')", name="ck_rack_reservations_face"),
        CheckConstraint("planning_w IS NULL OR planning_w >= 0", name="ck_rack_reservations_watts"),
    )
