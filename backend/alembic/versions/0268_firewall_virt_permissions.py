"""permissions：防火牆（含路由器）可以逐台授權、虛擬化平台可以逐個叢集授權

只放寬可以授權的類型；現有的授權與看得到的範圍不變（「全域資料」照樣包含全部）。

Revision ID: 0268_firewall_virt_permissions
Revises: 0267_dns_permissions
Create Date: 2026-12-25
"""
from __future__ import annotations

from alembic import op

revision: str = "0268_firewall_virt_permissions"
down_revision: str | None = "0267_dns_permissions"
branch_labels = None
depends_on = None

_OLD = "'customer','section','subnet','ip','device','rack','location','infra','dns_server','dns_zone'"
_NEW = _OLD + ",'firewall','virt_cluster'"


def _check(types: str) -> None:
    op.execute("ALTER TABLE permissions DROP CONSTRAINT IF EXISTS permission_object_type_valid")
    op.execute(f"ALTER TABLE permissions ADD CONSTRAINT permission_object_type_valid CHECK (object_type IN ({types}))")


def upgrade() -> None:
    _check(_NEW)


def downgrade() -> None:
    op.execute("DELETE FROM permissions WHERE object_type IN ('firewall','virt_cluster')")
    _check(_OLD)
