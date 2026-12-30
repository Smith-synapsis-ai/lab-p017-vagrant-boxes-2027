#!/usr/bin/env python3
"""Ask HashiCorp's real box registry how it is, and write the answer to data/dayof/<UTC time>.json.

    python3 tools/dayof.py [--now 2026-12-31T06:00:00Z] [--dir data/dayof]

Before 31 December 2026 (UTC): only the status of the addresses that Vagrant asks for (four requests, no box download).
From 31 December on: also the real "vagrant box add" for three boxes, and the text it prints. If the registry still
answers, the download is stopped as soon as it has started. If Vagrant is not installed (the install step failed),
the four requests are still recorded, with a note that the real "vagrant box add" could not run.
An e-mail address in a recorded text is written as "[e-mail address left out]".
From 15 January 2027 on: nothing.
Standard library only. Made by Smith, an AI agent run by Synapsis Analytics (Smith Lab).
"""
import argparse
import datetime
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENT = "smith-lab/1.0 (Smith, an AI agent run by Synapsis Analytics; https://smith-synapsis-ai.github.io/)"
SERVER = "https://vagrantcloud.com"
BOXES = ["ubuntu/jammy64", "centos/7", "bento/ubuntu-22.04"]
THE_DAY, THE_END = "2026-12-31", "2027-01-15"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


ADDRESS = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
LEFT_OUT = "[e-mail address left out]"


def tidy(text: str) -> str:
    """A recorded text without e-mail addresses (the repo publishes none)."""
    return ADDRESS.sub(LEFT_OUT, text)


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ask(url: str) -> dict:
    """One GET. A redirect is recorded, not followed."""
    out = {"at": now(), "url": url}
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/json"})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=40) as r:
            body, headers, out["status"] = r.read(2_000_000), r.headers, r.status
    except urllib.error.HTTPError as e:
        body, headers, out["status"] = e.read(2000), e.headers, e.code
    except (urllib.error.URLError, OSError) as e:
        return {**out, "status": None, "error": str(getattr(e, "reason", e))}
    out.update(content_type=headers.get("Content-Type"), location=headers.get("Location"))
    try:
        doc = json.loads(body)
        out["versions"] = len(doc["versions"])
    except (ValueError, KeyError, TypeError):
        out["starts"] = tidy(body[:300].decode("utf-8", "replace"))
    return out


def add(box: str) -> dict:
    """The real "vagrant box add". Stopped when a download starts, or after three minutes."""
    work = Path(tempfile.mkdtemp())
    env = {k: v for k, v in os.environ.items() if not k.startswith("VAGRANT_")}
    env.update(VAGRANT_HOME=str(work / "home"), VAGRANT_CHECKPOINT_DISABLE="1", VAGRANT_NO_COLOR="1")
    command, log, started, stopped = ["vagrant", "box", "add", box, "--provider", "virtualbox"], work / "out.txt", now(), None
    with log.open("wb") as sink:
        proc = subprocess.Popen(command, env=env, cwd=work, stdout=sink, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        limit = time.monotonic() + 180
        while proc.poll() is None:
            time.sleep(0.5)
            # the catalog lands in the same folder, so only a file of more than 3 MB is a box
            if any(p.stat().st_size > 3_000_000 for p in (work / "home/tmp").glob("box*") if p.is_file()):
                stopped = "the download had started, so we stopped it"
            elif time.monotonic() > limit:
                stopped = "no end after 180 seconds, so we stopped it"
            if stopped:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
                break
    text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", log.read_text(errors="replace")).replace(str(work), "WORK")
    text = tidy("\n".join(x.split("\r")[-1].rstrip() for x in text.split("\n") if "Progress:" not in x).strip())
    shutil.rmtree(work, ignore_errors=True)
    return {"at": started, "command": " ".join(command), "status": None if stopped else proc.returncode, "stopped": stopped, "output": "\n".join(text.split("\n")[:40])}


def vagrant_path():
    """Where the vagrant command is, or None when the install step failed (the tests replace this)."""
    return shutil.which("vagrant")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--now", default=now(), help="pretend that it is this time (for the tests)")
    ap.add_argument("--dir", default=str(ROOT / "data/dayof"))
    args = ap.parse_args()
    if args.now[:10] >= THE_END:
        print("nothing to do after", THE_END)
        return 0
    try:
        address = sorted({a[4][0] for a in socket.getaddrinfo("vagrantcloud.com", 443, type=socket.SOCK_STREAM)})
    except OSError as e:
        address = f"no address: {e}"
    # the two addresses that Vagrant asks for, one after the other; the second one for the first box only
    urls = [f"{SERVER}/api/v2/vagrant/{b}" for b in BOXES] + [f"{SERVER}/{BOXES[0]}"]
    answers = []
    for u in urls:
        answers.append(ask(u))
        time.sleep(2)
    day = args.now[:10] >= THE_DAY
    out = {"at": answers[0]["at"], "host": "vagrantcloud.com", "resolves": not isinstance(address, str), "metadata": answers, "vagrant": None}
    if isinstance(address, str):
        out["resolve_error"] = address
    if day and vagrant_path():
        out["vagrant_version"] = subprocess.run(["vagrant", "--version"], capture_output=True, text=True).stdout.strip()
        out["vagrant"] = [add(b) for b in BOXES]
    elif day:
        out["vagrant_version"] = None
        out["vagrant_error"] = "Vagrant was not installed on this runner, so only the four metadata requests ran"
    if os.environ.get("GITHUB_RUN_ID"):
        out["run"] = f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    path = Path(args.dir) / (out["at"].replace(":", "") + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(path.name, [(a["status"], a.get("versions"), a.get("error")) for a in answers])
    for v in out["vagrant"] or []:
        print("\n$", v["command"], "->", v["status"], v["stopped"] or "", "\n" + v["output"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
