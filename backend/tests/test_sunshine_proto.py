"""Sunshine 播放器 → 後端的 binary 訊息過濾（SPEC_SUNSHINE_PLAYER 第 2、4 節）。

瀏覽器送來的東西會原樣進到遠端電腦，所以只放行規格列出的種類，長度也要剛好。
"""
from __future__ import annotations

import pytest

from app.services import sunshine_proto as P


def _b(s: str) -> bytes:
    return bytes.fromhex(s.replace(" ", ""))


# 規格 4.2 的測試向量：（位元組、是不是使用者操作）
ALLOWED = {
    "要求關鍵畫格": ("00 02 03 02 00 00 00", False),
    "相對移動": ("00 06 02 0c 00 00 00 00 08 07 00 00 00 00 01 00 00", True),
    "絕對位置": ("00 06 02 12 00 00 00 00 0e 05 00 00 00 00 00 00 01 00 00 03 e8 03 e8", True),
    "左鍵按下": ("00 06 02 09 00 00 00 00 05 08 00 00 00 01", True),
    "左鍵放開": ("00 06 02 09 00 00 00 00 05 09 00 00 00 01", True),
    "垂直滾輪": ("00 06 02 0e 00 00 00 00 0a 0a 00 00 00 00 78 00 78 00 00", True),
    "水平滾輪": ("00 06 02 0a 00 00 00 00 06 01 00 00 55 00 0a", True),
    "按下 A": ("00 06 02 0e 00 00 00 00 0a 03 00 00 00 00 41 00 02 00 00", True),
    "放開 A": ("00 06 02 0e 00 00 00 00 0a 04 00 00 00 00 41 00 01 00 00", True),
    "文字": ("00 06 02 0d 00 00 00 00 09 17 00 00 00 68 65 6c 6c 6f", True),
    "遊戲控制器接上": ("00 06 02 10 00 00 00 00 0c 04 00 00 55 01 02 01 00 00 70 00 00", False),
    "遊戲控制器狀態": ("00 06 02 22 00 00 00 00 1e 0c 00 00 00 1a 00 00 00 01 00 14 00 00 90 02 03 04 00 05 00 06 00 "
                 "07 00 9c 00 04 00 55 00", True),
}


@pytest.mark.parametrize("name", list(ALLOWED))
def test_spec_vectors_pass(name: str) -> None:
    raw, activity = ALLOWED[name]
    f = P.ClientFilter()
    assert f.check(_b(raw)) == ("control", activity)


def test_probe_reply_is_separate_and_never_activity() -> None:
    f = P.ClientFilter()
    assert f.check(b"\x10" + b"x" * 125) == ("probe", False)
    assert f.check(b"\x10") == ("probe", False)
    with pytest.raises(P.ProtocolError):
        f.check(b"\x10" + b"x" * 126)


def test_unchanged_gamepad_state_is_not_activity() -> None:
    """播放器每秒補送一次遊戲控制器狀態；放著不動的遊戲控制器不可以讓閒置計時永遠不到期。"""
    f = P.ClientFilter()
    state = _b(ALLOWED["遊戲控制器狀態"][0])
    assert f.check(state) == ("control", True)
    assert f.check(state) == ("control", False)
    moved = bytearray(state)
    moved[24] ^= 1
    assert f.check(bytes(moved)) == ("control", True)


def _input(kind: int, data: bytes) -> bytes:
    inner = (4 + len(data)).to_bytes(4, "big") + kind.to_bytes(4, "little") + data
    return b"\x00" + (0x0206).to_bytes(2, "little") + len(inner).to_bytes(2, "little") + inner


@pytest.mark.parametrize("raw", [
    b"",
    b"\x01" + b"\x00" * 8,                                       # 影像頻道只能由後端送出
    b"\x00\x06",                                                 # 不完整的標頭
    b"\x00" + (0x0109).to_bytes(2, "little") + b"\x04\x00" + b"\x00" * 4,   # 結束串流
    b"\x00" + (0x0302).to_bytes(2, "little") + b"\x03\x00" + b"\x00" * 3,   # 長度不對
    b"\x00" + (0x0302).to_bytes(2, "little") + b"\x02\x00" + b"\x00" * 3,   # 後面多了東西
    _input(0x03, b"\x00" * 5),                                   # 按鍵資料少 1 byte
    _input(0x08, b"\x00"),                                       # 沒有 0 號按鍵
    _input(0x08, b"\x06"),
    _input(0x55000002, b"\x00" * 28),                            # 觸控：第一版不送
    _input(0x99, b"\x00" * 4),
    _input(0x17, b""),                                           # 空字串
    _input(0x17, b"a" * 33),
    _input(0x17, b"\xe4\xb8"),                                   # 切在字元中間
    _input(0x55000004, b"\x04" + b"\x00" * 7),                   # 第 5 支遊戲控制器
    _input(0x0C, b"\x1a\x00\x04\x00" + b"\x00" * 22),
    _input(0x0C, b"\x1b\x00\x00\x00" + b"\x00" * 22),            # 固定欄位不對
    b"\x20abc",
])
def test_everything_else_is_refused(raw: bytes) -> None:
    with pytest.raises(P.ProtocolError):
        P.ClientFilter().check(raw)


def test_inner_length_must_match() -> None:
    raw = bytearray(_b(ALLOWED["左鍵按下"][0]))
    raw[8] = 6
    with pytest.raises(P.ProtocolError):
        P.ClientFilter().check(bytes(raw))


def test_release_all_lets_go_of_what_is_held() -> None:
    """瀏覽器突然消失時由後端代為放開：按著的鍵、滑鼠按鍵、遊戲控制器都要歸零。"""
    f = P.ClientFilter()
    for name in ("按下 A", "左鍵按下", "遊戲控制器狀態"):
        f.check(_b(ALLOWED[name][0]))
    out = f.release_all()
    assert _input(0x04, b"\x00\x41\x00\x00\x00\x00") in out
    assert _input(0x09, b"\x01") in out
    pads = [m for m in out if m[9:13] == (0x0C).to_bytes(4, "little")]
    assert len(pads) == 1
    assert pads[0][13:19] == b"\x1a\x00\x00\x00\x00\x00"          # 遊戲控制器 0、沒有任何遊戲控制器接著
    assert f.release_all() == []
    check = P.ClientFilter()
    for m in out:
        check.check(m)                                            # 放開用的訊息自己也要合規格


def test_released_keys_are_not_released_again() -> None:
    f = P.ClientFilter()
    f.check(_b(ALLOWED["按下 A"][0]))
    f.check(_b(ALLOWED["放開 A"][0]))
    assert f.release_all() == []


@pytest.mark.parametrize("raw", ["", "[]", "{", '{"t": 1}', '{"t":"start"}'])
def test_bad_start_is_refused(raw: str) -> None:
    with pytest.raises(P.ProtocolError):
        P.parse_start(raw)


def _start(**kw):
    import json
    return json.dumps({"t": "start", "ticket": "T", "width": 1920, "height": 1080, "fps": 60, "bitrate_kbps": 15000,
                       "codecs": ["h264", "hevc"], **kw})


def test_start_is_parsed() -> None:
    s = P.parse_start(_start(prefer="hevc"))
    assert (s.ticket, s.width, s.height, s.fps, s.bitrate_kbps) == ("T", 1920, 1080, 60, 15000)
    assert s.codecs == 257 and s.prefer == 256
    # 自動：硬體解碼最普遍的優先。全部都給 Gateway 自己選會選到 AV1，沒有硬體解碼的電腦就跟不上（12-23 實機測試）
    assert P.parse_start(_start()).prefer == 1
    assert P.parse_start(_start(codecs=["av1", "h264"])).prefer == 1
    assert P.parse_start(_start(codecs=["av1", "hevc"])).prefer == 256
    assert P.parse_start(_start(codecs=["av1"])).prefer == 4096


@pytest.mark.parametrize("bad", [
    {"width": 0}, {"width": "1920"}, {"width": True}, {"height": 100000}, {"fps": 0}, {"fps": 1000}, {"bitrate_kbps": -1},
    {"codecs": []}, {"codecs": ["vp9"]}, {"codecs": "h264"}, {"prefer": "av1"}, {"ticket": ""}, {"ticket": "x" * 200},
])
def test_start_values_are_checked(bad) -> None:
    with pytest.raises(P.ProtocolError):
        P.parse_start(_start(**bad))


def test_limits_only_go_down() -> None:
    s = P.parse_start(_start(width=3840, height=2160, fps=120, bitrate_kbps=80000))
    out = P.apply_limits(s, max_width=1920, max_height=1080, max_fps=60, max_bitrate_kbps=20000)
    assert (out.width, out.height, out.fps, out.bitrate_kbps) == (1920, 1080, 60, 20000)
    # 比例不同時維持使用者螢幕的比例，寬高都是偶數（編碼器要求）
    s = P.parse_start(_start(width=2560, height=1600))
    out = P.apply_limits(s, max_width=1920, max_height=1080, max_fps=60, max_bitrate_kbps=20000)
    assert out.height == 1080 and out.width == 1728
    s = P.parse_start(_start(width=1366, height=767))
    out = P.apply_limits(s, max_width=1920, max_height=1080, max_fps=60, max_bitrate_kbps=20000)
    assert out.width % 2 == 0 and out.height % 2 == 0 and out.width <= 1366


def test_ready_is_built_from_the_gateway_response() -> None:
    resp = {"video_codec": 256, "audio_sample_rate": 48000, "audio_channel_count": 2, "audio_samples_per_frame": 240}
    codec, audio = P.negotiated(resp)
    assert codec == "hevc"
    assert audio == {"sample_rate": 48000, "channels": 2, "samples_per_frame": 240}
    with pytest.raises(P.ProtocolError):
        P.negotiated({**resp, "video_codec": 7})
