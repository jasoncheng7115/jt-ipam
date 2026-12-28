"""裝置型號庫的 CLI：安裝／升級腳本、每週排程（jt-ipam-device-library-refresh.timer）與離線主機用。

    python -m app.cli.device_library update               # 匯入隨附的（需要時），再下載有變動的型號
    python -m app.cli.device_library update --bundled     # 只匯入隨附的那一份，不連網
    python -m app.cli.device_library update --file FILE   # 離線：用另一台匯出的檔案
    python -m app.cli.device_library export FILE          # 匯出這台的型號庫，拿去離線主機用
    python -m app.cli.device_library status
    python -m app.cli.device_library stamp                # 開發用：改過 device_models_extra.txt 之後換上新版本

選用資料：更新失敗回非零並印出原因，不動已經裝好的；安裝腳本只警告、不中斷。
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.core.db import SessionLocal, engine
from app.models.device_model import DeviceLibraryEntry, ModuleLibraryEntry
from app.services import device_library as lib


async def _update(bundled: bool, file: str | None) -> int:
    async with SessionLocal() as s:
        if file:
            try:
                res = await lib.install_bundle(s, await asyncio.to_thread(Path(file).read_bytes), source=f"file:{Path(file).name}")
            except (OSError, lib.LibraryError) as exc:
                await s.rollback()
                print(f"error\t{exc}")
                return 1
            await s.commit()
            print(f"updated\t{res['models']} models")
            return 0
        if bundled:
            did = await lib.ensure_bundled(s)
            await s.commit()
            print(f"{'imported' if did else 'up_to_date'}\t{(await lib.status(s))['models']} models")
            return 0
        res = await lib.check_and_update(s)
        await s.commit()
        from app.services.background_tasks import record_refresh
        await record_refresh(s, "device_library.refresh", ok=res["status"] != "error", error=res.get("error"),
                             summary={k: res.get(k) for k in ("status", "models", "changed", "removed", "pending")})
    if own_error := (res.get("own") or {}).get("error"):                      # 更新關閉時沒有 own
        print(f"warning\tjt-ipam models not updated: {own_error}")
    if res["status"] == "error":
        print(f"error\t{res['error']}\t(installed: {res['models']} models)")
        return 1
    extra = f"\t{res['changed']} changed, {res['removed']} removed, {res['held']} held back by the automatic check" if res["status"] == "updated" else ""
    print(f"{res['status']}\t{res['models']} models{extra}")
    return 0


async def _export(file: str) -> int:
    async with SessionLocal() as s:
        st = await lib.status(s)
        rows = (await s.execute(select(DeviceLibraryEntry))).scalars().all()
        entries: list[dict[str, Any]] = [{c.name: getattr(r, c.name) for c in DeviceLibraryEntry.__table__.columns}
                                         | {"u_height": float(r.u_height)} for r in rows]
        cards = [{c.name: getattr(r, c.name) for c in ModuleLibraryEntry.__table__.columns}
                 for r in (await s.execute(select(ModuleLibraryEntry))).scalars()]
    if not entries:
        print("error\tthe device library is empty")
        return 1
    blob = await asyncio.to_thread(lib.dump_bundle, entries, commit=st["commit"] or "", commit_date=st["commit_date"], modules=cards)
    await asyncio.to_thread(Path(file).write_bytes, blob)
    print(f"exported\t{len(entries)} models\t{file}")
    return 0


async def _status() -> int:
    async with SessionLocal() as s:
        st = await lib.status(s)
    if not st["installed"]:
        print("not_installed" + (f"\tlast error: {st['error']}" if st.get("error") else ""))
        return 1
    print(f"installed\t{st['models']} models from {st['manufacturers']} manufacturers\tversion {st['commit_date'] or '-'}"
          f"\tchecked {st.get('checked_at') or '-'}" + (f"\tlast error: {st['error']}" if st.get("error") else ""))
    return 0


def _stamp() -> int:
    from datetime import date

    from app.services import device_library_extra as extra
    raw = extra.EXTRA.read_bytes()
    new = extra.stamp(raw, date.today().isoformat())
    if new != raw:
        extra.EXTRA.write_bytes(new)
    print(f"{'stamped' if new != raw else 'unchanged'}\t{'.'.join(map(str, extra.revision(new) or ()))}")
    return 0


async def _run(coro: Any) -> int:
    try:
        return int(await coro)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.cli.device_library", description="Device model library")
    sub = ap.add_subparsers(dest="cmd", required=True)
    up = sub.add_parser("update", help="import the bundled copy if needed, then download changed models from GitHub")
    up.add_argument("--bundled", action="store_true", help="only import the copy shipped with jt-ipam (no network)")
    up.add_argument("--file", help="replace the library with a file made by 'export' (hosts without Internet access)")
    ex = sub.add_parser("export", help="write the installed library to a file")
    ex.add_argument("file")
    sub.add_parser("status", help="show what is installed")
    sub.add_parser("stamp", help="development: give the edited jt-ipam model list a new revision")
    a = ap.parse_args(argv)
    if a.cmd == "stamp":
        return _stamp()
    if a.cmd == "update":
        return asyncio.run(_run(_update(a.bundled, a.file)))
    return asyncio.run(_run(_export(a.file) if a.cmd == "export" else _status()))


if __name__ == "__main__":
    sys.exit(main())
