#!/usr/bin/env python3
"""Ask each replacement source whether it still answers, without downloading a box. Writes data/checks.json.

    python3 tools/check_replacements.py [--out data/checks.json]

Direct files: a HEAD request (status, size, date) and, for plain tar files, the provider that the box itself names. Catalogs: read the JSON, compare the name, list the providers of the
newest version, and send a HEAD request for each of its files. HashiCorp's registry is not asked anything here.
Exit status 1 if a source did not answer as it should. Standard library only.
Made by Smith, an AI agent run by Synapsis Analytics (Smith Lab).
"""
import argparse
import concurrent.futures
import datetime
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENT = "smith-lab/1.0 (Smith, an AI agent run by Synapsis Analytics; https://smith-synapsis-ai.github.io/)"


def ask(url: str, method: str = "HEAD"):
    """(status, headers, body). Tries three times, because one busy mirror is not a missing box."""
    result = (0, {}, b"")
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": AGENT, "Accept": "application/json" if method == "GET" else "*/*"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.status, r.headers, r.read() if method == "GET" else b""
        except urllib.error.HTTPError as e:
            result = (e.code, e.headers, b"")
            if e.code in (404, 410):
                break
        except (OSError, ValueError) as e:
            result = (0, {}, str(e).encode())
        time.sleep(3 * (attempt + 1))
    return result


def head(url: str) -> dict:
    status, headers, _ = ask(url)
    return {"status": status, "bytes": int(headers.get("Content-Length") or 0), "modified": headers.get("Last-Modified")}


def piece(url: str, start: int, size: int) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Range": f"bytes={start}-{start + size - 1}"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read(size) if r.status == 206 else b""


def says(url: str):
    """The provider in the metadata.json of a box that is a plain tar file, read with a few small range requests. None if unknown."""
    at, names = 0, []
    try:
        for _ in range(12):      # from one tar header to the next, without the files between them
            header = piece(url, at, 512)
            if header[257:262] != b"ustar":
                # packed with gzip, or the end of the archive. Vagrant takes a box with box.ovf and no metadata.json for an old VirtualBox box.
                return "virtualbox, old box format without metadata.json" if "box.ovf" in names and not header.strip(b"\0") else None
            name, size = header[:100].rstrip(b"\0").decode("utf-8", "replace"), int(header[124:135].strip(b"\0 ") or b"0", 8)
            if name.lstrip("./") == "metadata.json":
                return json.loads(piece(url, at + 512, size)).get("provider")
            names.append(name.lstrip("./"))
            at += 512 + (size + 511) // 512 * 512
    except (OSError, ValueError):
        pass
    return None


def look(url: str) -> dict:
    return {**head(url), "provider_in_file": says(url)}


def order(version: str) -> list:
    return [int(x) if x.isdigit() else -1 for x in re.split(r"[.\-_r]+", version) if x]


def catalog(url: str, name: str) -> dict:
    status, headers, body = ask(url, "GET")
    kind = headers.get("Content-Type", "") if headers else ""
    out = {"url": url, "status": status, "content_type": kind, "ok": False, "providers": {}}
    if status != 200:
        return out
    doc = json.loads(body)
    newest = max(doc["versions"], key=lambda v: order(v["version"]))
    files = {}
    for p in newest["providers"]:
        out["providers"].setdefault(p["name"], []).append(p.get("architecture") or "unknown")
        files[f"{p['name']} {p.get('architecture') or 'unknown'}"] = {"url": p["url"], "checksum_type": p.get("checksum_type"), "checksum": p.get("checksum"), **head(p["url"])}
    out.update(name=doc["name"], versions=len(doc["versions"]), newest=newest["version"], files=files)
    out["ok"] = doc["name"] == name and "application/json" in kind and all(f["status"] == 200 for f in files.values())
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data/checks.json"))
    args = ap.parse_args()
    reps = [r for row in json.loads((ROOT / "data/boxes.json").read_text())["boxes"] for r in row["replacements"]]
    urls = sorted({u for r in reps if r["kind"] == "file" for u in r["files"].values()})
    # "server" sources answer at the first address that Vagrant asks for, or at the second
    catalogs = {r["box"]: [r["url"]] if r["kind"] == "catalog" else [f"{r['server']}/api/v2/vagrant/{r['box']}", f"{r['server']}/{r['box']}"] for r in reps if r["kind"] != "file"}

    def first(item):
        name, tries = item
        for u in tries:
            got = catalog(u, name)
            if got["status"] == 200:
                break
        return name, got

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        files = dict(zip(urls, pool.map(look, urls)))
        cats = dict(pool.map(first, sorted(catalogs.items())))
    bad = [u for u, r in files.items() if r["status"] != 200 or r["bytes"] < 50_000_000] + [n for n, c in cats.items() if not c["ok"]]
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    Path(args.out).write_text(json.dumps({"checked": now, "bad": bad, "files": files, "catalogs": cats}, indent=1) + "\n")
    print(f"{len(files)} files, {len(cats)} catalogs, {len(bad)} with a problem")
    for b in bad:
        print("PROBLEM", b, files.get(b) or {k: v for k, v in cats[b].items() if k != "files"})
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
