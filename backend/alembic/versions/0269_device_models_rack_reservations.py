"""裝置型號庫（device_library、device_models、devices.device_model_id）與機櫃空間預留（rack_reservations）

型號庫的內容由程式匯入（隨附一份，之後每週更新），遷移只建表，不動現有的裝置。

Revision ID: 0269_device_models_rack_resv
Revises: 0268_firewall_virt_permissions
Create Date: 2026-12-25
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "0269_device_models_rack_resv"
down_revision: str | None = "0268_firewall_virt_permissions"
branch_labels = None
depends_on = None


def _stamps() -> list[sa.Column]:
    return [sa.Column(n, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
            for n in ("created_at", "updated_at")]


def _id() -> sa.Column:
    return sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def upgrade() -> None:
    op.create_table(
        "device_library",
        sa.Column("slug", sa.String(120), primary_key=True),
        sa.Column("path", sa.Text, nullable=False),
        sa.Column("blob_sha", sa.String(64), nullable=False),
        sa.Column("manufacturer", sa.String(128), nullable=False),
        sa.Column("model", sa.String(255), nullable=False),
        sa.Column("part_number", sa.String(128)),
        sa.Column("u_height", sa.Numeric(4, 1), nullable=False),
        sa.Column("data", JSONB, nullable=False),
        sa.Column("front_image", sa.Text),
        sa.Column("rear_image", sa.Text),
        sa.Column("search", sa.Text, nullable=False),
    )
    op.create_index("ix_device_library_manufacturer", "device_library", ["manufacturer"])
    op.create_table(
        "device_models",
        _id(),
        sa.Column("manufacturer", sa.String(128), nullable=False),
        sa.Column("model", sa.String(255), nullable=False),
        sa.Column("part_number", sa.String(128)),
        sa.Column("library_slug", sa.String(120), unique=True),
        sa.Column("customized", sa.Boolean, server_default=sa.false(), nullable=False),
        sa.Column("device_type", sa.String(16)),
        sa.Column("u_height", sa.Numeric(4, 1), server_default="1", nullable=False),
        sa.Column("full_depth", sa.Boolean),
        sa.Column("airflow", sa.String(32)),
        sa.Column("weight_kg", sa.Numeric(8, 2)),
        sa.Column("planning_w", sa.Integer),
        sa.Column("components", JSONB, server_default="{}", nullable=False),
        sa.Column("front_image", sa.Text),
        sa.Column("rear_image", sa.Text),
        sa.Column("notes", sa.Text),
        *_stamps(),
        sa.CheckConstraint("u_height >= 0", name="ck_device_models_u_height"),
        sa.CheckConstraint("weight_kg IS NULL OR weight_kg >= 0", name="ck_device_models_weight"),
        sa.CheckConstraint("planning_w IS NULL OR planning_w >= 0", name="ck_device_models_planning_w"),
    )
    op.create_index("uq_device_models_name", "device_models",
                    [sa.text("lower(manufacturer)"), sa.text("lower(model)")], unique=True)
    op.add_column("devices", sa.Column("device_model_id", UUID(as_uuid=True),
                                       sa.ForeignKey("device_models.id", ondelete="SET NULL")))
    op.create_index("ix_devices_device_model_id", "devices", ["device_model_id"])
    op.create_table(
        "rack_reservations",
        _id(),
        sa.Column("rack_id", UUID(as_uuid=True), sa.ForeignKey("racks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("u_position", sa.Integer, nullable=False),
        sa.Column("u_size", sa.Integer, nullable=False),
        sa.Column("rack_face", sa.String(8)),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("device_model_id", UUID(as_uuid=True), sa.ForeignKey("device_models.id", ondelete="SET NULL")),
        sa.Column("customer_id", UUID(as_uuid=True), sa.ForeignKey("customers.id", ondelete="SET NULL")),
        sa.Column("planning_w", sa.Integer),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("description", sa.Text),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        *_stamps(),
        sa.CheckConstraint("u_position >= 1 AND u_size >= 1", name="ck_rack_reservations_range"),
        sa.CheckConstraint("rack_face IS NULL OR rack_face IN ('front','rear')", name="ck_rack_reservations_face"),
        sa.CheckConstraint("planning_w IS NULL OR planning_w >= 0", name="ck_rack_reservations_watts"),
    )
    for c in ("rack_id", "device_model_id", "customer_id", "expires_at"):
        op.create_index(f"ix_rack_reservations_{c}", "rack_reservations", [c])


def downgrade() -> None:
    op.drop_table("rack_reservations")
    op.drop_index("ix_devices_device_model_id", table_name="devices")
    op.drop_column("devices", "device_model_id")
    op.drop_table("device_models")
    op.drop_table("device_library")
