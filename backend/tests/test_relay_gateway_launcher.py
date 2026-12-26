"""agent/jt_ipam_relay.py gateway：每台 PC 一個 Gateway 行程、配對資料的交付與清除、舊檔的交出。

有裝真的 Gateway 程式的主機用真的跑；沒有的（CI）用一支只會登入與改檔案的替身。
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import textwrap
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("jt_ipam_relay", ROOT / "agent" / "jt_ipam_relay.py")
assert _spec
assert _spec.loader
R = importlib.util.module_from_spec(_spec)
sys.modules["jt_ipam_relay"] = R
_spec.loader.exec_module(R)

PAIRING = {"client_private_key": "K", "client_certificate": "C", "server_certificate": "S"}
CONFIG = ROOT / "deploy" / "systemd" / "jt-ipam-sunshine-gateway.json"
REAL = Path(R.PROGRAM)
STUB = """\
    #!%s
    import json, sys
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from pathlib import Path
    cfg = json.loads(Path("server/config.json").read_text())
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("Set-Cookie", "mlSession=abc; HttpOnly")
            self.send_header("Content-Length", "0")
            self.end_headers()
    host, port = cfg["web_server"]["bind_address"].split(":")
    HTTPServer((host, int(port)), H).serve_forever()
"""


@pytest.fixture
def program(tmp_path) -> str:
    p = tmp_path / "stub"
    p.write_text(textwrap.dedent(STUB) % sys.executable)
    p.chmod(0o755)
    return str(p)


@pytest.fixture
def box(tmp_path, program):
    b = R.Launcher(tmp_path / "run", program=program, config=str(CONFIG), legacy=tmp_path / "old.json")
    yield b
    b.shutdown()


def _files(b) -> list[Path]:
    return list(b.base.iterdir())


def test_one_process_per_pc_and_nothing_left_behind(box) -> None:
    one = box.open("1", address="198.51.100.1", port=47989, pairing=PAIRING)
    two = box.open("2", address="198.51.100.2", port=47989, pairing=PAIRING)
    assert one.port != two.port
    assert one.password != two.password
    data = json.loads((one.dir / "server" / "data.json").read_text())
    assert list(data["hosts"]) == ["1"]
    assert data["hosts"]["1"]["pair_info"] == PAIRING
    assert (one.dir / "server" / "data.json").stat().st_mode & 0o077 == 0
    cfg = json.loads((one.dir / "server" / "config.json").read_text())
    assert cfg["web_server"]["bind_address"] == f"127.0.0.1:{one.port}"
    assert box.open("1", address="198.51.100.1", port=47989, pairing=PAIRING) is one
    box.close("1")
    assert not one.alive()
    assert _files(box) == [two.dir]
    box.shutdown()
    assert not two.alive()
    assert not _files(box)


def test_new_pairing_data_starts_a_new_process(box) -> None:
    one = box.open("1", address="198.51.100.1", port=47989, pairing=PAIRING)
    again = box.open("1", address="198.51.100.1", port=47989, pairing={**PAIRING, "client_private_key": "K2"})
    assert again is not one
    assert not one.alive()


def test_the_process_that_paired_is_kept(box) -> None:
    """配對完成時不可以重開：PC 剛開始的那一段還在用。"""
    it = box.open("1", address="198.51.100.1", port=47989, pairing=None)
    assert it.pairing() is None
    path = it.dir / "server" / "data.json"
    data = json.loads(path.read_text())
    data["hosts"]["1"]["pair_info"] = PAIRING
    path.write_text(json.dumps(data))
    assert it.pairing() == PAIRING
    box.keep("1")
    assert box.open("1", address="198.51.100.1", port=47989, pairing=PAIRING) is it


def test_idle_and_dead_processes_are_removed(box, monkeypatch) -> None:
    idle = box.open("1", address="198.51.100.1", port=47989, pairing=PAIRING)
    dead = box.open("2", address="198.51.100.2", port=47989, pairing=PAIRING)
    busy = box.open("3", address="198.51.100.3", port=47989, pairing=PAIRING)
    idle.used -= R.IDLE_SECONDS + 1
    dead.proc.kill()
    dead.proc.wait()
    box.sweep()
    assert list(box.items) == ["3"]
    assert _files(box) == [busy.dir]


def test_leftovers_of_a_crash_are_removed_at_start(tmp_path, program) -> None:
    (tmp_path / "run" / "gdead" / "server").mkdir(parents=True)
    R.Launcher(tmp_path / "run", program=program, config=str(CONFIG))
    assert not list((tmp_path / "run").iterdir())


def test_a_program_that_cannot_run_is_reported(tmp_path) -> None:
    bad = tmp_path / "bad"
    bad.write_text("#!/bin/sh\nexit 3\n")
    bad.chmod(0o755)
    b = R.Launcher(tmp_path / "run", program=str(bad), config=str(CONFIG))
    assert "exit code 3" in (b.check() or "")
    assert not list((tmp_path / "run").iterdir())
    assert R.Launcher(tmp_path / "run", program="/nonexistent", config=str(CONFIG)).check()


def test_pairings_of_an_older_installation(box, tmp_path) -> None:
    assert box.legacy() == {}
    box.legacy_file.write_text(json.dumps({"version": "3", "hosts": {
        "3506411657": {"owner": 1, "address": "198.51.100.7", "http_port": 47989, "pair_info": PAIRING},
        "8": {"owner": 1, "address": "198.51.100.8", "http_port": 47989, "pair_info": None}}}))
    assert box.legacy() == {"3506411657": {"address": "198.51.100.7", "port": 47989, "pairing": PAIRING}}
    box.drop_legacy()
    box.drop_legacy()
    assert not box.legacy_file.exists()


def test_a_damaged_old_file_is_not_taken_as_empty(box) -> None:
    """讀不懂時要出錯：當成沒有的話，下一步就會把它刪掉。"""
    box.legacy_file.write_text("{ broken")
    with pytest.raises(ValueError):
        box.legacy()


# ── HTTP ──

@pytest.fixture
def api(box):
    handler = type("H", (R.Handler,), {"launcher": box, "secret": "s" * 32})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def call(method: str, path: str, body: object = None, secret: str = "s" * 32) -> tuple[int, dict]:
        req = urllib.request.Request(f"http://127.0.0.1:{server.server_port}/v1{path}", method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": f"Bearer {secret}"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())
    yield call
    server.shutdown()


def test_http(api, box) -> None:
    pc = {"address": "198.51.100.1", "port": 47989, "pairing": PAIRING}
    assert api("POST", "/pc/9", pc, secret="wrong")[0] == 401
    assert not box.items
    status, got = api("POST", "/pc/9", pc)
    assert status == 200
    assert got["port"] == box.items["9"].port
    assert got["session"] == "abc"
    assert api("GET", "/pc/9/pairing") == (200, {"pairing": PAIRING})
    assert api("GET", "/pc/10/pairing")[0] == 404
    assert api("DELETE", "/pc/9") == (200, {})
    assert api("DELETE", "/pc/9") == (200, {})
    assert not box.items
    assert api("GET", "/legacy") == (200, {"hosts": {}})


@pytest.mark.parametrize("body", [
    {}, {"address": "example.com", "port": 47989}, {"address": "198.51.100.1", "port": 0},
    {"address": "198.51.100.1", "port": 47989, "pairing": {"client_private_key": "K"}}, [1],
])
def test_bad_requests_start_nothing(api, box, body) -> None:
    assert api("POST", "/pc/9", body)[0] == 400
    assert not box.items


def test_the_secret_never_reaches_the_gateway(box) -> None:
    it = box.open("1", address="198.51.100.1", port=47989, pairing=PAIRING)
    env = Path(f"/proc/{it.proc.pid}/environ").read_bytes()
    assert it.password.encode() not in env
    assert {x.split(b"=")[0] for x in env.split(b"\0") if x} <= {b"HOME", b"PATH", b"LC_CTYPE"}


def test_only_loopback(tmp_path) -> None:
    (tmp_path / "secret").write_text("s" * 32)
    r = subprocess.run([sys.executable, str(ROOT / "agent" / "jt_ipam_relay.py"), "gateway", "--bind", "0.0.0.0:18111",
                        "--secret-file", str(tmp_path / "secret"), "--run-dir", str(tmp_path / "run")],
                       capture_output=True, text=True, timeout=30, check=False)
    assert r.returncode != 0
    assert "loopback" in r.stderr


# ── 真的 Gateway 程式 ──

@pytest.mark.skipif(not os.access(REAL, os.X_OK), reason="no Sunshine gateway on this host")
def test_the_real_gateway_knows_the_pc_right_after_starting(tmp_path) -> None:
    key, crt = tmp_path / "k", tmp_path / "c"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out", str(crt),
                    "-subj", "/CN=test", "-days", "2"], check=True, capture_output=True)
    pairing = {"client_private_key": key.read_text(), "client_certificate": crt.read_text(),
               "server_certificate": crt.read_text()}
    b = R.Launcher(tmp_path / "run", config=str(CONFIG))
    try:
        assert b.check() is None
        it = b.open("3506411657", address="127.0.0.1", port=9, pairing=pairing)
        req = urllib.request.Request(f"http://127.0.0.1:{it.port}/api/hosts", headers={"Cookie": f"mlSession={it.cookie}"})
        with urllib.request.urlopen(req, timeout=20) as r:
            hosts = json.loads(r.readline())["hosts"]
        assert [(h["host_id"], h["paired"]) for h in hosts] == [(3506411657, "Paired")]
        time.sleep(0.5)
        assert {k: v.replace("\r", "") for k, v in (it.pairing() or {}).items()} == pairing    # 它存檔時會改成 CRLF
    finally:
        b.shutdown()
