"""permissions：DNS 伺服器、DNS 網域與「全域資料」可以授權

以前只要有任一類物件的「全部」授權（例如全部子網路），就連 DNS、防火牆、NAT、VPN、虛擬化都看得到，
而且沒有辦法只給其中一部分。改成獨立的授權類型 `infra`（全域資料），DNS 另外可以逐台、逐網域授權。

升級時替原本就看得到全域資料的帳號與群組補上 `infra`，看得到的範圍不變。

Revision ID: 0267_dns_permissions
Revises: 0266_nat_ext_address
Create Date: 2026-12-25
"""
from __future__ import annotations

from alembic import op

revision: str = "0267_dns_permissions"
down_revision: str | None = "0266_nat_ext_address"
branch_labels = None
depends_on = None

_OLD = "'customer','section','subnet','ip','device','rack','location'"
_NEW = _OLD + ",'infra','dns_server','dns_zone'"

#: 系統匯入舊版的匯出檔時也做同一件事（system_transfer/importer._keep_global_read）
KEEP_GLOBAL_READ = """
        INSERT INTO permissions (id, object_type, object_id, principal_type, principal_id, level, created_at, updated_at)
        SELECT gen_random_uuid(), 'infra', NULL, p.principal_type, p.principal_id, 'read', now(), now()
        FROM (SELECT DISTINCT principal_type, principal_id FROM permissions
              WHERE object_id IS NULL
                AND object_type IN ('customer','section','subnet','device','rack','location')) p
        WHERE NOT EXISTS (SELECT 1 FROM permissions x WHERE x.object_type = 'infra'
                          AND x.principal_type = p.principal_type AND x.principal_id = p.principal_id)
    """


def _check(types: str) -> None:
    # 名稱照 0052 建立時的（沒有 ck_ 字首），op.drop_constraint 會照命名慣例加上字首而找不到
    op.execute("ALTER TABLE permissions DROP CONSTRAINT IF EXISTS permission_object_type_valid")
    op.execute(f"ALTER TABLE permissions ADD CONSTRAINT permission_object_type_valid CHECK (object_type IN ({types}))")


def upgrade() -> None:
    _check(_NEW)
    # 哪些「全部」授權原本算全域讀取：與 0.x 起的 require_global_read 相同（全部 IP 不算）
    op.execute(KEEP_GLOBAL_READ)


def downgrade() -> None:
    op.execute("DELETE FROM permissions WHERE object_type IN ('infra','dns_server','dns_zone')")
    _check(_OLD)
