"""Runs the real Vagrant on each replacement line, on the stand-in answers and on the traps, and records what it prints.

    python3 repro/run.py OUT.json          (Linux runner with Vagrant; see .github/workflows/check.yml)

How a case can end:
    added         Vagrant ended with status 0 and "vagrant box list" shows the box
    downloading   Vagrant accepted the lines and received the first megabytes of the box; then we stopped it
    failed        Vagrant ended with an error of its own
No case starts a virtual machine. The workflow points HashiCorp's registry names at 127.0.0.1 before this runs, so a case
that ends well did not use that registry. Standard library only.
Made by Smith, an AI agent run by Synapsis Analytics (Smith Lab).
"""
import concurrent.futures
import datetime
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / "tools")]
import standin  # noqa: E402
from check_vagrantfile import lines  # noqa: E402

ENOUGH = 3_000_000      # bytes that we wait for before we stop a download
RATE = "4M"             # the speed limit of such a download, for each second, so that it cannot run far past ENOUGH
MOST = 20_000           # and no file of such a case can grow past this many KiB (ulimit -f), whatever goes wrong


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def vagrantfile(config: list) -> str:
    return 'Vagrant.configure("2") do |config|\n' + "".join(f"  {x}\n" for x in config) + "end\n"


def look(path: Path) -> dict:
    """What the first bytes of a half-downloaded box are: a tar archive, and the provider in its metadata.json if we got that far."""
    head = path.read_bytes()[:12_000_000]
    out = {"archive": None, "provider": None}
    if head[:2] == b"\x1f\x8b":
        out["archive"] = "tar.gz"
        try:
            head = zlib.decompressobj(31).decompress(head)
        except zlib.error:
            return {**out, "archive": "broken gzip"}
    if head[257:262] != b"ustar":
        return {**out, "archive": "gzip, not tar" if out["archive"] else None}
    out["archive"] = out["archive"] or "tar"
    try:
        with tarfile.open(fileobj=io.BytesIO(head)) as tar:
            for m in tar:
                if m.name.lstrip("./") == "metadata.json":
                    out["provider"] = json.load(tar.extractfile(m)).get("provider")
                    break
    except (tarfile.TarError, EOFError, ValueError):
        pass      # metadata.json comes later in the file than what we have
    return out


def clean(raw: str, work: Path) -> str:
    """What Vagrant printed, line by line. Dropped: the redraws of the progress line, terminal codes, and our own folder name."""
    kept = []
    for line in re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", raw).split("\n"):
        parts = [x for x in line.split("\r") if x.strip() and not re.search(r"Progress: \d+%", x)]
        if parts or not line.strip():      # a line of redraws only is dropped, an empty line stays
            kept.append(parts[-1].rstrip() if parts else "")
    return "\n".join(kept).replace(str(work), "WORK").strip()


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def folder(path: Path):
    """What Vagrant would do with the /vagrant folder: "shared" or "off"."""
    if not path.exists():
        return None
    found = json.loads(path.read_text()).get("/vagrant")
    return "off" if found is None or found.get("disabled") else "shared"


def run(case: dict) -> dict:
    work = Path(tempfile.mkdtemp(prefix="case-")).resolve()
    home = work / "home"
    home.mkdir()
    shutil.copy(HERE / "home.Vagrantfile", home / "Vagrantfile")
    env = {k: v for k, v in os.environ.items() if not k.startswith("VAGRANT_")}
    env.update(VAGRANT_HOME=str(home), VAGRANT_CHECKPOINT_DISABLE="1", VAGRANT_NO_COLOR="1", LAB_BOX_FORMAT=case.get("format", "virtualbox"), **case.get("env", {}))
    if "config" in case:
        (work / "Vagrantfile").write_text(vagrantfile(case["config"]))
        command = ["vagrant", "up", *([case["machine"]] if "machine" in case else []), "--provider=lab", "--no-install-provider"]
    else:
        command = case["command"]
    want = case["expect"]["end"]
    if want != "added":
        env["LAB_RATE"] = RATE
        command = ["bash", "-c", f'ulimit -f {MOST}; exec "$@"', "limited", *command]
    env["LAB_FOLDERS"] = str(work / "folders.json")
    started, log = now(), work / "out.txt"
    size, half, stopped, limit = 0, {}, False, time.monotonic() + (120 if want == "downloading" else 1500)
    with log.open("wb") as sink:
        proc = subprocess.Popen(command, cwd=work, env=env, stdout=sink, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        while proc.poll() is None and time.monotonic() < limit:
            time.sleep(0.5)
            if want == "downloading":
                parts = [p for p in (home / "tmp").glob("box*") if p.is_file() and not p.name.endswith(".lock")]
                if parts:
                    big = max(parts, key=lambda p: p.stat().st_size)
                    size = big.stat().st_size
                    if size >= ENOUGH:
                        half, stopped = look(big), True
                        break
        timed_out = proc.poll() is None and not stopped
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
    text = clean(log.read_text(errors="replace"), work)
    listed, system = "", None
    if want == "added" or case["group"] == "standin":
        listed = subprocess.run(["vagrant", "box", "list"], cwd=home, env=env, capture_output=True, text=True).stdout.strip()
    for ovf in sorted((home / "boxes").glob("*/*/**/box.ovf")):      # which system is really in the box that was added
        found = re.search(r'<VirtualSystem ovf:id="([^"]+)"', ovf.read_text(errors="replace"))
        system = found[1] if found else None
    folders = [folder(work / "folders.json")]
    if "again" in case and proc.returncode == 0:      # the same box, now with these lines too. It is already there, so nothing is downloaded
        (work / "folders.json").unlink()
        (work / "Vagrantfile").write_text(vagrantfile(case["config"] + case["again"]))
        subprocess.run(command, cwd=work, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=300)
        folders.append(folder(work / "folders.json"))
    has_box = bool(listed) and "no installed boxes" not in listed.lower()
    if stopped:
        end = "downloading"
    elif timed_out:
        end = "timed out"
    elif proc.returncode == 0:
        end = "added" if has_box else "ended without a box"
    else:
        end = "failed"
    shutil.rmtree(work, ignore_errors=True)
    out = {"id": case["id"], "group": case["group"], "at": started, "end": end, "status": None if stopped or timed_out else proc.returncode, "output": text}
    out.update({k: case[k] for k in ("command", "config", "machine", "env", "format") if k in case})
    if want == "downloading":
        out.update(received=size, **half)
    if listed:
        out["box_list"] = listed
    if system:
        out["system_in_box"] = system
    if want == "added" and "config" in case:
        out["folder"] = folders[0]
    if "again" in case:
        out.update(again=case["again"], folder_again=folders[-1] if len(folders) > 1 else None)
    out["wrong"] = [] if end == want else [f"ended: {end}, expected: {want}"]
    out["wrong"] += [f"missing text: {t}" for t in case["expect"].get("contains", []) if flat(t) not in flat(text)]
    out["wrong"] += [f"{k}: {out.get(k)}, expected: {case['expect'][k]}" for k in ("folder", "folder_again") if k in case["expect"] and out.get(k) != case["expect"][k]]
    return out


def replacement_cases(data: dict, checks: dict) -> list:
    """One case for each different set of lines and kind of box. For catalogs: VirtualBox and libvirt, if the catalog has them."""
    cases = {}
    for row in data["boxes"]:
        for rep in row["replacements"]:
            kinds = list(rep["files"]) if rep["kind"] == "file" else [p for p in ("virtualbox", "libvirt") if p in checks["catalogs"][rep["box"]]["providers"]]
            for f in kinds:
                ident = f"{rep['box']} {f}"
                cases[ident] = {"id": ident, "group": "replacement", "config": lines(rep, "config", f), "format": f,
                                "expect": {"end": "downloading", "contains": [f"Adding box '{rep['box']}'"]}}
    return list(cases.values())


def show(r: dict) -> None:
    print("WRONG" if r["wrong"] else "ok   ", r["id"], "|", r["end"], *[f"{k}={r[k]}" for k in ("received", "archive", "provider", "folder", "folder_again") if k in r], *r["wrong"], flush=True)
    if "machine" in r:      # what the machine got, so that the log of the run shows it too
        for line in r["output"].split("\n"):
            if re.search(r"URL: |Adding box|Downloading: |Successfully added|different from|name: |version constraint|returned error|Failed to connect", line):
                print("         ", line.strip(), flush=True)
        for k in ("box_list", "system_in_box"):
            if k in r:
                print(f"          {k}: {r[k]}", flush=True)


def main(out: str) -> int:
    data = json.loads((ROOT / "data/boxes.json").read_text())
    checks = json.loads((ROOT / "data/checks.json").read_text())
    fixed = json.loads((HERE / "expect.json").read_text())["cases"]
    log = standin.start()
    version = subprocess.run(["vagrant", "--version"], capture_output=True, text=True).stdout.strip()
    results = []
    for case in fixed:      # one after the other, because the stand-ins log which addresses Vagrant asked for
        before = len(log)
        r = run(case)
        if case["group"] == "standin":
            r["requests"] = log[before:]
        results.append(r)
        show(r)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for r in pool.map(run, replacement_cases(data, checks)):
            results.append(r)
            show(r)
    server, repo, ident = (os.environ.get(k, "") for k in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID"))
    wrong = [r["id"] for r in results if r["wrong"]]
    Path(out).write_text(json.dumps({"run": f"{server}/{repo}/actions/runs/{ident}", "vagrant": version, "finished": now(), "cases": len(results), "wrong": wrong, "results": results}, indent=1, ensure_ascii=False) + "\n")
    print(f"\n{len(results)} cases, {len(wrong)} not as expected")
    for r in results:
        if r["wrong"]:
            print(f"\n--- {r['id']}: {r['wrong']}\n{r['output'][-1500:]}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
