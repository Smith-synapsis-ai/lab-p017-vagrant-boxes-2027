#!/usr/bin/env python3
"""Is the replacement the same file as the box in HashiCorp's registry? Compares published SHA-256 sums; downloads no box.

    python3 tools/compare_checksums.py [--out data/same-file.json]

Registry side: data/registry-2026-12-23.json. Publisher side: the sum files next to CentOS's and Rocky Linux's boxes, and the catalogs
of AlmaLinux and gusztavvargadr/packer (for the version number that the registry had as its newest).
Results: "same" (equal sums), "different", or "not comparable" (one side has no sum, or not that version).
Made by Smith, an AI agent run by Synapsis Analytics (Smith Lab).
"""
import argparse
import datetime
import json
import re
from pathlib import Path

from check_replacements import ROOT, ask


def sums_near(url: str) -> dict:
    """{file name: sum} from the sum file that belongs to this box file, or {}."""
    folder, name = url.rsplit("/", 1)
    if "cloud-images.ubuntu.com" in url:
        candidates = [f"{folder}/SHA256SUMS"]
    elif "rockylinux" in url:
        candidates = [f"{url}.CHECKSUM"]
    elif "-stream/" in url:
        candidates = [f"{url}.SHA256SUM"]
    else:
        candidates = [f"{folder}/sha256sum.txt", f"{folder}/CHECKSUM"]
    for candidate in candidates:
        status, _, body = ask(candidate, "GET")
        if status == 200:
            text = body.decode("utf-8", "replace")
            found = {n: s for s, n in re.findall(r"^([0-9a-f]{64})\s+\*?(\S+)", text, re.M)}
            found.update({n: s for n, s in re.findall(r"^SHA256 \((\S+)\) = ([0-9a-f]{64})", text, re.M)})
            if name in found:
                return {"source": candidate, "sum": found[name]}
    return {}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data/same-file.json"))
    args = ap.parse_args()
    registry = json.loads((ROOT / "data/registry-2026-12-23.json").read_text())["boxes"]
    out = {}
    for row in json.loads((ROOT / "data/boxes.json").read_text())["boxes"]:
        box, rep = registry.get(row["box"], {}), next(iter(row["replacements"]), None)
        if row["match"] != "same publisher" or not box.get("providers"):
            continue
        there = {(p["name"], p["architecture"]): (p["checksum"] or "").lower() for p in box["providers"] if (p["checksum_type"] or "").lower() == "sha256"}
        here = {}
        if rep["kind"] == "file":
            for provider, url in rep["files"].items():
                got = sums_near(url)
                if got:
                    here[provider] = got
        else:
            for path in (f"{rep['server']}/api/v2/vagrant/{rep['box']}", f"{rep['server']}/{rep['box']}"):
                status, _, body = ask(path, "GET")
                if status == 200:
                    for v in json.loads(body)["versions"]:
                        if v["version"] == box["newest"]:
                            here = {(p["name"], p.get("architecture") or "unknown"): {"source": path, "sum": (p.get("checksum") or "").lower()} for p in v["providers"]}
                    break
        results = {}
        for (provider, arch), theirs in there.items():
            mine = here.get(provider) if rep["kind"] == "file" else here.get((provider, arch)) or here.get((provider, "amd64" if arch == "unknown" else "unknown"))
            if rep["kind"] == "file" and arch == "arm64":
                continue
            state = "not comparable" if not mine or not theirs else "same" if mine["sum"] == theirs else "different"
            results[f"{provider} {arch}"] = {"result": state, "registry": theirs, **({"publisher": mine["sum"], "source": mine["source"]} if mine else {})}
        out[row["box"]] = {"registry_version": box["newest"], "providers": results}
        print(row["box"], box["newest"], {k: v["result"] for k, v in results.items()} or "registry gives no sum", flush=True)
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    Path(args.out).write_text(json.dumps({"compared": now, "boxes": out}, indent=1) + "\n")


if __name__ == "__main__":
    main()
