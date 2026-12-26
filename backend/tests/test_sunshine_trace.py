"""「慢在哪一段」的伺服器端量測（SPEC_SUNSHINE_PLAYER 1.4）。時間由測試給，不看時鐘。"""
from __future__ import annotations

from app.services.sunshine_trace import FRAMES_MAX, PROBES_MAX, Trace


def _video(ts: int, *, key: bool = False) -> bytes:
    return b"\x01" + bytes([key]) + ts.to_bytes(4, "big") + b"data"


def test_each_frame_carries_when_it_came_in_and_when_it_went_out() -> None:
    t = Trace(100.0)
    t.received(_video(4_000_000_000), 100.010)
    t.sent(100.0125)
    t.received(_video(16_667), 100.030)
    t.sent(100.0301)
    m = t.take(100.5)
    assert m["t"] == "trace"
    assert m["span"] == 500
    assert m["frames"] == [[4_000_000_000, 10.0, 12.5], [16_667, 30.0, 30.1]]


def test_a_frame_still_being_sent_waits_for_the_next_report() -> None:
    """瀏覽器收得慢時 send 會卡住：這一張的時間還不知道，不可以先報一個假的。"""
    t = Trace(0.0)
    t.received(_video(1), 0.1)
    assert t.take(0.5)["frames"] == []
    t.sent(0.9)
    m = t.take(1.0)
    assert m["frames"] == [[1, 100.0, 900.0]] and m["span"] == 500


def test_audio_tells_a_busy_pc_from_a_still_picture() -> None:
    """聲音固定每 5 ms 一包：畫面沒動時聲音照樣準時，PC 太忙時聲音也會斷。間隔要跨過兩次回報。"""
    t = Trace(0.0)
    for i in range(101):
        t.received(b"\x02opus", 0.005 * i)
        t.sent(0.005 * i)
    m = t.take(0.5)
    assert m["audio"] == [101, 5.0] and m["frames"] == []
    t.received(b"\x02opus", 0.6)
    t.received(b"\x02opus", 0.95)
    assert t.take(1.0)["audio"] == [2, 350.0]
    assert t.take(1.5)["audio"] == [0, 550.0]                     # 一直沒來也看得到


def test_no_audio_at_all_is_not_a_gap() -> None:
    assert Trace(0.0).take(0.5)["audio"] == [0, None]


def test_round_trip_to_the_browser_uses_the_probes() -> None:
    t = Trace(0.0)
    t.probe_out(b"a", 1.0)
    t.probe_out(b"b", 1.1)
    t.probe_back(b"a", 1.004)
    t.probe_back(b"b", 1.130)
    t.probe_back(b"never sent", 1.2)
    assert t.take(1.5)["rtt"] == 30.0                             # 這段時間裡最慢的一次
    assert t.take(2.0)["rtt"] is None


def test_a_probe_that_never_comes_back_does_not_look_like_a_slow_line() -> None:
    t = Trace(0.0)
    t.probe_out(b"lost", 1.0)
    t.probe_out(b"b", 5.0)
    t.probe_back(b"b", 5.004)
    assert t.take(5.5)["rtt"] == 4.0


def test_an_unanswered_probe_keeps_growing() -> None:
    t = Trace(0.0)
    t.probe_out(b"a", 1.0)
    assert t.take(1.2)["rtt"] == 200.0


def test_server_lag_is_the_worst_of_the_period() -> None:
    t = Trace(0.0)
    for ms in (0.4, 41.26, 3.0):
        t.lagged(ms)
    assert t.take(0.5)["lag"] == 41.3
    assert t.take(1.0)["lag"] == 0.0


def test_memory_stays_bounded() -> None:
    t = Trace(0.0)
    for i in range(FRAMES_MAX * 3):
        t.received(_video(i), i / 1000)
        t.sent(i / 1000)
    for i in range(PROBES_MAX * 3):
        t.probe_out(str(i).encode(), 0.1)
    m = t.take(1.0)
    assert len(m["frames"]) == FRAMES_MAX and m["frames"][-1][0] == FRAMES_MAX * 3 - 1
    assert len(t._probes) <= PROBES_MAX


def test_short_or_other_messages_are_ignored() -> None:
    t = Trace(0.0)
    for raw in (b"", b"\x01", b"\x01\x00\x00", b"\x00\x02\x03\x02\x00\x00\x00", b"\x55abc"):
        t.received(raw, 0.1)
        t.sent(0.1)
    m = t.take(0.5)
    assert m["frames"] == [] and m["audio"] == [0, None]
