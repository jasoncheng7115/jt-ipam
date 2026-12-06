"""連接埠的 VLAN 設定：PVID、untagged / tagged VLAN、模式與來源（SNMP Q-BRIDGE / Cisco、MikroTik、LibreNMS）。

Revision ID: 0256_port_vlans
Revises: 0255_fortigate_sdwan
Create Date: 2026-12-05
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0256_port_vlans"
down_revision: str | None = "0255_fortigate_sdwan"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("device_ports", sa.Column("vlan_mode", sa.String(8)))
    op.add_column("device_ports", sa.Column("pvid", sa.Integer()))
    op.add_column("device_ports", sa.Column("untagged_vlans", postgresql.ARRAY(sa.Integer())))
    op.add_column("device_ports", sa.Column("tagged_vlans", postgresql.ARRAY(sa.Integer())))
    op.add_column("device_ports", sa.Column("vlan_source", sa.String(64)))
    op.add_column("device_ports", sa.Column("vlan_seen_at", sa.DateTime(timezone=True)))
    # VLAN 頁「這個 VLAN 在哪些埠」：用 untagged / tagged 陣列查
    op.create_index("ix_device_ports_untagged_vlans", "device_ports", ["untagged_vlans"], postgresql_using="gin")
    op.create_index("ix_device_ports_tagged_vlans", "device_ports", ["tagged_vlans"], postgresql_using="gin")


def downgrade() -> None:
    op.drop_index("ix_device_ports_tagged_vlans", table_name="device_ports")
    op.drop_index("ix_device_ports_untagged_vlans", table_name="device_ports")
    for c in ("vlan_seen_at", "vlan_source", "tagged_vlans", "untagged_vlans", "pvid", "vlan_mode"):
        op.drop_column("device_ports", c)
