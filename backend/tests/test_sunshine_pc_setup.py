"""Linux PC 上的 Sunshine 設定腳本（agent/jt-ipam-sunshine-pc-setup.sh）。

2026-12-24 實機：KDE 每次問要不要分享畫面，沒有人按就連不上；允許之後，Sunshine 2026.914 啟動 10 次仍有 2 次
漏接桌面的回覆而永遠卡住。這裡用假的 flatpak／systemctl／ss 測腳本的判斷。
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "agent" / "jt-ipam-sunshine-pc-setup.sh"
APP = "dev.lizardbyte.app.Sunshine"
UNIT = f"app-{APP}.service"

FAKES = {
    "id": 'if [ "$1" = -un ]; then echo tester; else cat "$T/uid"; fi',
    "ss": 'if [ -e "$T/listening" ]; then echo "LISTEN 0 1 *:$(cat "$T/listening") *:*"; fi',
    "sleep": 'n=$(cat "$T/sleeps" 2>/dev/null || echo 0); echo $((n+1)) > "$T/sleeps"; [ "$n" -lt 40 ]',
    "flatpak": '''case "$1" in
      info) [ -e "$T/installed" ] || exit 1; printf '%14s %s\\n' ID: x Version: "$(cat "$T/version")" ;;
      permissions) cat "$T/perms" 2>/dev/null || true ;;
      permission-set) printf '%s\\t%s\\t%s\\t%s\\t0x00\\n' "$2" "$3" "$4" "$5" >> "$T/perms" ;;
      permission-remove) : > "$T/perms" ;;
    esac''',
    "systemctl": '''echo "$*" >> "$T/calls"; shift
    case "$1" in
      show-environment) echo "XDG_CURRENT_DESKTOP=$(cat "$T/desktop")"; echo XDG_SESSION_TYPE=wayland ;;
      show) echo 0 ;;
      is-enabled) [ ! -e "$T/disabled" ] ;;
      is-active) case "$*" in *watch*) [ -e "$T/watching" ] ;; *) true ;; esac ;;
      restart) case "$*" in *watch*) : > "$T/watching" ;; *) [ -e "$T/broken" ] || echo 47989 > "$T/listening" ;; esac ;;
      disable) rm -f "$T/watching" ;;
      enable) case "$*" in *watch*) ;; *) rm -f "$T/disabled" ;; esac ;;
    esac''',
}


class Pc:
    def __init__(self, tmp: Path) -> None:
        self.t, self.home, self.bin = tmp / "t", tmp / "home", tmp / "bin"
        for d in (self.t, self.home, self.bin):
            d.mkdir()
        for name, body in FAKES.items():
            f = self.bin / name
            f.write_text(f"#!/bin/bash\n{body}\n")
            f.chmod(0o755)
        (tmp / "plasma.desktop").write_text("X-KDE-PluginInfo-Version=6.8.4\n")
        (tmp / "uinput").write_text("")
        self.env = {"PATH": f"{self.bin}:{os.environ['PATH']}", "T": str(self.t), "HOME": str(self.home),
                    "JT_SUN_WAIT": "2", "JT_SUN_SESSIONS": str(tmp), "JT_SUN_UINPUT": str(tmp / "uinput")}
        self.conf = self.home / ".var/app" / APP / "config/sunshine/sunshine.conf"
        self.conf.parent.mkdir(parents=True)
        self.conf.write_text("upnp = disabled\ncapture = kwin\n")
        self.watch = self.home / ".local/share/jt-ipam-sunshine/jt-ipam-sunshine-watch.sh"
        self.set(uid="1000", version="2026.914.233613", desktop="KDE", installed="")

    def set(self, **files: str) -> None:
        for k, v in files.items():
            (self.t / k).write_text(v)

    def run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["bash", "-s", "--", *args], input=SCRIPT.read_text(), text=True, capture_output=True,
                              env=self.env, timeout=60, check=False)

    def perms(self) -> str:
        f = self.t / "perms"
        return f.read_text() if f.exists() else ""

    def restarts(self) -> int:
        f = self.t / "calls"
        return f.read_text().count(f"restart {UNIT}") if f.exists() else 0


@pytest.fixture
def pc(tmp_path) -> Pc:
    return Pc(tmp_path)


def test_sets_everything_up_and_is_quiet_the_second_time(pc) -> None:
    r = pc.run()
    assert r.returncode == 0, r.stdout + r.stderr
    assert pc.perms().split() == ["kde-authorized", "remote-desktop", APP, "yes", "0x00"]
    assert pc.conf.read_text() == "upnp = disabled\ncapture = portal\n"
    assert pc.watch.exists()
    assert pc.restarts() == 1
    again = pc.run()
    assert again.returncode == 0
    assert "[done]" not in again.stdout
    assert pc.restarts() == 1                            # 沒有改東西就不重啟，不會打斷正在用的人


def test_check_changes_nothing(pc) -> None:
    r = pc.run("--check")
    assert r.returncode == 1
    assert "KDE asks at the screen" in r.stdout
    assert "capture = kwin" in pc.conf.read_text()
    assert not pc.perms()
    assert not pc.watch.exists()
    assert pc.restarts() == 0


def test_undo_restores_what_was_there(pc) -> None:
    pc.run()
    pc.conf.write_text(pc.conf.read_text() + "encoder = nvenc\n")     # 之後使用者自己加的設定要留著
    r = pc.run("--undo")
    assert r.returncode == 0, r.stderr
    assert pc.conf.read_text() == "upnp = disabled\ncapture = kwin\nencoder = nvenc\n"
    assert not pc.perms()
    assert not pc.watch.exists()
    assert "Nothing to undo" in pc.run("--undo").stdout


def test_undo_leaves_a_permission_given_by_someone_else(pc) -> None:
    pc.set(perms=f"kde-authorized\tremote-desktop\t{APP}\tyes\t0x00\n")
    pc.run()
    pc.run("--undo")
    assert APP in pc.perms()


@pytest.mark.parametrize("version", ["2026.1106.1", "2026.1224.51019", "2027.105.1"])
def test_fixed_versions_need_no_watch(pc, version) -> None:
    pc.run()
    assert pc.watch.exists()
    pc.set(version=version)
    assert "no longer needed" in pc.run().stdout
    assert not pc.watch.exists()


def test_old_plasma_keeps_kwin(pc, tmp_path) -> None:
    (tmp_path / "plasma.desktop").write_text("X-KDE-PluginInfo-Version=6.7.9\n")
    pc.run()
    assert "capture = kwin" in pc.conf.read_text()


def test_gnome_gets_no_kde_changes(pc) -> None:
    pc.set(desktop="ubuntu:GNOME")
    r = pc.run()
    assert "GNOME cannot skip the question" in r.stdout
    assert not pc.perms()
    assert not pc.watch.exists()


def test_refuses_root_and_a_missing_sunshine(pc) -> None:
    pc.set(uid="0")
    assert "without sudo" in pc.run().stderr
    pc.set(uid="1000")
    (pc.t / "installed").unlink()
    r = pc.run()
    assert r.returncode == 2
    assert "not installed" in r.stderr


def test_says_so_when_sunshine_still_does_not_answer(pc) -> None:
    pc.set(broken="")
    r = pc.run()
    assert r.returncode == 1
    assert "does not answer on port 47989" in r.stdout


def _watch(pc: Pc, log: str) -> str:
    pc.run()
    (pc.conf.parent / "sunshine.log").write_text(log)
    (pc.t / "sleeps").write_text("0")
    before = pc.restarts()
    out = subprocess.run(["bash", str(pc.watch)], text=True, capture_output=True, env=pc.env, timeout=60, check=False).stdout
    return f"{pc.restarts() - before} {out}"


def test_watch_restarts_a_hung_sunshine_but_not_a_working_one(pc) -> None:
    waiting = "[t]: Info: [portalgrab] Loaded portal restore token from disk\n"
    found = "[t]: Info: [wayland] Found display [wayland-1]\n"
    assert _watch(pc, found + waiting + found).startswith("0 ")
    assert _watch(pc, found + waiting + "[t]: Info: something else\n").startswith("8 ")    # 10 分鐘內最多 8 次


def test_watch_ends_by_itself_after_an_update(pc) -> None:
    pc.run()
    pc.set(version="2026.1224.51019")
    r = subprocess.run(["bash", str(pc.watch)], text=True, capture_output=True, env=pc.env, timeout=60, check=False)
    assert r.returncode == 0
    assert "does not need the watch" in r.stdout


async def test_script_can_be_downloaded(client) -> None:
    r = await client.get("/api/v1/sunshine/pc-setup.sh")
    assert r.status_code == 200
    assert r.text == SCRIPT.read_text()
