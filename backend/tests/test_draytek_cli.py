"""DrayTek Vigor CLI 輸出的解析（services/draytek_cli.py）。

樣本全部來自原廠手冊（Vigor2927 User's Guide V1.6 的 Telnet Command 範例，見 fixtures/draytek/README.md），
**不是實機輸出**：整合標 Beta、「依文件實作、尚未實機驗證」。

守的是規格書（jt-ipam-draytek-vigor-spec v1.0）的幾條硬規則：
- 表格依表頭的欄位位置切，不可以單純用空白切（VLAN 的成員欄是空白就代表不是成員）
- 0.0.0.0 不推定為真實公網 IP；DMZ 不展開成 65535 筆
- 認不出的版型、缺結尾提示符、錯誤字串 → 「格式未知／不完整」，不可以當成成功的零筆
- 密碼、金鑰類欄位一律不留
"""

from pathlib import Path

import pytest

from app.services import draytek_cli as cli

FX = Path(__file__).parent / "fixtures" / "draytek"


def _fx(name: str) -> str:
    return (FX / name).read_text()


def test_sys_version():
    v = cli.parse_sys_version(_fx("sys_version.txt"))
    assert v.complete
    assert v.data["model"] == "Vigor2927Vac"
    assert v.data["firmware"] == "4.4.0"
    assert v.data["router_name"] == "DrayTek"
    assert v.data["serial"] is None                  # 「None」是沒有序號，不是一個叫 None 的序號
    assert v.data["lan_ip"] == "10.100.10.1"


def test_vlan_status_columns_follow_the_header():
    r = cli.parse_vlan_status(_fx("vlan_status.txt"))
    assert r.complete
    assert r.data["enabled"] is False                # 「VLAN is Disable」：全域關閉，但每列設定照樣保留
    rows = {v["index"]: v for v in r.data["vlans"]}
    assert len(rows) == 16
    assert rows[3]["members"] == ["p1", "s3", "s4"]  # 依表頭位置對應，不是數 V 的個數
    assert rows[0]["members"] == []
    assert rows[0]["subnet"] == "LAN2" and rows[1]["subnet"] == "LAN1"
    assert rows[3]["enabled"] is False and rows[3]["vid"] == 0
    # 成員欄只代表成員，看不出 tagged／untagged 或 PVID：不可以自己推
    assert "pvid" not in rows[3] and "tagged" not in rows[3]


def test_show_lan():
    r = cli.parse_show_lan(_fx("show_lan.txt"))
    assert r.complete
    lans = {x["name"]: x for x in r.data}
    assert lans["LAN1"]["enabled"] is True and lans["LAN2"]["enabled"] is False
    assert lans["LAN1"]["cidr"] == "10.100.10.0/24"
    assert lans["LAN1"]["gateway"] == "10.100.10.230"
    assert lans["LAN1"]["dhcp"] is True
    assert lans["LAN1"]["pool_start"] == "10.100.10.10" and lans["LAN1"]["pool_end"] == "10.100.10.209"
    assert lans["Route"]["pool_start"] is None            # 0.0.0.0／0 個：沒有發放範圍


def test_ip_arp_status_keeps_port():
    r = cli.parse_arp(_fx("ip_arp_status.txt"))
    assert r.complete
    by_ip = {x["ip"]: x for x in r.data}
    assert by_ip["10.100.10.10"] == {"ip": "10.100.10.10", "mac": "60:a4:4c:e6:5a:4f", "host": "A1000381",
                                     "interface": "LAN1", "vlan": None, "port": "P1"}
    assert by_ip["10.100.10.12"]["host"] is None and by_ip["10.100.10.12"]["port"] == "P3"


def test_srv_dhcp_status():
    r = cli.parse_dhcp_status(_fx("srv_dhcp_status.txt"))
    assert r.complete
    assert r.data["pools"] == [{"interface": "LAN1", "start": "10.100.10.10", "end": "10.100.10.209",
                                "gateway": "10.100.10.1"}]
    leases = {x["ip"]: x for x in r.data["leases"]}
    assert leases["10.100.10.10"]["mac"] == "00:1d:aa:0f:2e:68"
    assert leases["10.100.10.10"]["interface"] == "LAN1"
    assert leases["10.100.10.11"]["host"] is None


def test_srv_nat_showall_types_and_ranges():
    r = cli.parse_nat_showall(_fx("srv_nat_showall.txt"))
    assert r.complete
    by = {x["index"]: x for x in r.data}
    assert by["R01"]["kind"] == "port_redirection" and by["R01"]["number"] == 1
    assert by["R01"]["protocol"] == "tcp" and by["R01"]["active"] is True
    assert by["R01"]["wan_ip"] is None                    # 0.0.0.0 不是真的公網位址
    assert (by["R01"]["wan_port"], by["R01"]["wan_port_to"]) == (100, None)
    assert (by["R01"]["private_ip"], by["R01"]["private_port"]) == ("10.100.10.10", 200)
    assert by["O01"]["kind"] == "open_ports"
    assert (by["O01"]["wan_port"], by["O01"]["wan_port_to"]) == (56, 83)
    assert (by["O01"]["private_port"], by["O01"]["private_port_to"]) == (56, 83)
    assert by["D01"]["kind"] == "dmz" and by["D01"]["protocol"] == "any"
    assert by["D01"]["wan_port"] is None                   # DMZ 是整台，不展開成每個埠
    assert by["D01"]["private_ip"] == "10.100.10.96"


def test_wan_status():
    r = cli.parse_wan_status(_fx("wan_status.txt"))
    assert r.complete
    wans = {w["name"]: w for w in r.data}
    assert set(wans) == {"WAN1", "PVC_WAN3", "PVC_WAN4", "PVC_WAN5"}
    assert wans["WAN1"]["online"] is False and wans["WAN1"]["ip"] is None and wans["WAN1"]["gateway"] is None


def test_vpn_list_common_settings():
    r = cli.parse_kv(_fx("vpn_list_com.txt"))
    assert r.complete
    assert r.data["Profile Status"] == "Disable"
    assert r.data["Call Direction"] == "Both"
    assert r.data["Profile Name"] == "???"


def test_secrets_never_survive_the_key_value_parser():
    text = ("> vpn list 3 out\n% Dial-out Settings\n\n% Type of Server         : IPSec Tunnel\n"
            "% Server IP/Host Name for VPN : 203.0.113.9\n% Username                : branch\n"
            "% Password                : s3cr3t\n% Pre-Shared Key         : verysecret\n> ")
    r = cli.parse_kv(text)
    assert r.data["Type of Server"] == "IPSec Tunnel"
    assert r.data["Server IP/Host Name for VPN"] == "203.0.113.9"
    assert "Password" not in r.data and "Pre-Shared Key" not in r.data and "Username" not in r.data
    assert "s3cr3t" not in repr(r) and "verysecret" not in repr(r)


@pytest.mark.parametrize("name", ["vlan_status.txt", "show_lan.txt", "ip_arp_status.txt", "srv_nat_showall.txt"])
def test_truncated_output_is_not_a_success(name):
    """沒有讀到結尾的提示符（逾時、斷線、截斷）＝不完整：同步不可以拿它清掉上次的資料。"""
    text = _fx(name).rstrip()
    cut = text[: text.rfind("\n")]           # 拿掉最後的提示符那一行
    parse = {"vlan_status.txt": cli.parse_vlan_status, "show_lan.txt": cli.parse_show_lan,
             "ip_arp_status.txt": cli.parse_arp, "srv_nat_showall.txt": cli.parse_nat_showall}[name]
    assert parse(cut).complete is False


def test_error_and_unknown_layout_are_not_empty_successes():
    assert cli.parse_arp("> ip arp status\n% Unknown command\n> ").status == "error"
    unknown = cli.parse_vlan_status("> vlan status\nsomething completely different\n> ")
    assert unknown.status == "format_unknown" and not unknown.complete
    # 真的零筆（表頭在、沒有資料列、提示符在）才算成功的零筆
    empty = cli.parse_arp("> ip arp status\n[ARP Table]\n Index IP Address     MAC Address         HOST ID"
                          "          Interface  VLAN   Port\n> ")
    assert empty.complete and empty.data == []


def test_port_status_without_a_recognisable_header_is_format_unknown():
    """手冊沒有 `port status` 的輸出範例：認不出表頭就回報格式未知，不猜欄位。"""
    r = cli.parse_port_status("> port status\nPort1 is up and running at something\n> ")
    assert r.status == "format_unknown"


def test_port_status_generic_table():
    text = ("> port status\n"
            "Port   Link   Speed   Duplex\n"
            "P1     Up     1000M   Full\n"
            "P2     Down   ---     ---\n> ")
    r = cli.parse_port_status(text)
    assert r.status == "ok"
    assert r.data[0] == {"port": "P1", "link": "Up", "speed": "1000M", "duplex": "Full"}
    assert r.data[1]["speed"] is None                     # 「---」是未提供


def test_pager_prompt_is_removed():
    text = "line1\n --- MORE ---   ['q': Quit, 'Enter': New Lines, 'Space Bar': Next Page] ---\rline2\n"
    assert cli.strip_pager(text) == "line1\nline2\n"
    # 翻頁後用空白蓋掉提示：空白不能留在下一行開頭（會推移欄位位置）
    erased = "line1\n--- MORE --- ['q': Quit] ---\r" + " " * 40 + "\rline2\n"
    assert cli.strip_pager(erased) == "line1\nline2\n"


def test_device_echo_line_is_not_parsed_as_content() -> None:
    """互動 session 回來的第一行是設備回顯的指令（沒有 `>`），要拿掉；手冊格式照樣能解析。"""
    manual = (FX / "vlan_status.txt").read_text()
    live = manual.replace("> vlan status\n", "vlan status\r\n", 1).replace("\n", "\r\n")
    a = cli.parse_vlan_status(cli.strip_echo(live, "vlan status"))
    b = cli.parse_vlan_status(manual)
    assert a.complete and a.data == b.data
    assert cli.strip_echo("VLAN  is Disable :\n> ", "vlan status") == "VLAN  is Disable :\n> "   # 沒有回顯就不動


# ───────── 實機輸出（客戶 Vigor2962 4.4.6.4，2026-12-15；見 fixtures/draytek/README.md）─────────
def _real(name: str) -> str:
    return (Path(__file__).parent / "fixtures" / "draytek" / f"real_2962_{name}.txt").read_text()


def test_real_port_status_lines() -> None:
    # 「% port N : link UP, speed= 1G bps, duplex= FULL」逐行格式，手冊沒有範例 → 以前一律格式未知
    res = cli.parse_port_status(_real("port_status"))
    assert res.status == "ok"
    rows = {r["port"]: r for r in res.data}
    assert list(rows) == ["1", "2-SFP", "2-RJ45", "3", "4", "5", "6"]
    assert rows["1"]["link"] == "UP" and rows["1"]["speed"] == "1 Gbps" and rows["1"]["duplex"] == "FULL"
    assert rows["2-SFP"]["link"] == "DOWN" and rows["2-SFP"]["speed"] is None and rows["2-SFP"]["duplex"] is None


def test_real_show_lan_uppercase_header() -> None:
    # 表頭是大寫的 Status IP Mask DHCP Start IP Pool Gateway（手冊範例是小寫），列與列之間有空行
    res = cli.parse_show_lan(_real("show_lan"))
    assert res.status == "ok"
    lans = {r["name"]: r for r in res.data}
    assert lans["LAN1"]["enabled"] and lans["LAN1"]["cidr"] == "10.0.0.0/8" and not lans["LAN1"]["dhcp"]
    assert lans["LAN2"]["cidr"] == "192.168.50.0/24" and lans["LAN2"]["dhcp"]
    assert (lans["LAN2"]["pool_start"], lans["LAN2"]["pool_end"]) == ("192.168.50.130", "192.168.50.179")
    assert (lans["LAN3"]["pool_start"], lans["LAN3"]["pool_end"]) == ("192.168.51.10", "192.168.51.49")
    assert lans["LAN3"]["gateway"] == "192.168.51.100"
    assert not lans["LAN4"]["enabled"]


def test_real_vlan_and_dhcp_still_parse() -> None:
    v = cli.parse_vlan_status(_real("vlan_status"))
    assert v.status == "ok" and v.data["vlans"][0]["members"] == ["p3", "p4"]
    d = cli.parse_dhcp_status(_real("srv_dhcp_status"))
    assert d.status == "ok" and d.data["leases"] == []


def _real2952(name: str) -> str:
    return (Path(__file__).parent / "fixtures" / "draytek" / f"real_2952_{name}.txt").read_text()


def test_real_2952_port_status_with_mbps_flowcontrol_and_wan_lines() -> None:
    res = cli.parse_port_status(_real2952("port_status"))
    assert res.status == "ok"
    rows = {r["port"]: r for r in res.data}
    assert list(rows) == ["1", "2", "3", "4", "WAN1", "WAN2"]
    assert rows["1"]["link"] == "UP" and rows["1"]["speed"] == "1000 Mbps" and rows["1"]["duplex"] == "FULL"
    assert rows["2"]["link"] == "DOWN" and rows["2"]["speed"] is None and rows["2"]["duplex"] is None
    assert rows["WAN1"]["link"] == "UP"


def test_real_2952_lan_vlan_dhcp() -> None:
    lans = {r["name"]: r for r in cli.parse_show_lan(_real2952("show_lan")).data}
    assert lans["LAN1"]["cidr"] == "10.0.0.0/8" and not lans["LAN1"]["dhcp"] and not lans["LAN2"]["enabled"]
    v = cli.parse_vlan_status(_real2952("vlan_status"))
    assert v.status == "ok" and v.data["enabled"] is False and len(v.data["vlans"]) == 3
    d = cli.parse_dhcp_status(_real2952("srv_dhcp_status"))
    assert d.status == "ok" and d.data["leases"] == []


# ── 客戶實機 12-16：srv nat showall 的 Port Redirection 埠號位元組顛倒，改以 srv nat portmap table 為準 ──
def test_portmap_table_real_2952():
    r = cli.parse_nat_portmap_table(_fx("real_2952_srv_nat_portmap_table.txt"))
    assert r.status == "ok", r.error
    got = [(d["number"], d["service"], d["protocol"], d["public_port"], d["private_ip"], d["private_port"])
           for d in r.data]
    assert got == [
        (1, "smtp 142 10.0.0.17", "tcp", 25, "10.0.0.17", 25),       # 服務名稱裡的連續空白收成一個
        (2, "smtp 143 10.0.1.17", "tcp", 25, "10.0.1.17", 25),
        (3, "smtp 142 10.0.0.17", "tcp", 587, "10.0.0.17", 587),
        (4, "smtp 143 10.0.1.17", "tcp", 587, "10.0.1.17", 587),
        (9, "unifi controller", "tcp", 8080, "10.0.1.50", 8080),
        (10, "unifi 3478", "udp", 3478, "10.0.1.50", 3478),
        (11, "qr 143 port 80", "tcp", 80, "10.0.1.70", 80),
        (12, "archive 6690", None, 6690, "10.0.1.8", 6690),          # 停用的規則不印協定
        (13, "vmbakcup 6690", None, 6690, "10.0.0.9", 6690),
        (14, "smg 587", "tcp", 587, "10.0.0.17", 587),
    ]                                                                # 空的設定格（ifno -2、埠 0）不列
    assert [d["enabled"] for d in r.data] == [True] * 7 + [False, False, True]


def test_portmap_table_real_2962_names_with_words_that_look_like_protocols():
    r = cli.parse_nat_portmap_table(_fx("real_2962_srv_nat_portmap_table.txt"))
    assert r.status == "ok", r.error
    by = {d["number"]: d for d in r.data}
    assert sorted(by) == list(range(1, 12))
    assert (by[7]["service"], by[7]["protocol"], by[7]["public_port"]) == ("dns 77 udp", None, 53)
    assert (by[4]["service"], by[4]["private_ip"]) == ("10.0.1.7 smtp", "10.0.0.17")
    assert (by[11]["service"], by[11]["protocol"], by[11]["public_port"]) == ("exchange 2019 web", "tcp", 443)


def test_portmap_table_without_its_header_is_not_an_empty_success():
    assert cli.parse_nat_portmap_table("DrayTek> srv nat portmap table\n% Unknown command\nDrayTek> ").status != "ok"
    assert cli.parse_nat_portmap_table("DrayTek> srv nat portmap table\nsomething else\nDrayTek> ").status \
        == "format_unknown"


def test_showall_ports_are_byte_swapped_on_real_routers():
    """記錄實機的韌體行為：showall 的 R 列埠號是位元組顛倒的（之後解析若「修好」它，這裡會提醒）。"""
    rows = {d["index"]: d for d in cli.parse_nat_showall(_fx("real_2952_srv_nat_showall.txt")).data}
    swap = lambda p: ((p & 0xFF) << 8) | (p >> 8)   # noqa: E731
    assert swap(rows["R01"]["wan_port"]) == 25 and swap(rows["R09"]["private_port"]) == 8080


# ── 客戶實機 12-17：vpn list 總表（上限 200 個）與撥入設定 ──
def test_vpn_list_4x_has_live_status():
    r = cli.parse_vpn_list(_fx("real_2962_vpn_list.txt"))
    assert r.status == "ok", r.error
    assert r.data["max"] == 200 and len(r.data["profiles"]) == 200
    first = r.data["profiles"][:5]
    assert [(p["index"], p["name"], p["enabled"], p["online"]) for p in first] == [
        (1, "site-a", False, False), (2, "site-b", True, True), (3, "site-c", True, True),
        (4, "Form_Branch(2135)", True, True), (5, None, False, False)]


def test_vpn_list_3x_has_no_live_status():
    r = cli.parse_vpn_list(_fx("real_2952_vpn_list.txt"))
    assert r.status == "ok", r.error
    assert [(p["index"], p["name"], p["enabled"], p["online"]) for p in r.data["profiles"][:5]] == [
        (1, "site-m", False, None), (2, "site-p", False, None), (3, "site-b", False, None),
        (4, "tobranch", False, None), (5, None, False, None)]


def test_vpn_list_cut_short_is_not_complete():
    text = _fx("real_2962_vpn_list.txt")
    cut = "\n".join(ln for ln in text.splitlines() if not ln.startswith(" 1") or len(ln.split()[0]) < 3)
    assert cli.parse_vpn_list(cut).status == "incomplete"      # 少了 100 號以後：不可當成完整清單


def test_dial_in_settings_drop_credentials():
    r = cli.parse_kv(_fx("real_2952_vpn_list_1_in.txt"))
    assert r.status == "ok"
    assert r.data["Allow Dial-in Type"] == "ISDN" and r.data["Allow Dial-in from"] == "203.0.113.44"
    assert not any("fake" in v for v in r.data.values())
    assert not any(k in r.data for k in ("Username", "Password", "Pre-Shared Key"))
