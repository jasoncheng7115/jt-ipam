"""cloudflare：Cloudflare 公開 DNS（唯讀拉取）

- dns_servers.type 加 'cloudflare'
- dns_records.type 加 'CAA'：比對群組可以勾 CAA，但這裡的條件漏了它，勾了就整台拉取失敗
- integration_own_addresses.interfaces：位址在哪個介面上（有好幾個公網位址時，才知道公開 DNS 的名稱對到哪條 NAT）
- dns_records.proxied／comment：Cloudflare 的代理開關（橘色雲朵）與紀錄備註；其他來源留空

Revision ID: 0262_cloudflare_dns
Revises: 0261_ocs_server_id_index
Create Date: 2026-12-22
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0262_cloudflare_dns"
down_revision: str | None = "0261_ocs_server_id_index"
branch_labels = None
depends_on = None

_OLD_SRV = "type IN ('powerdns','bind9','unbound_opnsense','windows_dns','univention_ucs','technitium')"
_NEW_SRV = "type IN ('powerdns','bind9','unbound_opnsense','windows_dns','univention_ucs','technitium','cloudflare')"
_OLD_REC = "type IN ('A','AAAA','PTR','CNAME','MX','TXT','SRV','NS','SOA')"
_NEW_REC = "type IN ('A','AAAA','PTR','CNAME','MX','TXT','SRV','NS','SOA','CAA')"


def upgrade() -> None:
    op.drop_constraint("ck_dns_servers_type_valid", "dns_servers", type_="check")
    op.create_check_constraint("ck_dns_servers_type_valid", "dns_servers", _NEW_SRV)
    op.drop_constraint("ck_dns_records_type_valid", "dns_records", type_="check")
    op.create_check_constraint("ck_dns_records_type_valid", "dns_records", _NEW_REC)
    op.add_column("dns_records", sa.Column("proxied", sa.Boolean(), nullable=True))
    op.add_column("dns_records", sa.Column("comment", sa.Text(), nullable=True))
    op.add_column("integration_own_addresses", sa.Column("interfaces", JSONB(), nullable=True))


def downgrade() -> None:
    op.execute("DELETE FROM encrypted_secrets WHERE object_type = 'dns_server' "
               "AND object_id IN (SELECT id FROM dns_servers WHERE type = 'cloudflare')")
    op.execute("DELETE FROM dns_servers WHERE type = 'cloudflare'")
    op.execute("DELETE FROM dns_records WHERE type = 'CAA'")
    op.drop_column("integration_own_addresses", "interfaces")
    op.drop_column("dns_records", "comment")
    op.drop_column("dns_records", "proxied")
    op.drop_constraint("ck_dns_records_type_valid", "dns_records", type_="check")
    op.create_check_constraint("ck_dns_records_type_valid", "dns_records", _OLD_REC)
    op.drop_constraint("ck_dns_servers_type_valid", "dns_servers", type_="check")
    op.create_check_constraint("ck_dns_servers_type_valid", "dns_servers", _OLD_SRV)
