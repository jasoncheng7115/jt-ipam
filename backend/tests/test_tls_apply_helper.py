"""scripts/jt-ipam-tls-apply.py：網頁更換本站憑證（直接模式 uvicorn）的 root 端套用程式（2026-12-15）。

使用者要求：「記得要有 failback，萬一失敗要能自動回復」。這裡把每一條會換回舊憑證的路都走一遍：
重啟失敗、重啟後送出的不是新憑證、沒在時限內確認、管理員按復原、中途重開機。
也守住 root 讀 jtipam 可寫目錄的安全前提（符號連結、超大檔）與 nginx 模式不碰（使用者 12-15：nginx 走憑證派送）。

systemctl 與 TLS 連線都換成假的：「伺服器」送出的永遠是重啟那一刻憑證檔裡的那張。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import ssl
from pathlib import Path

import pytest

from app.services.cert_service import generate_self_signed

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "jt-ipam-tls-apply.py"


def _load():
    spec = importlib.util.spec_from_file_location("jt_ipam_tls_apply", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


def _fp(pem: str) -> str:
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem.split("-----END CERTIFICATE-----")[0]
                                                   + "-----END CERTIFICATE-----")).hexdigest()


class World:
    """一台假的直接模式主機。"""

    def __init__(self, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.m = _load()
        self.tmp = tmp
        self.stage = tmp / "stage"
        self.state = tmp / "state"
        self.tls = tmp / "etc-tls"
        for d in (self.stage, self.tls):
            d.mkdir()
        self.cert, self.key = self.tls / "server.crt", self.tls / "server.key"
        self.old_cert, self.old_key = generate_self_signed("ipam.example.com", days=30)
        self.cert.write_text(self.old_cert)
        self.key.write_text(self.old_key)
        os.chmod(self.key, 0o640)
        env = tmp / "backend.env"
        env.write_text(f"BACKEND_TLS_MODE=direct\nBACKEND_BIND_HOST=0.0.0.0\nBACKEND_BIND_PORT=8443\n"
                       f"BACKEND_TLS_CERT_FILE={self.cert}\nBACKEND_TLS_KEY_FILE={self.key}\n"
                       f"APP_PUBLIC_URL=https://ipam.example.com:8443\n")
        self.env = env
        monkeypatch.setattr(self.m, "STAGE_DIR", str(self.stage))
        monkeypatch.setattr(self.m, "STATE_DIR", str(self.state))
        monkeypatch.setattr(self.m, "BACKEND_ENV", str(env))
        self.clock = 1_000_000.0
        monkeypatch.setattr(self.m, "now", lambda: self.clock)
        self.sleeps: list = []

        def _sleep(s: float) -> None:
            self.clock += s
            for cb in list(self.sleeps):
                cb()
        monkeypatch.setattr(self.m.time, "sleep", _sleep)
        self.calls: list[list[str]] = []
        self.restart_rc = 0
        self.serving = _fp(self.old_cert)       # 重啟時才會讀檔
        self.serve_override: str | None = None

        def _run(argv, timeout=60):
            self.calls.append(argv)
            if argv[:2] == ["systemctl", "restart"]:
                if self.restart_rc == 0:
                    self.serving = _fp(self.cert.read_text())
                return self.restart_rc, "" if self.restart_rc == 0 else "Job failed"
            return 0, ""
        monkeypatch.setattr(self.m, "run", _run)

        def _probe(host, port, sni, timeout=5):
            assert (host, port, sni) == ("127.0.0.1", 8443, "ipam.example.com")
            return (self.serve_override or self.serving), 200
        monkeypatch.setattr(self.m, "probe", _probe)

    def stage_pair(self, cert: str, key: str, *, confirm_seconds: int = 300) -> str:
        sid = os.urandom(16).hex()
        d = self.stage / sid
        d.mkdir()
        (d / "cert.pem").write_text(cert)
        (d / "key.pem").write_text(key)
        (self.stage / "request.json").write_text(json.dumps(
            {"id": sid, "kind": "apply", "confirm_seconds": confirm_seconds, "by": "admin"}))
        return sid

    def confirm_on_first_wait(self, sid: str, name: str = "confirm.json") -> None:
        def cb() -> None:
            if self.m.load_status().get("phase") == "awaiting_confirm" and not (self.stage / name).exists():
                (self.stage / name).write_text(json.dumps({"id": sid, "by": "admin"}))
                self.sleeps.clear()
        self.sleeps.append(cb)

    def status(self) -> dict:
        return json.loads((self.state / "status.json").read_text())


@pytest.fixture
def w(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    return World(tmp_path, monkeypatch)


def test_apply_and_confirm_keeps_the_new_certificate(w: World) -> None:
    new_cert, new_key = generate_self_signed("ipam.example.com", days=90)
    sid = w.stage_pair(new_cert, new_key)
    w.confirm_on_first_wait(sid)
    assert w.m.main() == 0
    st = w.status()
    assert st["phase"] == "confirmed", st
    assert w.cert.read_text() == new_cert and w.key.read_text() == new_key
    assert ["systemctl", "restart", "jt-ipam-backend"] in w.calls
    # 私鑰權限沿用舊檔（uvicorn 以 jtipam 讀；run-backend.sh 要求其他人無權限）
    assert oct(os.stat(w.key).st_mode & 0o777) == "0o640"
    # 暫存的私鑰不留；舊憑證留了一份備份
    assert not (w.stage / sid).exists() and not (w.stage / "request.json").exists()
    backups = list((w.state / "backup").iterdir())
    assert len(backups) == 1 and (backups[0] / "cert.pem").read_text() == w.old_cert
    assert st["new_fingerprint"] == _fp(new_cert) and st["old_fingerprint"] == _fp(w.old_cert)


def test_not_confirmed_in_time_rolls_back(w: World) -> None:
    new_cert, new_key = generate_self_signed("ipam.example.com", days=90)
    w.stage_pair(new_cert, new_key, confirm_seconds=60)
    w.m.main()
    st = w.status()
    assert st["phase"] == "rolled_back" and st["reason"] == "tls_not_confirmed", st
    assert w.cert.read_text() == w.old_cert and w.key.read_text() == w.old_key
    assert w.serving == _fp(w.old_cert)      # 換回後又重啟了一次，送的是舊憑證
    assert [s["step"] for s in st["steps"]][-3:] == ["restore_files", "reload", "verify_old"]


def test_admin_rollback_button(w: World) -> None:
    new_cert, new_key = generate_self_signed("ipam.example.com", days=90)
    sid = w.stage_pair(new_cert, new_key)
    w.confirm_on_first_wait(sid, "rollback.json")
    w.m.main()
    st = w.status()
    assert st["phase"] == "rolled_back" and st["reason"] == "tls_rolled_back_by_admin"
    assert w.cert.read_text() == w.old_cert


def test_confirmation_for_another_apply_is_ignored(w: World) -> None:
    new_cert, new_key = generate_self_signed("ipam.example.com", days=90)
    w.stage_pair(new_cert, new_key, confirm_seconds=60)
    w.confirm_on_first_wait("0" * 32)        # 舊分頁送來上一次的確認
    w.m.main()
    assert w.status()["reason"] == "tls_not_confirmed"
    assert w.cert.read_text() == w.old_cert


def test_restart_failure_rolls_back_at_once(w: World) -> None:
    new_cert, new_key = generate_self_signed("ipam.example.com", days=90)
    w.stage_pair(new_cert, new_key)
    w.restart_rc = 1
    w.m.main()
    st = w.status()
    assert st["phase"] in ("rolled_back", "rollback_failed") and st["reason"] == "tls_reload_failed"
    assert w.cert.read_text() == w.old_cert and w.key.read_text() == w.old_key


def test_server_not_presenting_the_new_certificate_rolls_back(w: World) -> None:
    new_cert, new_key = generate_self_signed("ipam.example.com", days=90)
    w.stage_pair(new_cert, new_key)
    w.serve_override = "f" * 64              # 例如另一個程序佔著 port
    w.m.main()
    st = w.status()
    assert st["reason"] == "tls_verify_failed"
    assert w.cert.read_text() == w.old_cert
    # 換回後也驗不到舊指紋 → 明講換回失敗，不可以假裝成功
    assert st["phase"] == "rollback_failed"


def test_key_that_does_not_match_is_refused_without_touching_anything(w: World) -> None:
    new_cert, _ = generate_self_signed("ipam.example.com", days=90)
    _, other_key = generate_self_signed("ipam.example.com", days=90)
    sid = w.stage_pair(new_cert, other_key)
    w.m.main()
    st = w.status()
    assert st["phase"] == "refused" and st["reason"] == "tls_key_mismatch"
    assert w.cert.read_text() == w.old_cert and not w.calls
    assert not (w.stage / sid).exists()


def test_nginx_mode_is_left_alone(w: World) -> None:
    w.env.write_text("BACKEND_TLS_MODE=nginx\nAPP_PUBLIC_URL=https://ipam.example.com\n")
    new_cert, new_key = generate_self_signed("ipam.example.com", days=90)
    w.stage_pair(new_cert, new_key)
    w.m.main()
    assert w.status()["reason"] == "tls_mode_not_direct"
    assert w.cert.read_text() == w.old_cert and not w.calls


def test_symlinked_request_file_is_not_followed(w: World, tmp_path: Path) -> None:
    secret = tmp_path / "root-only.json"
    secret.write_text(json.dumps({"id": "a" * 32, "kind": "apply"}))
    (w.stage / "request.json").symlink_to(secret)
    w.m.main()
    assert not (w.state / "status.json").exists() and not w.calls


def test_symlinked_staged_key_is_refused(w: World, tmp_path: Path) -> None:
    new_cert, new_key = generate_self_signed("ipam.example.com", days=90)
    sid = w.stage_pair(new_cert, new_key)
    outside = tmp_path / "shadow"
    outside.write_text(new_key)
    (w.stage / sid / "key.pem").unlink()
    (w.stage / sid / "key.pem").symlink_to(outside)
    w.m.main()
    assert w.status()["phase"] == "refused" and w.cert.read_text() == w.old_cert
    assert outside.exists()                  # 清暫存時只刪連結本身


def test_oversized_file_is_refused(w: World) -> None:
    new_cert, new_key = generate_self_signed("ipam.example.com", days=90)
    w.stage_pair(new_cert + "\n" + "A" * (300 * 1024), new_key)
    w.m.main()
    assert w.status()["reason"] == "tls_stage_bad_file"


def test_same_certificate_is_refused(w: World) -> None:
    w.stage_pair(w.old_cert, w.old_key)
    w.m.main()
    assert w.status()["reason"] == "tls_same_cert" and not w.calls


def test_reboot_while_waiting_rolls_back_after_the_deadline(w: World) -> None:
    """套用後還沒確認就重開機：開機時服務會跑一次，過了時限就換回。"""
    new_cert, new_key = generate_self_signed("ipam.example.com", days=90)
    w.stage_pair(new_cert, new_key, confirm_seconds=60)

    class Reboot(Exception):
        pass

    def boom() -> None:
        if w.m.load_status().get("phase") == "awaiting_confirm":
            raise Reboot
    w.sleeps.append(boom)
    with pytest.raises(Reboot):
        w.m.main()
    assert w.cert.read_text() == new_cert
    w.sleeps.clear()
    w.clock += 3600
    w.m.main()                               # 開機後
    st = w.status()
    assert st["phase"] == "rolled_back" and st["reason"] == "tls_not_confirmed"
    assert w.cert.read_text() == w.old_cert


def test_crash_in_the_middle_of_applying_rolls_back_on_next_start(w: World) -> None:
    new_cert, new_key = generate_self_signed("ipam.example.com", days=90)
    w.stage_pair(new_cert, new_key)
    orig = w.m.wait_serving

    class Crash(Exception):
        pass

    def crash(*a, **k):
        raise Crash
    w.m.wait_serving = crash
    with pytest.raises(Crash):
        w.m.main()
    w.m.wait_serving = orig
    w.m.main()
    st = w.status()
    assert st["phase"] == "rolled_back" and st["reason"] == "tls_interrupted"
    assert w.cert.read_text() == w.old_cert


def test_restore_previous_uses_the_latest_backup(w: World) -> None:
    new_cert, new_key = generate_self_signed("ipam.example.com", days=90)
    sid = w.stage_pair(new_cert, new_key)
    w.confirm_on_first_wait(sid)
    w.m.main()
    rid = os.urandom(16).hex()
    (w.stage / "request.json").write_text(json.dumps({"id": rid, "kind": "restore", "confirm_seconds": 300}))
    w.confirm_on_first_wait(rid)
    w.m.main()
    assert w.status()["phase"] == "confirmed"
    assert w.cert.read_text() == w.old_cert and w.key.read_text() == w.old_key


def test_backups_are_pruned(w: World) -> None:
    for _ in range(w.m.KEEP_BACKUPS + 2):
        c, k = generate_self_signed("ipam.example.com", days=90)
        sid = w.stage_pair(c, k)
        w.confirm_on_first_wait(sid)
        w.clock += 1
        w.m.main()
    assert len(list((w.state / "backup").iterdir())) == w.m.KEEP_BACKUPS


def test_status_and_state_dir_are_not_world_readable(w: World) -> None:
    c, k = generate_self_signed("ipam.example.com", days=90)
    w.confirm_on_first_wait(w.stage_pair(c, k))
    w.m.main()
    assert os.stat(w.state).st_mode & 0o007 == 0
    assert os.stat(w.state / "backup").st_mode & 0o077 == 0
    assert os.stat(w.state / "status.json").st_mode & 0o007 == 0


def test_helper_is_stdlib_only() -> None:
    """系統 python3 執行（不用 venv）：只能 import 標準函式庫。"""
    import ast
    import sys
    tree = ast.parse(SCRIPT.read_text())
    mods = {n.names[0].name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import)}
    mods |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    mods.discard("__future__")
    assert mods <= set(sys.stdlib_module_names), mods - set(sys.stdlib_module_names)


def test_backups_json_lists_what_restore_would_put_back(w: World) -> None:
    c, k = generate_self_signed("ipam.example.com", days=90)
    w.confirm_on_first_wait(w.stage_pair(c, k))
    w.m.main()
    lst = json.loads((w.state / "backups.json").read_text())
    assert [b["fingerprint"] for b in lst] == [_fp(w.old_cert)]
    assert os.stat(w.state / "backups.json").st_mode & 0o007 == 0


def test_target_accepts_the_backend_environment(w: World) -> None:
    t = w.m.target({"BACKEND_TLS_MODE": "direct", "BACKEND_BIND_HOST": "10.0.0.5", "BACKEND_BIND_PORT": "9443",
                    "BACKEND_TLS_CERT_FILE": "/etc/jt-ipam/tls/server.crt",
                    "BACKEND_TLS_KEY_FILE": "/etc/jt-ipam/tls/server.key",
                    "APP_PUBLIC_URL": "https://ipam.lan:9443/"})
    assert (t["host"], t["port"], t["sni"]) == ("10.0.0.5", 9443, "ipam.lan")
    with pytest.raises(w.m.Refused) as e:
        w.m.target({"BACKEND_TLS_MODE": "direct", "BACKEND_TLS_CERT_FILE": "/etc/letsencrypt/live/x/fullchain.pem",
                    "BACKEND_TLS_KEY_FILE": "/etc/letsencrypt/live/x/privkey.pem"})
    assert e.value.code == "tls_managed_by_certbot"


def test_rollback_drops_its_own_backup_and_restore_still_finds_the_previous(w: World) -> None:
    """實機（12-15）抓到：換回後最新的備份就是目前這張，「還原上一張」被當成同一張而拒絕。"""
    one_c, one_k = generate_self_signed("ipam.example.com", days=90)
    w.confirm_on_first_wait(w.stage_pair(one_c, one_k))
    w.clock += 1
    w.m.main()                                            # 安裝時的 → one（確認）
    two_c, two_k = generate_self_signed("ipam.example.com", days=90)
    w.confirm_on_first_wait(w.stage_pair(two_c, two_k), "rollback.json")
    w.clock += 1
    w.m.main()                                            # one → two → 換回 one
    assert w.cert.read_text() == one_c
    lst = json.loads((w.state / "backups.json").read_text())
    assert [b["fingerprint"] for b in lst] == [_fp(w.old_cert)]   # 換回那次的備份不留
    rid = os.urandom(16).hex()
    (w.stage / "request.json").write_text(json.dumps({"id": rid, "kind": "restore", "confirm_seconds": 300}))
    w.confirm_on_first_wait(rid)
    w.m.main()
    assert w.status()["phase"] == "confirmed"
    assert w.cert.read_text() == w.old_cert


def test_restore_skips_backups_identical_to_the_current_certificate(w: World) -> None:
    # 舊版留下的、跟目前同一張的備份：略過，挑更早那份不同的
    one_c, one_k = generate_self_signed("ipam.example.com", days=90)
    w.confirm_on_first_wait(w.stage_pair(one_c, one_k))
    w.m.main()
    w.clock += 1
    w.m.backup_current(w.m.target(), "f" * 32)          # 內容＝目前的 one
    rid = os.urandom(16).hex()
    (w.stage / "request.json").write_text(json.dumps({"id": rid, "kind": "restore", "confirm_seconds": 300}))
    w.confirm_on_first_wait(rid)
    w.m.main()
    assert w.status()["phase"] == "confirmed" and w.cert.read_text() == w.old_cert
