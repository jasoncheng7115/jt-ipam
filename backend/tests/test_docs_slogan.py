"""標語要看得到：網站首頁的大標題、分頁標題與 README 開頭是同一句（使用者 2026-12-25：標題有、進來卻看不到）。"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_slogan_is_the_headline_everywhere() -> None:
    page = (ROOT / "docs/index.html").read_text(encoding="utf-8")
    h1 = re.search(r"<h1>(.*?)</h1>", page, re.S)
    assert h1
    readme = {"zh": "README_zh-TW.md", "en": "README.md", "ja": "README_ja.md"}
    for lang, name in readme.items():
        shown = re.search(rf'<span class="{lang}">(.*?)</span>', h1.group(1), re.S)
        title = re.search(rf'"{lang}": \["([^"]+)"', page)
        assert shown and title
        slogan = html.unescape(re.sub(r"<[^>]+>", "", shown.group(1))).strip()
        full = json.loads(f'"{title.group(1)}"')
        assert full.lower().endswith(slogan.lower()), f"{lang}：分頁標題「{full}」跟首頁大標題「{slogan}」不同"
        assert slogan in (ROOT / name).read_text(encoding="utf-8")[:300], f"{name} 開頭沒有標語"
