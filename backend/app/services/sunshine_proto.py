"""Sunshine 播放器與後端之間的格式：哪些訊息可以放行、start 的檢查、畫質上限。

後端把瀏覽器的操作原樣轉給遠端電腦，所以只放行規格列出的種類、長度也要剛好；其餘一律中斷連線。
這裡不連線、不碰資料庫，方便單獨測試。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, replace
from typing import Any, Literal

CH_CONTROL, CH_VIDEO, CH_AUDIO, CH_PROBE = 0x00, 0x01, 0x02, 0x10
PROBE_MAX = 125                      # WebSocket ping 的內容最多就是 125 bytes
CLIENT_BINARY_MAX = 256              # 最長的合法訊息遠小於這個值

_T_IDR = 0x0302
_T_INPUT = 0x0206
_KEY_DOWN, _KEY_UP = 0x03, 0x04
_BTN_DOWN, _BTN_UP = 0x08, 0x09
_TEXT = 0x17
_PAD_STATE = 0x0C
_PAD_ARRIVAL = 0x55000004
_FIXED = {
    _KEY_DOWN: 6, _KEY_UP: 6, 0x05: 10, 0x07: 4, _BTN_DOWN: 1, _BTN_UP: 1, 0x0A: 6, 0x55000001: 2,
    _PAD_STATE: 26, _PAD_ARRIVAL: 8,
}
_TEXT_MAX_BYTES = 32
_PADS = 4

# 順序＝「自動」時的優先順序：H.264 的硬體解碼最普遍
CODECS = {"h264": 1, "hevc": 256, "av1": 4096}
# 主機可能回細分的編碼設定檔（例如 HEVC Main10），歸到同一種
_CODEC_MASKS = (("h264", 0x000F), ("hevc", 0x0F00), ("av1", 0xF000))


class ProtocolError(ValueError):
    """播放器送了規格以外的內容。"""


def _input(kind: int, data: bytes) -> bytes:
    inner = (4 + len(data)).to_bytes(4, "big") + kind.to_bytes(4, "little") + data
    return b"\x00" + _T_INPUT.to_bytes(2, "little") + len(inner).to_bytes(2, "little") + inner


class ClientFilter:
    """一條連線一個：檢查每則 binary 訊息，並記住目前按著什麼（斷線時代為放開）。"""

    def __init__(self) -> None:
        self._keys: set[bytes] = set()
        self._buttons: set[int] = set()
        self._pads: dict[int, bytes] = {}

    def check(self, raw: bytes) -> tuple[Literal["control", "probe"], bool]:
        """回傳（頻道, 是不是使用者操作）。不允許的內容丟 ProtocolError。"""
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
        if kind == _TEXT:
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
            return False                       # 接上遊戲控制器不算操作（重連時會自動補送）
        elif kind == _PAD_STATE:
            pad = int.from_bytes(data[2:4], "little")
            if data[:2] != b"\x1a\x00" or data[6:8] != b"\x14\x00" or pad >= _PADS:
                raise ProtocolError("gamepad state")
            changed = self._pads.get(pad) != data
            self._pads[pad] = data
            return changed                     # 每秒補送的相同狀態不算操作
        return True

    def release_all(self) -> list[bytes]:
        """放開目前按著的所有東西。瀏覽器突然消失時用，否則遠端會一直以為按鍵按著。"""
        out = [_input(_KEY_UP, b"\x00" + k + b"\x00\x00\x00") for k in sorted(self._keys)]
        out += [_input(_BTN_UP, bytes([b])) for b in sorted(self._buttons)]
        out += [_input(_PAD_STATE, b"\x1a\x00" + p.to_bytes(2, "little") + b"\x00\x00\x14\x00" + b"\x00" * 12
                       + b"\x9c\x00\x00\x00\x55\x00") for p in sorted(self._pads)]
        self._keys.clear()
        self._buttons.clear()
        self._pads.clear()
        return out


@dataclass(frozen=True)
class Start:
    ticket: str
    width: int
    height: int
    fps: int
    bitrate_kbps: int
    codecs: int                      # 瀏覽器能解的編碼（位元旗標）
    prefer: int                      # 優先的編碼；自動＝能解的裡面最普遍的（照 CODECS 的順序）


def _int(obj: dict[str, Any], key: str, lo: int, hi: int) -> int:
    v = obj.get(key)
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise ProtocolError(key)
    return v


def parse_start(raw: str) -> Start:
    try:
        obj = json.loads(raw)
    except ValueError as exc:
        raise ProtocolError("start") from exc
    if not isinstance(obj, dict) or obj.get("t") != "start":
        raise ProtocolError("start")
    ticket, names, prefer = obj.get("ticket"), obj.get("codecs"), obj.get("prefer")
    if not isinstance(ticket, str) or not 1 <= len(ticket) <= 128:
        raise ProtocolError("ticket")
    if not isinstance(names, list) or not names or any(not isinstance(n, str) or n not in CODECS for n in names):
        raise ProtocolError("codecs")
    codecs = 0
    for n in names:
        codecs |= CODECS[n]
    if prefer is not None and prefer not in names:
        raise ProtocolError("prefer")
    return Start(ticket=ticket, width=_int(obj, "width", 64, 8192), height=_int(obj, "height", 64, 8192),
                 fps=_int(obj, "fps", 10, 240), bitrate_kbps=_int(obj, "bitrate_kbps", 500, 500_000),
                 codecs=codecs, prefer=CODECS[prefer or next(n for n in CODECS if n in names)])


def apply_limits(s: Start, *, max_width: int, max_height: int, max_fps: int, max_bitrate_kbps: int) -> Start:
    """降到核准的上限；寬高等比例縮小並取偶數。"""
    scale = min(1.0, max_width / s.width, max_height / s.height)
    return replace(s, width=int(round(s.width * scale, 6)) // 2 * 2, height=int(round(s.height * scale, 6)) // 2 * 2,
                   fps=min(s.fps, max_fps), bitrate_kbps=min(s.bitrate_kbps, max_bitrate_kbps))


def negotiated(resp: dict[str, Any]) -> tuple[str, dict[str, int]]:
    """Gateway 回覆的實際編碼與聲音格式。"""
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
