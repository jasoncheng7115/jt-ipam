"""`import app.models` 之後，每個外鍵都要找得到目標資料表。

2026-12-22：`ip_addresses.ocs_server_id` 指向 `ocs_servers`，但 `app/models/ocs.py` 沒有列在
`app/models/__init__.py`。只要行程沒有另外載入 OCS 的程式（代理回報、同步工作、測試），寫 IP 就丟
NoReferencedTableError。在另一個乾淨的行程裡檢查：同一輪測試的其他檔案會先把模型載入，看不出缺漏。
"""
from __future__ import annotations

import subprocess
import sys


def test_every_foreign_key_resolves_after_importing_models() -> None:
    code = ("import app.models\n"
            "from app.models.base import Base\n"
            "bad = []\n"
            "for t in Base.metadata.tables.values():\n"
            "    for fk in t.foreign_keys:\n"
            "        if fk.target_fullname.rsplit('.', 1)[0] not in Base.metadata.tables:\n"
            "            bad.append((t.name, fk.target_fullname))\n"
            "print(bad)\n")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)  # noqa: S603
    assert out.stdout.strip().splitlines()[-1] == "[]", out.stdout
