"""API 手冊寫的 MCP 工具數量要跟實際一致：總數、逐物件、全域、管理員限定、會異動。"""
import re
from pathlib import Path

import pytest
from app.mcp import tools as t

HTML = (Path(__file__).resolve().parents[2] / "docs" / "api.html").read_text(encoding="utf-8")
ALL = set(t.TOOLS)
TIERS = {"util": t.UTILITY_TOOLS, "global": t.GLOBAL_READ_TOOLS, "admin": t.ADMIN_TOOLS, "mutating": t.MUTATING_TOOLS,
         "scoped": t.DNS_SCOPED_TOOLS | t.FIREWALL_SCOPED_TOOLS | t.VIRT_SCOPED_TOOLS}


@pytest.mark.parametrize(("pattern", "count"), [
    (r"There are currently (\d+) tools", len(ALL)), (r"目前有 (\d+) 個工具", len(ALL)), (r"現在ツールは (\d+) 個", len(ALL)),
    (r"Calculators, external lookups and the UI map \((\d+)", len(ALL & TIERS["util"])),
    (r"Per-object data \((\d+)", len(ALL.difference(*TIERS.values()))), (r"逐物件資料（(\d+) 個", len(ALL.difference(*TIERS.values()))),
    (r"Global infrastructure \((\d+)", len(ALL & TIERS["global"])), (r"全域基礎設施（(\d+) 個", len(ALL & TIERS["global"])),
    (r"Admin-only, nothing is written \((\d+)", len(ALL & TIERS["admin"])), (r"Mutating \((\d+)", len(ALL & TIERS["mutating"])),
    (r"會異動資料（(\d+) 個", len(ALL & TIERS["mutating"])),
])
def test_the_manual_counts_the_tools(pattern, count) -> None:
    assert [int(n) for n in re.findall(pattern, HTML)] == [count]
