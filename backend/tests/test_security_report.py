"""每版的安全檢測報告（security/report.py）：公告都有存在的測試、結果照實寫、缺了就說缺了。"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("security_report", ROOT / "security" / "report.py")
assert spec and spec.loader
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


def test_every_advisory_names_tests_that_exist() -> None:
    items = report.advisories()
    assert len(items) >= 7 and len({a.id for a in items}) == len(items)
    for a in items:
        assert re.fullmatch(r"GHSA(-[0-9a-z]{4}){3}", a.id) and re.fullmatch(r"\d+\.\d+\.\d+", a.fixed), a.id
        for t in a.tests:
            path, _, name = t.partition("::")
            text = (ROOT / path).read_text(encoding="utf-8")
            assert re.search(rf"def {name}\(" if name else r"\bdef test_|\bit[.(]", text), f"{a.id}: {t}"


def test_lists_keep_their_format() -> None:
    for line in report.lines("maintainer-checks.txt"):
        assert re.fullmatch(r"\d+\.\d+\.\d+ ; .+ ; .+ ; \d{4}-\d{2}-\d{2} ; .+", line), line
    for zh in (False, True):
        ok, text = report.review((ROOT / "security/review.md").read_text(encoding="utf-8").split("\n")[0].split()[1], zh)
        assert ok and "Codex" in text


def _run(tmp_path: Path, files: dict[str, object]) -> tuple[str, str]:
    res = tmp_path / "results"
    res.mkdir()
    for name, data in files.items():
        (res / name).write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    (tmp_path / "run.json").write_text(json.dumps({"url": "https://ci.example/1", "headSha": "abc", "jobs": [
        {"name": "backend (ubuntu-24.04)", "conclusion": "success"}, {"name": "backend (ubuntu-26.04)", "conclusion": "failure"}]}))
    r = subprocess.run([sys.executable, str(ROOT / "security/report.py"), "--version", "9.9.9", "--run", str(tmp_path / "run.json"),
                        "--results", str(res), "--out", str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    en, zh = [(tmp_path / f"jt-ipam-security-9.9.9{t}.md").read_text(encoding="utf-8") for t in ("", "_zh-TW")]
    return en, zh


def test_missing_results_are_reported_as_missing(tmp_path: Path) -> None:
    en, zh = _run(tmp_path, {})
    assert en.count("**no result**") >= 6 and zh.count("**沒有結果**") >= 6
    assert "This version was not reviewed" in en and "這一版沒有做源碼審查" in zh
    assert "None recorded for this version" in en and "26.04" not in en


def test_results_are_reported_as_they_are(tmp_path: Path) -> None:
    case = '<testcase classname="{}" name="{}">{}</testcase>'
    back = "<testsuites><testsuite>" + "".join([
        case.format("tests.test_api_token_scope", "test_a[x]", ""), case.format("tests.test_api_token_scope", "test_a[y]", ""), case.format("tests.test_rbac_gaps", "test_b", "<failure/>"),
        case.format("tests.test_rbac_gaps", "test_webhook_notify_goes_through_ssrf_guard", ""), case.format("tests.test_safe_http_guard", "test_c", ""),
        case.format("tests.test_oidc_id_token_verify", "test_token_request_encodes_every_field", "<skipped/>")]) + "</testsuite></testsuites>"
    front = '<testsuites><testsuite><testcase classname="src/utils/__tests__/safeRedirect.test.ts" name="a &gt; b"/>' \
            '<testcase classname="src/api/__tests__/client.test.ts" name="c"/></testsuite></testsuites>'
    en, zh = _run(tmp_path, {
        "junit-backend.xml": back, "junit-frontend.xml": front,
        "pip-audit.json": {"dependencies": [{"name": "a", "version": "1", "vulns": []}, {"name": "b", "version": "2", "vulns": [
            {"id": "PYSEC-1", "aliases": ["CVE-2099-1"]}]}]},
        "pnpm-audit.json": {"metadata": {"vulnerabilities": {"low": 0, "high": 2}}},
        "zap-report.json": {"site": [{"alerts": [{"pluginid": "10055", "riskcode": "2", "name": "CSP"}, {"pluginid": "99999", "riskcode": "3", "name": "New"}]}]}})
    row = {ln.split(" | ")[0][2:]: ln.rsplit(" | ", 1)[1].rstrip(" |") for ln in en.splitlines() if ln.startswith("| GHSA-")}
    assert row["GHSA-75w9-p7q7-7c25"] == "passed" and row["GHSA-m2gg-gf9p-v54p"] == "**failed**" and row["GHSA-vp8w-xfgq-69rh"] == "passed"
    assert row["GHSA-p93j-35qm-2r5j"] == "skipped" and row["GHSA-p979-6ff6-rf28"] == "passed" and row["GHSA-v76m-fp5q-f7jr"] == "**no result**"
    assert "4 passed, 1 failed, 1 skipped" in en and "b 2: PYSEC-1" in en and "high 2" in en
    assert "Alerts outside the documented baseline: 1." in en and "**not accepted**" in en and "已寫明的基準以外的警示：1 項" in zh


def test_broken_files_and_ended_exceptions(tmp_path: Path, monkeypatch) -> None:
    en, _zh = _run(tmp_path, {"junit-backend.xml": "<testsuites><testsuite>", "pip-audit.json": {"error": "x"}, "pnpm-audit.json": {"error": {"code": "E"}},
                              "zap-report.json": {"site": []}})
    assert en.count("**no result**") >= 8
    monkeypatch.setattr(report, "lines", lambda name, base=None: ["CVE-2099-1  2020-01-01  reason"] if "allow" in name else [])
    (tmp_path / "results" / "pip-audit.json").write_text(json.dumps({"dependencies": [
        {"name": "b", "version": "2", "vulns": [{"id": "PYSEC-1", "aliases": ["CVE-2099-1"]}]}]}))
    a = report.argparse.Namespace(version="9.9.9", run=str(tmp_path / "run.json"), results=str(tmp_path / "results"), sbom=None, codeql=None)
    text = report.build(a, False)
    assert "b 2: PYSEC-1" in text and "**ended 2020-01-01**" in text


def test_the_release_workflow_builds_the_report() -> None:
    yaml = pytest.importorskip("yaml")
    wf = yaml.safe_load((ROOT / ".github/workflows/sbom.yml").read_text(encoding="utf-8"))
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    steps = "\n".join(s.get("run", "") for s in wf["jobs"]["report"]["steps"])
    for artifact in re.search(r"for n in ([\w -]+); do gh run download", steps)[1].split():
        assert f"name: {artifact}" in ci, artifact
    for f in ("junit-backend.xml", "junit-frontend.xml", "pip-audit.json", "pnpm-audit.json", "zap-report.json"):
        assert f in ci, f
