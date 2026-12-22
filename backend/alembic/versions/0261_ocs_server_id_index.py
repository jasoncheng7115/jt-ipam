"""ip_addresses.ocs_server_id 補索引：刪除 OCS 整合時外鍵檢查才不必整表掃描（0260 漏了）。

Revision ID: 0261_ocs_server_id_index
Revises: 0260_ocs_v3
Create Date: 2026-12-22
"""
from __future__ import annotations

from alembic import op

revision: str = "0261_ocs_server_id_index"
down_revision: str | None = "0260_ocs_v3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_ip_addresses_ocs_server_id", "ip_addresses", ["ocs_server_id"])


def downgrade() -> None:
    op.drop_index("ix_ip_addresses_ocs_server_id", table_name="ip_addresses")
