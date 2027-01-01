"""憑證派送代理（Linux）：代理金鑰不出現在命令列，私鑰檔從建立起就只有該看的人看得到（2027-01 源碼審查）。

真的跑 agent/jt_ipam_cert_agent.sh，curl 換成會記下命令列、並從 --config 讀標頭的假程式。
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

AGENT = Path(__file__).resolve().parents[2] / "agent" / "jt_ipam_cert_agent.sh"
KEY = "jt_cert_0123456789abcdef"


def test_key_is_not_an_argument_and_private_key_is_never_world_readable(tmp_path: Path) -> None:
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "curl").write_text(f"""#!/bin/bash
echo "$*" >> {tmp_path}/argv
out=""; part=""; cfg=""
while [ $# -gt 0 ]; do case "$1" in --config) cfg="$(cat "$2")"; shift ;; -o) out="$2"; shift ;; part=*) part="${{1#part=}}" ;; esac; url="$1"; shift; done
echo "$cfg" >> {tmp_path}/headers
case "$url" in
  */check*) printf 'agent_sha=\\nweb\\taabbccddeeff00\\t2027-12-31\\n' > "$out" ;;
  */raw) echo "PART $part" > "$out" ;;
  *) [ -n "$out" ] && exit 22; cat > /dev/null ;;
esac
""")
    # chmod 之前先看一眼：這時候檔案對別人是什麼權限
    (fake / "chmod").write_text(f'#!/bin/bash\nfor f in "$@"; do [ -f "$f" ] && echo "$(stat -Lc %a "$f") $(readlink -f "$f")" >> {tmp_path}/before; done\nexec /bin/chmod "$@"\n')
    for f in fake.iterdir():
        f.chmod(0o755)
    conf = tmp_path / "config"
    conf.write_text(f"SERVER=https://ipam.example.com\nAGENT_KEY={KEY}\nAUTO_UPDATE=false\nAUTO_PIN=false\n"
                    f"DEPLOY_1_CERT=web\nDEPLOY_1_PROFILE=files\n"
                    f"DEPLOY_1_KEY={tmp_path}/tls/web.key\nDEPLOY_1_FULLCHAIN={tmp_path}/tls/web.pem\n")
    env = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}", "STATE_DIR": str(tmp_path / "state")}
    src = AGENT.read_text(encoding="utf-8").replace("/var/lib/jt-ipam-cert-agent", str(tmp_path / "state"))
    script = tmp_path / "agent.sh"
    script.write_text(src)
    for _ in range(2):           # 第二次是更新既有的檔案
        r = subprocess.run(["bash", "-c", f"umask 022; exec bash {script} --config {conf} --force"], env=env, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stdout + r.stderr
    assert KEY not in (tmp_path / "argv").read_text()
    assert f'header = "X-Agent-Key: {KEY}"' in (tmp_path / "headers").read_text()
    key = tmp_path / "tls/web.key"
    assert key.read_text() == "PART key\n" and key.stat().st_mode & 0o777 == 0o640
    assert (tmp_path / "tls/web.pem").stat().st_mode & 0o777 == 0o644 and key.parent.stat().st_mode & 0o005 == 0o005
    seen = [ln for ln in (tmp_path / "before").read_text().splitlines() if ln.endswith("/out")]            # 放到定位之前、在自己的目錄裡
    assert seen and all(ln.startswith("600 ") for ln in seen), seen


def _deploy(tmp_path: Path, tools: dict[str, str]) -> tuple[subprocess.CompletedProcess[str], Path]:
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "curl").write_text("""#!/bin/bash
out=""; part=""
while [ $# -gt 0 ]; do case "$1" in --config) shift ;; -o) out="$2"; shift ;; part=*) part="${1#part=}" ;; esac; url="$1"; shift; done
case "$url" in
  */check*) printf 'agent_sha=\\nweb\\taabbccddeeff00\\t2027-12-31\\n' > "$out" ;;
  */raw) echo "PART $part" > "$out" ;;
  *) [ -n "$out" ] && exit 22; cat > /dev/null ;;
esac
""")
    for name, body in tools.items():
        (fake / name).write_text("#!/bin/bash\n" + body)
    for f in fake.iterdir():
        f.chmod(0o755)
    tls = tmp_path / "tls"
    tls.mkdir()
    (tls / "web.key").write_text("OLD key\n")
    (tls / "web.pem").write_text("OLD pem\n")
    conf = tmp_path / "config"
    conf.write_text(f"SERVER=https://ipam.example.com\nAGENT_KEY={KEY}\nAUTO_UPDATE=false\nAUTO_PIN=false\nDEPLOY_1_CERT=web\n"
                    f"DEPLOY_1_PROFILE=files\nDEPLOY_1_KEY={tls}/web.key\nDEPLOY_1_FULLCHAIN={tls}/web.pem\n")
    script = tmp_path / "agent.sh"
    script.write_text(AGENT.read_text(encoding="utf-8").replace("/var/lib/jt-ipam-cert-agent", str(tmp_path / "state")))
    env = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}"}
    r = subprocess.run(["bash", str(script), "--config", str(conf), "--force"], env=env, capture_output=True, text=True, timeout=60)
    return r, tls


def test_a_copy_that_fails_half_way_keeps_the_old_certificate(tmp_path: Path) -> None:
    """磁碟滿了：只寫了一半就失敗。不可以拿那一半換掉正在用的憑證，也不可以回報成功。"""
    r, tls = _deploy(tmp_path, {"cat": 'case "$*" in */f) printf PA; exit 1 ;; esac; exec /bin/cat "$@"\n'})
    assert ((tls / "web.key").read_text(), (tls / "web.pem").read_text()) == ("OLD key\n", "OLD pem\n"), r.stdout + r.stderr
    assert "cannot write" in r.stdout + r.stderr and not list(tls.glob("*.jt*"))


def test_a_backup_that_fails_does_not_touch_the_certificate_in_use(tmp_path: Path) -> None:
    """第二個檔案備份到一半磁碟滿了：第一個已經換掉的要還原，第二個原封不動，不可以被半份備份蓋掉。"""
    r, tls = _deploy(tmp_path, {"cp": 'case "$*" in *web.key*/b*) printf OL > "${@: -1}"; exit 1 ;; esac; exec /bin/cp "$@"\n'})
    assert ((tls / "web.key").read_text(), (tls / "web.pem").read_text()) == ("OLD key\n", "OLD pem\n"), r.stdout + r.stderr
    assert "cannot back up" in r.stdout + r.stderr and not list(tls.glob("*.jt*"))


def test_a_filesystem_that_refuses_owner_and_mode_is_fine(tmp_path: Path) -> None:
    """Proxmox 的 /etc/pve：cp -p、chmod、chown 都回失敗，內容其實寫好了，檔案系統自己不讓外人讀。"""
    r, tls = _deploy(tmp_path, {
        "cp": '/bin/cp "$@" || exit 1; case "$1" in -p*) exit 1 ;; esac; exit 0\n', "chown": "exit 1\n",
        "mv": '/bin/mv "$@" || exit 1; case "$*" in *.jtnew) /bin/chmod 640 "${@: -1}" ;; esac\n'})
    assert "filesystem-managed permissions" in r.stdout
    assert ((tls / "web.key").read_text(), (tls / "web.pem").read_text()) == ("PART key\n", "PART fullchain\n"), r.stdout + r.stderr
    assert not list(tls.glob("*.jt*"))


def test_a_private_key_is_not_left_readable_where_permissions_cannot_be_set(tmp_path: Path) -> None:
    """不收權限的檔案系統：cp 出來就是人人可讀、chmod 失敗 → 退回原檔。/etc/pve 那種自己擋住外人的照常。"""
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    for d, mode, ok in ((tmp_path / "a", "644", False), (tmp_path / "b", "640", True)):
        r, tls = _deploy(d, {"mv": f'case "$*" in *web.key.jtnew) [ -s "${{@: -2:1}}" ] && echo sent >> {d}/log ;; esac; /bin/mv "$@" || exit 1; case "$*" in *.jtnew) /bin/chmod {mode} "${{@: -1}}" ;; esac\n'})
        assert (d / "log").exists() is ok                  # 先用空檔試：不收權限就不把內容放過去
        assert ((tls / "web.key").read_text() == "PART key\n") is ok, r.stdout + r.stderr
        assert ("would be readable by everyone" in r.stdout + r.stderr) is not ok


@pytest.mark.parametrize("elsewhere", [False, True])
@pytest.mark.parametrize("trap", ["ln -s {victim}", "mkfifo", "ln {victim}"])
def test_what_waits_in_the_output_directory_is_never_opened(tmp_path: Path, trap: str, elsewhere: bool, monkeypatch) -> None:
    """輸出目錄可能屬於服務帳號：它可以隨時在暫存的檔名放連結或管線，等 root 把私鑰寫過去（2027-01 源碼審查）。
    elsewhere：暫存目錄在另一個檔案系統，mv 不是改名而是重新建立。"""
    if elsewhere:
        if not Path("/dev/shm").is_dir() or os.stat("/dev/shm").st_dev == os.stat(tmp_path).st_dev:
            pytest.skip("沒有另一個檔案系統")
        monkeypatch.setenv("TMPDIR", "/dev/shm")
    victim = tmp_path / "victim"
    victim.write_text("untouched\n")
    victim.chmod(0o600)
    # 暫存檔剛刪掉、還沒建立的那一瞬間也有人補上
    put = trap.format(victim=victim)
    r, tls = _deploy(tmp_path, {"rm": f'/bin/rm "$@"; rc=$?; case "$*" in *.jtnew*) {put} {tmp_path}/tls/web.key.jtnew 2>/dev/null ;; esac; exit $rc\n',
                                "mktemp": f'for n in key pem; do ln -sf {victim} {tmp_path}/tls/web.$n.jtbak; done; exec /bin/mktemp "$@"\n'})
    assert victim.read_text() == "untouched\n" and victim.stat().st_mode & 0o777 == 0o600, r.stdout + r.stderr
    key = tls / "web.key"
    assert key.is_file() and not key.is_symlink() and key.read_text() in ("PART key\n", "OLD key\n"), r.stdout + r.stderr
    if key.read_text() == "PART key\n":
        assert key.stat().st_mode & 0o007 == 0 and key.stat().st_nlink == 1


def test_a_failed_reload_puts_back_files_and_links(tmp_path: Path) -> None:
    """重新載入失敗：一般檔案還原內容與權限，原本是連結的還原成連結（不是把連結指到的內容複製過來）。"""
    fake = tmp_path / "bin"
    r, tls = _deploy(tmp_path, {})
    assert r.returncode == 0 and fake.is_dir()
    (tls / "real.pem").write_text("REAL\n")
    (tls / "web.pem").unlink()
    (tls / "web.pem").symlink_to("real.pem")
    (tls / "web.key").write_text("MINE\n")
    (tls / "web.key").chmod(0o600)
    conf = tmp_path / "config"
    conf.write_text(conf.read_text() + "DEPLOY_1_RELOAD=false\n")
    env = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}"}
    r = subprocess.run(["bash", str(tmp_path / "agent.sh"), "--config", str(conf), "--force"], env=env, capture_output=True, text=True, timeout=60)
    assert "reload failed" in r.stdout, r.stdout + r.stderr
    assert (tls / "web.key").read_text() == "MINE\n" and (tls / "web.key").stat().st_mode & 0o777 == 0o600
    assert (tls / "web.pem").is_symlink() and os.readlink(tls / "web.pem") == "real.pem" and (tls / "real.pem").read_text() == "REAL\n"
    assert not list(tls.glob("*.jt*"))
