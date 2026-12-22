"""重啟後端要能在 systemd 的時限內自己收完。

uvicorn 預設會一直等到所有連線結束；開著的主控台、AI 對話與代理的長輪詢不會自己結束，
等到 TimeoutStopSec 就被 SIGKILL，收尾（稽核、連線池）做到一半。"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_uvicorn_gives_up_waiting_before_systemd_kills_it() -> None:
    run = (ROOT / "scripts/run-backend.sh").read_text(encoding="utf-8")
    m = re.search(r"--timeout-graceful-shutdown[\"']?\s+[\"']?(\d+)", run)
    assert m, "run-backend.sh 沒有帶 --timeout-graceful-shutdown"
    unit = (ROOT / "deploy/systemd/jt-ipam-backend.service").read_text(encoding="utf-8")
    stop = int(re.search(r"^TimeoutStopSec=(\d+)", unit, re.M).group(1))
    assert 0 < int(m.group(1)) <= stop - 5, "留給收尾的時間不夠，會被 SIGKILL"
