#!/usr/bin/env python3
"""jt-ipam-tls-apply: swap jt-ipam's own TLS certificate, with automatic rollback (2026-12-15).

Runs as root, started by jt-ipam-tls-apply.path when the web UI (System settings -> Server certificate)
drops a request into /var/lib/jt-ipam/tls-apply/. The backend runs as `jtipam` in a sandbox and can
neither write the certificate files nor restart itself; this is the one small privileged step.

Installed root-owned at /usr/local/libexec/jt-ipam-tls-apply and run with the system python3 (never
from /opt/jt-ipam or its venv: a fresh install chowns the repo to jtipam, and root running code jtipam
can edit would be a privilege escalation). Standard library only, Python 3.9+ (Rocky / Alma 9).

Everything under the request directory is written by jtipam and is untrusted here: files are opened
relative to a directory descriptor with O_NOFOLLOW, must be regular files and are size-capped.

One apply:
  1. read the staged cert (full chain) + key, check they pair (ssl.load_cert_chain)
  2. find where uvicorn reads its certificate (BACKEND_TLS_CERT_FILE / _KEY_FILE in backend.env);
     only direct mode -- behind nginx the certificate is nginx's business and is not touched
  3. back up the current files, install the new ones (same owner / mode, atomic rename)
  4. restart jt-ipam-backend (uvicorn loads the certificate at start)
  5. connect to the local TLS port and check the server now presents the new certificate and
     /healthz answers -- otherwise put the old files back at once
  6. wait for the administrator to confirm from the browser (confirm_seconds); no confirmation
     (for example the browser no longer trusts the site and the page cannot reach us) -> roll back
A reboot or crash in the middle is picked up on the next start (the service also runs at boot).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import ssl
import stat
import subprocess  # nosec B404 -- fixed argv lists, no shell
import sys
import tempfile
import time

STAGE_DIR = "/var/lib/jt-ipam/tls-apply"         # jtipam-owned: requests from the web UI
STATE_DIR = "/var/lib/jt-ipam-tls"               # root-owned, group jtipam may read status.json
BACKEND_ENV = "/etc/jt-ipam/backend.env"
SERVICE_USER = "jtipam"

MAX_FILE = 256 * 1024
CONFIRM_MIN, CONFIRM_MAX, CONFIRM_DEFAULT = 30, 1800, 300
VERIFY_SECONDS = 90                 # direct mode restarts the backend; give it time to come up
KEEP_BACKUPS = 5
ID_RE = re.compile(r"^[0-9a-f]{32}$")

ACTIVE_PHASES = ("applying", "awaiting_confirm", "rolling_back")


class Refused(Exception):
    """Pre-flight failure: nothing was changed."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.code = code
        self.detail = detail


# ── small helpers ────────────────────────────────────────────────────────────

def now() -> float:
    return time.time()


def run(argv: list[str], timeout: float = 60) -> tuple[int, str]:
    """Run a fixed command; returns (rc, combined output tail)."""
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)  # noqa: S603  # nosec B603
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, str(exc)
    return p.returncode, ((p.stdout or "") + (p.stderr or "")).strip()[-2000:]


def log(msg: str) -> None:
    print(msg, flush=True)


def fingerprint_pem(pem: str) -> str:
    m = re.search(r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----", pem, re.S)
    if not m:
        raise Refused("tls_no_cert", "no certificate in the file")
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(m.group(0))).hexdigest()


def parse_env(path: str) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                    v = v[1:-1]
                out[k.strip()] = v
    except OSError:
        pass
    return out


def _host_of(url: str) -> str:
    m = re.match(r"^\w+://(\[[^\]]+\]|[^/:]+)", url or "")
    return m.group(1).strip("[]") if m else ""


# ── where does the running server read its certificate? ──────────────────────

def target(env: dict | None = None) -> dict:
    """{mode, cert, key, host, port, sni}; raises Refused when this host is not served by uvicorn directly.

    Only direct mode (uvicorn terminates TLS itself, BACKEND_TLS_MODE=direct) is handled. Behind nginx the
    certificate belongs to nginx's configuration and is left alone (user decision 2026-12-15).
    The backend imports this too, with its own environment (the same backend.env), so the page shows
    the same paths and the same reason.
    """
    if env is None:
        env = parse_env(BACKEND_ENV)
    mode = env.get("BACKEND_TLS_MODE", "nginx") or "nginx"
    if mode != "direct":
        raise Refused("tls_mode_not_direct", f"BACKEND_TLS_MODE={mode}")
    sni = _host_of(env.get("APP_PUBLIC_URL", "")) or "localhost"
    cert = env.get("BACKEND_TLS_CERT_FILE", "/etc/jt-ipam/tls/server.crt")
    key = env.get("BACKEND_TLS_KEY_FILE", "/etc/jt-ipam/tls/server.key")
    # only read to pick where to connect, nothing binds here
    bind = env.get("BACKEND_BIND_HOST", "0.0.0.0")  # noqa: S104  # nosec B104
    host = "127.0.0.1" if bind in ("0.0.0.0", "::", "") else bind  # noqa: S104  # nosec B104
    try:
        port = int(env.get("BACKEND_BIND_PORT", "8443"))
    except ValueError:
        port = 8443
    for p in (cert, key):
        if "$" in p or not p.startswith("/"):
            raise Refused("tls_path_unsupported", p)
        if os.path.realpath(p).startswith("/etc/letsencrypt/"):
            raise Refused("tls_managed_by_certbot", p)
        if os.path.islink(p):
            raise Refused("tls_path_symlink", p)
    return {"mode": mode, "cert": cert, "key": key, "host": host, "port": port, "sni": sni}


# ── live check ───────────────────────────────────────────────────────────────

def probe(host: str, port: int, sni: str, timeout: float = 5) -> tuple[str, int]:
    """(sha256 of the certificate the server presents, HTTP status of GET /healthz)."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2        # CodeQL #71：預設還允許 TLS 1.0 / 1.1
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE   # we compare the exact fingerprint instead  # nosec B501
    with socket.create_connection((host, port), timeout=timeout) as raw:
        with ctx.wrap_socket(raw, server_hostname=sni) as s:
            der = s.getpeercert(binary_form=True) or b""
            s.sendall(f"GET /healthz HTTP/1.1\r\nHost: {sni}\r\nConnection: close\r\n\r\n".encode())
            head = b""
            while b"\r\n" not in head and len(head) < 4096:
                chunk = s.recv(1024)
                if not chunk:
                    break
                head += chunk
    m = re.match(rb"HTTP/\d(?:\.\d)? (\d{3})", head)
    return hashlib.sha256(der).hexdigest(), int(m.group(1)) if m else 0


def wait_serving(t: dict, want_fp: str, seconds: float) -> tuple[bool, str]:
    deadline = now() + seconds
    last = "no answer"
    while True:
        try:
            fp, code = probe(t["host"], t["port"], t["sni"])
            if fp != want_fp:
                last = f"server presents {fp[:16]}…, expected {want_fp[:16]}…"
            elif not 200 <= code < 500:
                last = f"/healthz answered HTTP {code}"
            else:
                return True, f"{t['host']}:{t['port']} presents the certificate, /healthz HTTP {code}"
        except (OSError, ssl.SSLError) as exc:
            last = f"{t['host']}:{t['port']}: {exc}"
        if now() >= deadline:
            return False, last
        time.sleep(2)


def reload_server(t: dict) -> tuple[bool, str]:
    """uvicorn reads the certificate only at start: restart the backend."""
    rc, out = run(["systemctl", "restart", "jt-ipam-backend"], timeout=120)
    return rc == 0, "systemctl restart jt-ipam-backend" + (": " + out if out else "")


# ── untrusted request directory ──────────────────────────────────────────────

def _open_dir(path: str, dir_fd: int | None = None) -> int:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=dir_fd)
    return fd


def _read(dir_fd: int, name: str) -> str:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_FILE:
            raise Refused("tls_stage_bad_file", name)
        data = b""
        while len(data) <= MAX_FILE:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            data += chunk
        if len(data) > MAX_FILE:
            raise Refused("tls_stage_bad_file", name)
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise Refused("tls_stage_bad_file", name) from exc
    finally:
        os.close(fd)


def _unlink(dir_fd: int, name: str) -> None:
    try:
        os.unlink(name, dir_fd=dir_fd)
    except FileNotFoundError:
        pass


def _rm_stage(stage_fd: int, sid: str) -> None:
    try:
        fd = _open_dir(sid, stage_fd)
    except OSError:
        return
    try:
        for n in os.listdir(fd):
            _unlink(fd, n)
    finally:
        os.close(fd)
    try:
        os.rmdir(sid, dir_fd=stage_fd)
    except OSError:
        pass


def _read_json(dir_fd: int, name: str) -> dict | None:
    try:
        obj = json.loads(_read(dir_fd, name))
    except (OSError, ValueError, Refused):
        return None
    return obj if isinstance(obj, dict) else None


# ── state (root-owned) ───────────────────────────────────────────────────────

def _write_root(path: str, data: bytes, mode: int) -> None:
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp-")
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _service_gid() -> int:
    try:
        import grp
        return grp.getgrnam(SERVICE_USER).gr_gid
    except (KeyError, ImportError):
        return 0


def ensure_state_dir() -> None:
    os.makedirs(os.path.join(STATE_DIR, "backup"), mode=0o700, exist_ok=True)
    if os.geteuid() == 0:
        os.chown(STATE_DIR, 0, _service_gid())
    os.chmod(STATE_DIR, 0o750)   # noqa: S103 -- group jtipam reads status.json  # nosec B103
    os.chmod(os.path.join(STATE_DIR, "backup"), 0o700)


def load_status() -> dict:
    try:
        with open(os.path.join(STATE_DIR, "status.json"), encoding="utf-8") as f:
            obj = json.load(f)
        return obj if isinstance(obj, dict) else {}
    except (OSError, ValueError):
        return {}


def save_status(st: dict) -> None:
    path = os.path.join(STATE_DIR, "status.json")
    _write_root(path, json.dumps(st, ensure_ascii=False, indent=1).encode(), 0o640)
    if os.geteuid() == 0:
        os.chown(path, 0, _service_gid())


def step(st: dict, name: str, ok: bool, detail: str = "") -> None:
    st.setdefault("steps", []).append({"at": round(now()), "step": name, "ok": ok, "detail": detail[:1500]})
    log(f"[{'ok' if ok else 'FAIL'}] {name}: {detail}")
    save_status(st)


# ── files on the live server ─────────────────────────────────────────────────

def _install_file(path: str, data: bytes, ref: os.stat_result | None, default_mode: int, default_gid: int) -> None:
    """Atomically replace path, keeping the old file's owner / group / mode."""
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".jt-ipam-tls-")
    try:
        os.fchmod(fd, stat.S_IMODE(ref.st_mode) if ref else default_mode)
        if os.geteuid() == 0:
            os.fchown(fd, ref.st_uid if ref else 0, ref.st_gid if ref else default_gid)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    if _which("restorecon"):
        run(["restorecon", path])        # SELinux: label of the directory


def _which(cmd: str) -> bool:
    return any(os.access(os.path.join(p, cmd), os.X_OK) for p in os.environ.get("PATH", "/usr/sbin:/usr/bin:/sbin:/bin").split(":"))


def _stat(path: str) -> os.stat_result | None:
    try:
        return os.stat(path)
    except OSError:
        return None


def install_pair(t: dict, cert: bytes, key: bytes) -> None:
    # uvicorn runs as jtipam and must read the key (run-backend.sh wants no "other" bits)
    _install_file(t["key"], key, _stat(t["key"]), 0o640, _service_gid())
    _install_file(t["cert"], cert, _stat(t["cert"]), 0o644, 0)


def check_pair(cert: str, key: str) -> None:
    """ssl.load_cert_chain refuses a key that does not match the certificate."""
    d = tempfile.mkdtemp(dir=STATE_DIR, prefix=".check-")
    try:
        cp, kp = os.path.join(d, "c.pem"), os.path.join(d, "k.pem")
        for p, data in ((cp, cert), (kp, key)):
            fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(data)
        try:
            ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(cp, kp)
        except (ssl.SSLError, OSError) as exc:
            raise Refused("tls_key_mismatch", str(exc)) from exc
    finally:
        for n in os.listdir(d):
            os.unlink(os.path.join(d, n))
        os.rmdir(d)


def backup_current(t: dict, aid: str) -> str:
    d = os.path.join(STATE_DIR, "backup", time.strftime("%Y%m%d-%H%M%S") + "-" + aid[:8])
    os.makedirs(d, mode=0o700)
    meta = {"cert": t["cert"], "key": t["key"], "mode": t["mode"], "at": round(now())}
    for name, src in (("cert.pem", t["cert"]), ("key.pem", t["key"])):
        with open(src, "rb") as f:
            _write_root(os.path.join(d, name), f.read(), 0o600)
    try:
        with open(t["cert"], encoding="utf-8") as f:
            meta["fingerprint"] = fingerprint_pem(f.read())
    except (OSError, Refused, ValueError):
        meta["fingerprint"] = ""
    _write_root(os.path.join(d, "meta.json"), json.dumps(meta).encode(), 0o600)
    return d


def list_backups() -> list[str]:
    root = os.path.join(STATE_DIR, "backup")
    try:
        names = sorted(n for n in os.listdir(root) if os.path.isdir(os.path.join(root, n)))
    except OSError:
        return []
    return [os.path.join(root, n) for n in names]


def _rm_backup(d: str) -> None:
    try:
        for n in os.listdir(d):
            os.unlink(os.path.join(d, n))
        os.rmdir(d)
    except OSError:
        pass


def previous_backup(current_fp: str) -> str | None:
    """The newest backup that is not the certificate in use (what "restore previous" means)."""
    for d in reversed(list_backups()):
        try:
            with open(os.path.join(d, "meta.json"), encoding="utf-8") as f:
                fp = json.load(f).get("fingerprint", "")
        except (OSError, ValueError):
            continue
        if fp and fp != current_fp:
            return d
    return None


def prune_backups() -> None:
    for d in list_backups()[:-KEEP_BACKUPS]:
        _rm_backup(d)


def publish_backups() -> None:
    """backups.json: what "restore the previous certificate" would put back (the backup dir is root-only)."""
    out = []
    for d in list_backups():
        try:
            with open(os.path.join(d, "meta.json"), encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            continue
        out.append({"name": os.path.basename(d), "at": meta.get("at"), "fingerprint": meta.get("fingerprint", "")})
    path = os.path.join(STATE_DIR, "backups.json")
    _write_root(path, json.dumps(out).encode(), 0o640)
    if os.geteuid() == 0:
        os.chown(path, 0, _service_gid())


def _read_backup(d: str) -> tuple[bytes, bytes, dict]:
    with open(os.path.join(d, "cert.pem"), "rb") as f:
        cert = f.read()
    with open(os.path.join(d, "key.pem"), "rb") as f:
        key = f.read()
    try:
        with open(os.path.join(d, "meta.json"), encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        meta = {}
    return cert, key, meta


# ── the flow ─────────────────────────────────────────────────────────────────

def rollback(st: dict, reason: str, detail: str = "") -> None:
    st["phase"] = "rolling_back"
    st["reason"] = reason
    if detail:
        st["detail"] = detail[:1500]
    save_status(st)
    t = st["target"]
    try:
        cert, key, meta = _read_backup(st["backup"])
        install_pair(t, cert, key)
        step(st, "restore_files", True, st["backup"])
    except (OSError, KeyError) as exc:
        step(st, "restore_files", False, str(exc))
        st["phase"] = "rollback_failed"
        st["finished_at"] = round(now())
        save_status(st)
        return
    ok, out = reload_server(t)
    step(st, "reload", ok, out)
    want = meta.get("fingerprint") or st.get("old_fingerprint", "")
    ok2, out2 = wait_serving(t, want, VERIFY_SECONDS) if want else (ok, "old fingerprint unknown")
    step(st, "verify_old", ok2, out2)
    st["phase"] = "rolled_back" if ok and ok2 else "rollback_failed"
    st["finished_at"] = round(now())
    save_status(st)
    if st["phase"] == "rolled_back":
        # The backup made for this apply is the certificate now in use again; keeping it would make
        # "restore the previous certificate" put back the same one. On a failed rollback it stays.
        _rm_backup(st["backup"])


def wait_for_confirm(st: dict) -> None:
    aid = st["id"]
    while True:
        try:
            sfd = _open_dir(STAGE_DIR)
        except OSError:
            sfd = -1
        try:
            if sfd >= 0:
                for name, action in (("rollback.json", "rollback"), ("confirm.json", "confirm")):
                    obj = _read_json(sfd, name)
                    if obj is None:
                        continue
                    _unlink(sfd, name)
                    if obj.get("id") != aid:
                        continue
                    if action == "rollback":
                        step(st, "admin_rollback", True, str(obj.get("by", ""))[:120])
                        rollback(st, "tls_rolled_back_by_admin")
                    else:
                        step(st, "confirmed", True, str(obj.get("by", ""))[:120])
                        st["phase"] = "confirmed"
                        st["finished_at"] = round(now())
                        save_status(st)
                    return
        finally:
            if sfd >= 0:
                os.close(sfd)
        if now() >= st["deadline"]:
            step(st, "confirm_timeout", False, f"not confirmed within {st['confirm_seconds']} s")
            rollback(st, "tls_not_confirmed")
            return
        time.sleep(1)


def apply(req: dict, stage_fd: int) -> None:
    aid = req["id"]
    kind = req.get("kind") if req.get("kind") in ("apply", "restore") else "apply"
    try:
        secs = int(req.get("confirm_seconds", CONFIRM_DEFAULT))
    except (TypeError, ValueError):
        secs = CONFIRM_DEFAULT
    secs = max(CONFIRM_MIN, min(CONFIRM_MAX, secs))
    st: dict = {"id": aid, "kind": kind, "phase": "applying", "started_at": round(now()),
                "confirm_seconds": secs, "requested_by": str(req.get("by", ""))[:120], "steps": []}
    save_status(st)
    try:
        t = target()
        st["target"] = t
        if kind == "restore":
            with open(t["cert"], encoding="utf-8") as f:
                prev = previous_backup(fingerprint_pem(f.read()))
            if prev is None:
                raise Refused("tls_no_backup")
            cert_b, key_b, _meta = _read_backup(prev)
            cert, key = cert_b.decode("utf-8"), key_b.decode("utf-8")
        else:
            sfd = _open_dir(aid, stage_fd)
            try:
                cert, key = _read(sfd, "cert.pem"), _read(sfd, "key.pem")
            finally:
                os.close(sfd)
        st["new_fingerprint"] = fingerprint_pem(cert)
        check_pair(cert, key)
        with open(t["cert"], encoding="utf-8") as f:
            st["old_fingerprint"] = fingerprint_pem(f.read())
        if st["old_fingerprint"] == st["new_fingerprint"]:
            raise Refused("tls_same_cert")
        step(st, "preflight", True, f"{t['mode']}: {t['cert']} / {t['key']}")
    except Refused as exc:
        st.update(phase="refused", reason=exc.code, detail=exc.detail[:1500], finished_at=round(now()))
        step(st, "preflight", False, exc.detail or exc.code)
        return
    except OSError as exc:
        st.update(phase="refused", reason="tls_preflight_failed", detail=str(exc), finished_at=round(now()))
        step(st, "preflight", False, str(exc))
        return

    try:
        st["backup"] = backup_current(t, aid)
        step(st, "backup", True, st["backup"])
    except OSError as exc:
        st.update(phase="refused", reason="tls_backup_failed", detail=str(exc), finished_at=round(now()))
        step(st, "backup", False, str(exc))
        return

    try:
        install_pair(t, cert.encode(), key.encode())
        step(st, "install", True, f"{t['cert']}, {t['key']}")
    except OSError as exc:
        step(st, "install", False, str(exc))
        rollback(st, "tls_install_failed", str(exc))
        return
    ok, out = reload_server(t)
    step(st, "reload", ok, out)
    if not ok:
        rollback(st, "tls_reload_failed", out)
        return
    ok, out = wait_serving(t, st["new_fingerprint"], VERIFY_SECONDS)
    step(st, "verify", ok, out)
    if not ok:
        rollback(st, "tls_verify_failed", out)
        return
    st["phase"] = "awaiting_confirm"
    st["deadline"] = round(now()) + secs
    save_status(st)
    wait_for_confirm(st)


def finish(st: dict, stage_fd: int | None) -> None:
    if stage_fd is not None and st.get("id") and ID_RE.match(st["id"]):
        _rm_stage(stage_fd, st["id"])        # the staged private key does not stay around
    if st.get("phase") in ("confirmed",):
        prune_backups()


def recover() -> None:
    """A previous run did not finish (reboot, crash, killed): never leave an unconfirmed certificate."""
    st = load_status()
    if st.get("phase") not in ACTIVE_PHASES or not st.get("backup") or not st.get("target"):
        return
    if st["phase"] == "awaiting_confirm" and now() < st.get("deadline", 0):
        log(f"resuming the wait for confirmation of {st.get('id')}")
        wait_for_confirm(st)
        return
    step(st, "recover", False, f"found unfinished apply in phase {st['phase']}")
    rollback(st, "tls_not_confirmed" if st["phase"] == "awaiting_confirm" else "tls_interrupted")


def main() -> int:
    ensure_state_dir()
    recover()
    try:
        stage_fd = _open_dir(STAGE_DIR)
    except OSError:
        publish_backups()
        return 0
    try:
        req = _read_json(stage_fd, "request.json")
        _unlink(stage_fd, "request.json")
        if req is None:
            return 0
        if not ID_RE.match(str(req.get("id", ""))):
            log("ignoring a request with an invalid id")
            return 0
        if load_status().get("phase") in ACTIVE_PHASES:
            log("another apply is still running; ignoring the request")
            return 0
        apply(req, stage_fd)
        finish(load_status(), stage_fd)
    finally:
        os.close(stage_fd)
        publish_backups()
    st = load_status()
    return 1 if st.get("phase") == "rollback_failed" else 0


if __name__ == "__main__":
    sys.exit(main())
