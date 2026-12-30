"""An upgrade stops the jt-ipam timers and their jobs; a job that was cut off is run again at the end.

A weekly job (device library, fingerprints) that was interrupted used to wait a whole week.
The two pieces of the script are run with a stand-in ``systemctl``.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "jt-ipam.sh"

FAKE = """#!/bin/bash
echo "$*" >> "$CALLS"
case "$1 $2" in
  "list-units --type=timer") printf 'jt-ipam-sync.timer loaded active\\njt-ipam-oui-refresh.timer loaded active\\njt-ipam-backup.timer loaded active\\n';;
  "is-active jt-ipam-oui-refresh.service") echo activating; exit 3;;
  "is-active jt-ipam-backup.service") echo failed; exit 3;;
  "is-active jt-ipam-sync.service") echo inactive; exit 3;;
esac
"""


def _between(text: str, start: str, end: str) -> str:
    i = text.index(start)
    return text[i : text.index(end, i)]


def test_only_the_job_that_was_running_is_run_again(tmp_path: Path) -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    stop = _between(text, "    mapfile -t PAUSED_TIMERS", '    systemctl stop "$SVC"')
    resume = _between(text, "    # background timers paused for the data check", "    local _rdy_tls")
    fake = tmp_path / "systemctl"
    fake.write_text(FAKE, encoding="utf-8")
    fake.chmod(0o755)
    calls = tmp_path / "calls"
    out = subprocess.run(  # noqa: S603 -- our own script, stand-in systemctl
        ["bash", "-c", f"set -euo pipefail\nSVC=x; log() {{ echo \"$*\"; }}; warn() {{ log \"$*\"; }}\n{stop}\n{resume}"],  # noqa: S607
        env={"PATH": f"{tmp_path}:{os.environ['PATH']}", "CALLS": str(calls)}, capture_output=True, text=True, check=False,
    )
    assert out.returncode == 0, out.stderr
    lines = calls.read_text(encoding="utf-8").splitlines()
    assert [x for x in lines if x.startswith("start --no-block")] == ["start --no-block jt-ipam-oui-refresh.service"]
    for t in ("sync", "oui-refresh", "backup"):
        assert f"stop jt-ipam-{t}.timer jt-ipam-{t}.service" in lines
        assert f"start jt-ipam-{t}.timer" in lines
    assert lines.index("start jt-ipam-backup.timer") < lines.index("start --no-block jt-ipam-oui-refresh.service")
