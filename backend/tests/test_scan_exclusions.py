"""原碼掃描（SAST）的排除範圍在各工具設定檔裡一致（2026-12-12，比照 jt-doc-tools）。

客戶會請第三方做原碼檢測：測試碼（刻意放了假帳密、假權杖、攻擊字串）、測試靶、第三方函式庫、說明網站、
開發與發版工具都不算產品原碼，掃進去只會產生大量誤報（內部掃描的報告幾百項多半來自測試程式）。
同一份清單寫在 Sonar、Semgrep、Snyk、GitHub linguist 與三份 SECURITY.md 裡，一定會漂，所以逐一比對；
而且**產品原碼、安裝 / 升級 / 部署腳本、資料庫遷移、代理、CI 工作流程絕不可以被排除**。

改範圍時：先改這裡的清單，再改各設定檔與 SECURITY*.md（缺一處這支就紅）。
"""
from __future__ import annotations

import fnmatch
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

#: 測試碼（Sonar 另外標成 tests）
TESTS = ["backend/tests", "frontend/e2e", "frontend/src/**/__tests__", "scripts/tests"]

#: 唯一的排除清單
EXCLUDED = TESTS + [
    # 測試靶與安裝測試（開發機上用 Docker 起的模擬設備、全新安裝 / 升級關卡）
    "scripts/*-test-target", "scripts/router-test-targets", "scripts/kerberos-test-kdc",
    "scripts/test-fresh-install.sh", "scripts/test-upgrade.sh", "scripts/test-install-scenarios.sh",
    "scripts/smoke-test.sh", "scripts/upgrade-fixture.sql",
    # 第三方（元件弱點交給 SBOM / Dependabot）
    "frontend/src/vendor",
    # 說明網站（GitHub Pages）與截圖
    "docs",
    # 只在開發或發版時用的工具（服務與安裝腳本都不會執行）
    "scripts/publish", "frontend/scripts", "scripts/ci.sh", "scripts/dev.sh", "scripts/docs-shots.mjs",
    "scripts/gen-compliance-docs.py", "scripts/check-md-bold.py", "scripts/demo_dataset.py",
    "scripts/gen_floorplan.py",
    # 相依鎖定檔
    "frontend/pnpm-lock.yaml",
]

#: 絕不可以被排除（自己或任何上層路徑都不行）
NEVER_EXCLUDED = [
    "backend/app", "backend/alembic", "frontend/src/views", "frontend/src/api", "frontend/src/main.ts",
    "agent", "deploy", ".github/workflows",
    "scripts/jt-ipam.sh", "scripts/bootstrap.sh", "scripts/jt-ipam-upgrade.sh", "scripts/jt-ipam-sync.py",
    "scripts/jt-ipam-backup.sh", "scripts/run-backend.sh", "scripts/install-debian.sh", "scripts/sql",
    "scripts/guacd", "scripts/geoip_refresh.py", "scripts/oui_refresh.py",
    "scripts/generate-self-signed-cert.sh", "scripts/sign-agents.sh", "scripts/jt-ipam-tls-apply.py",
]


def _norm(p: str) -> str:
    return p.strip().rstrip("/").removesuffix("/**").rstrip("/")


def _sonar(prop: str) -> list[str]:
    txt = (ROOT / "sonar-project.properties").read_text(encoding="utf-8").replace("\\\n", "")
    m = re.search(rf"^{re.escape(prop)}=(.+)$", txt, re.M)
    assert m, f"sonar-project.properties 沒有 {prop}"
    return [x.strip() for x in m.group(1).split(",") if x.strip()]


def _lines(name: str) -> list[str]:
    return [x.strip() for x in (ROOT / name).read_text(encoding="utf-8").splitlines()
            if x.strip() and not x.strip().startswith("#")]


def _snyk() -> list[str]:
    return [x.strip()[2:].strip() for x in (ROOT / ".snyk").read_text(encoding="utf-8").splitlines()
            if x.strip().startswith("- ")]


CONFIGS = {
    "sonar-project.properties": lambda: _sonar("sonar.exclusions"),
    ".semgrepignore": lambda: _lines(".semgrepignore"),
    ".snyk": _snyk,
}


@pytest.mark.parametrize("name", list(CONFIGS))
def test_every_scanner_config_lists_exactly_the_same_exclusions(name: str) -> None:
    have = sorted({_norm(x) for x in CONFIGS[name]()})
    assert have == sorted(set(EXCLUDED)), f"{name} 與清單不同：少 {set(EXCLUDED) - set(have)}，多 {set(have) - set(EXCLUDED)}"


def test_sonar_marks_the_test_code_as_tests() -> None:
    assert sorted({_norm(x) for x in _sonar("sonar.test.inclusions")}) == sorted(TESTS)


def _tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=False).stdout
    files = out.split()
    if not files:   # 不是 git 工作目錄（例如打包後）：退回走檔案系統
        files = [str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts]
    return files


def _covers(pattern: str, path: str) -> bool:
    """pattern（已正規化）是否排除了 path：完全相同、是它的上層，或 glob 對上它自己或任何上層。"""
    parts = path.split("/")
    prefixes = ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]
    if "*" not in pattern:
        return pattern in prefixes
    pat = pattern.replace("**/", "*")      # fnmatch 的 * 本來就跨斜線
    return any(fnmatch.fnmatchcase(p, pat) for p in prefixes)


def test_every_excluded_path_exists() -> None:
    files = _tracked()
    missing = [p for p in EXCLUDED if not any(_covers(p, f) for f in files)]
    assert not missing, f"排除清單裡的路徑已經不存在：{missing}"


def test_product_code_is_never_excluded() -> None:
    hit = [(keep, pat) for keep in NEVER_EXCLUDED for pat in EXCLUDED if _covers(pat, keep)]
    assert not hit, f"產品原碼被排除了：{hit}"
    # 產品原碼裡真的有檔案沒被任何一條排除（防止 glob 寫太寬）
    files = _tracked()
    for keep in ("backend/app", "frontend/src/views", "agent", "deploy"):
        mine = [f for f in files if (f == keep or f.startswith(keep + "/")) and "/__tests__/" not in f]
        assert mine and all(not any(_covers(p, f) for p in EXCLUDED) for f in mine), keep


def test_bandit_skips_only_the_backend_tests() -> None:
    cfg = tomllib.loads((ROOT / "backend" / "pyproject.toml").read_text(encoding="utf-8"))
    assert cfg["tool"]["bandit"]["exclude_dirs"] == ["tests"]


def test_linguist_marks_vendored_docs_and_generated() -> None:
    attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    for line in ("frontend/src/vendor/** linguist-vendored", "docs/** linguist-documentation",
                 "frontend/pnpm-lock.yaml linguist-generated"):
        assert line in attrs, f".gitattributes 少了 {line}"


@pytest.mark.parametrize("doc", ["SECURITY.md", "SECURITY_zh-TW.md", "SECURITY_ja.md"])
def test_security_md_lists_the_scope(doc: str) -> None:
    txt = (ROOT / doc).read_text(encoding="utf-8")
    start = txt.index('<a id="scan-scope"></a>')
    title_end = txt.index("\n", txt.index("## ", start))
    nxt = txt.find("\n## ", title_end)
    sec = txt[start:nxt if nxt >= 0 else len(txt)]
    missing = [p for p in EXCLUDED if f"`{p}`" not in sec and f"`{p}/`" not in sec]
    assert not missing, f"{doc} 的原碼掃描範圍少了 {missing}"
