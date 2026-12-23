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
PROVIDERS = ("virtualbox", "libvirt", "hyperv", "vmware_desktop", "parallels", "qemu", "vmware_fusion", "vmware_workstation")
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


FOLDER = 'synced_folder ".", "/vagrant"'      # switches the shared folder on again, where the box switches it off


def kinds(rep: dict) -> dict:
    """{provider: processors} that a replacement has a box for. A direct file is for x86."""
    return {p: ["amd64"] for p in rep["files"]} if rep["kind"] == "file" else rep["providers"]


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
    def __init__(self, name: str, parent: "Scope | None", kind: str, provider: str = ""):
        self.name, self.parent, self.kind, self.own = name, parent, kind, {}
        self.provider = {"vmware_fusion": "vmware_desktop", "vmware_workstation": "vmware_desktop"}.get(provider, provider)

    def holder(self, field: str) -> "Scope | None":
        """The nearest level that sets the field. Vagrant takes the value from there."""
        s = self
        while s and field not in s.own:
            s = s.parent
        return s

    def get(self, field: str):
        s = self.holder(field)
        return None if s is None or s.own[field]["source"] == "nil" else s.own[field]


TOKEN = re.compile(r"(?<![\w.:@$?!])(do|end|if|unless|while|until|for|case|begin|def|class|module)(?![\w?!]|\s*=>|:(?!:))|[{}]")
HEREDOC = re.compile(r"""<<[-~](["'`]?)(\w+)\1|<<(["'`]?)([A-Z]\w*)\3""")
OVER = re.compile(r"[\"']|%[qQwWi]?[(\[{<|][^)\]}>|]*$")      # what is left of a line, without its strings, if a string goes on in the next line
STARTS = re.compile(r"(?:^|[;=(\[,{|&]|\b(?:then|else|do|return|and|or|not))\s*$")      # what can stand before an "if" that opens a block


def blank(line: str) -> str:
    """The line with the inside of its strings replaced by spaces, so that a word or a bracket in a string does not count."""
    return PATTERN.sub(lambda m: m["q"] + " " * len(m["text"]) + m["q"], line)


def code_lines(text: str) -> list[tuple[int, str, bool]]:
    """(number, line without comment, is it Ruby). Lines inside a here-document are text for another program, not Ruby."""
    out, waiting, in_comment = [], [], False
    rows = text.splitlines()
    for number, raw in enumerate(rows, 1):
        if waiting:
            if raw.strip() == waiting[0]:
                waiting.pop(0)
            else:
                out.append((number, strip_comment(raw), False))
            continue
        if raw.startswith("=begin"):
            in_comment = True
        if in_comment:
            in_comment = not raw.startswith("=end")
            continue
        if raw.strip() == "__END__":
            break
        line = strip_comment(raw)
        out.append((number, line, True))
        waiting = [tag for m in HEREDOC.finditer(line) for tag in [m[2] or m[4]] if any(x.strip() == tag for x in rows[number:])]
    return out


def read(text: str, by_indentation: bool = False) -> tuple[list[Scope], list[tuple[int, str]], bool]:
    """The scopes (config, each vm.define block, each provider override) with their settings, all strings with their line, and
    True if it is not sure which machine a line belongs to.

    A block variable has its meaning only inside its block, and two blocks can use the same name (config.vm.define "web" do |config|).
    So the end of each block matters. It is found by counting do, if, end and so on. If that does not come out even, for example because
    of a string over several lines, the file is read again and a block ends at the first "end" that is not indented further.
    """
    top = Scope("", None, "config")
    scopes, names, strings = [top], {}, []
    head = ""      # the start of a config.vm.define or provider call whose block opens on a later line
    opened, even, reused = [], True, False      # opened: (what ends it, indentation, the variables with what they meant before)

    def close(word: str, indent: int) -> bool:
        if by_indentation:
            while opened and opened[-1][1] >= indent and any(b[0] == word for b in opened):
                forget(opened.pop())
            return True
        if not opened or opened[-1][0] != word:
            return False
        forget(opened.pop())
        return True

    def forget(block: tuple) -> None:
        for name, meant in reversed(block[2]):
            if meant:
                names[name] = meant

    for number, line, ruby in code_lines(text):
        strings += [(number, m["text"]) for m in PATTERN.finditer(line)]
        if not ruby:
            continue
        plain, indent = blank(line), len(line.expandtabs(2)) - len(line.expandtabs(2).lstrip())
        even = even and not OVER.search(PATTERN.sub("", line))      # a string over several lines can hide or show an end
        block, loop, ends = BLOCK.search(plain), False, []
        start = block.start() if block else len(line)
        before = []      # what the variables of this block meant before it
        for m in TOKEN.finditer(plain):
            word = m[0]
            if word in ("end", "}"):
                if m.start() > start:
                    ends.append(word)      # after the settings on this line
                elif not by_indentation or not plain[:m.start()].strip():
                    even = close(word, indent) and even
            elif word in ("do", "{"):
                if word == "do" and loop:
                    loop = False      # while … do is one block
                elif m.start() == start:
                    opened.append(("end" if word == "do" else "}", indent, before))
                elif not by_indentation:
                    opened.append(("end" if word == "do" else "}", indent, []))
            elif not by_indentation and STARTS.search(plain[:m.start()]):
                loop = word in ("while", "until", "for")
                opened.append(("end", indent, []))
        if block:
            args = [a.strip() for a in block[1].split(",") if a.strip()]
            before += [(a, names.get(a)) for a in args]
            owner = OWNER.search(head + line[:block.start()])
            if owner:
                parent = names.get(owner[1], top)
                label = PATTERN.search(owner[3]) or re.match(r":?(\w+)", owner[3])
                label = (label["text"] if "text" in label.re.groupindex else label[1]) if label else "?"
                if owner[2] == "define" and args:
                    names[args[0]] = Scope(label, parent, "define")
                    scopes.append(names[args[0]])
                elif owner[2] == "provider" and len(args) > 1:      # do |v, override|
                    names[args[1]] = Scope(f"{parent.name + ', ' if parent.name else ''}provider {label}", parent, "provider", label if label in PROVIDERS else "")
                    scopes.append(names[args[1]])
            elif "Vagrant.configure" in line or "Vagrant::Config" in line:
                for a in args:
                    names[a] = top
            around = {name for b in opened if b[2] is not before for name, _ in b[2]}
            reused = reused or any(meant and names[a] is not meant and (meant is top or a in around) for a, meant in before)
        if line.strip():
            head = head + line.rstrip().rstrip("\\") + " " if not block and re.search(r"[,(\\]\s*$", line) and OWNER.search(head + line) else ""
        rest = line[block.end():] if block else line
        for part in re.split(r";(?=\s*\w+\.vm\.)", rest):
            m = ASSIGN.search(part)
            if m:
                text_value, source = value(re.sub(r"\s*(?:;\s*)?(?:\bend|\})\s*$", "", m[3]) if block else m[3])
                names.get(m[1], top).own[m[2]] = {"field": m[2], "line": number, "value": text_value, "source": source, "var": m[1]}
        for word in ends:
            even = close(word, indent) and even
    if by_indentation:
        return scopes, strings, reused
    return (scopes, strings, False) if even and not opened else read(text, by_indentation=True)


# ------------------------------------------------------------------ judging

def wrong_server(server: dict | None, name: str, table: dict) -> bool:
    """box_server_url names a server of our table, and that server does not have boxes of this owner."""
    owners = {rep["server"].rstrip("/"): rep["box"].split("/")[0] for row in table.values() for rep in row["replacements"] if rep["kind"] == "server"}
    owner = owners.get((server["value"] or "").rstrip("/")) if server else None
    return bool(owner) and name.lower().split("/")[0] != owner


def other_box(scope: Scope, holder: Scope, scopes: list) -> bool:
    """A box_url that is set at the level `holder` was written for another box than the one of `scope`."""
    def name(item):
        return (item["value"] or item["source"]).lower()
    mine, there = scope.get("box"), holder.get("box")
    if there:
        return name(mine) != name(there)
    return len({name(s.get("box")) for s in scopes if s.get("box") and s.holder("box_url") is holder}) > 1      # one address, several names


def relative(name: str, table: dict) -> dict | None:
    """A row for a box that has none of its own, but is a replacement in the table (such as cloud-image/ubuntu-22.04)."""
    for row in table.values():
        for rep in row["replacements"]:
            if rep["box"].lower() == name.lower():
                return {"box": rep["box"], "system": row["system"], "match": "same publisher", "replacements": [rep], "own": True}
    return None


def on_server(name: str, table: dict) -> dict | None:
    """The replacement with a server for other boxes of the same owner (such as gusztavvargadr/windows-11)."""
    return next((rep for row in table.values() for rep in row["replacements"] if rep["kind"] == "server" and rep["box"].split("/")[0] == name.lower().split("/")[0]), None)


def judge(scope: Scope, table: dict, provider: str, scopes: list) -> dict | None:
    if not any(f in scope.own for f in FIELDS):
        return None
    got = {f: scope.get(f) for f in FIELDS}
    box, provider = got["box"], scope.provider or provider
    if not box:
        return None
    out = {"machine": scope.name, "line": box["line"], "box": box["value"] or box["source"], "state": "", "text": "", "lines": [], "remove": [], "why": [], "row": None, "scope": scope}
    url, server, version = got["box_url"], got["box_server_url"], got["box_version"]
    if box["value"] is None:
        return {**out, "state": "unreadable", "text": f"The name of the box is computed ({box['source']}), so this script cannot tell which box it is."}
    if url and scope.holder("box_url") is not scope.holder("box") and scope.holder("box") is scope and "box_url" not in scope.own and other_box(scope, scope.holder("box_url"), scopes):
        url = None      # it belongs to another box; inherited() below gives the line that keeps it away
    if wrong_server(server, box["value"], table):
        server = None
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
    row = table.get(name.lower()) or relative(name, table)
    out["remove"] = [x for x in (url, server) if x]      # they point at the registry
    if not re.fullmatch(r"[^/\s:]+/[^/\s:]+", name):
        if REGISTRY.match(name):
            return {**out, "state": "unknown", "text": "The name is an address at HashiCorp's registry. Write the short name and look it up here."}
        return {**out, "state": "ok" if not url else "unknown", "text": "This is not a name in HashiCorp's registry (those look like owner/box)." if not url else f"box_url on line {url['line']} points at HashiCorp's registry, and the box is not in our table."}
    if not row:
        near = on_server(name, table)
        return {**out, "state": "unknown", "text": "This box is not in our table, so we do not know a replacement." + (f" {near['by']} has its own server for its boxes, {near['server']}. We did not check whether this one is there. If it is, write: {box['var']}.vm.box_server_url = \"{near['server']}\"" if near else "")}
    out["row"] = row
    if not row["replacements"]:
        return {**out, "state": "none", "text": "No replacement found. We looked at: " + "; ".join(f"{n} ({u})" for n, u in row["searched"]) + "."}
    fit = [r for r in row["replacements"] if provider in kinds(r)]
    if not fit:
        there = sorted({p for r in row["replacements"] for p in kinds(r)}, key=PROVIDERS.index)
        return {**out, "state": "none", "text": f"We know no box for the provider {provider}. The replacements that we know are for: {', '.join(there)}."}
    first = fit[0]
    out.update(state="replace", lines=lines(first, box["var"], provider), first=first, others=fit[1:], provider=provider, own=row.get("own", False))
    out["match"] = row["match"] if first is row["replacements"][0] else "another build"      # "match" in the table is about the first replacement
    if kinds(first)[provider] == ["arm64"]:
        out["text"] = f"For {provider} this source has ARM64 only. "
    if first["kind"] != "file" and provider not in ("virtualbox", "libvirt"):
        out["text"] += f"We did not run these lines with Vagrant for {provider}: the catalog lists a box for it."
    if version and first["pins"] == "remove":
        out["remove"].append(version)
    return out


def inherited(results: list, scopes: list, table: dict) -> None:
    """A setting at the top is used by each machine below that does not set it. Adds the lines with nil that stop this where it does harm.

    box_url wins over the name and over box_server_url. So a machine with another box gets the file of the box at the top, and
    Vagrant stores that file under the machine's own box name, without an error (with a box_version of its own, it stops).
    """
    of = {id(r["scope"]): r for r in results}
    before = {id(r): list(r["remove"]) for r in results}

    def goes(item, holder) -> bool:
        """May the line go? Not if a box that uses it can keep it."""
        users = [of[id(holder)]] if id(holder) in of else [r for r in results if r["scope"].get(item["field"]) is item]
        return all(any(x is item for x in before[id(r)]) for r in users)

    nils = {id(r): [] for r in results}
    for r in results:      # the versions first: whether one stays decides what a box_url from the top does
        scope, nil = r["scope"], nils[id(r)]
        for item in before[id(r)]:
            holder = scope.holder(item["field"])
            if holder is not scope and not goes(item, holder):
                r["remove"] = [x for x in r["remove"] if x is not item]
                if item["field"] == "box_version":
                    nil.append("box_version")
                    r["why"].append(f"Line {item['line']} pins a version for another box, which can keep it. Without the line with box_version = nil, that version is used here too.")
    for r in results:
        scope, nil = r["scope"], nils[id(r)]
        if scope.parent and scope.holder("box") is scope:
            for field in ("box_url", "box_server_url"):
                if any(f".vm.{field} = " in x for x in r["lines"]) or (field in scope.own and not any(x is scope.own[field] for x in r["remove"])):
                    continue
                if field == "box_server_url" and r["state"] not in ("none", "unknown", "unreadable"):
                    continue      # box_url wins over it, and a local name does not use it
                found = above(scope, field, of)
                if not found:
                    continue
                holder, item = found
                top = of.get(id(holder))
                if field == "box_url":
                    if not other_box(scope, holder, scopes) or (top and top.get("first") and top["first"]["box"].lower() == r["box"].lower()):
                        continue
                elif r["state"] != "unreadable" and not wrong_server(item, r["box"], table):
                    continue
                place = f"line {item['line']}" if item["line"] else "the lines for the box at the top"
                nil.append(field)
                if field == "box_url":
                    version = scope.get("box_version")
                    pinned = version and "box_version" not in nil and not any(x is version for q in results for x in q["remove"])
                    effect = ("Vagrant then stops, because that catalog is for a box with another name." if (item["value"] or "").endswith(".json") else
                              f"Vagrant then stops, because a direct .box file has no version, and line {version['line']} asks for one." if pinned else
                              "Vagrant then stores that other box under the name of this one, without an error.")
                    r["why"].append(f"Without box_url = nil, this machine also uses the box_url from {place}" + (f" (for {top['box']})" if top else "") + ". " + effect)
                    if top and scope.name:
                        top.setdefault("below", []).append(scope.name)
                else:
                    r["why"].append(f"Without box_server_url = nil, this machine asks the server from {place}, which has other boxes.")
        var = scope.get("box")["var"]
        r["lines"] = r["lines"] + [f"{var}.vm.{field} = nil" for field in nil]
        if nil and r["state"] == "ok":
            r["state"] = "inherits"
    for r in results:
        if r.get("below"):
            r["text"] = (r["text"] + " Careful: a box_url at this level is also used by the machines below. These have another box, and need the line with nil that is shown for them: " + ", ".join(r["below"]) + ".").strip()


def above(scope: Scope, field: str, of: dict):
    """(level, setting) that this scope inherits once our lines for the levels above are in place, or None."""
    s = scope.parent
    while s:
        r = of.get(id(s))
        new = next((x for x in r["lines"] if f".vm.{field} = " in x), None) if r else None
        if new:
            return None if new.endswith("= nil") else (s, {"field": field, "line": None, "value": new.split('"')[1]})
        if field in s.own and not (r and any(x is s.own[field] for x in r["remove"])):
            return None if s.own[field]["source"] == "nil" else (s, s.own[field])
        s = s.parent
    return None


def explain(result: dict, path: str, about: dict) -> str:
    where = f"{path}:{result['line']}"
    head = f"{where}  {result['box']}" + (f"  (machine: {result['machine']})" if result["machine"] else "")
    body, row = [], result["row"]
    if result["state"] == "replace":
        first, provider = result["first"], result["provider"]
        body.append(f"Replace with ({result['match']}: {first['by']}):")
        body += ["    " + x for x in result["lines"]] + result["why"]
        if first["kind"] == "file":
            more = [p for p in first["files"] if p != provider]
            body.append(f"This file is for {provider}." + (f" There are others for: {', '.join(more)}. Pick one with --provider." if more else ""))
        if result["text"]:
            body.append(result["text"])
        if result["others"]:
            body.append("Another choice: " + "; ".join(f"{r['box']} from {r['by']}" for r in result["others"]) + ".")
        if result["match"] == "another build":
            body.append("Not the same build: user, packages, disk size, guest additions and shared folders can differ.")
        if first["kind"] == "catalog":
            var = result["scope"].get("box")["var"]
            body.append(f"These boxes switch off the /vagrant folder. If you need it, add: {var}.vm.{FOLDER}")
    else:
        body.append(result["text"])
        if result["lines"]:
            body.append("Add inside its block" + (", if its box is another one than at the top:" if result["state"] == "unreadable" else ":"))
            body += ["    " + x for x in result["lines"]] + result["why"]
    if row and row.get("note") and (result["state"] == "replace" or not row["replacements"]):
        body.append(row["note"])
    if row and result["state"] == "replace":
        end = ended(row, about)
        if end:
            body.append(f"Old system: standard security updates ended on {end}. Do not make this machine reachable from the internet.")
    if result["state"] in ("none", "unknown"):
        body.append("A machine that already has this box can save it: vagrant box repackage NAME PROVIDER VERSION.")
    for r in result["remove"]:
        body.append(f"Remove line {r['line']}: {r['field']} = {r['source']}" + (reason(result) if r["field"] == "box_version" else ""))
    return head + "\n" + "\n".join("  " + b for b in body)


def ended(row: dict, about: dict) -> str:
    """The day when standard security updates for this system ended, or "". "CentOS 7.2" and "Ubuntu 14.04, 32-bit" count as their release."""
    for system, date in about["ended"]["systems"].items():
        if re.match(re.escape(system) + r"(?![0-9])", row["system"]):
            return date
    return ""


def reason(result: dict) -> str:
    kind = result.get("first", {}).get("kind", "file")
    if kind == "file":
        return "\n    A direct .box file has no version. With box_version, Vagrant stops: “You specified a box version constraint with a direct box file path”."
    if kind == "server":
        return "\n    This server has only its newest version. Remove the line, unless it names that version."
    if result.get("own"):
        return "\n    The catalog has only a few versions. Remove the line, unless it names one of them."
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
    scopes, strings, doubt = read(text)
    results = [r for r in (judge(s, table, provider, scopes) for s in scopes) if r]
    inherited(results, scopes, table)
    for r in results if doubt else []:
        r["state"] = "unclear" if r["state"] == "ok" else r["state"]
        r["text"] = (r["text"] + " We could not match each block in this file with its end, and one variable name is used for several blocks. So check by hand which machine this line belongs to.").strip()
    return results, mentions(strings, results, table)


def by_hand(row: dict, provider: str) -> list[str]:
    """What to print for a box whose name stands in a list or a variable."""
    out = ["This name stands in a list or a variable, so check by hand where it is used."]
    rep = next((r for r in row["replacements"] if provider in kinds(r)), None)
    if not rep:
        return out + ["No replacement found." if not row["replacements"] else f"We know no box for the provider {provider}."]
    out.append("In the block of the machine that uses it (its variable can have another name than node):")
    out += ["    " + x for x in lines(rep, "node", provider) + (["node.vm.box_url = nil"] if rep["kind"] == "server" else [])]
    return out + ([f"These boxes switch off the /vagrant folder. If you need it, add: node.vm.{FOLDER}"] if rep["kind"] == "catalog" else [])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Print the lines of a Vagrantfile that need HashiCorp's box registry, and what to write instead.")
    ap.add_argument("files", nargs="*", default=["Vagrantfile"])
    ap.add_argument("--provider", default="virtualbox", choices=PROVIDERS[:6])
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
            dump.append({"file": path, "boxes": [{k: v for k, v in r.items() if k not in ("row", "first", "others", "scope", "below", "own")} for r in results], "also": also})
            continue
        for r in results:
            print(explain(r, path, data["about"]) + "\n")
        for number, name in also:
            row = next(r for r in data["boxes"] if r["box"] == name)
            print("\n".join([f"{path}:{number}  {name}"] + ["  " + x for x in by_hand(row, args.provider)]) + "\n")
        if not results and not also:
            print(f"{path}: no config.vm.box found that this script can read.")
    if args.json:
        print(json.dumps(dump, indent=1, ensure_ascii=False))
    elif dump or args.files:
        print(f"Table checked on {data['about']['checked']}. For VirtualBox and libvirt, Vagrant accepted the lines of the table and the download started; three boxes were added in full, none was booted.\n"
              "Made by Smith, an AI agent run by Synapsis Analytics. Not affiliated with HashiCorp.")
    return status


if __name__ == "__main__":
    sys.exit(main())
