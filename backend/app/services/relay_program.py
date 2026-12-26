"""轉送節點的程式檔：版本，以及安裝與更新要用的檔案包。"""
from __future__ import annotations

import gzip
import io
import re
import tarfile
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PROGRAM = ROOT / "agent" / "jt_ipam_relay.py"
INSTALLER = ROOT / "agent" / "jt-ipam-relay-node-installer.sh"
#: 節點安裝與更新要用的檔案清單：每個檔案的 sha256，由 scripts/sign-agents.sh 產生並簽章。
#: 節點只裝簽章驗得過、而且比目前新的（清單第一行的 serial）。
MANIFEST = ROOT / "agent" / "relay-package.sha256"
SIGNATURE = ROOT / "agent" / "relay-package.sha256.sig"


def package_files() -> list[str]:
    return [line.split("  ", 1)[1] for line in MANIFEST.read_text(encoding="ascii").splitlines()
            if line and not line.startswith("#")]


@lru_cache(maxsize=4)
def _version(mtime: int, size: int) -> str:
    found = re.search(rb'^VERSION = "([^"]+)"', PROGRAM.read_bytes(), re.M)
    return found[1].decode() if found else ""


def program_version() -> str:
    try:
        st = PROGRAM.stat()
    except OSError:
        return ""
    return _version(st.st_mtime_ns, st.st_size)


def package() -> bytes:
    """安裝用的 tar.gz。內容固定，同一版每次都一樣（時間與擁有者歸零）。"""
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz, tarfile.open(fileobj=gz, mode="w") as tar:
        for name in package_files():
            raw = (ROOT / name).read_bytes()
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(raw), 0o644
            tar.addfile(info, io.BytesIO(raw))
    return buf.getvalue()
