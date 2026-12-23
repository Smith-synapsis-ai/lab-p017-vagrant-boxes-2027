#!/usr/bin/env python3
"""Read the small Vagrantfile inside each replacement box, and record what it does with the /vagrant folder. Writes data/box-folders.json.

    python3 tools/read_box_folders.py [--out data/box-folders.json]

Reads the files and the newest catalog versions that are named in data/checks.json, each with range requests from its start, and stops as
soon as the Vagrantfile is there (at most 3 MB for a file). HashiCorp's registry is not asked anything. Standard library only.
    off       synced_folder … "/vagrant", disabled: true (or "true")
    rsync     synced_folder … "/vagrant", type: "rsync"
    default   no line about /vagrant, so Vagrant's own default counts: the project folder is shared there
    unread    no Vagrantfile in the first 3 MB
Made by Smith, an AI agent run by Synapsis Analytics (Smith Lab).
"""
import argparse
import concurrent.futures
import datetime
import json
import re
import zlib
from pathlib import Path

from check_replacements import ROOT, piece
from check_vagrantfile import strip_comment

STEP, MOST = 65_536, 3_000_000


def vagrantfile(url: str):
    """(text of the Vagrantfile or None, bytes read)."""
    raw, size = b"", STEP
    while len(raw) < MOST:
        got = piece(url, len(raw), size)
        raw += got
        data = raw
        if raw[:2] == b"\x1f\x8b":
            data = zlib.decompressobj(31).decompress(raw)
        at = 0
        while data[at + 257:at + 262] == b"ustar" and at + 512 <= len(data):
            name, length = data[at:at + 100].rstrip(b"\0").decode("utf-8", "replace"), int(data[at + 124:at + 135].strip(b"\0 ") or b"0", 8)
            if name.removeprefix("./") == "Vagrantfile" and at + 512 + length <= len(data):
                return data[at + 512:at + 512 + length].decode("utf-8", "replace"), len(raw)
            at += 512 + (length + 511) // 512 * 512
        if len(got) < size:
            break
        size = min(size * 2, MOST - len(raw)) or 1
    return None, len(raw)


def folder(text) -> str:
    if text is None:
        return "unread"
    found = [x for x in map(strip_comment, text.splitlines()) if "synced_folder" in x and re.search(r"""["']/vagrant["']""", x)]
    if not found:
        return "default"
    return "off" if re.search(r"""disabled(?::|\s*=>)\s*["']?true""", found[-1]) else "rsync" if "rsync" in found[-1] else found[-1].strip()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data/box-folders.json"))
    args = ap.parse_args()
    checks = json.loads((ROOT / "data/checks.json").read_text())
    urls = {u: ["direct file", ""] for u in checks["files"]}
    urls.update({f["url"]: [name, kind] for name, cat in checks["catalogs"].items() for kind, f in cat["files"].items()})

    def one(item):
        url, (name, kind) = item
        text, count = vagrantfile(url)
        return {"url": url, "box": name, "for": kind, "folder": folder(text), "bytes_read": count}

    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        files = list(pool.map(one, sorted(urls.items())))
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    Path(args.out).write_text(json.dumps({"read": now, "files": files}, indent=1) + "\n")
    print(len(files), "files,", sum(f["bytes_read"] for f in files), "bytes")


if __name__ == "__main__":
    main()
