#!/usr/bin/env python3
"""The security report of a release: what was checked, the results, the exceptions, and what was not checked.

  report.py --version 1.2.3 --run ci-run.json --results DIR --out DIR [--sbom FILE] [--codeql alerts.json]

Run by .github/workflows/sbom.yml for a version tag; the two files it writes (English and Traditional Chinese) are attached
to the GitHub Release. Nothing is assumed: a result that is missing is reported as missing.

--run      `gh run view <id> --json jobs,url,headSha` of the CI run of the released commit
--results  the artifacts of that run: junit-backend.xml, junit-frontend.xml, zap-report.json, pip-audit.json, pnpm-audit.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET  # noqa: S405  -- reads the test results this project's own CI wrote
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RISK = {"3": ("High", "高"), "2": ("Medium", "中"), "1": ("Low", "低"), "0": ("Informational", "資訊")}


class Advisory:
    def __init__(self, line: str) -> None:
        self.id, self.fixed, self.title, tests = (x.strip() for x in line.split(" ; "))
        self.tests = [t.strip() for t in tests.split(",")]


def lines(name: str, base: Path = HERE) -> list[str]:
    f = base / name
    return [s for s in (x.strip() for x in f.read_text(encoding="utf-8").splitlines()) if s and not s.startswith("#")] if f.exists() else []


def advisories() -> list[Advisory]:
    return [Advisory(x) for x in lines("advisories.txt")]


def junit(path: Path) -> list[tuple[str, str]] | None:
    """[("<file>::<test>", passed | failed | skipped)], one entry per executed case; None when there is no usable file."""
    try:
        root = ET.parse(path).getroot()  # noqa: S314
    except (OSError, ET.ParseError):
        return None
    out = []
    for case in root.iter("testcase"):
        cls, name = case.get("classname") or "", re.sub(r"\[.*", "", case.get("name") or "", flags=re.S)
        where = f"frontend/{cls}" if "/" in cls else f"backend/{'/'.join(cls.split('.')[:2])}.py"
        state = "failed" if case.find("failure") is not None or case.find("error") is not None else \
            "skipped" if case.find("skipped") is not None else "passed"
        out.append((f"{where}::{name}", state))
    return out or None


def result_of(test: str, results: list[tuple[str, str]]) -> str | None:
    """A named test, or every test of a file: passed only when every case ran and passed."""
    hit = {v for k, v in results if k == test or ("::" not in test and k.startswith(test + "::"))}
    return next((x for x in ("failed", "skipped", "passed") if x in hit), None)


def load(path: Path) -> object | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def table(head: list[str], rows: list[list[str]]) -> str:
    cell = lambda s: str(s).replace("|", "\\|").replace("\n", " ")  # noqa: E731
    return "\n".join("| " + " | ".join(map(cell, r)) + " |" for r in [head, ["---"] * len(head), *rows]) + "\n"


def review(version: str, zh: bool) -> tuple[bool, str]:
    text = (HERE / "review.md").read_text(encoding="utf-8")
    head, body = text.split("\n---\n", 1)
    reviewed = head.split(":", 1)[1].strip()
    en, _, tw = body.partition("\n--- zh-TW\n")
    return reviewed == version, (tw if zh else en).strip() + "\n" if reviewed == version else (
        f"這一版沒有做源碼審查；最近一次審查的是 {reviewed}。\n" if zh else
        f"This version was not reviewed; the last reviewed version is {reviewed}.\n")


def build(a: argparse.Namespace, zh: bool) -> str:
    T = lambda en, tw: tw if zh else en  # noqa: E731
    res, missing = Path(a.results), T("**no result**", "**沒有結果**")
    word = {"passed": T("passed", "通過"), "failed": T("**failed**", "**失敗**"), "skipped": T("skipped", "略過"), None: missing,
            "success": T("passed", "通過"), "failure": T("**failed**", "**失敗**")}
    run = load(Path(a.run)) or {}
    out = [T(f"# jt-ipam {a.version}: security report\n", f"# jt-ipam {a.version} 安全檢測報告\n"),
           T("Written by the release workflow of the project. These are the project's own checks: not a certification and not a test by an outside laboratory.\n",
             "由專案的發版流程產生。這些是專案自行檢測的結果，不是認證，也不是外部實驗室的檢測。\n"),
           table([T("Item", "項目"), ""], [
               [T("Version", "版本"), a.version], [T("Commit", "Commit"), f"`{run.get('headSha') or '?'}`"],
               [T("Generated", "產生時間"), dt.datetime.now(dt.UTC).strftime("%Y-%m-%d %H:%M UTC")],
               [T("CI run", "CI 執行紀錄"), run.get("url") or missing]])]

    # 1. automated checks
    back, front = junit(res / "junit-backend.xml"), junit(res / "junit-frontend.xml")
    count = lambda r: missing if r is None else T("{p} passed, {f} failed, {s} skipped", "{p} 項通過、{f} 項失敗、{s} 項略過").format(  # noqa: E731
        **{k[0]: sum(v == k for _, v in r) for k in ("passed", "failed", "skipped")})
    jobs = [[j["name"], word.get(j.get("conclusion") or None, str(j.get("conclusion")))] for j in run.get("jobs", []) if "26.04" not in j["name"]]
    out += [T("## 1. Automated checks of this commit\n", "## 1. 這個 commit 的自動檢查\n"),
            table([T("CI job", "CI 工作"), T("Result", "結果")], jobs) if jobs else missing + "\n",
            table([T("Check", "檢查"), T("Result", "結果")], [
                [T("Backend tests (pytest with PostgreSQL)", "後端測試（pytest，含 PostgreSQL）"), count(back)],
                [T("Web UI unit tests (vitest)", "網頁單元測試（vitest）"), count(front)],
                [T("Static rules (ruff, including the security rules of bandit)", "靜態規則（ruff，含 bandit 的安全規則）"), T("part of the backend job above", "在上面的 backend 工作裡")]])]

    # 2. dependencies
    pip, pnpm = load(res / "pip-audit.json"), load(res / "pnpm-audit.json")
    allow = [x.split(None, 2) for x in lines("audit-allowlist.txt", ROOT / ".github")]
    today = dt.datetime.now(dt.UTC).date().isoformat()
    if not isinstance(pip, dict) or not isinstance(pip.get("dependencies"), list):
        pip = None                                        # an error document instead of a result
    found = None if pip is None else [(d["name"], d["version"], v["id"], [v["id"], *v.get("aliases", [])]) for d in pip.get("dependencies", []) for v in d.get("vulns", [])]
    known = {x[0] for x in allow if x[1] >= today}        # an exception that has ended does not count
    open_ = None if found is None else [f for f in found if not known & set(f[3])]
    sev = pnpm.get("metadata", {}).get("vulnerabilities") if isinstance(pnpm, dict) else None
    out += [T("## 2. Dependencies\n", "## 2. 相依套件\n"), table([T("Check", "檢查"), T("Result", "結果")], [
        ["pip-audit", missing if open_ is None else T("{n} packages, no open finding", "{n} 個套件，沒有未處理的項目").format(n=len(pip["dependencies"])) if not open_
         else "**" + ", ".join(f"{n} {v}: {i}" for n, v, i, _ in open_) + "**"],
        ["pnpm audit", missing if not sev else ", ".join(f"{k} {v}" for k, v in sev.items())]])]
    if allow:
        out += [T("Exceptions, each with an end date after which CI fails:\n", "例外，每一項都有到期日，過期 CI 會失敗：\n"),
                table([T("Id", "編號"), T("Until", "到期日"), T("Reason", "理由")],
                      [[x[0], x[1] if x[1] >= today else T("**ended {d}**", "**{d} 已到期**").format(d=x[1]), x[2]] for x in allow])]
    else:
        out.append(T("No exceptions.\n", "沒有例外。\n"))

    # 3. ZAP
    zap = load(res / "zap-report.json")
    base = {p[0]: p[2] for p in (x.split("\t", 2) for x in lines("zap-baseline.conf", ROOT / "deploy")) if len(p) == 3}
    out.append(T("## 3. OWASP ZAP baseline scan\n", "## 3. OWASP ZAP 基準掃描\n"))
    alerts = [al for s in zap["site"] for al in s.get("alerts", [])] if isinstance(zap, dict) and zap.get("site") else None
    if alerts is None:
        out.append(missing + "\n")
    else:
        new = [x for x in alerts if x["pluginid"] not in base]
        out += [T("Alerts outside the documented baseline: {n}.\n", "已寫明的基準以外的警示：{n} 項。\n").format(n=len(new)),
                table([T("Rule", "規則"), T("Risk", "風險"), T("Accepted because", "接受的理由")],
                      [[f"{x['pluginid']} {x.get('name', '')}", RISK.get(str(x.get("riskcode")), ("?", "?"))[zh],
                        base.get(x["pluginid"], T("**not accepted**", "**未接受**"))] for x in sorted(alerts, key=lambda x: -int(x.get("riskcode") or 0))])]

    # 4. CodeQL
    ql = load(Path(a.codeql)) if a.codeql else None
    out += [T("## 4. CodeQL\n", "## 4. CodeQL\n"), (missing if not isinstance(ql, list) else
            T("Open alerts on the default branch when this report was made: {n}.", "產生報告時，預設分支上未結案的警示：{n} 項。").format(n=len(ql))) + "\n"]

    # 5. review
    out += [T("## 5. Source code review\n", "## 5. 源碼審查\n"), review(a.version, zh)[1]]

    # 6. advisories
    both = None if back is None and front is None else [*(back or []), *(front or [])]
    out += [T("## 6. Published advisories and their regression tests\n", "## 6. 已公開的安全公告與回歸測試\n"),
            T("Every published advisory has tests that fail if the defect comes back.\n", "每一則公告都有測試，問題再出現時測試會失敗。\n"),
            table([T("Advisory", "公告"), T("Fixed in", "修正版本"), T("Defect", "問題"), T("Tests", "測試"), T("Result", "結果")],
                  [[x.id, x.fixed, x.title, ", ".join(f"`{t}`" for t in x.tests),
                    missing if both is None else word[max((result_of(t, both) for t in x.tests), key=lambda r: {"passed": 0, "skipped": 1, None: 2, "failed": 3}[r])]] for x in advisories()])]

    # 7. maintainer
    mine = [p for p in (x.split(" ; ") for x in lines("maintainer-checks.txt")) if p[0] == a.version]
    out += [T("## 7. Checks by the maintainer\n", "## 7. 維護者自己執行的檢查\n"),
            T("Run on a private test host; there is no public log.\n", "在維護者自己的測試主機上執行，沒有公開的紀錄。\n"),
            table([T("Check", "檢查"), T("Date", "日期"), T("Result", "結果")], [[p[2] if zh else p[1], p[3], p[4]] for p in mine]) if mine
            else T("None recorded for this version.\n", "這一版沒有登記。\n")]

    # 8. SBOM
    out.append(T("## 8. Software bill of materials\n", "## 8. 軟體物料清單\n"))
    sbom = Path(a.sbom) if a.sbom else None
    if sbom is not None and sbom.exists():
        n = len((load(sbom) or {}).get("components", []))
        out.append(T("`{f}` (CycloneDX 1.5, {n} components) is attached to the same release. SHA-256: `{h}`\n", "`{f}`（CycloneDX 1.5，{n} 個元件）附在同一個 Release。SHA-256：`{h}`\n").format(
            f=sbom.name, n=n, h=hashlib.sha256(sbom.read_bytes()).hexdigest()))
    else:
        out.append(missing + "\n")

    # 9. not checked
    out += [T("## 9. What was not checked\n", "## 9. 沒有檢查的部分\n"), T(
        "- No penetration test and no test by an outside organisation.\n"
        "- The ZAP scan in CI looks at the pages a visitor sees before signing in.\n"
        "- The source code of third-party packages; only known, published vulnerabilities are looked up.\n"
        "- The operating system, the database server, the reverse proxy and the devices of a site.\n"
        "- Python packages are installed in the newest version allowed when a site is installed or upgraded: the SBOM of a site (Admin > Version Info) can differ from the one of the release.\n",
        "- 沒有做滲透測試，也沒有外部單位的檢測。\n"
        "- CI 的 ZAP 掃描看的是登入前看得到的頁面。\n"
        "- 第三方套件的原始碼；只查已公開的漏洞。\n"
        "- 站台的作業系統、資料庫伺服器、反向代理與設備。\n"
        "- Python 套件在站台安裝或升級時裝當下允許的最新版：站台自己的物料清單（管理 > 版本資訊）可能跟 Release 的不同。\n")]
    return "\n".join(out)


def main() -> int:
    p = argparse.ArgumentParser()
    for k, need in (("version", True), ("run", True), ("results", True), ("out", True), ("sbom", False), ("codeql", False)):
        p.add_argument(f"--{k}", required=need)
    a = p.parse_args()
    for zh, tail in ((False, ""), (True, "_zh-TW")):
        f = Path(a.out) / f"jt-ipam-security-{a.version}{tail}.md"
        f.write_text(build(a, zh), encoding="utf-8")
        print(f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
