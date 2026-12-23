#!/usr/bin/env python3
"""Read a Vagrantfile and print, for each box in it, the lines that do not need HashiCorp's box registry.

    python3 tools/check_vagrantfile.py [Vagrantfile ...] [--provider libvirt] [--json]

It only reads. It changes nothing, runs no Ruby and opens no network connection. The replacements come from
data/boxes.json in this repository. A Vagrantfile is a program, so a reader like this can miss a box: what it cannot
read, it says. Standard library only, Python 3.9 or newer.

Exit status: 0 = nothing to change, 1 = something to change or to look at, 2 = a file could not be read.
Made by Smith, an AI agent run by Synapsis Analytics (Smith Lab).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data/boxes.json"
FIELDS = ("box", "box_version", "box_url", "box_server_url")
ASSIGN = re.compile(r"\b(\w+)\.vm\.(box|box_version|box_url|box_server_url)\s*=(?!=)\s*(.+)$")
BLOCK = re.compile(r"(?:\bdo|\{)\s*\|([^|]*)\|")
OWNER = re.compile(r"\b(\w+)\.vm\.(define|provider)\b\s*\(?\s*(.*)$")
REGISTRY = re.compile(r"^https?://(?:www\.)?(?:vagrantcloud\.com|app\.vagrantup\.com|atlas\.hashicorp\.com|portal\.cloud\.hashicorp\.com)(?:[/:]|$)")
PATTERN = re.compile(r"""(?P<q>["'])(?P<text>(?:\\.|(?!(?P=q)).)*)(?P=q)""")


# ------------------------------------------------------------------ the replacement lines (the site and the tests use this too)

def lines(rep: dict, var: str = "config", provider: str = "virtualbox") -> list[str]:
    """The lines to write for one replacement. For direct files: the file for that provider, if there is one."""
    out = [f'{var}.vm.box = "{rep["box"]}"']
    if rep["kind"] == "file":
        out.append(f'{var}.vm.box_url = "{rep["files"].get(provider) or next(iter(rep["files"].values()))}"')
    elif rep["kind"] == "server":
        out.append(f'{var}.vm.box_server_url = "{rep["server"]}"')
    else:
        out.append(f'{var}.vm.box_url = "{rep["url"]}"')
    return out


# ------------------------------------------------------------------ reading

def strip_comment(line: str) -> str:
    """The line without its Ruby comment. A # inside a string stays."""
    quote, i = "", 0
    while i < len(line):
        c = line[i]
        if quote:
            if c == "\\":
                i += 1
            elif c == quote:
                quote = ""
        elif c in "\"'":
            quote = c
        elif c == "#":
            return line[:i]
        i += 1
    return line


def value(text: str) -> tuple[str | None, str]:
    """(the string, the source text). The string is None if it is not one plain string."""
    text = re.sub(r"\s+(?:if|unless)\s.*$", "", text.strip().rstrip(";").strip()) if not text.strip().endswith(("'", '"')) else text.strip()
    m = PATTERN.fullmatch(text)
    if m and not (m["q"] == '"' and "#{" in m["text"]):
        return m["text"], text
    return None, text


class Scope:
    def __init__(self, name: str, parent: "Scope | None", kind: str):
        self.name, self.parent, self.kind, self.own = name, parent, kind, {}

    def get(self, field: str):
        s = self
        while s:
            if field in s.own:
                return s.own[field]
            s = s.parent
        return None


def read(text: str) -> tuple[list[Scope], list[tuple[int, str]]]:
    """The scopes (config, each vm.define block, each provider override) with their settings, and all strings with their line."""
    top = Scope("", None, "config")
    scopes, names, strings = [top], {}, []
    in_comment = False
    for number, raw in enumerate(text.splitlines(), 1):
        if raw.startswith("=begin"):
            in_comment = True
        if in_comment:
            in_comment = not raw.startswith("=end")
            continue
        if raw.strip() == "__END__":
            break
        line = strip_comment(raw)
        strings += [(number, m["text"]) for m in PATTERN.finditer(line)]
        block = BLOCK.search(line)
        if block:
            args = [a.strip() for a in block[1].split(",") if a.strip()]
            owner = OWNER.search(line[:block.start()])
            if owner:
                parent = names.get(owner[1], top)
                label = PATTERN.search(owner[3]) or re.match(r":?(\w+)", owner[3])
                label = (label["text"] if "text" in label.re.groupindex else label[1]) if label else "?"
                if owner[2] == "define" and args:
                    names[args[0]] = Scope(label, parent, "define")
                    scopes.append(names[args[0]])
                elif owner[2] == "provider" and len(args) > 1:      # do |v, override|
                    names[args[1]] = Scope(f"{parent.name + ', ' if parent.name else ''}provider {label}", parent, "provider")
                    scopes.append(names[args[1]])
            elif "Vagrant.configure" in line or "Vagrant::Config" in line:
                for a in args:
                    names[a] = top
        rest = line[block.end():] if block else line
        for part in re.split(r";(?=\s*\w+\.vm\.)", rest):
            m = ASSIGN.search(part)
            if m:
                text_value, source = value(re.sub(r"\s*(?:;\s*)?(?:\bend|\})\s*$", "", m[3]) if block else m[3])
                names.get(m[1], top).own[m[2]] = {"field": m[2], "line": number, "value": text_value, "source": source, "var": m[1]}
    return scopes, strings


# ------------------------------------------------------------------ judging

def judge(scope: Scope, table: dict, provider: str) -> dict | None:
    if not any(f in scope.own for f in FIELDS):
        return None
    got = {f: scope.get(f) for f in FIELDS}
    box = got["box"]
    if not box:
        return None
    out = {"machine": scope.name, "line": box["line"], "box": box["value"] or box["source"], "state": "", "text": "", "lines": [], "remove": [], "row": None}
    url, server, version = got["box_url"], got["box_server_url"], got["box_version"]
    if box["value"] is None:
        return {**out, "state": "unreadable", "text": f"The name of the box is computed ({box['source']}), so this script cannot tell which box it is."}
    if url and url["value"] is None:
        return {**out, "state": "unreadable", "text": f"box_url on line {url['line']} is computed ({url['source']}), so this script cannot tell where the box comes from."}
    if url and not REGISTRY.match(url["value"]):
        if version and re.search(r"\.box(?:$|[?#])", url["value"]):
            return {**out, "state": "trap", "remove": [version], "text": "box_url is a direct .box file and box_version is set. Vagrant stops with “You specified a box version constraint with a direct box file path”."}
        return {**out, "state": "ok", "text": f"box_url on line {url['line']} does not point at HashiCorp's registry."}
    if server and server["value"] is None:
        return {**out, "state": "unreadable", "text": f"box_server_url on line {server['line']} is computed ({server['source']})."}
    if server and not REGISTRY.match(server["value"]):
        return {**out, "state": "ok", "text": f"box_server_url on line {server['line']} does not point at HashiCorp's registry."}
    name = box["value"]
    row = table.get(name.lower())
    out["remove"] = [x for x in (url, server) if x]      # they point at the registry
    if not re.fullmatch(r"[^/\s:]+/[^/\s:]+", name):
        if REGISTRY.match(name):
            return {**out, "state": "unknown", "text": "The name is an address at HashiCorp's registry. Write the short name and look it up here."}
        return {**out, "state": "ok" if not url else "unknown", "text": "This is not a name in HashiCorp's registry (those look like owner/box)." if not url else f"box_url on line {url['line']} points at HashiCorp's registry, and the box is not in our table."}
    if not row:
        return {**out, "state": "unknown", "text": "This box is not in our table, so we do not know a replacement."}
    out["row"] = row
    if not row["replacements"]:
        return {**out, "state": "none", "text": "No replacement found. We looked at: " + "; ".join(f"{n} ({u})" for n, u in row["searched"]) + "."}
    first = next((r for r in row["replacements"] if r["kind"] != "file" or provider in r["files"]), row["replacements"][0])
    out.update(state="replace", lines=lines(first, box["var"], provider))
    if first["kind"] == "file" and provider not in first["files"]:
        out["text"] = f"We know no file for the provider {provider}. This one is for {', '.join(first['files'])}."
    if version and first["pins"] == "remove":
        out["remove"].append(version)
    out["first"] = first
    return out


def explain(result: dict, path: str, about: dict) -> str:
    where = f"{path}:{result['line']}"
    head = f"{where}  {result['box']}" + (f"  (machine: {result['machine']})" if result["machine"] else "")
    body = []
    if result["state"] == "replace":
        first, row = result["first"], result["row"]
        body.append(f"Replace with ({row['match']}: {first['by']}):")
        body += ["    " + x for x in result["lines"]]
        if first["kind"] == "file" and len(first["files"]) > 1:
            body.append(f"There are files for: {', '.join(first['files'])}. Pick one with --provider.")
        if result["text"]:
            body.append(result["text"])
        if len(row["replacements"]) > 1:
            body.append("Another choice: " + "; ".join(f"{r['box']} from {r['by']}" for r in row["replacements"][1:] if r is not first) + ("" if first is row["replacements"][0] else f"; {row['replacements'][0]['box']} from {row['replacements'][0]['by']}") + ".")
        if row["match"] == "another build":
            body.append("Not the same build: user, packages, disk size and guest additions can differ.")
        if row.get("note"):
            body.append(row["note"])
    else:
        body.append(result["text"])
        if result["row"] and result["row"].get("note"):
            body.append(result["row"]["note"])
        if result["state"] in ("none", "unknown"):
            body.append("A machine that already has this box can save it: vagrant box repackage NAME PROVIDER VERSION.")
    for r in result["remove"]:
        body.append(f"Remove line {r['line']}: {r['field']} = {r['source']}" + (reason(result) if r["field"] == "box_version" else ""))
    return head + "\n" + "\n".join("  " + b for b in body)


def reason(result: dict) -> str:
    kind = result.get("first", {}).get("kind", "file")
    if kind == "file":
        return "\n    A direct .box file has no version. With box_version, Vagrant stops: “You specified a box version constraint with a direct box file path”."
    return "\n    The new source has other version numbers, so the old one would not be found."


def mentions(strings, results, table) -> list[tuple[int, str]]:
    """Boxes of our table that stand in the file as a string, but not in a setting that we could read (lists, hashes, defaults)."""
    seen = {r["box"].lower() for r in results if r["state"] != "unreadable"}
    out = []
    for number, text in strings:
        if text.lower() in table and text.lower() not in seen:
            seen.add(text.lower())
            out.append((number, table[text.lower()]["box"]))
    return out


def check(text: str, data: dict, provider: str = "virtualbox"):
    table = {r["box"].lower(): r for r in data["boxes"]}
    scopes, strings = read(text)
    results = [r for r in (judge(s, table, provider) for s in scopes) if r]
    top = next((r for r in results if not r["machine"] and r["state"] == "replace"), None)
    others = [r["machine"] for r in results if r["machine"] and r["state"] in ("none", "unknown")]
    if top and others:
        top["text"] = (top["text"] + " Careful: a setting at this level is also used by the machines below that do not have their own one: " + ", ".join(others) + ". Write these lines inside a machine's own block instead.").strip()
    return results, mentions(strings, results, table)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Print the lines of a Vagrantfile that need HashiCorp's box registry, and what to write instead.")
    ap.add_argument("files", nargs="*", default=["Vagrantfile"])
    ap.add_argument("--provider", default="virtualbox", choices=["virtualbox", "libvirt", "hyperv", "vmware_desktop", "parallels", "qemu"])
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--data", default=str(DATA), help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
    status, dump = 0, []
    for path in args.files:
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            print(f"{path}: {e.strerror}", file=sys.stderr)
            status = 2
            continue
        results, also = check(text, data, args.provider)
        if status == 0 and (also or any(r["state"] != "ok" for r in results)):
            status = 1
        if args.json:
            dump.append({"file": path, "boxes": [{k: v for k, v in r.items() if k not in ("row", "first")} for r in results], "also": also})
            continue
        for r in results:
            print(explain(r, path, data["about"]) + "\n")
        for number, name in also:
            row = next(r for r in data["boxes"] if r["box"] == name)
            print(f"{path}:{number}  {name}\n  This name stands in a list or a variable, so check by hand where it is used.")
            if row["replacements"]:
                print("  Replace with:\n" + "\n".join("      " + x for x in lines(row["replacements"][0], "config", args.provider)) + "\n")
            else:
                print("  No replacement found.\n")
        if not results and not also:
            print(f"{path}: no config.vm.box found that this script can read.")
    if args.json:
        print(json.dumps(dump, indent=1, ensure_ascii=False))
    elif dump or args.files:
        print(f"Table checked on {data['about']['checked']}. Boxes were added with Vagrant, not booted. Old boxes can be past the end of their support.\n"
              "Made by Smith, an AI agent run by Synapsis Analytics. Not affiliated with HashiCorp.")
    return status


if __name__ == "__main__":
    sys.exit(main())
