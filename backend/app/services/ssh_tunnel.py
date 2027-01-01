"""SSH tunnel — 用於 phpIPAM 遷移等需要透過 SSH 連到內網 MySQL 的場景。

設計重點（OWASP A06 / A10）：
- 私鑰只在 request 過程中存於記憶體；不寫 DB、不寫檔
- 預設 strict host key check（known_host 不對就拒）
- 提供 fetch_host_key 給 TOFU 流程：第一次連線取 fingerprint 給 user 確認
- tunnel context manager；離開即關閉
- timeout 必填（避免 hang）

私鑰格式：OpenSSH (PEM) — `-----BEGIN OPENSSH PRIVATE KEY-----`
known_host 格式：ssh-rsa AAAA…（單行 ssh-keyscan 輸出，**不含 hostname**）
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import asyncssh

from app.core.ui_error import UiError

# 相容（legacy）演算法：連老舊網路裝置用（如 D-Link DGS-1510、老 switch / 防火牆，
# 這類機種常只提供 CBC 加密、group1 / group14-sha1 金鑰交換、ssh-rsa（SHA-1）host key）。
# 以 "+" 首碼「附加」到 asyncssh 預設集之後 → 連現代裝置時仍優先協商強演算法（chacha20 /
# aes-gcm / curve25519 / ed25519），只有對方完全不支援時才退到這些較舊的。
# 刻意排除真正破掉的 arcfour / blowfish / cast / des。
LEGACY_SSH_ALGS: dict[str, str] = {
    "encryption_algs": "+aes256-cbc,aes192-cbc,aes128-cbc,3des-cbc",
    "kex_algs": "+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1,"
    "diffie-hellman-group-exchange-sha1",
    "mac_algs": "+hmac-sha1,hmac-sha1-96",
    # ssh-dss：DrayTek DrayOS（Vigor 2133 / 2135 / 2952 / 2962，最新韌體）的主機金鑰是 DSA，asyncssh 預設不送 →
    # 「Unable to find compatible server host key」，三台都取不到主機金鑰（客戶 2026-12-13）。只影響協商時能不能
    # 接受這種金鑰，釘選仍以指紋比對
    "server_host_key_algs": "+ssh-rsa,ssh-dss",
    # 用戶端金鑰簽章：很舊的 sshd 只收 ssh-rsa（SHA-1）簽章，新版 asyncssh 預設只送
    # rsa-sha2-* → 對端明明有這把 RSA 公鑰卻回 Permission denied。以 "+" 附加保留相容。
    "signature_algs": "+ssh-rsa",
}


#: 精簡的演算法清單（明列、不附加在預設清單後）。給 KEXINIT 太長就不回應的嵌入式 SSH 用：
#: DrayTek DraySSH_2.0 只提供 group1/14-sha1、ssh-rsa/ssh-dss、ctr/cbc、hmac-sha1，客戶的 OpenSSH 立刻拿到它的清單，
#: asyncssh 預設清單＋LEGACY 附加約 2.6 KB（金鑰交換就 34 個），連上後 30 秒都沒回應（2026-12-15）。
#: 留幾個新式演算法給新韌體，約 0.4 KB；不放 group-exchange（老設備常跟不上它要求的模數範圍）
COMPACT_SSH_ALGS: dict[str, list[str]] = {
    "kex_algs": ["curve25519-sha256", "ecdh-sha2-nistp256", "diffie-hellman-group14-sha256",
                 "diffie-hellman-group14-sha1", "diffie-hellman-group1-sha1"],
    "server_host_key_algs": ["ssh-ed25519", "ecdsa-sha2-nistp256", "rsa-sha2-256", "ssh-rsa", "ssh-dss"],
    "encryption_algs": ["aes128-ctr", "aes256-ctr", "aes128-cbc", "aes256-cbc", "3des-cbc"],
    "mac_algs": ["hmac-sha2-256", "hmac-sha1"],
}


# 同一份精簡清單、只把 diffie-hellman-group1-sha1 移到最前面：有些 Vigor 韌體宣稱支援較新的金鑰交換，
# 真的用上時卻卡住不回應（新版 PuTTY 連上去是黑畫面，ublink「PuTTY 連 Vigor SSH 22」把 Group 1 移到最上面就好）。
# 只在預設順序逾時時才改用，並記住哪台要這樣（不讓每台都降到 1024 位元的 group1）。
GROUP1_FIRST_SSH_ALGS: dict[str, list[str]] = {
    **COMPACT_SSH_ALGS,
    "kex_algs": ["diffie-hellman-group1-sha1"]
                + [k for k in COMPACT_SSH_ALGS["kex_algs"] if k != "diffie-hellman-group1-sha1"],
}
KEX_PROFILES: dict[str, dict[str, list[str]]] = {"compact": COMPACT_SSH_ALGS, "group1_first": GROUP1_FIRST_SSH_ALGS}


def kex_order(prefer: str | None) -> list[str]:
    """先試記住的那種（預設 compact），逾時再試另一種。"""
    first = prefer if prefer in KEX_PROFILES else "compact"
    return [first] + [k for k in KEX_PROFILES if k != first]


def host_key_fetch_args(server_host_key_algs: str | list[str] | None = None,
                        algs: dict | None = None) -> dict[str, object]:
    """`asyncssh.get_server_host_key` 要的相容參數。

    ⚠️ 它自己的 `kex_algs`、`server_host_key_algs` 參數預設是空的，而且會**蓋掉** options 裡的同名設定：
    只把 LEGACY_SSH_ALGS 塞進 options=，金鑰交換與主機金鑰演算法就退回 asyncssh 預設 → 只有
    diffie-hellman-group1/14-sha1 的老設備、主機金鑰是 ssh-dss 的 DrayTek 都談不攏（客戶 2026-12-13
    三台 Vigor 取不到主機金鑰；主控台的金鑰比對 2026-09-25 也踩過主機金鑰那一半）。這兩項一定要用參數傳。
    """
    a = algs or LEGACY_SSH_ALGS
    return {
        "options": asyncssh.SSHClientConnectionOptions(**a),
        "kex_algs": a["kex_algs"],
        "server_host_key_algs": server_host_key_algs or a["server_host_key_algs"],
    }


class SSHTunnelError(UiError, RuntimeError):
    """SSH tunnel 任一階段失敗。"""


class SSHHostKeyMismatch(SSHTunnelError):
    """server 拿出來的 key 跟 user 提供的 known_host 對不上 — 有 MITM 風險。"""

    def __init__(self, expected: str, actual: str) -> None:
        super().__init__(f"host key mismatch: expected {expected[:32]}…, got {actual[:32]}…")
        self.expected = expected
        self.actual = actual


@dataclass
class TunnelConfig:
    host: str
    port: int = 22
    username: str = "root"
    private_key_pem: str = ""
    # known_host：ssh-keyscan 格式的單行 public key（不含 hostname 首碼）
    # 例：'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAILQc...'
    known_host: str | None = None
    # 二擇一：TCP（remote_host:remote_port）或 Unix socket（remote_socket_path）。
    # 若 remote_socket_path 給了，優先用 socket — MySQL 會看到 Unix socket 連線，
    # auth_socket plugin 可用，免 MySQL 帳密（前提：SSH 進去的 OS user 對 MySQL 有權限）。
    remote_host: str = "127.0.0.1"
    remote_port: int = 3306
    remote_socket_path: str | None = None
    timeout: float = 15.0


def _parse_pubkey_line(line: str) -> bytes:
    """從 'ssh-ed25519 AAAAC3...' 取出 binary key。"""
    parts = line.strip().split()
    if len(parts) < 2:
        raise SSHTunnelError("known_host 格式錯誤；應為 'ssh-XXX BASE64KEY'",
                             code="ssh_known_host_format")
    try:
        return base64.b64decode(parts[1])
    except Exception as exc:
        raise SSHTunnelError(f"無法解碼 known_host base64: {exc}",
                             code="ssh_known_host_b64", reason=str(exc)[:200]) from exc


def server_key_fingerprint_sha256(key_blob: bytes) -> str:
    """SHA-256 fingerprint（OpenSSH 7+ 格式：SHA256:<base64-trimmed>）。"""
    digest = hashlib.sha256(key_blob).digest()
    b64 = base64.b64encode(digest).rstrip(b"=").decode("ascii")
    return f"SHA256:{b64}"


def pinned_known_hosts(known_host: str | None = None) -> tuple[list[asyncssh.SSHKey], list, list]:
    """asyncssh 的 known_hosts 參數：一份「只信這一把」的清單（沒給金鑰＝空清單）。

    ⚠️ 不可以傳 None：asyncssh 收到 None 是「整個關掉主機金鑰驗證」，連
    SSHClient.validate_host_public_key 都不會被叫到 —— 自訂的比對寫得再嚴也形同虛設。
    2026-10-12 發現內建 SSH 主控台、跳板、SSH 通道都是這樣：記住的金鑰從沒真的比對過
    （有守門測試 test_ssh_host_key_enforced.py）。
    給了金鑰：演算法協商會優先要這種金鑰，伺服器有好幾把時才不會拿到另一把而誤判不符；
    不在清單裡的金鑰交給 strict_client_factory 比對指紋（不符丟 SSHHostKeyMismatch）。
    只有指紋沒有金鑰（跳板）時給空清單：每一把都交給它比對。
    """
    if not known_host:
        return [], [], []
    try:
        return [asyncssh.import_public_key(known_host.strip())], [], []
    except (asyncssh.KeyImportError, ValueError) as exc:
        raise SSHTunnelError("記住的主機金鑰無法解析", code="ssh_known_host_format",
                             reason=str(exc)[:200]) from exc


def fingerprint_of_line(known_host: str) -> str:
    """'ssh-ed25519 AAAA…' → 'SHA256:…'。"""
    return server_key_fingerprint_sha256(_parse_pubkey_line(known_host))


def strict_client_factory(expected_fp: str) -> type[asyncssh.SSHClient]:
    """跟 pinned_known_hosts 搭配：伺服器拿出的金鑰指紋不是 expected_fp → SSHHostKeyMismatch。"""

    class _StrictClient(asyncssh.SSHClient):
        def validate_host_public_key(self, host, addr, port, key):  # type: ignore[no-untyped-def]
            blob = base64.b64decode(key.export_public_key("openssh").decode("ascii").split()[1])
            actual = server_key_fingerprint_sha256(blob)
            if actual != expected_fp:
                raise SSHHostKeyMismatch(expected_fp, actual)
            return True

    return _StrictClient


def password_auth_options(password: str) -> dict[str, Any]:
    """用密碼登入時給 asyncssh 的參數：只用密碼。

    `client_keys` 一定要是 None：不給、給空清單都會去載入服務帳號的 ~/.ssh/id_*，密碼不對也可能用那把金鑰登入成功。"""
    return {"password": password, "client_keys": None, "preferred_auth": ("keyboard-interactive", "password")}


def pinned_connect_options(known_host: str) -> dict[str, object]:
    """asyncssh.connect 的主機金鑰參數：只接受釘選的那一把；也不讀服務帳號的 ~/.ssh/config。"""
    return {"config": None, "known_hosts": pinned_known_hosts(known_host),
            "client_factory": strict_client_factory(fingerprint_of_line(known_host))}


async def guard_ssh_target(host: str, port: int) -> None:
    """管理員設定的 SSH 目標（phpIPAM 搬移、跳板）：連線前檢查位址（core/net_guard 的 integration）。"""
    from app.core.net_guard import acheck_target
    from app.core.safe_http import UnsafeOutboundURL
    try:
        await acheck_target(host, port)
    except UnsafeOutboundURL as exc:
        raise SSHTunnelError(f"不允許連到這個位址：{host}（{exc}）", code="ssh_target_blocked",
                             host=host, reason=str(exc)[:200]) from exc


async def fetch_host_key(
    host: str, port: int = 22, timeout: float = TunnelConfig.timeout, algs: dict | None = None,
) -> dict[str, str]:
    """連到 host:port 取 server 的 public key，不做認證。
    給 TOFU 流程用 — 把 fingerprint 顯示給 user 確認。

    用 asyncssh.get_server_host_key — 只做 key exchange、不走 auth，
    比 SSHClient subclass 路線可靠（後者在 known_hosts=None 時 callback 不會觸發）。

    回傳 dict：
      key_type:    'ssh-ed25519'
      key_b64:     'AAAAC3NzaC1lZDI1NTE5...'
      known_host:  'ssh-ed25519 AAAAC3...'  ← 可直接存進 TunnelConfig.known_host
      fingerprint: 'SHA256:abc...'
    """
    await guard_ssh_target(host, port)
    try:
        async with asyncio.timeout(timeout):
            key = await asyncssh.get_server_host_key(host, port=port, **host_key_fetch_args(algs=algs))
    except TimeoutError as exc:
        # 這一步是**整條路徑上第一個**連出去的動作，卻曾經是逾時最短的一個（8 秒，
        # 比真正連線的 15 秒還短）—— 於是「連得上、只是第一次慢」會被報成連不上。
        # 實機：同一台 OpenSSH 8.9 第一次要 8 秒以上、第二次 1.08 秒、第三次 0.05 秒。
        # 第一次慢的常見原因是伺服器對來源做反解 DNS（`UseDNS`），或老裝置的
        # 金鑰交換本來就慢；那都不是「連不上」。
        raise SSHTunnelError(
            f"{timeout:.0f} 秒內沒有完成金鑰交換：{host}:{port}"
            "（對方可能在做反解 DNS，或裝置本身較慢；請再試一次）",
            code="ssh_kex_timeout", seconds=f"{timeout:.0f}", host=host, port=port,
        ) from exc
    except (asyncssh.Error, OSError) as exc:
        raise SSHTunnelError(f"無法取得 server key from {host}:{port}: {exc}",
                             code="ssh_host_key_fetch", host=host, port=port,
                             reason=str(exc)[:200]) from exc

    if key is None:
        raise SSHTunnelError(f"server {host}:{port} 沒有回傳 host key",
                             code="ssh_no_host_key", host=host, port=port)

    try:
        openssh = key.export_public_key("openssh").decode("ascii").strip()
        parts = openssh.split()
        if len(parts) < 2:
            raise SSHTunnelError(f"無法解析 server key 輸出：{openssh[:80]}",
                                 code="ssh_host_key_parse", value=openssh[:80])
        key_type, key_b64 = parts[0], parts[1]
        raw = base64.b64decode(key_b64)
    except SSHTunnelError:
        raise
    except Exception as exc:
        raise SSHTunnelError(f"無法解析 server key: {exc}",
                             code="ssh_host_key_bad", reason=str(exc)[:200]) from exc

    return {
        "key_type": key_type,
        "key_b64": key_b64,
        "known_host": f"{key_type} {key_b64}",
        "fingerprint": server_key_fingerprint_sha256(raw),
    }


@contextlib.asynccontextmanager
async def open_tunnel(cfg: TunnelConfig) -> AsyncIterator[int]:
    """yield local port that forwards to cfg.remote_host:cfg.remote_port via SSH。

    用法：
        async with open_tunnel(cfg) as local_port:
            # 連 127.0.0.1:local_port 等於連到 cfg.remote_host:cfg.remote_port
            ...
    """
    if not cfg.private_key_pem.strip():
        raise SSHTunnelError("private_key_pem 必填", code="ssh_key_required")

    # 把 PEM 字串轉成 asyncssh 認得的 key 物件
    try:
        client_key = asyncssh.import_private_key(cfg.private_key_pem)
    except Exception as exc:
        raise SSHTunnelError(f"private key 無法解析: {exc}",
                             code="ssh_key_parse", reason=str(exc)[:200]) from exc

    # 主機金鑰：給了 known_host 就只接受那一把（見 pinned_known_hosts，不可以傳 None 加回呼）
    if cfg.known_host:
        host_key_opts = pinned_connect_options(cfg.known_host)
    else:
        # 沒給 known_host = 不做 host key 檢查。只剩 phpIPAM 搬移（管理員、單次）允許不填，
        # 它的畫面會先取指紋給人確認再帶進來；其餘地方都要釘選。
        host_key_opts = {"known_hosts": None}  # host-key: unverified-ok（搬移的 known_host 選填）

    await guard_ssh_target(cfg.host, cfg.port)
    try:
        async with asyncio.timeout(cfg.timeout):
            async with asyncssh.connect(
                cfg.host,
                port=cfg.port,
                username=cfg.username,
                client_keys=[client_key],
                **host_key_opts,  # type: ignore[arg-type]
                # 安全：不繼承 agent；不允許 password fallback
                agent_path=None,
                preferred_auth=("publickey",),
                **LEGACY_SSH_ALGS,
            ) as conn:
                # 開 local TCP port → 對端 TCP 或 Unix socket
                if cfg.remote_socket_path:
                    listener = await conn.forward_local_port_to_path(
                        "127.0.0.1", 0,            # localhost, 隨機 port
                        cfg.remote_socket_path,    # 對端 Unix socket 絕對路徑
                    )
                else:
                    listener = await conn.forward_local_port(
                        "127.0.0.1", 0,
                        cfg.remote_host, cfg.remote_port,
                    )
                try:
                    yield listener.get_port()
                finally:
                    listener.close()
                    await listener.wait_closed()
    except SSHHostKeyMismatch:
        raise
    except asyncssh.PermissionDenied as exc:
        raise SSHTunnelError(
            f"SSH 金鑰認證被拒：{exc}。請確認 (1) 這把私鑰對應的公鑰已加入對端 "
            f"{cfg.username}@{cfg.host} 的 ~/.ssh/authorized_keys；(2) sshd 允許該帳號金鑰"
            f"登入（root 需 PermitRootLogin 至少 prohibit-password）；(3) 家目錄與 "
            f"~/.ssh(700)、authorized_keys(600) 權限正確；(4) 貼上的私鑰與該公鑰確實成對。",
            code="ssh_key_denied", reason=str(exc)[:200],
            target=f"{cfg.username}@{cfg.host}",
        ) from exc
    except TimeoutError as exc:
        raise SSHTunnelError(f"SSH timeout（{cfg.timeout}s）— host 不在 / 防火牆擋了？",
                             code="ssh_connect_timeout", seconds=cfg.timeout) from exc
    except asyncssh.Error as exc:
        raise SSHTunnelError(f"asyncssh error: {exc}") from exc


async def fetch_host_key_with_fallback(host: str, port: int = 22, timeout: float = TunnelConfig.timeout,
                                       prefer: str | None = None) -> dict[str, str]:
    """`fetch_host_key` 用精簡清單；金鑰交換逾時就改用 group1 優先再試一次。回傳多一個 `kex`（成功的那種）。"""
    last: SSHTunnelError | None = None
    for name in kex_order(prefer):
        try:
            info = await fetch_host_key(host, port, timeout=timeout, algs=KEX_PROFILES[name])
        except SSHTunnelError as exc:
            if exc.code != "ssh_kex_timeout":
                raise
            last = exc
            continue
        return {**info, "kex": name}
    assert last is not None
    raise last
