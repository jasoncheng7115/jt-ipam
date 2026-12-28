#!/usr/bin/env python3
"""Build backend/app/resources/device_library.json.gz from a checkout of netbox-community/devicetype-library (CC0).

    git clone --depth 1 --filter=blob:none --sparse https://github.com/netbox-community/devicetype-library.git src
    git -C src sparse-checkout set --no-cone /device-types/ /module-types/
    backend/.venv/bin/python scripts/gen-device-library.py src

Run before a release when the bundled copy is a few months old. Installed sites update themselves every week,
so the bundled copy only matters for new installs and for hosts without Internet access.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))


def main(src: str) -> int:
    from app.services import device_library as lib

    def git(*a: str) -> str:
        env = {**os.environ, "TZ": "UTC"}
        return subprocess.run(["git", "-C", src, *a], check=True, capture_output=True, text=True, env=env).stdout  # noqa: S603, S607

    commit = git("rev-parse", "HEAD").strip()
    date = git("log", "-1", "--format=%cd", "--date=format-local:%Y-%m-%dT%H:%M:%SZ").strip()
    tree = {"tree": [{"type": "blob", "path": p, "sha": meta.split()[2]}
                     for meta, p in (ln.split("\t", 1) for ln in git("-c", "core.quotePath=false", "ls-tree", "-r", "HEAD").splitlines())]}
    files = {p: s for p, s in lib._read_tree(tree, "").items() if p.startswith(("device-types/", "module-types/"))}
    rows, cards, bad = {}, {}, []
    for path, sha in files.items():
        raw = (Path(src) / path).read_bytes()
        try:
            if lib.blob_sha(raw) != sha:
                raise ValueError("hash mismatch")
            e = lib._parse_file(raw, path, sha)
            (cards if lib._is_module(path) else rows)[e["slug"]] = e
        except ValueError as exc:
            bad.append(f"{path}: {exc}")
    blob = lib.dump_bundle(list(rows.values()), commit=commit, commit_date=date, modules=list(cards.values()))
    lib.BUNDLED.parent.mkdir(exist_ok=True)
    lib.BUNDLED.write_bytes(blob)
    print(f"{len(rows)} models, {len(cards)} modules, "
          f"{len(bad)} skipped, {len(blob) / 1e6:.2f} MB -> {lib.BUNDLED.relative_to(ROOT)}")
    for b in bad[:10]:
        print("  skipped", b)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
