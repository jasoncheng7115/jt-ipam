"""型號庫每週差異的自動審核：上游改的內容看起來不對，就留著原本的並記下原因，不用人看過才收。

只做確定性的檢查，門檻對照隨附的一萬八千多個型號，以及上游一整年（2025-12 到 2026-12）改過的
1,150 個型號訂的：擋下約 1%。擋下來的綁定那個檔案的雜湊：上游再改過就重新審核。
查證過、確定要收的，把（slug, 雜湊）加進 ACCEPTED。
"""
from __future__ import annotations

from typing import Any

from app.services import device_bays
from app.services import device_library_extra as extra

#: 規則改過就加一：之前擋下的全部重新審核
RULES = 1
#: 被擋下、但查證過是對的：（slug, 上游檔案的雜湊）
ACCEPTED: set[tuple[str, str]] = set()

MAX_HEIGHT = 60
MAX_COUNT = {"ports": 600, "power": 24, "outlets": 96, "bays": 200}
MAX_WEIGHT_KG = 1500
MAX_WATTS = 60_000


def mark() -> str:
    return f"{RULES}:{len(ACCEPTED)}"


def _count(data: dict[str, Any], key: str) -> int:
    return len(data.get(key) or [])


def _why(code: str, old: Any = None, new: Any = None) -> dict[str, Any]:
    return {"code": code, "old": old, "new": new}


def implausible(e: dict[str, Any]) -> list[dict[str, Any]]:
    """單看這一筆就不合理的地方。卡片型號沒有高度。"""
    data, out = e["data"], []
    height = float(e.get("u_height") or 0)
    if height < 0 or height > MAX_HEIGHT or height * 2 % 1:
        out.append(_why("height", new=height))
    for key, most in MAX_COUNT.items():
        if (n := _count(data, key)) > most:
            out.append(_why(key, new=n))
    if (w := data.get("weight_kg") or 0) > MAX_WEIGHT_KG:
        out.append(_why("weight", new=w))
    if (w := max((p.get("max_w") or 0 for p in data.get("power") or []), default=0)) > MAX_WATTS:
        out.append(_why("watts", new=w))
    return out


def _height_jump(old: float, new: float) -> bool:
    """1U 改 2U 是常見的更正；變成不上機架（或反過來）、或一次差很多，要擋。"""
    return old != new and (not old or not new or (abs(old - new) >= 2 and max(old, new) >= 2 * min(old, new)))


def _count_jump(old: int, new: int) -> bool:
    """整組不見、少了一半以上，或多了好幾倍。"""
    return bool(old) and (new == 0 or (old >= 4 and new * 2 < old) or (new > 3 * old and new - old > 24))


def undone(slug: str, old_sha: str, new: dict[str, Any], old: dict[str, Any] | None = None) -> bool:
    """這次更新會不會把我們查證過的更正蓋掉。上游已經改成跟我們一樣就不算。"""
    fix = extra.FIXES.get((slug, old_sha)) or {}
    for k, v in fix.items():
        got = new.get("u_height") if k == "u_height" else new["data"].get(k)
        if got != (device_bays.parse(v) if k == "bays" else v):
            return True
    ops = extra.PATCHES.get((slug, old_sha))
    if ops and old:                                      # 上游新的寫法再套一次更正：還有得改，就是還沒改好
        u, data, _ = extra.patch(ops, float(new.get("u_height") or 0), new["data"])
        same = lambda a, b: all((a.get(k) or []) == (b.get(k) or []) for k in ("ports", "power", "outlets"))  # noqa: E731
        return u != float(new.get("u_height") or 0) or (not same(data, new["data"]) and same(data, old["data"]))
    return False


def review(new: dict[str, Any], old: dict[str, Any] | None) -> list[dict[str, Any]]:
    """這一筆不該收的原因；空的就是可以收。`old` 是目前裝好的那一筆（已含我們的更正），沒有就是新型號。"""
    if (new["slug"], new["blob_sha"]) in ACCEPTED:
        return []
    out = implausible(new)
    if old is None:
        return out
    if undone(new["slug"], old["blob_sha"], new, old):
        out.append(_why("correction"))
    a, b = old["data"], new["data"]
    ha, hb = float(old.get("u_height") or 0), float(new.get("u_height") or 0)
    if _height_jump(ha, hb):
        out.append(_why("height", ha, hb))
    # 電源改寫成可抽換的插槽：套用型號時會依插槽建立電源埠，資料沒有少
    slots = any(x.get("kind") == "psu" for x in b.get("bays") or [])
    for key in MAX_COUNT:
        if key == "power" and slots:
            continue
        if _count_jump(_count(a, key), _count(b, key)):
            out.append(_why(key, _count(a, key), _count(b, key)))
    wa, wb = a.get("weight_kg"), b.get("weight_kg")
    if wa and wb and max(wa, wb) > 4 * min(wa, wb):       # 公斤與磅差 2.2 倍，公克當公斤差一千倍
        out.append(_why("weight", wa, wb))
    seen: dict[str, dict[str, Any]] = {}
    for x in out:
        seen[x["code"]] = x                               # 同一項只留有前後對照的那個
    return list(seen.values())


def too_many_gone(gone: int, total: int) -> bool:
    """上游一次刪掉一大批，多半是搬家或弄錯：先都留著。"""
    return gone > max(200, total // 20)
