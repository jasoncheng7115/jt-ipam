"""「慢在哪一段」：一條 Sunshine 連線在伺服器這一端的量測。

每 0.5 秒整理成一則 `trace` 訊息給播放器，播放器用畫格的時間戳接上自己的解碼與顯示時間，就得到整條路徑每一段花多久。
只有時間與數量，不含任何畫面、聲音或操作內容；只給這條連線自己的瀏覽器。

- `frames`：[時間戳（PC 給的，原樣）, 收到, 交給瀏覽器連線]，後兩個是本連線開始後的毫秒
- `audio`：[封包數, 最長間隔]。聲音固定每 5 ms 一包，跟畫面有沒有變化無關：畫面停住而聲音準時，是畫面沒有變化；
  兩個一起斷，是 PC 太忙或 PC 到伺服器的線路有問題
- `rtt`：到瀏覽器的來回時間。Gateway 的壅塞探測本來就交給瀏覽器回，順便量
- `lag`：伺服器自己排不到 CPU 的時間
"""
from __future__ import annotations

from typing import Any

from app.services.sunshine_proto import CH_AUDIO, CH_VIDEO

FRAMES_MAX = 240                     # 0.5 秒最多 60 張（120 fps），留給卡住之後一次湧到的
PROBES_MAX = 64
_VIDEO_HEAD = 6


class Trace:
    """時間一律由呼叫端給（單調時鐘，秒），方便測試。"""

    def __init__(self, start: float) -> None:
        self._start = self._since = start
        self._frames: list[list[float]] = []
        self._current: list[float] | None = None      # 收到了、還沒送完的那一張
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
        while True:                                   # 依序送達：比它早的不會再回來了
            first = next(iter(self._probes))
            at = self._probes.pop(first)
            if first == payload:
                break
        self._rtt = max(self._rtt or 0.0, now - at)

    def lagged(self, ms: float) -> None:
        self._lag = max(self._lag, ms)

    def take(self, now: float) -> dict[str, Any]:
        """這一段時間的結果，並重新起算。"""
        rtt = self._rtt
        if self._probes:                              # 還沒回來的也算：線路斷住時才看得到它一直變長
            waiting = now - next(iter(self._probes.values()))
            if rtt is None or waiting > rtt:
                rtt = waiting
        # 還沒等到下一包的時間也算：完全斷掉時才看得到
        gap = None if self._audio_last is None else round(max(self._gap, now - self._audio_last) * 1000, 1)
        out = {"t": "trace", "span": round((now - self._since) * 1000), "frames": self._frames,
               "audio": [self._audio, gap], "rtt": None if rtt is None else round(rtt * 1000, 1),
               "lag": round(self._lag, 1)}
        self._since, self._frames, self._audio, self._gap, self._rtt, self._lag = now, [], 0, 0.0, None, 0.0
        return out
