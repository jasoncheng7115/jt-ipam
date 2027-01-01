#!/usr/bin/env python3
"""jt-ipam relay program (standard library only).

    jt_ipam_relay.py gateway --secret-file FILE [--bind 127.0.0.1:18111]
    jt_ipam_relay.py node                          (settings from the environment, see run_node)

`gateway` starts and stops Sunshine gateway processes (moonlight-web-stream, unmodified) on this host,
one per PC. The gateway keeps pairing keys in a file it reads only at start, so each process gets a
private directory on a memory file system with the pairing data of just that one PC, and the directory
is removed when the process ends. jt-ipam stores the pairing data (encrypted) and hands it over here.

Only loopback, and every request needs the secret. The processes also listen on loopback only, each
with its own random password.

`node` is a relay node: browsers connect to it over HTTPS for RDP, VNC and Sunshine, and it connects to the
target through guacd or the gateway on this host. It holds no accounts and makes no decision: the browser
brings a ticket from jt-ipam, and the node exchanges it for what this one connection needs. Every 2 seconds it
reports its connections and is told which ones to end; without an answer for 15 seconds it ends all of them.
It only calls out to jt-ipam, never the other way round. The program cannot change itself: updates are
installed by jt-ipam-relay-update.timer after checking their signature.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import codecs
import contextlib
import hashlib
import hmac
import http.client
import ipaddress
import json
import logging
import os
import re
import secrets
import shutil
import signal
import socket
import ssl
import struct
import subprocess  # noqa: S404 - starts the fixed gateway program only
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Awaitable, Callable, Literal

VERSION = "1.0.2"
PROTOCOL = 1                            # the format between a relay node and jt-ipam
SERVER = os.environ.get("JT_IPAM_URL", "").rstrip("/")
INSECURE = os.environ.get("JT_IPAM_INSECURE", "") in ("1", "true", "yes")
log = logging.getLogger("relay")

PROGRAM = "/opt/jt-ipam-sunshine-gateway/web-server"
CONFIG = "/opt/jt-ipam-sunshine-gateway/config.json"
LOGIN_NAME = "jt-ipam"
DATA_VERSION = "3"                      # data.json format of the gateway version we ship
START_SECONDS = 20.0
IDLE_SECONDS = 90.0                     # nobody asked for it this long: end the process
LOGIN_SECONDS = 3600.0                  # renew the login before the gateway expires it
MAX_PROCESSES = 32
MAX_BODY = 256 * 1024
_PAIR_KEYS = ("client_private_key", "client_certificate", "server_certificate")


class RelayError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def clean_pairing(value: object) -> dict[str, str] | None:
    """Only the three fields the gateway uses, all of them text."""
    if value is None:
        return None
    if not isinstance(value, dict) or any(not isinstance(value.get(k), str) or not value[k] for k in _PAIR_KEYS):
        raise RelayError(400, "bad pairing data")
    return {k: value[k] for k in _PAIR_KEYS}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class Instance:
    """One gateway process for one PC."""

    def __init__(self, base: Path, *, program: str, config: str, host_id: int, address: str, port: int,
                 pairing: dict[str, str] | None) -> None:
        self.host_id, self.address, self.http_port = host_id, address, port
        self.mark = fingerprint(address, port, pairing)
        self.dir = base / f"g{secrets.token_hex(8)}"
        self.password = secrets.token_urlsafe(32)
        self.cookie, self.cookie_at = "", 0.0
        self.used = time.monotonic()
        self.port = free_port()
        self.lock = threading.Lock()
        server = self.dir / "server"
        server.mkdir(parents=True, mode=0o700)
        (self.dir / "static").mkdir()
        cfg = json.loads(Path(config).read_text(encoding="utf-8"))
        cfg["web_server"]["bind_address"] = f"127.0.0.1:{self.port}"
        self._write(server / "config.json", cfg)
        self._write(server / "data.json", {
            "version": DATA_VERSION, "users": {}, "roles": {}, "default_role_id": None, "default_user_id": None,
            # Without an owner; the first login takes it over (first_login_assign_global_hosts)
            "hosts": {str(host_id): {"owner": None, "address": address, "http_port": port, "pair_info": pairing,
                                     "cache": {"name": "", "mac": None}}}})
        try:
            self.proc = subprocess.Popen(  # noqa: S603 - fixed program, no arguments
                [program], cwd=self.dir, stdin=subprocess.DEVNULL, env={"HOME": str(self.dir), "PATH": "/usr/bin:/bin"})
            self._wait()
        except BaseException:
            self.close()
            raise

    @staticmethod
    def _write(path: Path, data: object) -> None:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def _wait(self) -> None:
        deadline = time.monotonic() + START_SECONDS
        while True:
            if self.proc.poll() is not None:
                raise RelayError(502, f"the gateway ended while starting (exit code {self.proc.returncode})")
            try:
                self.login()
                return
            except OSError as exc:
                if time.monotonic() > deadline:
                    raise RelayError(502, "the gateway did not start in time") from exc
                time.sleep(0.03)

    def login(self) -> str:
        """The first login creates the account, so this process is ours alone."""
        if self.cookie and time.monotonic() - self.cookie_at < LOGIN_SECONDS:
            return self.cookie
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request("POST", "/api/login", json.dumps({"name": LOGIN_NAME, "password": self.password}),
                         {"Content-Type": "application/json"})
            r = conn.getresponse()
            r.read()
            got = re.match(r"mlSession=([^;]+)", r.getheader("Set-Cookie") or "")
            if r.status != 200 or not got:
                raise RelayError(502, f"gateway login failed: HTTP {r.status}")
        finally:
            conn.close()
        self.cookie, self.cookie_at = got[1], time.monotonic()
        return self.cookie

    def pairing(self) -> dict[str, str] | None:
        """What the gateway stored after pairing; None while it is not there yet."""
        try:
            data = json.loads((self.dir / "server" / "data.json").read_text(encoding="utf-8"))
            return clean_pairing(data["hosts"][str(self.host_id)]["pair_info"])
        except (OSError, ValueError, KeyError, TypeError, RelayError):
            return None

    def alive(self) -> bool:
        return self.proc.poll() is None

    def close(self) -> None:
        proc = getattr(self, "proc", None)
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        shutil.rmtree(self.dir, ignore_errors=True)


def fingerprint(address: str, port: int, pairing: dict[str, str] | None) -> str:
    return hashlib.sha256(json.dumps([address, port, pairing], sort_keys=True).encode()).hexdigest()


class Launcher:
    def __init__(self, base: Path, *, program: str = PROGRAM, config: str = CONFIG, legacy: Path | None = None) -> None:
        self.base, self.program, self.config, self.legacy_file = base, program, config, legacy
        self.items: dict[str, Instance] = {}
        self.lock = threading.Lock()
        self.starting: dict[str, threading.Lock] = {}
        self.problem: str | None = "not checked yet"
        self.checked = threading.Event()
        base.mkdir(parents=True, exist_ok=True, mode=0o700)
        for old in base.glob("g*"):                      # left behind by a crash
            shutil.rmtree(old, ignore_errors=True)

    def _new(self, **kw: object) -> Instance:
        return Instance(self.base, program=self.program, config=self.config, **kw)  # type: ignore[arg-type]

    def check(self) -> str | None:
        """Start one without any pairing: proves that the program runs on this host."""
        try:
            self._new(host_id=1, address="127.0.0.1", port=1, pairing=None).close()
            self.problem = None
        except (OSError, RelayError, ValueError, KeyError) as exc:
            self.problem = f"{type(exc).__name__}: {exc}"[:200]
        self.checked.set()
        return self.problem

    def open(self, key: str, *, address: str, port: int, pairing: dict[str, str] | None) -> Instance:
        """The process for this PC; starts it, or starts it again when its data has changed."""
        mark = fingerprint(address, port, pairing)
        with self.lock:
            gate = self.starting.setdefault(key, threading.Lock())
        with gate:
            with self.lock:
                it = self.items.get(key)
                if it is not None:
                    it.used = time.monotonic()
            if it is not None and it.alive() and it.mark == mark:
                it.login()
                return it
            if it is not None:
                self.close(key)
            with self.lock:
                if len(self.items) >= MAX_PROCESSES:
                    raise RelayError(503, "too many gateway processes")
            it = self._new(host_id=int(key), address=address, port=port, pairing=pairing)
            with self.lock:
                self.items[key] = it
            log.info("started a gateway process for %s", address)
            return it

    def get(self, key: str) -> Instance:
        with self.lock:
            it = self.items.get(key)
            if it is None or not it.alive():
                raise RelayError(404, "no such process")
            it.used = time.monotonic()
            return it

    def keep(self, key: str) -> None:
        """After pairing: the process now holds this pairing, so opening it with that data must not restart it."""
        it = self.get(key)
        it.mark = fingerprint(it.address, it.http_port, it.pairing())

    def close(self, key: str) -> None:
        with self.lock:
            it = self.items.pop(key, None)
        if it is not None:
            it.close()

    def sweep(self) -> None:
        now = time.monotonic()
        with self.lock:
            old = [k for k, i in self.items.items() if now - i.used > IDLE_SECONDS or not i.alive()]
        for k in old:
            self.close(k)

    def shutdown(self) -> None:
        for k in list(self.items):
            self.close(k)

    # -- Pairings of installations before 1.0.33: one gateway for all PCs, with its own file --

    def legacy(self) -> dict[str, dict[str, object]]:
        if self.legacy_file is None:
            return {}
        try:
            data = json.loads(self.legacy_file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        out: dict[str, dict[str, object]] = {}
        for host_id, h in (data.get("hosts") or {}).items():
            with contextlib.suppress(RelayError, KeyError, TypeError, ValueError):
                pairing = clean_pairing(h["pair_info"])
                if pairing:
                    out[str(int(host_id))] = {"address": str(h["address"]), "port": int(h["http_port"]), "pairing": pairing}
        return out

    def drop_legacy(self) -> None:
        if self.legacy_file is not None:
            self.legacy_file.unlink(missing_ok=True)


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "jt-ipam-relay", ""
    protocol_version = "HTTP/1.1"
    timeout = 60
    launcher: Launcher
    secret: str

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - signature of the base class
        log.debug(format, *args)

    def _answer(self, status: int, body: object) -> None:
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        if status >= 400:
            self.close_connection = True          # a body that was refused has not been read
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(raw)

    def _body(self) -> dict[str, object]:
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            size = -1
        if not 0 <= size <= MAX_BODY:
            raise RelayError(413, "bad length")
        try:
            data = json.loads(self.rfile.read(size) or b"{}")
        except ValueError as exc:
            raise RelayError(400, "not JSON") from exc
        if not isinstance(data, dict):
            raise RelayError(400, "not an object")
        return data

    def _handle(self) -> None:
        try:
            given = (self.headers.get("Authorization") or "").removeprefix("Bearer ").encode()
            if not hmac.compare_digest(given, self.secret.encode()):
                raise RelayError(401, "wrong secret")
            self._answer(200, self._route())
        except RelayError as exc:
            self._answer(exc.status, {"error": str(exc)})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as exc:                  # one bad request must not end the service
            log.exception("request failed")
            self._answer(500, {"error": type(exc).__name__})

    do_GET = do_POST = do_DELETE = _handle

    def _route(self) -> object:
        box, what = self.launcher, f"{self.command} {self.path}"
        if what == "GET /v1/health":
            box.checked.wait(START_SECONDS)              # right after starting: wait for the first check
            return {"ok": box.problem is None, "problem": box.problem, "version": VERSION, "running": len(box.items)}
        if what == "GET /v1/legacy":
            return {"hosts": box.legacy()}
        if what == "DELETE /v1/legacy":
            box.drop_legacy()
            return {}
        m = re.fullmatch(r"/v1/pc/(\d{1,12})(/pairing)?", self.path)
        if m is None:
            raise RelayError(404, "unknown path")
        key, sub = m[1], m[2]
        if self.command == "GET" and sub:
            return {"pairing": box.get(key).pairing()}
        if self.command == "POST" and sub:
            box.keep(key)
            return {}
        if self.command == "DELETE" and not sub:
            box.close(key)
            return {}
        if self.command == "POST":
            b = self._body()
            try:
                address, port = str(ipaddress.ip_address(str(b.get("address")))), int(str(b.get("port")))
            except ValueError as exc:
                raise RelayError(400, "bad address") from exc
            if not 0 < port < 65536:
                raise RelayError(400, "bad port")
            it = box.open(key, address=address, port=port, pairing=clean_pairing(b.get("pairing")))
            return {"port": it.port, "session": it.cookie}
        raise RelayError(405, "method not allowed")


def run_gateway(args: argparse.Namespace) -> int:
    host, _, port = args.bind.rpartition(":")
    if not ipaddress.ip_address(host).is_loopback:
        sys.exit("--bind must be a loopback address")
    from_stdin = args.secret_file in ("-",)
    secret = (sys.stdin.read() if from_stdin else Path(args.secret_file).read_text(encoding="ascii")).strip()
    if len(secret) < 16:
        sys.exit("the secret is empty or too short")
    box = Launcher(Path(args.run_dir), program=args.program, config=args.config,
                   legacy=Path(args.legacy) if args.legacy else None)
    handler = type("BoundHandler", (Handler,), {"launcher": box, "secret": secret})
    server = ThreadingHTTPServer((host, int(port)), handler)
    server.daemon_threads = True

    def stop(*_a: object) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    def background() -> None:
        problem = box.check()
        if problem:
            log.error("the Sunshine gateway does not work on this host: %s", problem)
        while True:
            time.sleep(5)
            box.sweep()

    threading.Thread(target=background, daemon=True).start()
    log.info("ready on %s", args.bind)
    try:
        server.serve_forever()
    finally:
        box.shutdown()
    return 0


# =============================================================================
# Relay node: which jt-ipam it talks to
# =============================================================================

# ── 伺服器身分（2026-11-04）──────────────────────────────────────────────────
# 安裝指令帶 jt-ipam 憑證公鑰的指紋（JT_IPAM_PIN=sha256//<base64>，跟 curl --pinnedpubkey 同格式）：代理只跟
# 出示這把公鑰的伺服器講話，握手完、送出金鑰之前就比對。沒有指紋時用系統 CA 驗證；JT_IPAM_INSECURE 才完全不驗。
# 以前的安裝指令一律 INSECURE：能攔截網路的人可以假冒 jt-ipam，拿走金鑰、推一支以 root 執行的「新版代理」。
# 這一段在掃描代理與 RustDesk 代理裡一字不差（tests/test_python_agent_trust.py 比對）。
PIN = os.environ.get("JT_IPAM_PIN", "").strip()
# 自我更新只裝用 jt-ipam 簽章金鑰簽過的版本（RSA-3072、PKCS#1 v1.5、SHA-256；私鑰不在程式庫裡）
AGENT_SIGNING_N = int.from_bytes(base64.b64decode(
    "58yoM59293eHgMFKcrE6nWfpIWVQqHr7SJIhyXmCjaAQVoqwCY2VNqinJIMGGDE2wAiKKjxm8xSi+0Cx89/fF/hNAs59s+T9m8q4pV7f39QW/AeREcMj+1qk3Y+f4XbarAh2kd82f9eNx4mQ7P+1AIpyFTfPRsX/lzcNVZ8L9PcwgOA08qydmiuJ0yLNR987OMaWuc2wRIXjcYmwjYLXrpqxDC+jCccY2Ni25nCrJzJIoqGbhWJP5Ddu3lq/gD37DiNoqmleNYiDeEAM1/w7LtplmMF0Pn4QsMvcRzgORMwYoBFrT09ouC3iKiIcZNlDnlg9dBvpE1QmyY2EwLVxS7Y+FmMPyfgTvKQyT2s63+3KrXhR3nOESdfolZdbjW09dEybI6TPSRjAlQKl7cuIKyJeySlxeFu4ARscP6HcmoBNVpqLZP2epoDz0mORCeGG9U2K4yDDHZwrmI+U+/BvO7LX+hO8YXbYeONCuztgg1MiwFyWdPk+xg0/jC651a2N"), "big")
AGENT_SIGNING_E = 65537
_SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")


def _tls_mode() -> str:
    """回報給伺服器（X-Agent-Tls）：pinned / ca / insecure。http 根本沒加密，算 insecure。"""
    if not SERVER.startswith("https"):
        return "insecure"
    return "pinned" if PIN else ("insecure" if INSECURE else "ca")


def _ctx() -> ssl.SSLContext | None:
    if not SERVER.startswith("https"):
        return None
    ctx = ssl.create_default_context()
    # 代理連回伺服器一律 TLS 1.2 以上（CodeQL #43）。Python 3.10 起預設就是，明寫出來不靠預設值
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    if PIN or INSECURE:
        # 釘選時身分由 _check_pin 比對公鑰（自簽憑證、用 IP 連都可以）；只有 INSECURE 是真的不驗
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _der_tlv(der: bytes, i: int) -> tuple[int, int, int]:
    """DER 的一個 TLV → (tag, 內容起點, 結尾)。"""
    tag, n = der[i], der[i + 1]
    i += 2
    if n & 0x80:
        k = n & 0x7F
        n = int.from_bytes(der[i:i + k], "big")
        i += k
    return tag, i, i + n


def _spki_pin(der: bytes) -> str:
    """憑證 DER → sha256//<base64>（SubjectPublicKeyInfo 的 SHA-256）。標準函式庫取不出公鑰，自己走 X.509 結構。"""
    _, i, _ = _der_tlv(der, 0)                 # Certificate
    _, i, _ = _der_tlv(der, i)                 # TBSCertificate 的內容
    tag, _, end = _der_tlv(der, i)
    if tag == 0xA0:                            # [0] version（v1 憑證沒有這欄）
        i = end
    for _ in range(5):                         # serialNumber, signature, issuer, validity, subject
        i = _der_tlv(der, i)[2]
    end = _der_tlv(der, i)[2]                  # subjectPublicKeyInfo 整段
    return "sha256//" + base64.b64encode(hashlib.sha256(der[i:end]).digest()).decode()


def _check_pin(sock: ssl.SSLSocket, pin: str | None = None) -> None:
    want = PIN if pin is None else pin                 # pin：還沒採用、先試連一次的候選公鑰
    if not want:
        return
    try:
        got = _spki_pin(sock.getpeercert(binary_form=True) or b"")
    except (IndexError, ValueError):
        got = ""
    if not hmac.compare_digest(got.encode(), want.encode()):
        sock.close()
        raise ssl.SSLError("server certificate does not match JT_IPAM_PIN "
                           "(not the jt-ipam server this agent was installed for)")


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    pin: str | None = None

    def connect(self) -> None:
        super().connect()
        _check_pin(self.sock, self.pin)


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):  # type: ignore[no-untyped-def]
        return self.do_open(_PinnedHTTPSConnection, req, context=self._context)


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    """urllib 轉址時會把代理金鑰的標頭一起帶過去，也會從 https 轉到 http：只跟同一台伺服器的轉址，或它把 http 換成 https。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        a, b = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        port = {"http": 80, "https": 443}
        same = a.scheme == b.scheme and (a.port or port.get(a.scheme)) == (b.port or port.get(b.scheme))
        if a.hostname != b.hostname or not (same or (a.scheme == "http" and b.scheme == "https")):
            raise urllib.error.HTTPError(req.full_url, code, f"redirect to {b.scheme}://{b.netloc} refused", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _urlopen(req: urllib.request.Request, timeout: float):  # type: ignore[no-untyped-def]
    """連回伺服器的 HTTP(S) 都走這裡：釘選時在送出請求（與金鑰）之前比對公鑰。"""
    if PIN and SERVER.startswith("https"):
        return urllib.request.build_opener(_SafeRedirect, _PinnedHTTPSHandler(context=_ctx())).open(req, timeout=timeout)
    return urllib.request.build_opener(_SafeRedirect, urllib.request.HTTPSHandler(context=_ctx())).open(req, timeout=timeout)


def _verify_signature(data: bytes, sig_b64: str) -> bool:
    """自我更新的簽章：jt-ipam 的程式簽章金鑰（內建在這支程式裡）。"""
    return _rsa_verify(AGENT_SIGNING_N, AGENT_SIGNING_E, data, sig_b64)


# ── 不必重裝就改成驗證 jt-ipam（2026-11-07）──────────────────────────────────────
# 1.0.20 以前裝的代理不驗證伺服器。與其要客戶逐台重跑安裝指令，代理自己來（JT_IPAM_AUTO_PIN，預設開）：
# 抓 jt-ipam 的信任資料（目前憑證的公鑰，用這台 jt-ipam 自己的身分金鑰簽章；抓的時候不帶代理金鑰），
# 先試一般 CA 驗證、不行就釘選公鑰，**用新設定真的連得上才換**。同時記下身分金鑰：之後 jt-ipam 換憑證，
# 新的公鑰要有那把身分金鑰的簽章、而且用它真的連得上，才跟著換。
# 學到的存在程式旁邊的 jt-ipam-trust（RustDesk 代理只有程式目錄可寫），優先於環境變數；安裝程式會清掉。
AUTO_PIN = os.environ.get("JT_IPAM_AUTO_PIN", "true").strip().lower() not in ("0", "false", "no", "off")
TRUST_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jt-ipam-trust")
TRUST_IDENTITY: tuple[int, int] | None = None          # 身分公鑰 (n, e)
_PIN_FORMAT = re.compile(r"sha256//[A-Za-z0-9+/]{43}=")
_TRUST_NEXT = {"maintain": 0.0, "recover": 0.0}


def _rsa_verify(n: int, e: int, data: bytes, sig_b64: str) -> bool:
    """RSA PKCS#1 v1.5 / SHA-256 驗章，純 Python：不靠 openssl，也就不會因為主機沒裝而跳過。"""
    try:
        sig = base64.b64decode(sig_b64.strip(), validate=True)
    except (ValueError, TypeError):
        return False
    k = (n.bit_length() + 7) // 8
    s = int.from_bytes(sig, "big")
    if len(sig) != k or s >= n:
        return False
    t = _SHA256_DIGEST_INFO + hashlib.sha256(data).digest()
    if k < len(t) + 11:
        return False
    want = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
    return hmac.compare_digest(pow(s, e, n).to_bytes(k, "big"), want)


def _trust_load() -> None:
    global PIN, INSECURE, TRUST_IDENTITY
    try:
        with open(TRUST_FILE, encoding="utf-8") as f:
            kv = dict(line.rstrip("\n").split("=", 1) for line in f if "=" in line)
    except OSError:
        return
    mode, pin = kv.get("TRUST_MODE"), kv.get("TRUST_PIN", "")
    if mode == "pinned" and _PIN_FORMAT.fullmatch(pin):
        PIN, INSECURE = pin, False
    elif mode == "ca":
        PIN, INSECURE = "", False
    else:
        return
    try:
        TRUST_IDENTITY = (int.from_bytes(base64.b64decode(kv["TRUST_N"], validate=True), "big"),
                          int.from_bytes(base64.b64decode(kv["TRUST_E"], validate=True), "big"))
    except (KeyError, ValueError):
        TRUST_IDENTITY = None


def _trust_save(mode: str, pin: str, n_b64: str, e_b64: str) -> bool:
    tmp = TRUST_FILE + ".new"
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(f"TRUST_MODE={mode}\nTRUST_PIN={pin}\nTRUST_N={n_b64}\nTRUST_E={e_b64}\n")
        os.replace(tmp, TRUST_FILE)
    except OSError as exc:
        print(f"[trust] cannot save {TRUST_FILE}: {exc}", file=sys.stderr, flush=True)
        return False
    _trust_load()
    return True


def _trust_get(how: str, pin: str = "") -> bytes | None:
    """jt-ipam 的信任資料；how = insecure / ca / pin。不帶代理金鑰（還不確定對面是誰）。"""
    req = urllib.request.Request(f"{SERVER}/api/v1/agent-trust", method="GET")  # noqa: S310
    ctx = ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    if how != "ca":
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    try:
        if how == "pin":
            conn = type("_TrustPinned", (_PinnedHTTPSConnection,), {"pin": pin})
            handler = _PinnedHTTPSHandler(context=ctx)
            handler.https_open = lambda r: handler.do_open(conn, r, context=ctx)  # type: ignore[method-assign]
            resp = urllib.request.build_opener(handler).open(req, timeout=20)
        else:
            resp = urllib.request.urlopen(req, timeout=20, context=ctx)  # noqa: S310
        with resp:
            return resp.read(65536)
    except (OSError, ValueError):
        return None


def _trust_parse(raw: bytes | None) -> dict[str, str] | None:
    """一行一個 key=value，最後是 sig=（簽的是它之前的所有位元組）；格式不對 → None。"""
    try:
        text = (raw or b"").decode("ascii")
        i = text.index("\nsig=")
        f = dict(line.split("=", 1) for line in text[:i].split("\n") if "=" in line)
        f["_body"], f["_sig"] = text[:i + 1], text[i + 5:].strip()
        f["_n"] = str(int.from_bytes(base64.b64decode(f["identity_n"], validate=True), "big"))
        f["_e"] = str(int.from_bytes(base64.b64decode(f["identity_e"], validate=True), "big"))
        if f.get("jt-ipam-agent-trust") != "1" or not _PIN_FORMAT.fullmatch(f.get("spki_pin", "")):
            return None
        return f
    except (ValueError, KeyError, UnicodeDecodeError):
        return None


def _trust_maintain() -> None:
    """記下 jt-ipam 的身分（一次）；不驗證的代理也趁這時改成驗證。失敗一小時後再試，絕不丟例外。"""
    if not SERVER.startswith("https://") or not AUTO_PIN or TRUST_IDENTITY is not None:
        return
    now = time.monotonic()
    if now < _TRUST_NEXT["maintain"]:
        return
    _TRUST_NEXT["maintain"] = now + 3600
    try:
        mode = _tls_mode()
        f = _trust_parse(_trust_get("pin", PIN) if mode == "pinned" else _trust_get(mode))
        if f is None or not _rsa_verify(int(f["_n"]), int(f["_e"]), f["_body"].encode(), f["_sig"]):
            return
        n_b64, e_b64, pin = f["identity_n"], f["identity_e"], f["spki_pin"]
        if mode == "pinned":
            if pin == PIN:
                _trust_save("pinned", pin, n_b64, e_b64)
        elif mode == "ca":
            _trust_save("ca", "", n_b64, e_b64)
        elif f.get("auto_pin") != "1":
            pass                                         # jt-ipam 關掉了自動改成驗證
        elif _trust_get("ca") is not None:
            if _trust_save("ca", "", n_b64, e_b64):
                print("[trust] now verifying jt-ipam's certificate (certificate authorities)", flush=True)
        elif _trust_get("pin", pin) is not None:
            if _trust_save("pinned", pin, n_b64, e_b64):
                print(f"[trust] now only talking to the jt-ipam server with public key {pin}", flush=True)
    except Exception as exc:  # noqa: BLE001 — 這只是加強，不能讓代理停下來
        print(f"[trust] {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)


def _trust_cert_error(exc: BaseException) -> bool:
    reason = getattr(exc, "reason", exc)
    return isinstance(exc, ssl.SSLError) or isinstance(reason, ssl.SSLError)


def _trust_recover() -> bool:
    """驗證過的連線因為憑證失敗：jt-ipam 換了憑證、而且有記下的身分簽章 → 跟著換（True＝換了，馬上重試）。"""
    if TRUST_IDENTITY is None or _tls_mode() == "insecure":
        return False
    now = time.monotonic()
    if now < _TRUST_NEXT["recover"]:
        return False
    _TRUST_NEXT["recover"] = now + 300
    try:
        f = _trust_parse(_trust_get("insecure"))
        if f is None or (int(f["_n"]), int(f["_e"])) != TRUST_IDENTITY:
            return False
        if not _rsa_verify(*TRUST_IDENTITY, f["_body"].encode(), f["_sig"]):
            print("[trust] the server's certificate changed but the change is not signed by this jt-ipam; "
                  "not following it", file=sys.stderr, flush=True)
            return False
        pin = f["spki_pin"]
        if pin == PIN or int(f.get("not_after", "0")) <= time.time() or _trust_get("pin", pin) is None:
            return False
        if _trust_save("pinned", pin, f["identity_n"], f["identity_e"]):
            print(f"[trust] jt-ipam changed its certificate; following it (signed by this jt-ipam): {pin}", flush=True)
            return True
    except Exception as exc:  # noqa: BLE001
        print(f"[trust] {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
    return False


_trust_load()

# What was learned about jt-ipam is kept in the state directory: this program may not write next to itself.
if os.environ.get("JT_IPAM_TRUST_FILE"):
    TRUST_FILE = os.environ["JT_IPAM_TRUST_FILE"]
    _trust_load()


# =============================================================================
# Relay node
# =============================================================================

BEAT_SECONDS = 2.0
SERVER_LOST_SECONDS = 15.0              # no answer from jt-ipam this long: end every connection
STATUS_SECONDS = 30.0
HEAD_SECONDS = 5.0
FIRST_MESSAGE_SECONDS = 10.0                # the page sends it at once
PING_SECONDS = 20.0
SILENT_SECONDS = 65.0                   # a browser answers every ping by itself
MAX_HEAD = 16 * 1024
MAX_MESSAGE = 1024 * 1024
MAX_FIRST = 16 * 1024                   # until the ticket has been checked
MAX_PARTS = 1024                        # fragments of one message
MAX_WAITING = 256                       # connections that have not shown a ticket yet
MAX_WAITING_EACH = 32                   # ... from one address
GUACD = ("127.0.0.1", 4822)
GATEWAY = ("127.0.0.1", 18111)
KINDS = ("rdp", "vnc", "sunshine", "check")
SUN_START_SECONDS = 30.0                # the PC starts the application and the encoder
SUN_MESSAGE = 16 * 1024 * 1024          # a 4K keyframe is far smaller
SUN_TEXT = 4096
SUN_NOTICE = 60
_TICKET = re.compile(r"[A-Za-z0-9_-]{65}")
_WS_GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_TEXT, _BINARY, _CLOSE, _PING, _PONG = 1, 2, 8, 9, 10


class Refused(Exception):
    """Something the user has to see: `code` is translated by the page (errors.<code>)."""

    def __init__(self, code: str, reason: str = "", params: dict[str, object] | None = None) -> None:
        super().__init__(reason or code)
        self.code = code
        self.params = params if params is not None else {"reason": reason}

    def message(self) -> dict[str, object]:
        return {"type": "error", "code": self.code, "params": self.params, "message": str(self)}


class Ended(Exception):
    """The connection ends for `reason`; `revoked` tells the page that access was taken away."""

    def __init__(self, reason: str, *, revoked: bool = False, close: int = 1000, shown: str | None = None,
                 resumable: bool = False) -> None:
        super().__init__(reason)
        self.reason, self.revoked, self.close = reason, revoked, close
        self.shown, self.resumable = shown, resumable       # Sunshine: what its player is told


# ── WebSocket (RFC 6455) over asyncio streams ──

def _mask(data: bytes, key: bytes) -> bytes:
    n = len(data)
    pad = (key * (n // 4 + 1))[:n]
    return (int.from_bytes(data, "little") ^ int.from_bytes(pad, "little")).to_bytes(n, "little")


class WebSocket:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, *, client: bool,
                 limit: int = MAX_MESSAGE, answer_pings: bool = True) -> None:
        self.reader, self.writer, self.client, self.limit = reader, writer, client, limit
        self.answer_pings = answer_pings        # False: receive() hands pings to the caller
        self.heard = time.monotonic()
        self.lost = False                       # ended without a close message
        self.sent = self.received = 0
        self._lock = asyncio.Lock()
        self._closed = False

    async def _frame(self) -> tuple[bool, int, bytes]:
        head = await self.reader.readexactly(2)
        fin, opcode, masked, size = bool(head[0] & 0x80), head[0] & 0x0F, bool(head[1] & 0x80), head[1] & 0x7F
        if head[0] & 0x70 or masked == self.client or (opcode >= 8 and (size > 125 or not fin)):
            raise Ended("protocol", close=1002)
        if size == 126:
            size = struct.unpack("!H", await self.reader.readexactly(2))[0]
        elif size == 127:
            size = struct.unpack("!Q", await self.reader.readexactly(8))[0]
        if size > self.limit:
            raise Ended("protocol", close=1009)
        key = await self.reader.readexactly(4) if masked else b""
        data = await self.reader.readexactly(size) if size else b""
        self.heard = time.monotonic()
        self.received += size
        return fin, opcode, _mask(data, key) if masked and data else data

    async def receive(self) -> tuple[int, bytes]:
        """The next message: (_TEXT or _BINARY, data). _CLOSE when the other side has gone."""
        parts: list[bytes] = []
        kind = total = 0
        try:
            while True:
                fin, opcode, data = await self._frame()
                if opcode == _PING:
                    if not self.answer_pings:
                        return _PING, data
                    await self.send(data, _PONG)
                elif opcode == _PONG:
                    if not self.answer_pings:
                        return _PONG, data
                elif opcode == _CLOSE:
                    return _CLOSE, data
                elif opcode in (_TEXT, _BINARY) and not parts and not kind or opcode == 0 and kind:
                    kind = kind or opcode
                    parts.append(data)
                    total += len(data)
                    if total > self.limit or len(parts) > MAX_PARTS:
                        raise Ended("protocol", close=1009)
                    if fin:
                        return kind, b"".join(parts) if len(parts) > 1 else parts[0]
                else:
                    raise Ended("protocol", close=1002)
        except (asyncio.IncompleteReadError, ConnectionError, ssl.SSLError):
            self.lost = True
            return _CLOSE, b""

    async def send(self, data: bytes | str, opcode: int | None = None) -> None:
        if isinstance(data, str):
            data, opcode = data.encode(), opcode or _TEXT
        opcode = opcode or _BINARY
        n, flag = len(data), 0x80 if self.client else 0
        head = bytes([0x80 | opcode]) + (bytes([flag | n]) if n < 126 else bytes([flag | 126]) + struct.pack("!H", n)
                                         if n < 65536 else bytes([flag | 127]) + struct.pack("!Q", n))
        if self.client:
            key = os.urandom(4)
            head, data = head + key, _mask(data, key) if data else data
        async with self._lock:
            if self._closed:
                raise ConnectionResetError("closed")
            self.writer.write(head + data)
            await self.writer.drain()
        self.sent += n

    async def send_json(self, obj: object) -> None:
        await self.send(json.dumps(obj, ensure_ascii=False))

    async def close(self, code: int = 1000, reason: str = "") -> None:
        if not self._closed:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self.send(struct.pack("!H", code) + reason.encode()[:120], _CLOSE), 3)
            self._closed = True
        with contextlib.suppress(Exception):
            self.writer.close()


def _accept(key: str) -> str:
    return base64.b64encode(hashlib.sha1(key.encode() + _WS_GUID).digest()).decode()  # noqa: S324 - RFC 6455


async def connect_websocket(host: str, port: int, path: str, headers: dict[str, str], *, limit: int) -> WebSocket:
    """A WebSocket to a program on this host."""
    reader, writer = await asyncio.open_connection(host, port, limit=limit)
    key = base64.b64encode(os.urandom(16)).decode()
    lines = [f"GET {path} HTTP/1.1", f"Host: {host}:{port}", "Upgrade: websocket", "Connection: Upgrade",
             f"Sec-WebSocket-Key: {key}", "Sec-WebSocket-Version: 13", *(f"{k}: {v}" for k, v in headers.items())]
    writer.write(("\r\n".join(lines) + "\r\n\r\n").encode())
    head = (await reader.readuntil(b"\r\n\r\n")).decode("latin-1")
    if " 101 " not in head.split("\r\n", 1)[0] + " " or _accept(key) not in head:
        writer.close()
        raise ConnectionError(f"no WebSocket: {head.splitlines()[0][:100]}")
    return WebSocket(reader, writer, client=True, limit=limit, answer_pings=False)


# ── guacd ── (the same protocol code as jt-ipam's app/services/guacd.py; a test compares the two)

def guac_encode(*parts: object) -> str:
    vals = ["" if p is None else str(p) for p in parts]
    return ",".join(f"{len(v)}.{v}" for v in vals) + ";"


class GuacParser:
    """Incremental: the data can be cut anywhere."""

    def __init__(self) -> None:
        self._buf, self._pos = "", 0
        # the instruction that is still incomplete: its parts so far and its length (the limit counts all of it)
        self._parts: list[str] = []
        self._used = 0

    def feed(self, text: str) -> list[list[str]]:
        self._buf += text
        out: list[list[str]] = []
        while True:
            ins = self._one()
            if ins is None:
                break
            out.append(ins)
        if self._pos:
            self._buf, self._pos = self._buf[self._pos:], 0
        return out

    def _one(self) -> list[str] | None:
        buf = self._buf
        while True:
            i = self._pos
            dot = buf.find(".", i, i + 8)
            if dot < 0:
                if len(buf) - i > 7:
                    raise ValueError("malformed instruction")
                return None
            digits = buf[i:dot]
            if not (digits.isascii() and digits.isdigit()):
                raise ValueError("malformed instruction")
            n = int(digits)
            if self._used + n > MAX_MESSAGE or len(self._parts) >= 1024:
                raise ValueError("instruction too long")
            end = dot + 1 + n
            if end >= len(buf):
                return None
            self._parts.append(buf[dot + 1:end])
            self._used += end + 1 - i
            self._pos = end + 1
            if buf[end] == ";":
                parts, self._parts, self._used = self._parts, [], 0
                return parts
            if buf[end] != ",":
                raise ValueError("malformed instruction")


class Guacd:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader, self.writer = reader, writer
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self._parser, self._pending = GuacParser(), []

    @classmethod
    async def open(cls) -> Guacd:
        try:
            return cls(*await asyncio.wait_for(asyncio.open_connection(*GUACD), 5))
        except (OSError, asyncio.TimeoutError) as exc:
            raise Refused("guacd_unavailable", f"{GUACD[0]}:{GUACD[1]} {type(exc).__name__}") from exc

    async def send(self, *parts: object) -> None:
        await self.send_raw(guac_encode(*parts))

    async def send_raw(self, text: str) -> None:
        self.writer.write(text.encode())
        await self.writer.drain()

    async def read(self) -> str | None:
        """Decoded text (may be empty); None at the end."""
        data = await self.reader.read(65536)
        return self._decoder.decode(data) if data else None

    async def instruction(self, seconds: float) -> list[str]:
        async def one() -> list[str]:
            while not self._pending:
                text = await self.read()
                if text is None:
                    raise EOFError
                self._pending.extend(self._parser.feed(text))
            return self._pending.pop(0)
        return await asyncio.wait_for(one(), seconds)

    async def start(self, spec: dict[str, Any], codes: dict[str, str]) -> str:
        """Handshake, then everything up to the first complete picture (to be sent to the browser first)."""
        protocol = str(spec["protocol"])

        def refused(ins: list[str]) -> Refused:
            message = ins[1] if len(ins) > 1 else ""
            if "host key" in message.lower():
                return Refused("guacd_host_key_mismatch", message)
            return Refused(codes.get(ins[2] if len(ins) > 2 else "", "guacd_upstream_error"), message)

        try:
            await self.send("select", protocol)
            args = await self.instruction(10)
            if args[0] != "args":
                raise Refused("guacd_protocol_missing", f"{protocol}: {args[1] if len(args) > 1 else ''}")
            await self.send("size", spec["width"], spec["height"], spec["dpi"])
            await self.send("audio")
            await self.send("video")
            await self.send("image", "image/png", "image/jpeg", "image/webp")
            if spec.get("timezone"):
                await self.send("timezone", spec["timezone"])
            params = spec["params"]
            await self.send("connect", *("VERSION_1_5_0" if n.startswith("VERSION_") else params.get(n, "")
                                         for n in args[1:]))
            ready = await self.instruction(10)
        except asyncio.TimeoutError as exc:
            raise Refused("guacd_handshake_failed", "timeout") from exc
        except EOFError as exc:
            raise Refused("guacd_protocol_missing", protocol) from exc
        except ValueError as exc:
            raise Refused("guacd_handshake_failed", str(exc)) from exc
        if ready[0] == "error":
            raise refused(ready)
        if ready[0] != "ready":
            raise Refused("guacd_handshake_failed", f"expected ready, got {ready[0]}")

        shown: list[str] = []
        seconds = float(spec["first_frame_seconds"])
        deadline = time.monotonic() + seconds
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise Refused("guacd_first_frame_timeout", f"{int(seconds)}s")
            try:
                ins = await self.instruction(min(5.0, left))
            except asyncio.TimeoutError:
                await self.send("nop")
                continue
            except EOFError as exc:
                raise Refused("guacd_session_closed", "guacd closed the connection") from exc
            if ins[0] == "error":
                raise refused(ins)
            if ins[0] == "required":
                raise Refused("guacd_vnc_username_required" if protocol == "vnc" and "username" in ins[1:]
                              else "guacd_auth_required", ",".join(ins[1:]))
            if ins[0] == "disconnect":
                raise Refused("guacd_session_closed", "disconnect")
            shown.append(guac_encode(*ins))
            if ins[0] == "sync":
                return "".join(shown)

    async def close(self) -> None:
        with contextlib.suppress(Exception):
            await asyncio.wait_for(self.send("disconnect"), 2)
        with contextlib.suppress(Exception):
            self.writer.close()


def _layer_size(text: str) -> tuple[int, int] | None:
    """The size of the default layer: a VNC server decides how large its desktop is."""
    for ins in GuacParser().feed(text):
        if ins[0] == "size" and len(ins) >= 4 and ins[1] == "0":
            return int(ins[2]), int(ins[3])
    return None


# ── what jt-ipam is told and answers ──

class Api:
    """Calls to jt-ipam. Blocking; the node runs them in threads."""

    def __init__(self, key: str) -> None:
        self.key = key

    def call(self, method: str, path: str, body: object = None, timeout: float = 15) -> dict[str, Any]:
        req = urllib.request.Request(  # noqa: S310 - https only, checked in run_node
            f"{SERVER}/api/v1/relay-node{path}", method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json", "X-Relay-Key": self.key, "X-Agent-Tls": _tls_mode(),
                     "User-Agent": f"jt-ipam-relay/{VERSION}"})
        try:
            with _urlopen(req, timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as exc:
            detail: object = None
            with contextlib.suppress(Exception):
                detail = json.loads(exc.read()).get("detail")
            if isinstance(detail, dict) and detail.get("code"):
                refused = Refused(str(detail["code"]), str(detail.get("message") or ""), dict(detail.get("params") or {}))
                raise refused from exc
            raise Unavailable(f"HTTP {exc.code} {detail or ''}".strip(), status=exc.code) from exc
        except (OSError, ValueError, http.client.HTTPException) as exc:
            if _trust_cert_error(exc):
                _trust_recover()
            raise Unavailable(f"{type(exc).__name__}: {exc}"[:200]) from exc


class Unavailable(Exception):
    def __init__(self, message: str, *, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


# ── Sunshine ── (the same code as jt-ipam's app/services/sunshine_proto.py and sunshine_trace.py; a test compares them)

CH_CONTROL, CH_VIDEO, CH_AUDIO, CH_PROBE = 0x00, 0x01, 0x02, 0x10
PROBE_MAX = 125                      # the most a WebSocket ping can carry
CLIENT_BINARY_MAX = 256

_T_IDR = 0x0302
_T_INPUT = 0x0206
_KEY_DOWN, _KEY_UP = 0x03, 0x04
_BTN_DOWN, _BTN_UP = 0x08, 0x09
_IN_TEXT = 0x17
_PAD_STATE = 0x0C
_PAD_ARRIVAL = 0x55000004
_FIXED = {
    _KEY_DOWN: 6, _KEY_UP: 6, 0x05: 10, 0x07: 4, _BTN_DOWN: 1, _BTN_UP: 1, 0x0A: 6, 0x55000001: 2,
    _PAD_STATE: 26, _PAD_ARRIVAL: 8,
}
_TEXT_MAX_BYTES = 32
_PADS = 4
_CODEC_MASKS = (("h264", 0x000F), ("hevc", 0x0F00), ("av1", 0xF000))


class ProtocolError(ValueError):
    pass


def _sun_input(kind: int, data: bytes) -> bytes:
    inner = (4 + len(data)).to_bytes(4, "big") + kind.to_bytes(4, "little") + data
    return b"\x00" + _T_INPUT.to_bytes(2, "little") + len(inner).to_bytes(2, "little") + inner


class ClientFilter:
    """Lets only the known kinds of input through and remembers what is pressed."""

    def __init__(self) -> None:
        self._keys: set[bytes] = set()
        self._buttons: set[int] = set()
        self._pads: dict[int, bytes] = {}

    def check(self, raw: bytes) -> tuple[Literal["control", "probe"], bool]:
        if not raw:
            raise ProtocolError("empty message")
        if raw[0] == CH_PROBE:
            if len(raw) > 1 + PROBE_MAX:
                raise ProtocolError("probe too long")
            return "probe", False
        if raw[0] != CH_CONTROL or not 5 <= len(raw) <= CLIENT_BINARY_MAX:
            raise ProtocolError(f"channel {raw[0]:#04x}")
        mtype = int.from_bytes(raw[1:3], "little")
        body = raw[5:]
        if int.from_bytes(raw[3:5], "little") != len(body):
            raise ProtocolError("length mismatch")
        if mtype == _T_IDR:
            if len(body) != 2:
                raise ProtocolError("keyframe request")
            return "control", False
        if mtype != _T_INPUT or len(body) < 8 or int.from_bytes(body[:4], "big") != len(body) - 4:
            raise ProtocolError(f"control type {mtype:#06x}")
        return "control", self._check_input(int.from_bytes(body[4:8], "little"), body[8:])

    def _check_input(self, kind: int, data: bytes) -> bool:
        if kind == _IN_TEXT:
            if not 1 <= len(data) <= _TEXT_MAX_BYTES:
                raise ProtocolError("text length")
            try:
                data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ProtocolError("text encoding") from exc
            return True
        if _FIXED.get(kind) != len(data):
            raise ProtocolError(f"input kind {kind:#010x}")
        if kind in (_BTN_DOWN, _BTN_UP):
            if not 1 <= data[0] <= 5:
                raise ProtocolError("mouse button")
            (self._buttons.add if kind == _BTN_DOWN else self._buttons.discard)(data[0])
        elif kind in (_KEY_DOWN, _KEY_UP):
            (self._keys.add if kind == _KEY_DOWN else self._keys.discard)(data[1:3])
        elif kind == _PAD_ARRIVAL:
            if data[0] >= _PADS:
                raise ProtocolError("gamepad number")
            return False
        elif kind == _PAD_STATE:
            pad = int.from_bytes(data[2:4], "little")
            if data[:2] != b"\x1a\x00" or data[6:8] != b"\x14\x00" or pad >= _PADS:
                raise ProtocolError("gamepad state")
            changed = self._pads.get(pad) != data
            self._pads[pad] = data
            return changed
        return True

    def release_all(self) -> list[bytes]:
        out = [_sun_input(_KEY_UP, b"\x00" + k + b"\x00\x00\x00") for k in sorted(self._keys)]
        out += [_sun_input(_BTN_UP, bytes([b])) for b in sorted(self._buttons)]
        out += [_sun_input(_PAD_STATE, b"\x1a\x00" + p.to_bytes(2, "little") + b"\x00\x00\x14\x00" + b"\x00" * 12
                       + b"\x9c\x00\x00\x00\x55\x00") for p in sorted(self._pads)]
        self._keys.clear()
        self._buttons.clear()
        self._pads.clear()
        return out


def negotiated(resp: dict[str, Any]) -> tuple[str, dict[str, int]]:
    try:
        fmt = int(resp["video_codec"])
        audio = {"sample_rate": int(resp["audio_sample_rate"]), "channels": int(resp["audio_channel_count"]),
                 "samples_per_frame": int(resp["audio_samples_per_frame"])}
    except (KeyError, TypeError, ValueError) as exc:
        raise ProtocolError("gateway response") from exc
    for name, mask in _CODEC_MASKS:
        if fmt & mask:
            if name == "h264" and fmt not in (1, 4):
                break
            return name, audio
    raise ProtocolError(f"video codec {fmt:#x}")


FRAMES_MAX = 240
PROBES_MAX = 64
_VIDEO_HEAD = 6


class Trace:
    """Where the time goes. Times are given by the caller (monotonic clock)."""

    def __init__(self, start: float) -> None:
        self._start = self._since = start
        self._frames: list[list[float]] = []
        self._current: list[float] | None = None
        self._probes: dict[bytes, float] = {}
        self._audio_last: float | None = None
        self._audio, self._gap = 0, 0.0
        self._rtt: float | None = None
        self._lag = 0.0

    def _ms(self, now: float) -> float:
        return round((now - self._start) * 1000, 1)

    def received(self, data: bytes, now: float) -> None:
        if len(data) > _VIDEO_HEAD and data[0] == CH_VIDEO:
            self._current = [int.from_bytes(data[2:6], "big"), self._ms(now)]
        elif len(data) > 1 and data[0] == CH_AUDIO:
            self._audio += 1
            if self._audio_last is not None:
                self._gap = max(self._gap, now - self._audio_last)
            self._audio_last = now

    def sent(self, now: float) -> None:
        if self._current is not None:
            self._frames.append([*self._current, self._ms(now)])
            self._current = None
            del self._frames[:-FRAMES_MAX]

    def probe_out(self, payload: bytes, now: float) -> None:
        while len(self._probes) >= PROBES_MAX:
            del self._probes[next(iter(self._probes))]
        self._probes[payload] = now

    def probe_back(self, payload: bytes, now: float) -> None:
        if payload not in self._probes:
            return
        while True:
            first = next(iter(self._probes))
            at = self._probes.pop(first)
            if first == payload:
                break
        self._rtt = max(self._rtt or 0.0, now - at)

    def lagged(self, ms: float) -> None:
        self._lag = max(self._lag, ms)

    def take(self, now: float) -> dict[str, Any]:
        rtt = self._rtt
        if self._probes:
            waiting = now - next(iter(self._probes.values()))
            if rtt is None or waiting > rtt:
                rtt = waiting

        gap = None if self._audio_last is None else round(max(self._gap, now - self._audio_last) * 1000, 1)
        out = {"t": "trace", "span": round((now - self._since) * 1000), "frames": self._frames,
               "audio": [self._audio, gap], "rtt": None if rtt is None else round(rtt * 1000, 1),
               "lag": round(self._lag, 1)}
        self._since, self._frames, self._audio, self._gap, self._rtt, self._lag = now, [], 0, 0.0, None, 0.0
        return out


# ── the node ──

class Link:
    """One connection of a browser through this node."""

    def __init__(self, session_id: str, ws: WebSocket) -> None:
        self.id, self.ws, self.state = session_id, ws, "connecting"
        self.stopped: asyncio.Future[Ended] = asyncio.get_running_loop().create_future()
        self.stats: dict[str, float] = {}
        self.report: dict[str, object] = {}         # Sunshine: goes to jt-ipam with every report

    def stop(self, reason: str, shown: str | None = None, resumable: bool = False) -> None:
        if not self.stopped.done():
            lost = reason in ("server_lost", "node_stopped", "lost")
            self.stopped.set_result(Ended(reason, revoked=not lost and (shown is None or shown == "revoked"),
                                          close=1011 if lost else 4403 if shown in (None, "revoked") else 1000,
                                          shown=shown, resumable=resumable))


def _blocked_target(address: str) -> bool:
    """This host, link-local and reserved addresses are never a target, whatever jt-ipam says; the owner of the
    host can narrow it further with JT_IPAM_RELAY_ALLOW (comma separated networks)."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return True
    ip = getattr(ip, "ipv4_mapped", None) or ip
    if ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
        return True
    allowed = [n.strip() for n in os.environ.get("JT_IPAM_RELAY_ALLOW", "").split(",") if n.strip()]
    return bool(allowed) and not any(ip in ipaddress.ip_network(n, strict=False) for n in allowed)


#: What jt-ipam may set for guacd. The destination is not in the list: it is always the address that was checked.
_GUACD_PARAMS = frozenset({"username", "password", "domain", "security", "ignore-cert", "resize-method", "disable-copy",
                           "disable-paste", "disable-audio", "client-name"})


def _guacd_params(params: dict[str, Any], host: str, port: int) -> dict[str, str]:
    return {**{k: str(v) for k, v in params.items() if k in _GUACD_PARAMS}, "hostname": host, "port": str(port)}


class Node:
    def __init__(self, api: Api, state_dir: Path, *, gateway_secret: str = "") -> None:
        self.api, self.dir, self.gateway_secret = api, state_dir, gateway_secret
        self.links: dict[str, Link] = {}
        self.waiting: dict[str, int] = {}                # by address: connections without a checked ticket
        self.used: dict[str, float] = {}                 # tickets this node has already sent to jt-ipam
        self.ticket_key = hashlib.sha256(api.key.encode()).hexdigest().encode()
        # Reports have their own thread: requests for connections can wait for a PC and must not hold them up
        self.reporter = ThreadPoolExecutor(max_workers=1)
        self.beat_now = asyncio.Event()
        self.answered = time.monotonic()
        self.config: dict[str, Any] = {}
        self.cert_problem = "no certificate yet"
        self.cert_loaded: tuple[object, ...] = ()
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.context.set_alpn_protocols(["http/1.1"])
        self.tasks: set[asyncio.Task[Any]] = set()
        self.status_at = -STATUS_SECONDS
        self.status: dict[str, object] | None = None      # not reported yet

    async def in_thread(self, fn: Callable[..., Any], *args: Any) -> Any:
        return await asyncio.get_running_loop().run_in_executor(None, fn, *args)

    # -- certificate --

    def _pair(self, source: str) -> tuple[Path, Path]:
        return self.dir / f"{source}-cert.pem", self.dir / f"{source}-key.pem"

    def load_certificate(self) -> None:
        """Use the certificate this node was told to use; the self-signed one until that exists."""
        source = str(self.config.get("tls_source") or "managed")
        self.cert_problem = ""
        for name in dict.fromkeys((source, "self_signed")):
            cert, key = self._pair(name)
            try:
                mark = (name, cert.stat().st_mtime_ns, key.stat().st_mtime_ns)
                if mark != self.cert_loaded:
                    self.context.load_cert_chain(cert, key)
                    self.cert_loaded = mark
                    self.status_at = -STATUS_SECONDS
                    log.info("using the %s certificate", name)
                return
            except (OSError, ssl.SSLError) as exc:
                if name == source:
                    self.cert_problem = f"{name}: {type(exc).__name__}"

    def fetch_certificate(self) -> None:
        got = self.api.call("GET", "/certificate")
        cert, key = self._pair("managed")
        for path, text, mode in ((key, got["key_pem"], 0o600), (cert, got["chain_pem"], 0o644)):
            tmp = path.with_suffix(".new")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
            with os.fdopen(fd, "w", encoding="ascii") as f:
                f.write(text)
            os.replace(tmp, path)
        (self.dir / "managed.fingerprint").write_text(str(got["fingerprint"]), encoding="ascii")

    async def certificate(self) -> None:
        want = self.config.get("certificate")
        have = ""
        with contextlib.suppress(OSError):
            have = (self.dir / "managed.fingerprint").read_text(encoding="ascii")
        if self.config.get("tls_source") == "managed" and want and want != have:
            try:
                await self.in_thread(self.fetch_certificate)
            except (Unavailable, Refused, OSError, KeyError) as exc:
                log.warning("could not get the certificate: %s", exc)
        self.load_certificate()

    # -- reporting --

    async def _probe_guacd(self) -> dict[str, object]:
        protocols: dict[str, bool] = {}
        problem = ""
        for name in ("rdp", "vnc"):
            try:
                g = await Guacd.open()
            except Refused as exc:
                problem = str(exc)
                break
            try:
                await g.send("select", name)
                protocols[name] = (await g.instruction(3))[0] == "args"
            except (asyncio.TimeoutError, EOFError, ValueError, OSError):
                protocols[name] = False
            finally:
                g.writer.close()
        version = ""
        with contextlib.suppress(OSError):
            text = Path("/opt/jt-ipam-guacd/share/doc/jt-ipam-guacd/SOURCE").read_text(encoding="utf-8")
            version = next((x.split(":", 1)[1].strip() for x in text.splitlines() if x.startswith("version:")), "")
        return {"protocols": protocols, "problem": problem, "version": version}

    def gateway_call(self, method: str, path: str, body: object = None, timeout: float = 40) -> dict[str, Any]:
        """The launcher of the Sunshine gateway on this host."""
        conn = http.client.HTTPConnection(*GATEWAY, timeout=timeout)
        try:
            conn.request(method, f"/v1{path}", json.dumps(body) if body is not None else None,
                         {"Authorization": f"Bearer {self.gateway_secret}", "Content-Type": "application/json"})
            r = conn.getresponse()
            got = json.loads(r.read() or b"{}")
            if r.status != 200:
                raise Refused("sun_gateway_unavailable", str(got.get("error") or f"HTTP {r.status}")[:200])
            return got
        except (OSError, ValueError, http.client.HTTPException) as exc:
            raise Refused("sun_gateway_unavailable", f"{type(exc).__name__}: {exc}"[:200]) from exc
        finally:
            conn.close()

    async def _probe_gateway(self) -> dict[str, object]:
        try:
            got = await self.in_thread(self.gateway_call, "GET", "/health", None, 5)
            version = ""
            with contextlib.suppress(OSError):
                version = Path("/opt/jt-ipam-sunshine-gateway/VERSION").read_text(encoding="ascii").strip()
            return {"ok": got.get("ok") is True, "problem": got.get("problem") or "", "version": version}
        except Refused as exc:
            return {"ok": False, "problem": str(exc)}

    async def _status(self) -> dict[str, object]:
        guacd, gateway = await asyncio.gather(self._probe_guacd(), self._probe_gateway())
        pem = ""
        if self.cert_loaded:
            with contextlib.suppress(OSError):
                pem = self._pair(str(self.cert_loaded[0]))[0].read_text(encoding="ascii")
        return {"components": {"guacd": guacd, "gateway": gateway}, "cert_pem": pem.split("-----END CERTIFICATE-----")[0]
                + "-----END CERTIFICATE-----\n" if pem else "", "cert_problem": self.cert_problem, "system": _system()}

    async def report(self) -> None:
        while True:
            body: dict[str, object] = {"version": VERSION, "protocol": PROTOCOL,
                                       "sessions": [{"id": i, "state": k.state, **k.report} for i, k in self.links.items()]}
            status = self.status
            if status is not None:
                body["status"] = status
            began = time.monotonic()
            try:
                got = await asyncio.get_running_loop().run_in_executor(
                    self.reporter, self.api.call, "POST", "/beat", body, 10)
                self.answered = time.monotonic()
                if self.status is status:
                    self.status = None
                self.config = dict(got.get("config") or {})
                for s in got.get("stop") or []:
                    link = self.links.get(str(s.get("id")))
                    if link is not None:
                        link.stop(str(s.get("reason") or "lost"), s.get("shown") or None, bool(s.get("resumable")))
            except (Unavailable, Refused) as exc:
                log.warning("jt-ipam did not accept the report: %s", exc)
                if getattr(exc, "status", 0) == 401 or time.monotonic() - self.answered > SERVER_LOST_SECONDS:
                    for link in list(self.links.values()):
                        link.stop("server_lost")
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self.beat_now.wait(), max(0.2, BEAT_SECONDS - (time.monotonic() - began)))
            self.beat_now.clear()
            with contextlib.suppress(OSError):           # the updater waits until nobody is connected
                (self.dir / "sessions").write_text(str(len(self.links)), encoding="ascii")

    async def upkeep(self) -> None:
        """What can take a while; the reports do not wait for it."""
        while True:
            if self.config:
                await self.certificate()
                await self.in_thread(_trust_maintain)
            if time.monotonic() - self.status_at >= STATUS_SECONDS:
                self.status_at = time.monotonic()        # first: a new certificate asks for another one
                self.status = await self._status()
                self.beat_now.set()
            now = time.monotonic()
            self.used = {t: at for t, at in self.used.items() if now - at < 600}
            await asyncio.sleep(1)

    async def finish(self, link: Link, reason: str, failed: bool) -> None:
        body = {"id": link.id, "reason": reason, "failed": failed, "stats": {
            "bytes_to_browser": link.ws.sent, "bytes_to_target": link.ws.received, **link.stats}}
        for wait in (0, 1, 3):                           # not stored: jt-ipam ends it 15 seconds later by itself
            await asyncio.sleep(wait)
            with contextlib.suppress(Unavailable, Refused):
                await self.in_thread(self.api.call, "POST", "/end", body)
                return

    # -- browsers --

    async def client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        if task is not None:
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)
        source = str((writer.get_extra_info("peername") or ("",))[0])
        if self.waiting.get(source, 0) >= MAX_WAITING_EACH or sum(self.waiting.values()) >= MAX_WAITING:
            writer.close()
            return
        self.waiting[source] = self.waiting.get(source, 0) + 1
        admitted = [False]

        def admit() -> None:
            if not admitted[0]:
                admitted[0] = True
                self.waiting[source] -= 1
                if not self.waiting[source]:
                    del self.waiting[source]
        try:
            await self._client(reader, writer, admit)
        except (OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError, Ended):
            pass                                         # Ended: not a WebSocket message; nothing was opened yet
        except Exception:
            log.exception("a connection failed")
        finally:
            admit()
            with contextlib.suppress(Exception):
                writer.close()

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter,
                      admit: Callable[[], None]) -> None:
        raw = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), HEAD_SECONDS)
        lines = raw.decode("latin-1").split("\r\n")
        headers = {k.strip().lower(): v.strip() for k, _, v in (x.partition(":") for x in lines[1:] if x)}
        method, _, rest = lines[0].partition(" ")
        path = rest.split(" ", 1)[0].split("?", 1)[0]
        kind = path[len("/relay/v1/"):] if path.startswith("/relay/v1/") else ""
        key = headers.get("sec-websocket-key", "")

        async def answer(status: str, body: str) -> None:
            writer.write((f"HTTP/1.1 {status}\r\nContent-Type: text/plain\r\nContent-Length: {len(body)}\r\n"
                          "Connection: close\r\nX-Content-Type-Options: nosniff\r\nCache-Control: no-store\r\n\r\n"
                          + body).encode())
            await writer.drain()

        if method == "GET" and path == "/healthz":
            await answer("200 OK", "ok\n")
            return
        if (method != "GET" or kind not in KINDS or headers.get("upgrade", "").lower() != "websocket"
                or headers.get("sec-websocket-version") != "13" or len(key) != 24):
            await answer("404 Not Found", "not found\n")
            return
        writer.write((f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      f"Sec-WebSocket-Accept: {_accept(key)}\r\n\r\n").encode())
        ws = WebSocket(reader, writer, client=False, limit=MAX_FIRST)
        peer = writer.get_extra_info("peername") or ("",)
        who = {"kind": kind, "origin": headers.get("origin", "")[:300] or None, "client_ip": str(peer[0])[:64] or None,
               "user_agent": headers.get("user-agent", "")[:500] or None}
        try:
            opcode, data = await asyncio.wait_for(ws.receive(), FIRST_MESSAGE_SECONDS)
        except asyncio.TimeoutError:
            await ws.close(4408, "no first message")
            return
        try:
            first = json.loads(data) if opcode == _TEXT else None
            ticket = first.pop("ticket")
            if not isinstance(ticket, str):
                raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError):
            await ws.close(4400, "bad first message")
            return
        if not self.genuine(kind, ticket):
            wrong = Refused("sun_ticket_invalid" if kind == "sunshine" else "relay_ticket_invalid", "the ticket is not valid")
            await (self._sun_error(ws, wrong) if kind == "sunshine" else ws.send_json(wrong.message()))
            await ws.close(4401)
            return
        admit()
        ws.limit = MAX_MESSAGE
        handler: dict[str, Callable[..., Awaitable[None]]] = {"check": self.check, "sunshine": self.sunshine}
        await handler.get(kind, self.console)(ws, first, {**who, "ticket": ticket})

    def genuine(self, kind: str, ticket: str) -> bool:
        """Made by jt-ipam for this node, and not seen before. jt-ipam decides; this keeps strangers from making
        this node ask it over and over."""
        if not _TICKET.fullmatch(ticket) or ticket in self.used:
            return False
        want = hmac.new(self.ticket_key, f"{kind}:{ticket[:43]}".encode(), hashlib.sha256).digest()[:16]
        if not hmac.compare_digest(base64.urlsafe_b64encode(want).decode().rstrip("="), ticket[43:]):
            return False
        self.used[ticket] = time.monotonic()
        return True

    async def redeem(self, body: dict[str, object], seconds: float = 15) -> dict[str, Any]:
        try:
            return await self.in_thread(self.api.call, "POST", "/redeem", body, seconds)
        except Unavailable as exc:
            raise Refused("relay_server_unreachable", str(exc)) from exc

    async def check(self, ws: WebSocket, _first: dict[str, Any], who: dict[str, object]) -> None:
        """The test from the management page: proves browser → node → jt-ipam."""
        try:
            await ws.send_json({"type": "answer", "answer": (await self.redeem(who)).get("answer")})
        except Refused as exc:
            await ws.send_json(exc.message())
        await ws.close()

    async def supervise(self, link: Link, work: list[Awaitable[None]]) -> None:
        """Run until one part ends or jt-ipam wants the connection to end. Always ends with an exception."""
        async def alive() -> None:
            while True:
                await asyncio.sleep(PING_SECONDS)
                if time.monotonic() - link.ws.heard > SILENT_SECONDS:
                    raise Ended("browser_gone", close=1011)
                try:                                     # a browser that reads nothing blocks this too
                    await asyncio.wait_for(link.ws.send(b"", _PING), SILENT_SECONDS - PING_SECONDS)
                except asyncio.TimeoutError:
                    raise Ended("browser_gone", close=1011) from None

        tasks = [asyncio.ensure_future(w) for w in (*work, alive())]
        try:
            done, _ = await asyncio.wait({*tasks, link.stopped}, return_when=asyncio.FIRST_COMPLETED)
            if link.stopped in done:
                raise link.stopped.result()
            for t in tasks:
                if t in done:
                    await t
            raise Ended("closed")
        finally:
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def carry(self, link: Link, run: Callable[[], Awaitable[None]],
                    tell: Callable[[WebSocket, Refused], Awaitable[None]] | None = None) -> None:
        """Everything from admission to the final report."""
        self.links[link.id] = link
        reason, failed = "error", True
        try:
            await run()
            reason, failed = "closed", False
        except Ended as exc:
            reason, failed = exc.reason, exc.reason == "protocol"
            if exc.shown:
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(link.ws.send_json(
                        {"t": "ended", "reason": exc.shown, "resumable": exc.resumable}), 3)
            await link.ws.close(exc.close, f"access revoked: {exc.reason}" if exc.revoked else exc.reason)
        except Refused as exc:
            reason = exc.code
            with contextlib.suppress(Exception):
                await (tell(link.ws, exc) if tell else link.ws.send_json(exc.message()))
        except (OSError, asyncio.IncompleteReadError) as exc:
            reason, failed = "connection_lost", False
            log.info("connection lost: %s", type(exc).__name__)
        finally:
            await link.ws.close()
            self.links.pop(link.id, None)
            await asyncio.shield(self.finish(link, reason, failed))

    # -- RDP and VNC through guacd --

    async def console(self, ws: WebSocket, config: dict[str, Any], who: dict[str, object]) -> None:
        password = config.pop("password", None)
        try:
            await ws.send_json({"type": "status", "state": "connecting"})
            spec = await self.redeem({**who, "config": config})
        except Refused as exc:
            await ws.send_json(exc.message())
            await ws.close()
            return
        if spec.get("password_from_browser"):
            spec["params"]["password"] = str(password or "")
        link = Link(str(spec["session_id"]), ws)
        await self.carry(link, lambda: self._console(link, spec))

    async def _console(self, link: Link, spec: dict[str, Any]) -> None:
        ws, host, port = link.ws, str(spec["host"]), int(spec["port"])
        if _blocked_target(host):
            raise Refused("relay_target_blocked", host)
        spec["params"] = _guacd_params(dict(spec["params"]), host, port)
        guacd = await Guacd.open()
        try:
            async def start() -> str:
                return await guacd.start(spec, {str(k): str(v) for k, v in dict(spec["status_codes"]).items()})

            opening = asyncio.ensure_future(start())
            done, _ = await asyncio.wait({opening, link.stopped}, return_when=asyncio.FIRST_COMPLETED)
            if link.stopped in done:
                opening.cancel()
                raise link.stopped.result()
            try:
                initial = await opening
            except Refused as exc:
                if spec["protocol"] == "vnc" and exc.code == "guacd_upstream_not_found":
                    raise await self._vnc_reason(exc, host, port) from exc
                raise
            finally:
                spec.pop("params", None)
            size = (spec["width"], spec["height"])
            if spec["protocol"] == "vnc":
                size = _layer_size(initial) or size
            link.state = "active"
            self.beat_now.set()
            ready = json.dumps({"type": "status", "state": "connected", "engine": "guacd", "width": size[0], "height": size[1]})
            await self.supervise(link, [self._pictures(ws, guacd, ready, initial), self._input(ws, guacd, frozenset(spec["client_opcodes"])),
                                        self._keep(guacd)])
        finally:
            await guacd.close()

    async def _vnc_reason(self, exc: Refused, host: str, port: int) -> Refused:
        """guacd says the same for "wrong password" and "unreachable". Only tried after a failure: servers count
        a connection that is dropped at once as a failed login."""
        try:
            _r, w = await asyncio.wait_for(asyncio.open_connection(host, port), 5)
            w.close()
        except (OSError, asyncio.TimeoutError) as why:
            return Refused("console_connect_failed", f"{host}:{port} {type(why).__name__}")
        return Refused("guacd_vnc_rejected", str(exc))

    async def _pictures(self, ws: WebSocket, guacd: Guacd, *first: str) -> None:
        for text in first:
            await ws.send(text)
        while True:
            text = await guacd.read()
            if text is None:
                raise Ended("remote_closed")
            if text:
                await ws.send(text)

    async def _input(self, ws: WebSocket, guacd: Guacd, allowed: frozenset[str]) -> None:
        parser = GuacParser()
        while True:
            opcode, data = await ws.receive()
            if opcode == _CLOSE:
                raise Ended("closed")
            try:
                instructions = parser.feed(data.decode()) if opcode == _TEXT else None
            except ValueError:
                instructions = None
            if instructions is None:
                raise Ended("protocol", close=1002)
            out = [guac_encode(*i) for i in instructions if i and i[0] in allowed]
            if out:
                await guacd.send_raw("".join(out))
            if any(i and i[0] == "disconnect" for i in instructions):
                raise Ended("closed")

    async def _keep(self, guacd: Guacd) -> None:
        # guacd ends a connection after 15 silent seconds; timers of a background tab run once a minute
        while True:
            await asyncio.sleep(5)
            await guacd.send("nop")

    # -- Sunshine --

    async def sunshine(self, ws: WebSocket, start: dict[str, Any], who: dict[str, object]) -> None:
        """Only pictures, sound and input pass through here. jt-ipam reserves the PC, checks its state and ends the
        application afterwards."""
        await ws.send_json({"t": "stage", "stage": "check"})
        start.pop("t", None)
        try:
            spec = await self.redeem({**who, "config": start}, 100)          # may wait for the PC
        except Refused as exc:
            await self._sun_error(ws, exc)
            await ws.close(4401 if exc.code == "sun_ticket_invalid" else 4403 if exc.code == "sun_not_permitted" else 1000)
            return
        link = Link(str(spec["session_id"]), ws)
        await self.carry(link, SunStream(self, link, spec).run, self._sun_error)

    @staticmethod
    async def _sun_error(ws: WebSocket, exc: Refused) -> None:
        params = dict(exc.params)
        detail = str(params.pop("reason", "") or params.pop("detail", "") or "")
        await ws.send_json({"t": "error", "code": exc.code, "params": params, "detail": detail})

    # -- running --

    async def run(self, listen: str) -> None:
        self.load_certificate()
        if not self.cert_loaded:
            raise SystemExit(f"no certificate in {self.dir}: {self.cert_problem}")
        host, _, port = listen.rpartition(":")
        server = await asyncio.start_server(self.client, host.strip("[]") or None, int(port), ssl=self.context,
                                            limit=MAX_HEAD, ssl_handshake_timeout=HEAD_SECONDS)
        log.info("relay node %s ready on port %s", VERSION, port)
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=64))
        stop = asyncio.Event()
        for sig in (signal.SIGTERM, signal.SIGINT):
            asyncio.get_running_loop().add_signal_handler(sig, stop.set)
        reporting = asyncio.gather(self.report(), self.upkeep())
        waiting = asyncio.ensure_future(stop.wait())
        await asyncio.wait({reporting, waiting}, return_when=asyncio.FIRST_COMPLETED)
        server.close()
        for link in list(self.links.values()):
            link.stop("node_stopped")
        if self.tasks:
            await asyncio.wait(set(self.tasks), timeout=8)
        if reporting.done():
            reporting.result()
        reporting.cancel()


class SunStream:
    """One Sunshine connection. The messages to and from the player are those of jt-ipam's own WebSocket."""

    def __init__(self, node: Node, link: Link, spec: dict[str, Any]) -> None:
        self.node, self.link, self.ws, self.spec = node, link, link.ws, spec
        self.up: WebSocket | None = None
        self.filter = ClientFilter()
        self.trace: Trace | None = None
        self.stream: dict[str, Any] = {}
        self.touched = time.monotonic()                  # the last time the user did something

    async def run(self) -> None:
        address = str(self.spec["pc"]["address"])
        if _blocked_target(address):
            raise Refused("relay_target_blocked", address)
        opening = asyncio.ensure_future(self._open())
        try:
            done, _ = await asyncio.wait({opening, self.link.stopped}, return_when=asyncio.FIRST_COMPLETED)
            if self.link.stopped in done:
                raise self.link.stopped.result()
            audio, waiting = await opening
            self.link.state = "active"
            self.link.report = {"stream": self.stream}
            self.node.beat_now.set()
            ready = json.dumps({"t": "ready", **self.stream, "audio": audio, **self.spec["ready"]}, ensure_ascii=False)
            self.touched = time.monotonic()
            self.trace = Trace(self.touched)
            try:
                await self.node.supervise(
                    self.link, [self._watch(), self._obey(), self._play([ready, *waiting]), self._measure(), self._hold()])
            except Refused as exc:                       # it did start: not a failed connection
                await self.node._sun_error(self.ws, exc)
                raise Ended("protocol" if exc.code == "sun_protocol" else "gateway_lost") from exc
        finally:
            if not opening.done():
                opening.cancel()
                await asyncio.gather(opening, return_exceptions=True)
            await self._let_go()

    async def _open(self) -> tuple[dict[str, int], list[bytes]]:
        await self.ws.send_json({"t": "stage", "stage": "host"})
        host_id = int(self.spec["host_id"])
        got = await self.node.in_thread(self.node.gateway_call, "POST", f"/pc/{host_id}", self.spec.pop("pc"))
        try:
            up = self.up = await connect_websocket("127.0.0.1", int(got["port"]), "/api/host/stream/web_socket",
                                                   {"Cookie": f"mlSession={got['session']}"}, limit=SUN_MESSAGE)
            await up.send_json(self.spec["request"])
            waiting: list[bytes] = []
            answer = await asyncio.wait_for(self._answer(up, waiting), SUN_START_SECONDS)
        except (OSError, EOFError, KeyError, asyncio.LimitOverrunError) as exc:
            raise Refused("sun_gateway_unavailable", f"{type(exc).__name__}: {exc}"[:200]) from exc
        except asyncio.TimeoutError as exc:
            raise Refused("sun_start_failed", f"no answer within {SUN_START_SECONDS:.0f} s") from exc
        try:
            codec, audio = negotiated(answer)
        except ProtocolError as exc:
            raise Refused("sun_start_failed", str(exc)) from exc
        self.stream = {"codec": codec, **self.spec["stream"]}
        return audio, waiting

    async def _answer(self, up: WebSocket, waiting: list[bytes]) -> dict[str, Any]:
        while True:
            opcode, data = await up.receive()
            if opcode == _TEXT:
                with contextlib.suppress(ValueError, AttributeError):
                    answer = json.loads(data).get("Response")
                    if isinstance(answer, dict):
                        return answer
            elif opcode == _PING:
                await up.send(data, _PONG)               # nothing is flowing yet: does not disturb its measurement
            elif opcode == _BINARY:
                waiting.append(data)
            elif opcode == _CLOSE:
                raise Refused("sun_start_failed", "the gateway closed the connection without a reason")

    # PC -> browser
    async def _play(self, first: list[Any]) -> None:
        up, ws, trace = self.up, self.ws, self.trace
        if up is None or trace is None:
            return
        for item in first:
            await ws.send(item)
        while True:
            opcode, data = await up.receive()
            if opcode == _BINARY:
                trace.received(data, time.monotonic())
                await ws.send(data)
                trace.sent(time.monotonic())
            elif opcode == _PING:                        # answered by the browser: the gateway measures the whole way
                trace.probe_out(data, time.monotonic())
                await ws.send(bytes([CH_PROBE]) + data)
            elif opcode == _TEXT:
                with contextlib.suppress(ValueError, KeyError, TypeError):
                    rtt = json.loads(data)["Stats"]["RelayRtt"]
                    await ws.send_json({"t": "rtt", "ms": round(float(rtt["rtt_ms"]), 1),
                                        "var_ms": round(float(rtt["rtt_variance_ms"]), 1)})
            elif opcode == _CLOSE:
                if up.lost:
                    raise Refused("sun_gateway_unavailable", "the gateway connection was lost")
                raise Ended("host_closed", shown="host_closed")

    # browser -> PC
    async def _obey(self) -> None:
        up, ws, trace = self.up, self.ws, self.trace
        if up is None or trace is None:
            return
        try:
            while True:
                opcode, raw = await ws.receive()
                if opcode == _CLOSE:
                    raise Ended("browser_gone", close=1011)
                if opcode == _BINARY:
                    kind, touched = self.filter.check(raw)
                    if touched:
                        self.touched = time.monotonic()
                    with contextlib.suppress(OSError):   # _play() explains why the gateway has gone
                        if kind == "probe":
                            trace.probe_back(raw[1:], time.monotonic())
                            await up.send(raw[1:], _PONG)
                        else:
                            await up.send(raw)
                    continue
                self._said(raw)
        except ProtocolError as exc:
            raise Refused("sun_protocol", str(exc)) from exc

    def _said(self, raw: bytes) -> None:
        try:
            obj = json.loads(raw) if len(raw) <= SUN_TEXT else None
        except ValueError:
            obj = None
        if not isinstance(obj, dict):
            raise ProtocolError("text")
        what, ms = obj.get("t"), obj.get("ms")
        if what == "leave":
            raise Ended("left", shown="user", resumable=True)
        if what == "quit":
            raise Ended("user_quit", shown="user")
        if what == "first_frame" and "first_frame_ms" not in self.stream and isinstance(ms, (int, float)) \
                and not isinstance(ms, bool) and 0 <= ms <= 600_000:
            self.stream = {**self.stream, "first_frame_ms": round(ms)}
            self.link.report = {**self.link.report, "stream": self.stream}
        elif what == "stats":
            self.link.report = {**self.link.report, "stats": {k: v for k, v in obj.items() if k != "t"}}

    async def _watch(self) -> None:
        begun = time.monotonic()
        idle, longest = float(self.spec["idle_seconds"]), float(self.spec["max_seconds"])
        told_idle = told_max = False
        while True:
            await asyncio.sleep(1)
            now = time.monotonic()
            quiet = now - self.touched
            if now - begun > longest:
                raise Ended("max_time", shown="expired", resumable=True)
            if quiet > idle:
                raise Ended("idle", shown="idle", resumable=True)
            if not told_max and now - begun > longest - SUN_NOTICE:
                told_max = True
                await self.ws.send_json({"t": "notice", "code": "sun_max_soon", "params": {"seconds": SUN_NOTICE}})
            if quiet < idle - SUN_NOTICE:
                told_idle = False
            elif not told_idle:
                told_idle = True
                await self.ws.send_json({"t": "notice", "code": "sun_idle_soon", "params": {"seconds": SUN_NOTICE}})

    async def _measure(self) -> None:
        """Where the time goes; how late our own timer is shows a node that has no CPU time left."""
        due = time.monotonic() + 0.5
        while self.trace is not None:
            before = time.monotonic()
            await asyncio.sleep(0.05)
            now = time.monotonic()
            self.trace.lagged((now - before - 0.05) * 1000)
            if now >= due:
                due = now + 0.5
                await self.ws.send_json(self.trace.take(now))

    async def _hold(self) -> None:
        while True:                                      # the launcher ends a gateway nobody asks for
            await asyncio.sleep(IDLE_SECONDS / 3)
            with contextlib.suppress(Refused):
                await self.node.in_thread(self.node.gateway_call, "GET", f"/pc/{int(self.spec['host_id'])}/pairing")

    async def _let_go(self) -> None:
        """Release what is still pressed: the PC would keep it down."""
        if self.up is None:
            return
        with contextlib.suppress(Exception):
            async def release() -> None:
                for data in self.filter.release_all():
                    await self.up.send(data)             # type: ignore[union-attr]
            await asyncio.wait_for(release(), 2)
        await self.up.close()


_cpu_before = [0, 0]


def _cpu_percent() -> float | None:
    """CPU use since the last call (the load average also counts waiting for disks and can exceed 100 %)."""
    v = [int(x) for x in Path("/proc/stat").read_text(encoding="ascii").splitlines()[0].split()[1:9]]
    total, idle = sum(v), v[3] + v[4]
    spent, waited = total - _cpu_before[0], idle - _cpu_before[1]
    _cpu_before[:] = [total, idle]
    return round(min(100.0, max(0.0, 100 * (1 - waited / spent))), 1) if spent > 0 else None


def _system() -> dict[str, object]:
    out: dict[str, object] = {"hostname": socket.gethostname(), "cpus": os.cpu_count() or 1}
    with contextlib.suppress(OSError, ValueError, IndexError):
        out["cpu_percent"] = _cpu_percent()
    with contextlib.suppress(OSError, ValueError, KeyError, ZeroDivisionError):
        mem = {k: int(v.split()[0]) for k, _, v in (x.partition(":") for x in Path("/proc/meminfo").read_text().splitlines())}
        out["memory_percent"] = round(100 * (1 - mem["MemAvailable"] / mem["MemTotal"]), 1)
    with contextlib.suppress(OSError):
        text = Path("/etc/os-release").read_text(encoding="utf-8")
        name = re.search(r'^PRETTY_NAME="?([^"\n]+)', text, re.M)
        out["os"] = name[1] if name else ""
    return out


def run_enroll(_args: argparse.Namespace) -> int:
    try:
        got = Api("").call("POST", "/enroll", {"code": sys.stdin.readline().strip(), "version": VERSION,
                                               "protocol": PROTOCOL, "hostname": socket.gethostname()[:255]}, 30)
    except (Unavailable, Refused) as exc:
        sys.exit(str(exc))
    for name in ("key", "public_url", "tls_source", "name"):        # read line by line by the installer
        print(f"{name}={re.sub(r'[^ -~]', '?', str(got.get(name) or ''))}")
    return 0


def run_fetch(args: argparse.Namespace) -> int:
    try:
        with _urlopen(urllib.request.Request(f"{SERVER}/api/v1/relay-node/{args.name}"), 60) as r:  # noqa: S310
            sys.stdout.buffer.write(r.read())
    except (OSError, http.client.HTTPException) as exc:
        if _trust_cert_error(exc):
            _trust_recover()
        sys.exit(f"{type(exc).__name__}: {exc}"[:300])
    return 0


def run_node(args: argparse.Namespace) -> int:
    """JT_IPAM_URL, JT_IPAM_RELAY_KEY, JT_IPAM_PIN or CA verification, JT_IPAM_RELAY_LISTEN (default :443),
    JT_IPAM_RELAY_ALLOW (networks this node may connect to; empty: whatever jt-ipam admits)."""
    key = os.environ.get("JT_IPAM_RELAY_KEY", "")
    if not SERVER.startswith("https://") or not key:
        sys.exit("JT_IPAM_URL (https) and JT_IPAM_RELAY_KEY are required")
    if INSECURE:
        sys.exit("a relay node must verify jt-ipam: set JT_IPAM_PIN or use a trusted certificate")
    secret = ""
    if args.gateway_secret_file in ("-",):
        secret = sys.stdin.read(4096).strip()
    elif args.gateway_secret_file:
        secret = Path(args.gateway_secret_file).read_text(encoding="ascii").strip()

    async def go() -> None:
        await Node(Api(key), Path(args.state_dir), gateway_secret=secret).run(
            os.environ.get("JT_IPAM_RELAY_LISTEN", "") or ":443")

    asyncio.run(go())
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="jt_ipam_relay.py", description="jt-ipam relay program")
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="command", required=True)
    g = sub.add_parser("gateway", help="run Sunshine gateway processes for jt-ipam on this host")
    g.add_argument("--bind", default="127.0.0.1:18111")
    g.add_argument("--secret-file", required=True, help="- reads it from standard input")
    g.add_argument("--run-dir", default="/run/jt-ipam-sunshine-gateway")
    g.add_argument("--program", default=PROGRAM)
    g.add_argument("--config", default=CONFIG)
    g.add_argument("--legacy", default="", help="data.json of an older installation, to hand over once")
    n = sub.add_parser("node", help="run a relay node for jt-ipam (settings from the environment)")
    n.add_argument("--state-dir", default="/var/lib/jt-ipam-relay")
    n.add_argument("--gateway-secret-file", default="", help="- reads it from standard input")
    sub.add_parser("enroll", help="exchange a registration code (standard input) for this node's key")
    f = sub.add_parser("fetch", help="download a file of the relay node package to standard output")
    f.add_argument("name", choices=("package.sha256", "package.sha256.sig", "package.tar.gz"))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    return {"node": run_node, "gateway": run_gateway, "enroll": run_enroll, "fetch": run_fetch}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
