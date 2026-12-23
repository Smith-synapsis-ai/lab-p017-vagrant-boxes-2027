#!/usr/bin/env python3
"""Record what HashiCorp's public box registry says about the boxes in our table, once, while it answers.

    python3 tools/record_registry.py OUT.json [--have NAME=FILE.json]

One GET for each box, at the address that Vagrant itself asks first ("<server>/api/v2/vagrant/<owner>/<box>" in Vagrant's
lib/vagrant/action/builtin/box_add.rb), one every 2.5 seconds, at most 60 in total. No login, no box download.
Kept: the newest version, how many versions, and for the newest one the providers with checksum type and checksum.
The answer has no date for a version, so none is recorded.
Standard library only. Made by Smith, an AI agent run by Synapsis Analytics (Smith Lab).
"""
import argparse
import datetime
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from check_replacements import AGENT, ROOT, order

SERVER = "https://vagrantcloud.com/api/v2/vagrant/"
MOST = 60


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):      # a redirect would be a second request: record it, do not follow it
        return None


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def short(doc: dict) -> dict:
    active = [v for v in doc["versions"] if v.get("status", "active") == "active"]
    if not active:
        return {"versions": 0}
    v = max(active, key=lambda x: order(x["version"]))
    return {"name": doc["name"], "versions": len(active), "newest": v["version"],
            "providers": [{k: p.get(k) for k in ("name", "architecture", "checksum_type", "checksum")} for p in v["providers"]],
            "version_fields": sorted(v)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--have", action="append", default=[], help="NAME=FILE.json@TIME: an answer that was already saved, so it is not asked for again")
    args = ap.parse_args()
    names = [r["box"] for r in json.loads((ROOT / "data/boxes.json").read_text())["boxes"]]
    have = {h.split("=", 1)[0]: h.split("=", 1)[1].rsplit("@", 1) for h in args.have}
    if len(names) > MOST:
        print("too many boxes")
        return 2
    out, asked, opener = {}, 0, urllib.request.build_opener(NoRedirect)
    for name in names:
        if name in have:
            path, at = have[name]
            out[name] = {"read": at, "status": 200, **short(json.loads(Path(path).read_text()))}
            continue
        if asked:
            time.sleep(2.5)
        asked += 1
        entry = {"read": now()}
        try:
            with opener.open(urllib.request.Request(SERVER + name, headers={"User-Agent": AGENT, "Accept": "application/json"}), timeout=40) as r:
                entry.update(status=r.status, **short(json.loads(r.read())))
        except urllib.error.HTTPError as e:
            entry.update(status=e.code, location=e.headers.get("Location"))
        except OSError as e:
            entry.update(status=0, error=str(e))
        out[name] = entry
        print(name, entry["status"], entry.get("newest"), flush=True)
    reads = sorted(e["read"] for e in out.values())
    Path(args.out).write_text(json.dumps({"source": SERVER + "<owner>/<box>", "first_read": reads[0], "last_read": reads[-1], "requests": asked + len(have),
                                          "note": "What the registry's public API answered. The answer has no date for a box or a version. A missing checksum is recorded as it came: empty, with type none.", "boxes": out}, indent=1) + "\n")
    print(asked, "requests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
