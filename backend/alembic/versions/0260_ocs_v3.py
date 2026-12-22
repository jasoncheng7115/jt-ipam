"""OCS Inventory 3.x：整合的 API 類型與網頁介面網址；IP 上的 OCS 資料記下是哪一套寫的。

客戶 2026-12-22：OCS 換成 3.1.0 之後整合只剩 404 —— 3.x 沒有 /ocsapi/v1，是另一套 API。
`ip_addresses.ocs_server_id`：以前 IP 上的 OCS 欄位不記是哪一套寫的，好幾套並存時電腦編號會撞在一起、
也不敢清掉過期資料。升級時只有一套 OCS 才回填（好幾套時不猜，下一次同步對到就會寫上）。

Revision ID: 0260_ocs_v3
Revises: 0259_vpn_networks
Create Date: 2026-12-22
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0260_ocs_v3"
down_revision: str | None = "0259_vpn_networks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ocs_servers", sa.Column("api_family", sa.String(8), nullable=False, server_default="v2"))
    op.create_check_constraint("ck_ocs_api_family", "ocs_servers", "api_family in ('v2','v3')")
    op.add_column("ocs_servers", sa.Column("web_url", sa.Text()))
    op.add_column("ip_addresses", sa.Column(
        "ocs_server_id", postgresql.UUID(as_uuid=True),
        sa.ForeignKey("ocs_servers.id", ondelete="SET NULL", name="fk_ip_addresses_ocs_server_id"), nullable=True))
    op.execute("""
        UPDATE ip_addresses SET ocs_server_id = (SELECT id FROM ocs_servers)
         WHERE (ocs_id IS NOT NULL OR last_seen_ocs IS NOT NULL) AND (SELECT count(*) FROM ocs_servers) = 1
    """)


def downgrade() -> None:
    op.drop_column("ip_addresses", "ocs_server_id")
    op.drop_column("ocs_servers", "web_url")
    op.drop_constraint("ck_ocs_api_family", "ocs_servers", type_="check")
    op.drop_column("ocs_servers", "api_family")
