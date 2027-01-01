"""每日備份加密（由 root 的 /usr/local/bin/jt-ipam-backup.sh 以服務帳號身分呼叫）。

    tar -cf - 2026-10-09 | python -m app.cli.backup_encrypt --stdin 2026-10-09 > jt-ipam-2026-10-09.jtbak
        → 標準輸入是 tar，標準輸出是加密後的備份；讀寫檔案的是備份腳本，這支不需要 root
    python -m app.cli.backup_encrypt /var/backups/jt-ipam/2026-10-09
        → /var/backups/jt-ipam/jt-ipam-2026-10-09.jtbak，明文目錄刪除

結束碼：0＝已加密（印出檔名）；3＝沒有設定備份加密密碼（備份維持明文目錄）；其他＝失敗
（明文目錄保留、備份腳本把這一輪記成失敗，系統診斷看得到）。
解密不需要這支（也不需要資料庫）：python3 app/services/backup_crypt.py decrypt <檔案> --out <目錄>
"""

from __future__ import annotations

import argparse
import asyncio
import shutil
import sys
from pathlib import Path

NOT_CONFIGURED = 3
UNREADABLE = "the stored backup passphrase cannot be decrypted (set it again in the system settings)"


class PassphraseUnreadable(Exception):
    """設定過備份密碼、但解不開：這一輪算失敗，不可以當成沒有設定。"""


async def _passphrase() -> str | None:
    from app.core.db import SessionLocal, engine
    from app.services.system_config import get_backup_encryption
    try:
        async with SessionLocal() as session:
            cfg = await get_backup_encryption(session)
        if cfg["unreadable"]:
            raise PassphraseUnreadable(UNREADABLE)
        return cfg["passphrase"]
    finally:
        await engine.dispose()


def _stream(name: str) -> int:
    from app.services.backup_crypt import BackupCryptError, encrypt_stream
    # 記錄不可以混進標準輸出（那裡是加密後的內容）
    out, sys.stdout = sys.stdout.buffer, sys.stderr
    try:
        passphrase = asyncio.run(_passphrase())
    except PassphraseUnreadable as exc:
        print(f"error\t{exc}", file=sys.stderr)
        return 1
    if not passphrase:
        return NOT_CONFIGURED
    try:
        encrypt_stream(sys.stdin.buffer, out, name, passphrase)
    except (BackupCryptError, OSError) as exc:
        print(f"error\t{exc}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dir", type=Path, nargs="?", help="the dated backup directory to encrypt")
    ap.add_argument("--stdin", metavar="NAME", help="read a tar archive from stdin, write the encrypted backup to stdout")
    args = ap.parse_args(argv)
    if args.stdin:
        return _stream(args.stdin)
    if args.dir is None:
        ap.error("a directory or --stdin is required")
    src: Path = args.dir.resolve()
    if not src.is_dir():
        print(f"error\tnot a directory: {src}", file=sys.stderr)
        return 1
    try:
        passphrase = asyncio.run(_passphrase())
    except PassphraseUnreadable as exc:
        print(f"error\t{exc}", file=sys.stderr)
        return 1
    if not passphrase:
        print("not-configured")
        return NOT_CONFIGURED
    from app.services.backup_crypt import BackupCryptError, encrypt_dir
    out = src.parent / f"jt-ipam-{src.name}.jtbak"
    try:
        encrypt_dir(src, out, passphrase)
    except (BackupCryptError, OSError) as exc:
        print(f"error\t{exc}", file=sys.stderr)
        return 1
    shutil.rmtree(src)
    print(f"encrypted\t{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
