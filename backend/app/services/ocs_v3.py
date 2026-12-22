"""OCS Inventory 3.x 的讀取端 —— 把 3.x 的資料整理成 2.x 的形狀，交給 `services/ocs.py` 套用。

客戶 2026-12-22：OCS 換成 3.1.0 之後整合只剩 404。3.x 是重寫的後端（Django），沒有 `/ocsapi/v1`；
以下都是用官方 3.1.0 映像檔與套件實機驗證過的，動這裡前先讀完：

1. **網址是後端 API，不是網頁介面**：套件預設把後端放在 8081、網頁在 80。網頁那邊對任何路徑都回同一頁
   HTML（200），所以「連得上」不代表網址對。
2. **登入換 Token**：`POST /api-auth/token`，帳密錯是 400 不是 401。Token 只留在記憶體，用完登出。
   除了登入 / 登出之外**只打 GET**。
3. **資料是「範本 → 區段 → 欄位」**：區段列只有編號，名稱要另外查 `/templates/`。編號每一套都不同
   （自訂範本、升級過的站台），一律用名稱對，不可寫死編號。
4. **網卡一個位址一列**：同一張網卡的 IPv4 與 fe80 各一列、MAC 相同；也沒有「虛擬網卡」的標記。
5. **更新不是一次完成**：代理回報時先改資產、再把它的區段整批刪掉重建（編號全換）。讀到一半的電腦
   這一輪不碰（`deferred`），下一輪再處理；分頁則重疊一列，發現前面的列被刪了就往回退一頁。
6. **`last_update` 是唯一的時間**：盤點與在 OCS 裡手動編輯都會更新它。
"""

from __future__ import annotations

import contextlib
import json
import re
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.safe_http import UnsafeOutboundURL, safe_client, safe_request, transport_detail
from app.models.ocs import OcsServer
from app.services.arp_precedence import normalize_mac
from app.services.ocs import OcsError, _auth, _decode_json

DEFAULT_PORT = 8081          # ocsinventory-backend 套件的預設連接埠
_PAGE_BASES = 200
_PAGE_SECTIONS = 500
_MAX_PAGES = 20_000          # 安全上限：一種區段 1,000 萬列
_MAX_STEP_BACKS = 50         # 分頁途中一直有電腦在回報：退這麼多次還接不上就放棄這一輪
#: 資產剛被更新、區段可能還沒寫完的時間窗
_SETTLE = timedelta(seconds=60)

#: 需要的區段；軟體、服務之類的大區段不抓
_SECTIONS = ("NETWORKS", "BIOS", "CPUS", "MEMORIES", "STORAGES", "VIDEOS", "HARDWARE", "ACCOUNTINFO")

#: Linux 上不是實體網卡的介面（2.x 代理會標 VIRTUALDEV，3.x 沒有這個欄位）。
#: vmbr（PVE 橋接器）與 bond 帶著主機自己的位址，不在此列。
_VIRTUAL_IF = re.compile(
    r"^(lo|docker\d+|br-[0-9a-f]{12}|veth.*|virbr\d+.*|vnet\d+|tap.*|tun\d+.*|wg\d+|fwbr.*|fwpr.*|fwln.*|"
    r"cni.*|flannel.*|cali.*|cilium.*|vxlan.*|lxc[a-z]*br\d+|lxdbr\d+|podman\d+|kube-.*|dummy\d+|zt[a-z0-9]{8,}|"
    r"tailscale\d+)$", re.IGNORECASE)


# ─────────────────── 純函式 ───────────────────

def _canon(name: Any) -> str:
    """區段 / 欄位名稱：「LOCAL_USERS」與「LOCAL USERS」視為同一個，大小寫不計。"""
    return " ".join(str(name or "").replace("_", " ").upper().split())


def _text(v: Any) -> str | None:
    if v is None or isinstance(v, (dict, list)):
        return None
    return str(v).strip() or None


def _number(v: Any) -> float | None:
    """開頭的數字：「2000 MHz」「3200 MT/s」「429496.7296」→ 數值；認不得回 None。"""
    m = re.match(r"\s*(\d+(?:\.\d+)?)", str(v)) if v is not None else None
    return float(m.group(1)) if m else None


_UNIT_MIB = {"K": 1 / 1024, "M": 1.0, "G": 1024.0, "T": 1024.0 ** 2, "P": 1024.0 ** 3}


def _mib(v: Any) -> int | None:
    """容量 → MiB。沒寫單位的就是 MiB（Windows 代理）或 MB（2.x 代理，本來就是這樣存）。"""
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*([KMGTP])?", str(v), re.IGNORECASE) if v is not None else None
    if not m:
        return None
    n = float(m.group(1)) * _UNIT_MIB[(m.group(2) or "M").upper()]
    return round(n) or None


def _int(v: Any) -> int | None:
    n = _number(v)
    return int(n) if n else None


def parse_time(v: Any) -> datetime | None:
    """`2026-12-22T07:57:19+0000`。沒有時區的不收：猜錯會差上好幾個小時。"""
    try:
        t = datetime.fromisoformat(str(v))
    except ValueError:
        return None
    return t if t.tzinfo else None


def _addresses(v: Any) -> list[str]:
    """IP 欄位：Linux 一列一個；Windows 可能是陣列，或用逗號 / 空白隔開的一串。"""
    items = v if isinstance(v, list) else re.split(r"[,;\s]+", str(v or ""))
    return [s for s in (str(i).strip() for i in items if i) if s]


def _networks(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in rows:
        name = _text(r.get("DESCRIPTION")) or ""
        virtual = bool(_VIRTUAL_IF.match(name)) or _canon(r.get("TYPE")) == "LOOPBACK"
        for addr in _addresses(r.get("IP ADDRESS")) or [None]:
            out.append({"MACADDR": _text(r.get("MAC ADDRESS")), "IPADDRESS": addr, "DESCRIPTION": name,
                        "VIRTUALDEV": 1 if virtual else 0})
    return out


def _bios(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    names = {"SMANUFACTURER": "MANUFACTURER", "SMODEL": "MODEL", "SSN": "SERIAL NUMBER", "TYPE": "TYPE",
             "BMANUFACTURER": "BIOS MANUFACTURER", "BVERSION": "BIOS VERSION", "BDATE": "BIOS DATE",
             "MMANUFACTURER": "MOTHERBOARD MANUFACTURER", "MMODEL": "MOTHERBOARD MODEL",
             "MSN": "MOTHERBOARD SERIAL NUMBER"}
    return [{k: _text(r.get(v)) for k, v in names.items()} for r in rows[:1]]


def _disk_mb(row: dict[str, Any]) -> int | None:
    """磁碟大小 → MB（十進位，跟 2.x 一樣）。「DISK SIZE (MB)」是 2.x 代理的十進位 MB；
    3.x 代理的「DISK SIZE」是 lsblk 的「400G」或 Windows 的 MiB 數字，都是二進位單位。"""
    if row.get("DISK SIZE (MB)") is not None:
        return _int(row.get("DISK SIZE (MB)"))
    mib = _mib(row.get("DISK SIZE"))
    return round(mib * 1.048576) if mib else None


def _os_comments(base: dict[str, Any], hardware: dict[str, Any]) -> str | None:
    """比「osname osversion」更完整的 OS 名稱（「Ubuntu 24.04.4 LTS」）。

    3.x 代理放在資產的說明；2.x 代理放在 HARDWARE 的 SERVICE PACK。兩個欄位也可能放別的東西
    （說明會被人改、舊代理放核心編譯日期），所以要開頭跟 osname 同一個字才採用。
    """
    osname = _text(base.get("osname"))
    first = osname.split()[0].lower() if osname else ""
    if not first:
        return None
    for v in (_text(base.get("description")), _text(hardware.get("SERVICE PACK"))):
        if v and len(v) > len(first) and v.lower().startswith(first):
            return v
    return None


def _tag(base: dict[str, Any], rows: list[dict[str, Any]]) -> str | None:
    """資產標籤。3.x 的管理資料是「自訂名稱 → 值」；沒有的話看 2.x 代理送來的 ACCOUNTINFO 區段。"""
    info = base.get("accountinfo")
    if isinstance(info, dict):
        for k, v in info.items():
            if _canon(k) == "TAG" and _text(v):
                return _text(v)
    for r in rows:
        if _canon(r.get("KEY NAME")) == "TAG":
            return _text(r.get("KEY VALUE"))
    return None


def to_computer(base: dict[str, Any], sections: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """3.x 的一台資產 → 2.x `/computer/:id` 的形狀（只含 jt-ipam 用得到的欄位）。"""
    hw_rows = sections.get("HARDWARE") or []
    hw = hw_rows[0] if hw_rows else {}
    osname, osver = _text(base.get("osname")), _text(base.get("osversion"))
    if osname and osver and osver in osname:
        osver = None                 # 「Ubuntu 24.04」＋「24.04」：不要接成「Ubuntu 24.04 24.04」
    memories = [{"CAPTION": _text(r.get("CAPTION")), "DESCRIPTION": _text(r.get("DESCRIPTION")),
                 "TYPE": _text(r.get("TYPE")), "CAPACITY": _mib(r.get("CAPACITY")), "SPEED": _int(r.get("SPEED"))}
                for r in sections.get("MEMORIES") or []]
    bios = _bios(sections.get("BIOS") or [])
    serial = _text(base.get("serial"))
    if not bios and serial and not serial.upper().startswith("OCS-GEN-"):
        bios = [{"SSN": serial}]     # OCS-GEN-…：代理讀不到序號時自己編的，不是真的序號
    return {
        "hardware": {
            "NAME": _text(base.get("name")), "OSNAME": osname, "OSVERSION": osver,
            "OSCOMMENTS": _os_comments(base, hw), "USERAGENT": _text(base.get("agent")),
            "LASTDATE": parse_time(base.get("last_update")),
            # 3.x 代理沒有總容量這個欄位：用各條加起來
            "MEMORY": _mib(hw.get("MEMORY")) or sum(m["CAPACITY"] or 0 for m in memories) or None,
        },
        "networks": _networks(sections.get("NETWORKS") or []),
        "bios": bios,
        "cpus": [{"TYPE": _text(r.get("TYPE")), "MANUFACTURER": _text(r.get("MANUFACTURER")),
                  "CORES": _int(r.get("CORES NUMBER")), "LOGICAL_CPUS": _int(r.get("LOGICAL CPUS")),
                  "SPEED": _int(r.get("FREQUENCY")), "CURRENT_SPEED": _int(r.get("CURRENT SPEED"))}
                 for r in sections.get("CPUS") or []],
        "memories": memories,
        "storages": [{"NAME": _text(r.get("NAME")), "MODEL": _text(r.get("MODEL")), "TYPE": _text(r.get("TYPE")),
                      "DISKSIZE": _disk_mb(r)} for r in sections.get("STORAGES") or []],
        "videos": [{"NAME": _text(r.get("NAME")), "CHIPSET": _text(r.get("CHIPSET")),
                    "MEMORY": _mib(r.get("MEMORY") if r.get("MEMORY") is not None else r.get("MEMORY (MB)"))}
                   for r in sections.get("VIDEOS") or []],
        "accountinfo": [{"TAG": _tag(base, sections.get("ACCOUNTINFO") or [])}],
    }


def asset_url(web_url: str | None, asset_id: int | None) -> str | None:
    """OCS 3.x 網頁介面上這台資產的頁面。網頁固定掛在 `/ocsreports` 底下（前端路由寫死）。"""
    if not web_url or asset_id is None:
        return None
    root = web_url.split("#", 1)[0].split("?", 1)[0].rstrip("/")
    root = re.sub(r"/ocsreports(/.*)?$", "", root)
    return f"{root}/ocsreports/inventory/asset/{asset_id}"


# ─────────────────── REST 客戶端 ───────────────────

class OcsV3Api:
    """一輪同步 / 一次診斷用的連線：進來登入、離開登出。"""

    def __init__(self, server: OcsServer, client: httpx.AsyncClient) -> None:
        if not server.base_url:
            raise OcsError("這套 OCS 沒有設定網址", code="ocs_no_url")
        self.server = server
        self.client = client
        self.root = server.base_url.rstrip("/")
        self.server_time: datetime | None = None
        self._token: str | None = None
        self._relogged = False

    async def __aenter__(self) -> OcsV3Api:
        await self.login()
        return self

    async def __aexit__(self, *exc: object) -> bool:
        if self._token:
            # 登出失敗不影響結果：Token 閒置一段時間後會自己失效
            with contextlib.suppress(Exception):
                await self._request("POST", "/api-auth/token/logout")
            self._token = None
        return False

    async def _request(self, method: str, path: str, **kw: Any) -> httpx.Response:
        headers = {"Accept": "application/json"}
        if self._token:
            headers["Authorization"] = f"Token {self._token}"
        try:
            return await safe_request(method, self.root + path, client=self.client, headers=headers,
                                      verify=self.server.verify_tls, follow_redirects=False, **kw)
        except (httpx.HTTPError, UnsafeOutboundURL) as exc:
            why = transport_detail(exc)
            raise OcsError(f"連不到這套 OCS（{why}）", code="ocs_unreachable", reason=why) from exc

    async def login(self) -> None:
        creds = _auth(self.server)
        if creds is None or not creds[1]:
            raise OcsError("OCS 3.x 一定要帳號密碼", code="ocs_v3_needs_login")
        self._token = None
        resp = await self._request("POST", "/api-auth/token", json={"username": creds[0], "password": creds[1]})
        if resp.status_code in (400, 401, 403) and _is_json(resp):
            raise OcsError(f"OCS 需要驗證，但帳密不正確或未提供（HTTP {resp.status_code}）",
                           code="ocs_auth_required", reason=f"HTTP {resp.status_code}")
        token = _json(resp).get("token") if resp.status_code == 200 and _is_json(resp) else None
        if not isinstance(token, str) or not token:
            await self._wrong_address(resp)
        self._token = token

    async def _wrong_address(self, resp: httpx.Response) -> None:
        """登入端點回的不是 Token：網址不是 3.x 的後端 API。講明是哪一種情況。"""
        why = f"HTTP {resp.status_code}"
        old: httpx.Response | None = None
        if resp.is_redirect:
            why += f" → {resp.headers.get('location', '')[:200]}"
        elif resp.status_code >= 500:
            raise OcsError(f"OCS 3.x 回應錯誤（{why}）", code="ocs_v3_http", path="/api-auth/token", reason=why)
        with contextlib.suppress(OcsError):
            old = await self._request("GET", "/ocsapi/v1/computers/listID")
        if old is not None and (old.status_code in (401, 403) or (old.status_code == 200 and _is_json(old))):
            raise OcsError("這是 OCS 2.x，請把整合的 API 類型改成 2.x", code="ocs_is_v2")
        raise OcsError(f"這個網址不是 OCS 3.x 的後端 API（{why}）。後端 API 預設在連接埠 {DEFAULT_PORT}，跟網頁介面不同",
                       code="ocs_v3_not_api", reason=why, port=DEFAULT_PORT)

    async def get(self, path: str, **params: Any) -> Any:
        url = path + ("?" + urlencode(params) if params else "")
        resp = await self._request("GET", url)
        if resp.status_code == 401 and not self._relogged:
            self._relogged = True            # 同步途中 Token 過期：重新登入一次，只有一次
            await self.login()
            resp = await self._request("GET", url)
        if resp.status_code == 401:
            raise OcsError("OCS 需要驗證，但帳密不正確或未提供（HTTP 401）", code="ocs_auth_required", reason="HTTP 401")
        if resp.status_code == 403:
            raise OcsError(f"OCS 帳號沒有讀取 {path} 的權限", code="ocs_v3_forbidden", path=path)
        if resp.status_code != 200 or not _is_json(resp):
            why = f"HTTP {resp.status_code}" if resp.status_code != 200 else "not JSON"
            raise OcsError(f"OCS 3.x 的 {path} 沒有正確回應（{why}）", code="ocs_v3_http", path=path, reason=why)
        if self.server_time is None and (d := resp.headers.get("date")):
            with contextlib.suppress(ValueError):
                self.server_time = parsedate_to_datetime(d)
        return _decode_json(resp.content)

    async def rows(self, path: str, *, limit: int, **params: Any) -> AsyncIterator[dict[str, Any]]:
        """依編號由小到大逐列讀完，每一頁跟上一頁重疊一列。

        途中有電腦回報時，它的舊列會被刪掉、後面的列往前移；重疊的那一列對不上就往回退一頁再接，
        不會漏列。`next` 不跟：它是對方自己組的網址，反向代理後面常常指到內部位址。
        """
        offset = last = steps = 0
        for _ in range(_MAX_PAGES):
            body = await self.get(path, **params, limit=limit, offset=offset, ordering="id")
            page = body.get("results") if isinstance(body, dict) else body
            if not isinstance(page, list):
                raise OcsError(f"OCS 3.x 的 {path} 回應格式不符", code="ocs_v3_http", path=path, reason="no results")
            ids = [r["id"] for r in page if isinstance(r, dict) and isinstance(r.get("id"), int)]
            if offset and (not ids or ids[0] > last):
                steps += 1
                if steps > _MAX_STEP_BACKS:
                    break
                offset = max(0, offset - limit)
                continue
            for r in page:
                if isinstance(r, dict) and isinstance(r.get("id"), int) and r["id"] > last:
                    last = r["id"]
                    yield r
            if len(page) < limit:
                return
            offset += limit - 1
        raise OcsError(f"讀取 {path} 時資料一直在變動，沒有讀完整", code="ocs_v3_unstable", path=path)


def _is_json(resp: httpx.Response) -> bool:
    return resp.content.lstrip()[:1] in (b"{", b"[")


def _json(resp: httpx.Response) -> dict[str, Any]:
    try:
        body = json.loads(resp.content)
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


# ─────────────────── 讀取整批資料 ───────────────────

@dataclass
class Template:
    name: str
    #: 區段編號 → （區段名稱, {欄位編號: 欄位名稱}），只留需要的區段
    sections: dict[int, tuple[str, dict[int, str]]]

    @property
    def usable(self) -> bool:
        """有沒有網卡的 MAC 可以比對。SNMP 掃描到的設備、改過名稱的自訂範本會沒有。"""
        return any(name == "NETWORKS" and "MAC ADDRESS" in fields.values() for name, fields in self.sections.values())


async def templates(api: OcsV3Api) -> dict[int, Template]:
    out: dict[int, Template] = {}
    body = await api.get("/templates/", expand="*")
    for t in (body.get("results") if isinstance(body, dict) else body) or []:
        secs = {}
        for s in t.get("sections") or []:
            if isinstance(s, dict) and _canon(s.get("name")) in _SECTIONS:
                secs[s["id"]] = (_canon(s["name"]),
                                 {f["id"]: _canon(f.get("name")) for f in s.get("fields") or [] if isinstance(f, dict)})
        out[t["id"]] = Template(name=str(t.get("name") or t["id"]), sections=secs)
    return out


@dataclass
class Inventory:
    total: int = 0
    #: 對得到 jt-ipam 既有 MAC 的電腦（其他的只計數）
    bases: dict[int, dict[str, Any]] = field(default_factory=dict)
    sections: dict[int, dict[str, list[dict[str, Any]]]] = field(default_factory=dict)
    #: 這一輪正在更新、沒有讀的電腦：編號 → 名稱。它們先前的資料要留著
    deferred: dict[int, str | None] = field(default_factory=dict)
    #: 讀不出網卡的範本：名稱 → 台數
    unsupported: dict[str, int] = field(default_factory=dict)
    #: 有讀到網卡。整站一張都沒有多半是權限或範本的問題，這種結果不能拿來清掉舊資料
    has_networks: bool = False

    def computers(self) -> Iterator[tuple[int, dict[str, Any]]]:
        for aid, base in self.bases.items():
            yield aid, to_computer(base, self.sections.get(aid) or {})


_BASE_KEYS = ("id", "name", "description", "serial", "osname", "osversion", "agent", "template", "last_update",
              "accountinfo")


async def collect(api: OcsV3Api, *, known_mac: Callable[[str], bool]) -> Inventory:
    """讀完所有資產。先讀網卡，只有 MAC 對得到的電腦才留其他區段（大站台省記憶體）。"""
    tpls = await templates(api)
    inv = Inventory()
    bases: dict[int, dict[str, Any]] = {}
    async for b in api.rows("/asset/bases/", limit=_PAGE_BASES, accountinfo="true"):
        inv.total += 1
        tpl = tpls.get(b.get("template") or 0)
        if tpl is None or not tpl.usable:
            name = tpl.name if tpl else "-"
            inv.unsupported[name] = inv.unsupported.get(name, 0) + 1
            continue
        bases[b["id"]] = {k: b.get(k) for k in _BASE_KEYS}
    if not bases:
        return inv

    used = {b["template"] for b in bases.values()}

    async def _read(section: str, keep: Callable[[int], bool]) -> dict[int, list[dict[str, Any]]]:
        got: dict[int, list[dict[str, Any]]] = {}
        for tid in sorted(used):
            for sid, (name, fields) in tpls[tid].sections.items():
                if name != section:
                    continue
                async for r in api.rows("/asset/sections/", limit=_PAGE_SECTIONS, expand="fields",
                                        template_section=sid):
                    if keep(r.get("base") or 0):
                        got.setdefault(r["base"], []).append(
                            {fields[f["template_field"]]: f.get("value") for f in r.get("fields") or []
                             if isinstance(f, dict) and f.get("template_field") in fields})
        return got

    nets = await _read("NETWORKS", bases.__contains__)
    inv.has_networks = bool(nets)
    wanted = {aid for aid, rows in nets.items()
              if any(known_mac(normalize_mac(r.get("MAC ADDRESS"))) for r in rows)}
    for aid in wanted:
        inv.sections[aid] = {"NETWORKS": nets[aid]}
    for section in _SECTIONS:
        if section != "NETWORKS" and wanted:
            for aid, rows in (await _read(section, wanted.__contains__)).items():
                inv.sections[aid][section] = rows

    # 讀的期間（或剛開始讀之前）有回報的電腦，區段可能只讀到一半 → 這一輪不碰
    newest = max((str(b["last_update"] or "") for b in bases.values()), default="")
    settled = api.server_time - _SETTLE if api.server_time else None
    for aid, b in bases.items():
        t = parse_time(b["last_update"])
        if settled and t and t > settled:
            inv.deferred[aid] = _text(b.get("name"))
    async for b in _recently_changed(api, newest):
        old = bases.get(b["id"])
        if old is not None and b.get("last_update") != old["last_update"]:
            inv.deferred[b["id"]] = _text(old.get("name"))
    # 同一台換過代理（2.x → 3.x）會有兩筆資產、MAC 相同：由舊到新，最近更新的最後寫入
    inv.bases = {aid: bases[aid] for aid in sorted(wanted, key=lambda i: (str(bases[i]["last_update"] or ""), i))
                 if aid not in inv.deferred}
    return inv


async def _recently_changed(api: OcsV3Api, since: str) -> AsyncIterator[dict[str, Any]]:
    """`last_update` 比 `since` 新的資產（由新到舊讀，遇到舊的就停）。"""
    for page in range(_MAX_PAGES):
        body = await api.get("/asset/bases/", limit=_PAGE_BASES, offset=page * _PAGE_BASES, ordering="-last_update")
        rows = body.get("results") if isinstance(body, dict) else body
        for r in rows or []:
            if str(r.get("last_update") or "") <= since:
                return
            yield r
        if len(rows or []) < _PAGE_BASES:
            return


# ─────────────────── 連線診斷 ───────────────────

async def diagnose(server: OcsServer, *, timeout: float) -> dict[str, Any]:
    """登入、讀得到幾台、每一種需要的資源有沒有權限、哪些範本讀不出網卡。"""
    out: dict[str, Any] = {"base_url": server.base_url, "source_type": server.source_type, "api_family": "v3"}
    async with safe_client(timeout=timeout, verify=server.verify_tls) as client, OcsV3Api(server, client) as api:
        out["reachable"] = True
        body = await api.get("/asset/bases/", limit=1, offset=0, ordering="id", accountinfo="true")
        out["computer_count"] = body.get("count") if isinstance(body, dict) else None
        tpls = await templates(api)
        await api.get("/asset/sections/", limit=1, offset=0, expand="fields")
        out["unsupported_templates"] = await _unsupported_in_use(api, tpls)
    out["incremental"] = False
    out["auth_required"] = True
    out["unauthenticated_access"] = False
    #: 帳密與 Token 沒有加密就送出去
    out["plain_http"] = (server.base_url or "").lower().startswith("http://")
    return out


async def _unsupported_in_use(api: OcsV3Api, tpls: dict[int, Template]) -> dict[str, int]:
    out: dict[str, int] = {}
    for tid, t in tpls.items():
        if t.usable:
            continue
        body = await api.get("/asset/bases/", limit=1, offset=0, template=tid)
        n = body.get("count") if isinstance(body, dict) else 0
        if n:
            out[t.name] = int(n)
    return out
