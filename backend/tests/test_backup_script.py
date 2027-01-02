"""每日備份腳本：失敗要留下看得到的原因，而且不可以毀掉同一天先前成功的那份。

prod（2026-10-08 發現）：一張 postgres 擁有的殘留表讓 pg_dump 每天都「permission denied」，
備份至少失敗了六週，每天留下一個空目錄；CLI 的 doctor 看到「最新的目錄存在」就說 OK，
系統診斷頁根本沒有這一項，所以沒有人知道。

這裡用假的 pg_dump 跑真正的腳本（不碰資料庫）。
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "jt-ipam-backup.sh"


def _run(tmp_path: Path, pg_dump_body: str, encrypt_exit: int | None = None) -> subprocess.CompletedProcess[str]:
    """`encrypt_exit`：None＝沒有後端（跳過加密那一步）；其他＝假的 `python -m app.cli.backup_encrypt` 的結束碼。"""
    app_dir = tmp_path / "app"
    if encrypt_exit is not None:
        py = app_dir / ".venv" / "bin" / "python"
        py.parent.mkdir(parents=True, exist_ok=True)
        # 0＝加密成功：標準輸入的 tar 原樣送到標準輸出（真的 CLI 是加密）；記下是誰在跑
        body = f'id -u > "{tmp_path}/ran-as"; echo "$HOME" > "{tmp_path}/home"; cat\n' if encrypt_exit == 0 else "echo 'PermissionError: no access' >&2\n"
        py.write_text(f"#!/bin/bash\n{body}exit {encrypt_exit}\n")
        py.chmod(0o755)
    fake = tmp_path / "bin"
    fake.mkdir(exist_ok=True)
    pg = fake / "pg_dump"
    pg.write_text("#!/bin/bash\n" + pg_dump_body)
    pg.chmod(0o755)
    env_file = tmp_path / "backend.env"
    env_file.write_text("POSTGRES_DB=jt_ipam\nPOSTGRES_USER=jt_ipam\nPOSTGRES_PASSWORD=x\n")
    env = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}", "BACKUP_DIR": str(tmp_path / "backups"),
           "ENV_FILE": str(env_file), "TLS_DIR": str(tmp_path / "no-tls"), "UPLOAD_DIR": str(tmp_path / "no-up"),
           "APP_DIR": str(app_dir)}
    return subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60)


def _status(tmp_path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in (tmp_path / "backups" / "last-run").read_text().splitlines():
        k, _, v = line.partition("=")
        out[k] = v
    return out


# 假的 pg_dump：找到 -f 後面的檔名寫入內容
_OK = 'while [[ $# -gt 0 ]]; do if [[ $1 == -f ]]; then echo dumpdata > "$2"; fi; shift; done\n'
_FAIL = ('echo "pg_dump: error: query failed: ERROR:  permission denied for table stray_backup_20260806" >&2\n'
         'while [[ $# -gt 0 ]]; do if [[ $1 == -f ]]; then echo partial > "$2"; fi; shift; done\nexit 1\n')


@pytest.mark.skipif(not SCRIPT.exists(), reason="no backup script")
def test_success_writes_a_status_file(tmp_path: Path) -> None:
    r = _run(tmp_path, _OK)
    assert r.returncode == 0, r.stderr
    st = _status(tmp_path)
    assert st["status"] == "ok"
    assert st["last_success_at"] == st["finished_at"]
    dumps = list((tmp_path / "backups").glob("*/*.dump"))
    assert len(dumps) == 1 and dumps[0].read_text().strip() == "dumpdata"


@pytest.mark.skipif(not SCRIPT.exists(), reason="no backup script")
def test_failure_records_the_reason_and_keeps_the_earlier_dump(tmp_path: Path) -> None:
    assert _run(tmp_path, _OK).returncode == 0
    first = _status(tmp_path)
    r = _run(tmp_path, _FAIL)
    assert r.returncode != 0
    st = _status(tmp_path)
    assert st["status"] == "fail"
    assert "permission denied for table stray_backup_20260806" in st["error"]
    assert st["last_success_at"] == first["last_success_at"]      # 上一次成功的時間留著
    # 同一天先前成功的那份不可以被失敗的這次蓋掉或截斷
    dumps = list((tmp_path / "backups").glob("*/*.dump"))
    assert len(dumps) == 1 and dumps[0].read_text().strip() == "dumpdata"
    assert not list((tmp_path / "backups").glob("*/*.partial"))
    # 權限問題要直接說怎麼修
    assert "OWNER TO" in r.stderr


@pytest.mark.skipif(not SCRIPT.exists(), reason="no backup script")
def test_first_ever_failure_leaves_no_empty_directory(tmp_path: Path) -> None:
    """失敗留下空目錄，會讓「最新的備份目錄」看起來像有備份。"""
    assert _run(tmp_path, _FAIL).returncode != 0
    assert not [p for p in (tmp_path / "backups").iterdir() if p.is_dir()]
    st = _status(tmp_path)
    assert st["status"] == "fail" and st.get("last_success_at", "") == ""


@pytest.mark.skipif(not SCRIPT.exists(), reason="no backup script")
def test_encrypted_backup_replaces_the_plain_directory(tmp_path: Path) -> None:
    r = _run(tmp_path, _OK, encrypt_exit=0)
    assert r.returncode == 0, r.stderr
    st = _status(tmp_path)
    assert st["status"] == "ok" and st["encrypted"] == "1"
    names = sorted(p.name for p in (tmp_path / "backups").iterdir())
    assert any(n.endswith(".jtbak") for n in names)
    assert not any((tmp_path / "backups" / n).is_dir() for n in names), "明文目錄應該已經刪掉"
    import tarfile
    f = next((tmp_path / "backups").glob("*.jtbak"))
    assert f.stat().st_mode & 0o077 == 0
    with tarfile.open(f) as t:
        assert any(n.endswith(".dump") for n in t.getnames())


@pytest.mark.skipif(os.geteuid() != 0, reason="needs root to switch to another account")
def test_application_code_does_not_run_as_root(tmp_path: Path) -> None:
    """備份以 root 執行，但後端的程式與套件屬於服務帳號：那一段要以那個帳號執行。"""
    for d in (tmp_path, *tmp_path.parents):
        if d != Path("/") and d.stat().st_uid == os.geteuid() and str(d) != "/tmp":      # 讓別的帳號走得進來
            d.chmod(0o755)
    tmp_path.chmod(0o777)
    (tmp_path / "app").mkdir()
    os.chown(tmp_path / "app", 65534, 65534)
    r = _run(tmp_path, _OK, encrypt_exit=0)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "ran-as").read_text().strip() == "65534"
    # 正式站台（2027-01-01）：帳號換了、家目錄還是 /root，資料庫程式庫讀 ~/.postgresql 被拒絕，加密就失敗
    import pwd
    assert (tmp_path / "home").read_text().strip() == pwd.getpwuid(65534).pw_dir
    assert not list((tmp_path / "backups").glob("*.partial"))


def test_a_link_in_place_of_the_dated_directory_is_refused(tmp_path: Path) -> None:
    from datetime import date
    (tmp_path / "backups").mkdir()
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "backups" / date.today().isoformat()).symlink_to(tmp_path / "elsewhere")
    assert _run(tmp_path, _OK).returncode != 0
    assert not list((tmp_path / "elsewhere").iterdir())


@pytest.mark.skipif(not SCRIPT.exists(), reason="no backup script")
def test_no_passphrase_keeps_the_plain_backup(tmp_path: Path) -> None:
    r = _run(tmp_path, _OK, encrypt_exit=3)
    assert r.returncode == 0, r.stderr
    assert _status(tmp_path)["encrypted"] == "0"


@pytest.mark.skipif(not SCRIPT.exists(), reason="no backup script")
def test_encryption_failure_fails_the_run_and_keeps_the_plain_copy(tmp_path: Path) -> None:
    r = _run(tmp_path, _OK, encrypt_exit=1)
    assert r.returncode != 0
    assert _status(tmp_path)["status"] == "fail"
    assert "PermissionError: no access" in _status(tmp_path)["error"], "狀態要寫出真正的原因"
    assert any(p.is_dir() for p in (tmp_path / "backups").iterdir()), "加密失敗時明文要留著"


def test_the_plain_copy_stays_when_the_encrypted_one_did_not_reach_the_disk(tmp_path: Path) -> None:
    (tmp_path / "bin").mkdir()
    sync = tmp_path / "bin" / "sync"
    sync.write_text("#!/bin/bash\necho 'sync: Input/output error' >&2\nexit 1\n")
    sync.chmod(0o755)
    r = _run(tmp_path, _OK, encrypt_exit=0)
    assert r.returncode != 0 and _status(tmp_path)["status"] == "fail"
    assert list((tmp_path / "backups").glob("*/*.dump")) and not list((tmp_path / "backups").glob("*.jtbak*"))


def test_the_unit_can_switch_to_the_service_account() -> None:
    """User=root＋NoNewPrivileges＋seccomp 類的沙箱設定：systemd 會拿掉 CAP_SETUID，加密那一段就切不過去
    （2027-01-01 安裝關卡與正式站台都重現；手動執行腳本看不到）。"""
    unit = (SCRIPT.parents[1] / "deploy" / "systemd" / "jt-ipam-backup.service").read_text(encoding="utf-8")
    lines = [x.strip() for x in unit.splitlines() if not x.lstrip().startswith("#")]
    assert not [x for x in lines if x.startswith(("User=", "Group=", "CapabilityBoundingSet="))]
    assert "NoNewPrivileges=true" in lines and "ProtectSystem=strict" in lines


@pytest.mark.skipif(os.geteuid() != 0, reason="needs root to switch to another account")
def test_a_program_directory_of_root_still_encrypts_as_the_service_account(tmp_path: Path) -> None:
    """1.0.47 起程式目錄屬於 root：改看服務以哪個帳號執行，不可以退回用 root 跑後端程式。"""
    for d in (tmp_path, *tmp_path.parents):
        if d != Path("/") and d.stat().st_uid == os.geteuid() and str(d) != "/tmp":
            d.chmod(0o755)
    tmp_path.chmod(0o777)
    (tmp_path / "bin").mkdir()
    sc = tmp_path / "bin" / "systemctl"
    sc.write_text('#!/bin/bash\n[[ "$*" == *"-p User"*"jt-ipam-backend.service"* ]] && echo nobody\n')
    sc.chmod(0o755)
    r = _run(tmp_path, _OK, encrypt_exit=0)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "ran-as").read_text().strip() == "65534"
