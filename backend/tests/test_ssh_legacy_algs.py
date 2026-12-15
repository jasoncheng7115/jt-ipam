"""相容（legacy）SSH 演算法設定的單元測試（不需 DB / 不需真 server）。

驗證 LEGACY_SSH_ALGS：
- 涵蓋連老舊網路裝置所需的四類演算法（enc / kex / mac / host key）
- 以 "+" 首碼附加（現代裝置仍優先強演算法）
- 刻意排除真正破掉的 arcfour / blowfish / cast / des
- asyncssh 能吃這份設定（SSHClientConnectionOptions 建得起來）
"""

import asyncssh
from app.services.ssh_tunnel import LEGACY_SSH_ALGS


def test_legacy_algs_cover_categories():
    assert set(LEGACY_SSH_ALGS) == {
        "encryption_algs",
        "kex_algs",
        "mac_algs",
        "server_host_key_algs",
        "signature_algs",   # 用戶端金鑰簽章 ssh-rsa（老 sshd 相容，phpIPAM 遷移用）
    }


def test_legacy_algs_include_client_ssh_rsa_signature():
    # 很舊的 sshd 只收 ssh-rsa（SHA-1）用戶端簽章 → 必須附加
    assert "ssh-rsa" in LEGACY_SSH_ALGS["signature_algs"]


def test_legacy_algs_are_additive():
    # 每一項都用 "+" 首碼 → 附加到 asyncssh 預設集之後，不取代
    for spec in LEGACY_SSH_ALGS.values():
        assert spec.startswith("+"), spec


def test_legacy_algs_include_old_device_algorithms():
    assert "aes256-cbc" in LEGACY_SSH_ALGS["encryption_algs"]
    assert "3des-cbc" in LEGACY_SSH_ALGS["encryption_algs"]
    assert "diffie-hellman-group1-sha1" in LEGACY_SSH_ALGS["kex_algs"]
    assert "diffie-hellman-group14-sha1" in LEGACY_SSH_ALGS["kex_algs"]
    assert "hmac-sha1" in LEGACY_SSH_ALGS["mac_algs"]
    # 老 D-Link / switch 的 host key 幾乎都是 ssh-rsa（SHA-1）；DrayTek DrayOS 是 ssh-dss（DSA）
    assert "ssh-rsa" in LEGACY_SSH_ALGS["server_host_key_algs"]
    assert "ssh-dss" in LEGACY_SSH_ALGS["server_host_key_algs"]


def test_legacy_algs_exclude_truly_broken_ciphers():
    # 逐 token 比對（避免把刻意保留的 3des-cbc 誤判成單 DES）
    tokens = set()
    for spec in LEGACY_SSH_ALGS.values():
        tokens.update(spec.lstrip("+").split(","))
    for broken in ("arcfour", "blowfish-cbc", "cast128-cbc", "des-cbc"):
        assert broken not in tokens, f"不該啟用已破解的 {broken}"
    # 3des-cbc 是刻意保留的（老裝置相容），確認它在、且不是被誤刪
    assert "3des-cbc" in tokens


def test_asyncssh_accepts_legacy_options():
    # asyncssh 建得起帶 legacy 演算法的 client options，且現代演算法仍在最前面（優先）
    opts = asyncssh.SSHClientConnectionOptions(**LEGACY_SSH_ALGS)
    enc = [a.decode() if isinstance(a, bytes) else a for a in opts.encryption_algs]
    assert "aes256-cbc" in enc
    assert enc[0] != "aes256-cbc"  # 現代演算法排在前面、優先協商


# ───────── 實際交握：只給 ssh-dss 主機金鑰的設備（DrayTek DrayOS，客戶 2026-12-13 三台都取不到主機金鑰）─────────
# DrayOS 的 SSH 伺服器提供的主機金鑰是 DSA（ssh-dss），金鑰交換只有 diffie-hellman-group1/14-sha1、加密是 CBC。
# asyncssh 預設不送 ssh-dss，LEGACY_SSH_ALGS 原本只附加 ssh-rsa → 交握在主機金鑰演算法就談不攏。
import pytest  # noqa: E402
from app.services import ssh_tunnel  # noqa: E402


async def _drayos_like_server():
    key = asyncssh.generate_private_key("ssh-dss")

    class _Srv(asyncssh.SSHServer):
        def begin_auth(self, username):
            return True

        def password_auth_supported(self):
            return True

        def validate_password(self, username, password):
            return username == "admin" and password == "pw"

    async def _shell(process):
        process.stdout.write("DrayTek> ")
        line = await process.stdin.readline()
        process.stdout.write(f"echo:{line.strip()}\nDrayTek> ")
        process.exit(0)

    srv = await asyncssh.create_server(
        _Srv, "127.0.0.1", 0, server_host_keys=[key], process_factory=_shell,
        signature_algs=["ssh-dss"],   # asyncssh 伺服器端預設也不用 DSA 簽章；DrayOS 只會這個
        kex_algs=["diffie-hellman-group14-sha1", "diffie-hellman-group1-sha1"],   # 主機金鑰只有 DSA 那把
        encryption_algs=["aes128-cbc", "3des-cbc"], mac_algs=["hmac-sha1"])
    port = srv.sockets[0].getsockname()[1]
    return srv, port, key


@pytest.fixture
def no_ssh_guard(monkeypatch):
    async def _ok(host, port):
        return None
    monkeypatch.setattr(ssh_tunnel, "guard_ssh_target", _ok)


async def test_host_key_of_a_dss_only_device_can_be_fetched(no_ssh_guard):
    srv, port, key = await _drayos_like_server()
    try:
        info = await ssh_tunnel.fetch_host_key("127.0.0.1", port, timeout=15)
        assert info["key_type"] == "ssh-dss"
        assert info["known_host"].split()[1] == key.export_public_key("openssh").decode().split()[1]
    finally:
        srv.close()


async def test_pinned_dss_host_key_logs_in_and_runs_a_command(no_ssh_guard):
    srv, port, _key = await _drayos_like_server()
    try:
        info = await ssh_tunnel.fetch_host_key("127.0.0.1", port, timeout=15)
        async with asyncssh.connect("127.0.0.1", port=port, username="admin", password="pw",
                                    client_keys=None, agent_path=None, **LEGACY_SSH_ALGS,
                                    **ssh_tunnel.pinned_connect_options(info["known_host"])) as conn:
            proc = await conn.create_process(term_type="vt100", encoding="utf-8")
            assert "DrayTek>" in await proc.stdout.readuntil("> ")
            proc.stdin.write("sys version\n")
            assert "echo:sys version" in await proc.stdout.readuntil("> ")
    finally:
        srv.close()


# ───────── KEXINIT 太長就卡住的設備（DraySSH_2.0，客戶 2026-12-15 實測）─────────
# 客戶的 OpenSSH 立刻拿到路由器的演算法清單；asyncssh 連上後 30 秒都沒有回應。DraySSH 只提供
# group1/14-sha1、ssh-rsa/ssh-dss、ctr/cbc、hmac-sha1，LEGACY_SSH_ALGS 都涵蓋 —— 差別在送出去的量：
# asyncssh 預設清單＋附加的舊演算法約 2.6 KB（光金鑰交換就 34 個），嵌入式 SSH 收到太長的 KEXINIT 就不回應。
# 這裡用代理模擬：用戶端第一個封包超過上限就不再轉送。DrayTek 改用精簡清單（COMPACT_SSH_ALGS）。
import asyncio  # noqa: E402
import struct  # noqa: E402

from app.services.ssh_tunnel import COMPACT_SSH_ALGS  # noqa: E402


async def _choking_proxy(backend_port: int, limit: int = 2048):
    async def handle(cr, cw):
        br, bw = await asyncio.open_connection("127.0.0.1", backend_port)

        async def to_backend():
            bw.write(await cr.readuntil(b"\n"))          # 用戶端版本字串
            head = await cr.readexactly(4)
            (plen,) = struct.unpack(">I", head)
            if plen > limit:                             # 像 DraySSH：太長就卡住，不回應也不斷線
                await asyncio.sleep(3600)
            bw.write(head + await cr.readexactly(plen))
            while data := await cr.read(65536):
                bw.write(data)

        async def to_client():
            while data := await br.read(65536):
                cw.write(data)
        await asyncio.gather(to_backend(), to_client(), return_exceptions=True)

    srv = await asyncio.start_server(handle, "127.0.0.1", 0)
    return srv, srv.sockets[0].getsockname()[1]


def test_compact_algs_cover_drayssh_and_stay_short():
    # 客戶路由器（DraySSH_2.0）實際提供的清單
    offer = {"kex_algs": {"diffie-hellman-group1-sha1", "diffie-hellman-group14-sha1"},
             "server_host_key_algs": {"ssh-rsa", "ssh-dss"},
             "encryption_algs": {"aes128-ctr", "aes128-cbc", "3des-cbc"},
             "mac_algs": {"hmac-sha1"}}
    for k, theirs in offer.items():
        assert theirs & set(COMPACT_SSH_ALGS[k]), k
    assert sum(len(",".join(v)) for v in COMPACT_SSH_ALGS.values()) < 600


async def test_drayssh_like_device_answers_the_compact_list_only(no_ssh_guard):
    srv, port, key = await _drayos_like_server()
    proxy, pport = await _choking_proxy(port)
    try:
        with pytest.raises(ssh_tunnel.SSHTunnelError) as ei:          # 原本的長清單：卡到逾時
            await ssh_tunnel.fetch_host_key("127.0.0.1", pport, timeout=3)
        assert ei.value.code == "ssh_kex_timeout"
        info = await ssh_tunnel.fetch_host_key("127.0.0.1", pport, timeout=15, algs=COMPACT_SSH_ALGS)
        assert info["key_type"] == "ssh-dss"
        assert info["known_host"].split()[1] == key.export_public_key("openssh").decode().split()[1]
        # 釘選後用同一份精簡清單登入並執行指令（DrayTek 採集走這條）
        async with asyncssh.connect("127.0.0.1", port=pport, username="admin", password="pw",
                                    client_keys=None, agent_path=None, **COMPACT_SSH_ALGS,
                                    **ssh_tunnel.pinned_connect_options(info["known_host"])) as conn:
            proc = await conn.create_process(term_type="vt100", encoding="utf-8")
            assert "DrayTek>" in await proc.stdout.readuntil("> ")
    finally:
        proxy.close()
        srv.close()
