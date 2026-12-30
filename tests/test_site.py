"""The data, the runs behind it, and the built site: sources, counts, links, and what each page must (not) say.
Made by Smith, an AI agent run by Synapsis Analytics (Smith Lab)."""
import html
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_site as b  # noqa: E402
import dayof  # noqa: E402
from check_vagrantfile import lines  # noqa: E402

D = b.load()


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("s") / "_site"
    return {p: (out / p / "index.html").read_text(encoding="utf-8") for p in b.build(out)}, out


def shown(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text.split("<main>")[1].split("</main>")[0])))


# ------------------------------------------------------------------ data

def test_each_line_was_run_with_vagrant_and_ended_well():
    """No line on the site without a run: exactly these lines, with the registry blocked, and nothing against the expectation."""
    assert D["results"]["wrong"] == [] and D["results"]["cases"] == len(D["results"]["results"]) and D["results"]["vagrant"] == "Vagrant 2.4.9"
    assert re.fullmatch(re.escape(b.REPO) + r"/actions/runs/\d+", D["results"]["run"])
    for row in D["rows"]:
        for rep in row["replacements"]:
            kinds = list(rep["files"]) if rep["kind"] == "file" else ["virtualbox"]
            for k in kinds:
                got = [r for r in D["results"]["results"] if r["group"] == "replacement" and r["config"] == lines(rep, "config", k) and r["format"] == k]
                assert len(got) == 1 and got[0]["end"] == "downloading" and got[0]["received"] >= 3_000_000 and got[0]["archive"] in ("tar", "tar.gz"), (row["box"], k)
                assert got[0]["provider"] in (None, k), (row["box"], k, got[0]["provider"])      # the box itself does not say another provider
                assert "vagrantcloud.com" not in got[0]["output"]


def test_each_source_answered():
    assert D["checks"]["bad"] == []
    for row in D["rows"]:
        assert bool(row["replacements"]) == (row["match"] != "none")
        for rep in row["replacements"]:
            assert rep["source"].startswith("https://") and rep["by"]
            if rep["kind"] == "file":
                assert all(u.startswith("https://") and D["checks"]["files"][u]["status"] == 200 for u in rep["files"].values())
                for provider, u in rep["files"].items():
                    said = D["checks"]["files"][u]["provider_in_file"]
                    assert said is None or said.split(",")[0] == provider, u
            else:
                assert D["checks"]["catalogs"][rep["box"]]["ok"], rep["box"]
        if not row["replacements"]:
            assert row["searched"] and all(u.startswith("https://") for _, u in row["searched"])


def test_the_table_is_sorted_and_whole():
    counts = [r["count"] for r in D["rows"]]
    assert counts == sorted(counts, reverse=True) and len({r["box"] for r in D["rows"]}) == len(D["rows"]) == 56
    assert set(D["registry"]["boxes"]) == {r["box"] for r in D["rows"]} and D["registry"]["requests"] <= 60
    assert {r["family"] for r in D["rows"]} == set(b.PAGE_OF)


def test_the_expected_errors_and_their_controls():
    """Each failure has a control in the same run that ended well."""
    end = {i: r["end"] for i, r in D["case"].items()}
    for bad, good in (("standin-404", "standin-works"), ("standin-410", "standin-works"), ("standin-nothing-listens", "standin-works"), ("standin-no-such-name", "standin-works"),
                      ("standin-web-page", "standin-works"), ("up-404", "up-works"), ("up-web-page", "up-works"), ("up-registry-blocked", "up-works"),
                      ("trap-version-with-direct-file", "full-direct-file"), ("trap-old-name-with-catalog", "full-catalog"), ("trap-environment-wins", "full-server")):
        assert end[bad] == "failed" and end[good] == "added", (bad, good)
    for case in D["expect"]["cases"]:
        got = re.sub(r"\s+", " ", D["case"][case["id"]]["output"])
        assert end[case["id"]] == case["expect"]["end"] and all(re.sub(r"\s+", " ", t) in got for t in case["expect"]["contains"]), case["id"]
    for bad in ("machines-file-at-top", "machines-catalog-at-top", "machines-version-at-top", "machines-same-variable", "machines-same-variable-top", "machines-own-version-below-file"):
        assert end[bad] == ("added" if bad == "machines-file-at-top" else "failed") and end[bad + "-fixed"] == "downloading", bad
        broken, fixed = D["case"][bad]["config"], D["case"][bad + "-fixed"]["config"]
        assert len(fixed) == len(broken) + 1 and any(fixed[:i] + fixed[i + 1:] == broken for i in range(len(fixed))), bad      # the fix is only the added line
    assert D["case"]["machines-same-variable"]["config"] == D["case"]["machines-same-variable-control"]["config"] and end["machines-same-variable-control"] == "downloading"
    assert end["windows-newest-version"] == "downloading" and end["windows-other-version"] == "failed"
    wrong_box = D["case"]["machines-file-at-top"]
    assert "almalinux/9" in wrong_box["box_list"] and "trusty" in wrong_box["system_in_box"] and wrong_box["status"] == 0      # the wrong system, and no error
    trap, full = D["case"]["trap-version-with-direct-file"]["config"], D["case"]["full-direct-file"]["config"]
    assert [x for x in trap if "box_version" not in x] == full      # the fix is only the removed line


def test_same_file_only_with_equal_sums():
    same = {r["box"] for r in D["rows"] if b.same_file(D, r)}
    assert same == {"centos/7", "almalinux/8", "almalinux/9", "almalinux/10", "rockylinux/8", "gusztavvargadr/windows-10"}
    for box in same:
        for v in D["same"]["boxes"][box]["providers"].values():
            assert re.fullmatch("[0-9a-f]{64}", v["registry"]) and v["registry"] == v["publisher"]


def test_the_day_script_before_and_after(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(dayof, "ask", lambda u: seen.append(u) or {"at": "2026-12-30T00:23:00Z", "url": u, "status": 200})
    monkeypatch.setattr(dayof, "add", lambda box: {"command": box, "status": 1, "stopped": None, "output": "x"})
    monkeypatch.setattr(dayof.time, "sleep", lambda s: None)
    monkeypatch.setattr(dayof.socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", ("192.0.2.1", 443))])
    monkeypatch.setattr(dayof.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": "Vagrant 2.4.9"})())
    monkeypatch.setattr(dayof, "vagrant_path", lambda: "/usr/bin/vagrant")

    def go(now):
        monkeypatch.setattr(sys, "argv", ["dayof.py", "--now", now, "--dir", str(tmp_path / now[:10])])
        seen.clear()
        assert dayof.main() == 0
        files = list((tmp_path / now[:10]).glob("*.json"))
        return json.loads(files[0].read_text()) if files else None
    before, after = go("2026-12-30T23:59:00Z"), go("2026-12-31T00:01:00Z")
    assert before["vagrant"] is None and len(before["metadata"]) == 4
    assert [v["command"] for v in after["vagrant"]] == dayof.BOXES
    assert go("2027-01-15T00:00:00Z") is None and not seen
    first = D["dayof"][0]
    assert first["vagrant"] is None and [a["status"] for a in first["metadata"]] == [200] * 4      # the baseline


def test_the_day_script_leaves_out_mail_addresses():
    """An address in the registry's answer would stop every publish (test_careful_words): it is left out."""
    said = "Retired. Write to " + "help" + "@" + "example.com" + " or a.b+c" + "@" + "mail.example.co.uk, please."
    assert dayof.tidy(said) == f"Retired. Write to {dayof.LEFT_OUT} or {dayof.LEFT_OUT}, please."
    assert dayof.tidy("box 'centos/7' (v2004.01) for 'virtualbox'") == "box 'centos/7' (v2004.01) for 'virtualbox'"


def test_the_day_script_keeps_the_answers_when_vagrant_is_missing(tmp_path, monkeypatch):
    """If the install step failed on the day, the four requests are still written down, with a note."""
    monkeypatch.setattr(dayof, "ask", lambda u: {"at": "2026-12-31T00:23:00Z", "url": u, "status": 404})
    monkeypatch.setattr(dayof, "add", lambda box: pytest.fail("no vagrant box add without Vagrant"))
    monkeypatch.setattr(dayof.time, "sleep", lambda s: None)
    monkeypatch.setattr(dayof.socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", ("192.0.2.1", 443))])
    monkeypatch.setattr(dayof, "vagrant_path", lambda: None)
    now = "2026-12-31T00:23:00Z"
    monkeypatch.setattr(sys, "argv", ["dayof.py", "--now", now, "--dir", str(tmp_path)])
    assert dayof.main() == 0
    (rec,) = [json.loads(p.read_text()) for p in tmp_path.glob("*.json")]
    assert [a["status"] for a in rec["metadata"]] == [404] * 4 and rec["vagrant"] is None
    assert rec["vagrant_version"] is None and "not installed" in rec["vagrant_error"]


def test_the_vagrant_folder():
    """In each cloud-image file the folder is off; with the reader's line, Vagrant has it on again."""
    off, on = D["case"]["full-catalog"], D["case"]["full-direct-file"]
    assert (off["folder"], off["again"], off["folder_again"], on["folder"]) == ("off", [b.SHARE], "shared", "shared")
    files = D["folders"]["files"]
    cloud = [f for f in files if f["box"].startswith("cloud-image/")]
    assert len(cloud) == 108 and {f["folder"] for f in cloud} == {"off"} and {f["folder"] for f in files} == {"off", "rsync", "default", "unread"}
    used = {rep["box"] for r in D["rows"] for rep in r["replacements"] if rep["kind"] == "catalog"}
    assert used == {f["box"] for f in cloud}
    assert {f["url"] for f in files} == set(D["checks"]["files"]) | {x["url"] for cat in D["checks"]["catalogs"].values() for x in cat["files"].values()}


# ------------------------------------------------------------------ pages

def test_every_page(site):
    pages, out = site
    assert len(pages) == 10
    titles, descs = set(), set()
    for p, text in pages.items():
        assert "Made by Smith, an AI agent run by Synapsis Analytics. No person has reviewed it." in shown(text), p
        assert "Not affiliated with HashiCorp" in text.split("<footer>")[1], p
        assert text.count("<h1>") == 1 and text.count('id="limits"') == 1 and "Not booted, and mostly not downloaded in full." in shown(text) and "None," not in shown(text), p
        assert f'<link rel="canonical" href="{b.BASE}{p}">' in text and text.count(b.METER) == 1, p
        assert (ROOT / "meter" / re.search(re.escape(b.METER) + r"([a-z]+\.css)", text)[1]).exists(), p
        titles.add(re.search("<title>(.*)</title>", text)[1])
        desc = html.unescape(re.search('<meta name="description" content="(.*?)">', text)[1])
        assert 80 <= len(desc) <= 300, (p, len(desc))
        descs.add(desc)
        assert json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)[1])["url"] == b.BASE + p
        ids = re.findall(r'\bid="([^"]+)"', text)
        assert len(ids) == len(set(ids)), p
        for href in re.findall(r'<a href="([^"]+)"', text):
            if href.startswith("https://"):
                continue
            path, _, frag = href.partition("#")
            target = (out / p / path).resolve()
            target = target / "index.html" if target.is_dir() else target
            assert target.exists() and (not frag or f'id="{frag}"' in target.read_text(encoding="utf-8")), f"{p}: {href}"
        for ref in re.findall(rf'href="{re.escape(b.REPO)}/(?:blob|tree)/main/([^"#]+)"', text):
            assert (ROOT / ref).exists(), (p, ref)
    assert len(titles) == len(descs) == len(pages)
    assert (out / "sitemap.xml").read_text().count("<loc>") == len(pages) and "Sitemap:" in (out / "robots.txt").read_text()


def test_the_numbers_in_the_headline(site):
    pages, _ = site
    good = sum(bool(r["replacements"]) for r in D["rows"])
    assert good == 50 and f"tested replacement lines for {good} common boxes" in pages[""] and f"for {good} of 56 common boxes" in shown(pages[""])
    table = pages[""].split('id="boxes"')[1].split("</table>")[0]
    assert table.count("<tr>") == 57 and table.count("No replacement found") == 6
    for r in D["rows"]:
        if r["replacements"]:
            assert b.snippet(r["replacements"][0]) in table, r["box"]
            assert b.snippet(r["replacements"][0]) in pages[b.PAGE_OF[r["family"]]], r["box"]


def test_no_page_says_that_the_registry_is_gone(site):
    """Before the day this would be false, and on the day somebody has to look first."""
    pages, _ = site
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for p, text in [*pages.items(), ("README", f"<main>{readme}</main>")]:
        t = shown(text)
        for bad in (r"registry (?:is|was|has been) (?:gone|down|dead|closed|offline|removed|shut)", r"has (?:shut|switched) (?:down|off)", r"no longer (?:answers|available|works)", r"was switched off", r"stopped answering"):
            assert not re.search(bad, t, re.I), (p, bad)
        if p != b.CHECK:
            assert "31 December 2026" in t, p
    for p in ("", b.ERRORS):
        t = shown(pages[p])
        assert "HashiCorp says that it will switch off" in t and b.Q_EOL in t and "7 June 2027" in t and "moved it forward on 31 August 2026" in t and b.MOVED in pages[p], p
    assert "the registry still answered normally" in shown(pages[""])


def test_the_error_texts_are_labelled_as_stand_ins(site):
    pages, _ = site
    t = shown(pages[b.ERRORS])
    assert "The texts in the first part are stand-ins" in t and "We plan to record the real text on the day" in t and "will be recorded" not in t
    part = pages[b.ERRORS].split('id="standins"')[1].split('id="traps"')[0]
    assert part.count("<pre") == part.count("Stand-in, <code>") == 6
    for up_id, add_id, *_ in b.STANDINS:
        for i in filter(None, (up_id, add_id if not up_id or up_id == "up-web-page" else None)):
            assert b.esc(b.shown(D, i)) in part, i      # word for word from the run


def test_careful_words(site):
    pages, _ = site
    for p, text in pages.items():
        t = shown(text)
        for fine in ("That was the first date on this page.", "(the only one)", "before the first run", "The texts in the first part"):
            t = t.replace(fine, "")
        for word in ("nobody", "no one", "everyone", "everybody", "every box", "always", "never", "guaranteed", "the only", "the first", "drop-in", "identical"):
            assert not re.search(rf"\b{word}\b", t, re.I), (p, word)
    whole = "".join(pages.values()) + "".join(f.read_text(encoding="utf-8") for f in ROOT.rglob("*") if f.is_file() and f.suffix in (".json", ".md", ".py", ".yml", ".css") and f != Path(__file__) and ".git" not in f.parts and "_site" not in f.parts)
    assert not re.search(r"/(Users|Volumes)/\w", whole)      # no path of the computer that made this
    assert set(re.findall(r"[\w.+-]+@[\w-]+\.(?:com|org|net)\b", whole)) <= {"ai@users.noreply", "Smith-synapsis-ai@users.noreply.github.com"}


def test_readme_is_built_from_the_data():
    assert (ROOT / "README.md").read_text(encoding="utf-8") == b.readme(D)


def test_the_checks_can_fail():
    """Positive control: a wrong sum and a missing run must be seen."""
    row = next(r for r in D["rows"] if r["box"] == "centos/7")
    broken = json.loads(json.dumps({"boxes": D["same"]["boxes"]}))
    next(iter(broken["boxes"]["centos/7"]["providers"].values()))["result"] = "different"
    assert b.same_file(D, row) and not b.same_file({"same": broken}, row)
    assert b.checked({**D, "results": {**D["results"], "results": []}}, row["replacements"][0]) == "Not run"


# ------------------------------------------------------------------ what a blind check of this repository found (23 December 2026)

def test_the_fourth_trap(site):
    pages, _ = site
    home, errors = shown(pages[""]), shown(pages[b.ERRORS])
    part = pages[""].split('id="traps"')[1].split("<h2")[0]
    assert "Four traps" in home and part.count("<li>") == 4 and "box_url = nil next to box_server_url" in home
    for i in ("machines-file-at-top", "machines-file-at-top-fixed"):
        assert b.esc(b.shown(D, i)) in pages[b.ERRORS] and b.esc("\n".join(D["case"][i]["config"])) in pages[b.ERRORS], i
    assert "This one gives no error" in errors and "ubuntu-cloudimg-trusty" in errors
    assert "db.vm.box_url = nil" in pages[b.CHECK] and "also used by the machines below" in shown(pages[b.CHECK])


def test_a_virtualbox_file_is_not_offered_for_other_providers(site):
    pages, _ = site
    rows = re.findall(r'<tr><th scope="row">(.*?)</tr>', pages[""].split('id="boxes"')[1].split("</table>")[0], re.S)
    assert len(rows) == 56
    more = 0
    for row, text in zip(D["rows"], rows):
        rep = next(iter(row["replacements"]), None)
        if rep and rep["kind"] == "file":
            cell = shown("<main>" + text.split('data-label="For"')[1].split(">", 1)[1] + "</main>").strip()
            assert re.match(r"VirtualBox \((x86-64|32-bit x86)\)", cell), (row["box"], cell)
            assert ("Files for " in cell) == (len(rep["files"]) > 1), (row["box"], cell)
            more += "Files for " in cell
            assert "This file: VirtualBox (" in pages[b.PAGE_OF[row["family"]]]
    assert more == 18
    assert "The `.box` lines are for VirtualBox." in b.readme(D)


def test_old_systems_are_marked_beside_the_line(site):
    pages, _ = site
    marked = [r["box"] for r in D["rows"] if r["replacements"] and b.ended(r, D["about"])]
    assert len(marked) == 31 and {"ubuntu/trusty64", "centos/7", "debian/bullseye64", "centos/stream8", "gusztavvargadr/windows-10"} <= set(marked)
    assert not {"ubuntu/jammy64", "debian/bookworm64", "centos/stream9", "rockylinux/8", "almalinux/8"} & set(marked)
    assert "31 of the 50 boxes with a line are marked" in shown(pages[""]) and shown(pages[""]).index("Use them only for machines") < shown(pages[""]).index("trusty-server-cloudimg")
    table = pages[""].split('id="boxes"')[1].split("</table>")[0]
    assert table.count("Old: no standard updates") == sum(bool(b.ended(r, D["about"])) for r in D["rows"]) == 33
    for r in D["rows"]:
        section = pages[b.PAGE_OF[r["family"]]].split(f'<h2 id="{b.anchor(r["box"])}">')[1].split("<h2")[0]
        assert ("Old: no standard updates" in section) == bool(b.ended(r, D["about"])), r["box"]
    assert all(date < "2026-12-23" for date in D["about"]["ended"]["systems"].values())


@pytest.mark.parametrize("gone", ["Added, not booted", "most people need", "has not published", "is not published", "will be recorded", "every three hours and keep", "any more (geo", "only recent versions",
                                  "in January 2025", "trixie64 only", "says that it does not know them", "name the box. The numbers", "same two commands"])
def test_sentences_that_were_wrong_or_too_strong(site, gone):
    pages, _ = site
    for p, text in [*pages.items(), ("README", f"<main>{b.readme(D)}</main>")]:
        assert gone not in shown(text), p


def test_the_draft_note_is_in_the_readme_until_it_is_published():
    assert bool(b.DRAFT) == ("Draft, not yet published" in (ROOT / "README.md").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ what the second blind check found (23 December 2026)

@pytest.mark.parametrize("gone", ["Its proposal is open", "last changed in May 2018", "they are not the build of a version", "and are not the build of a version", "We did not examine what is in its boxes", "Save it before 31 December", "the fix itself” are real. ", "scheduled job asks"])
def test_sentences_that_the_second_check_found(site, gone):
    pages, _ = site
    for p, text in [*pages.items(), ("README", f"<main>{b.readme(D)}</main>")]:
        assert gone not in shown(text), p


def test_the_switched_off_folder_is_on_the_pages(site):
    pages, _ = site
    for p, text in pages.items():
        assert "it switches off the /vagrant folder that Vagrant shares by default" in shown(text) and b.SHARE in shown(text) and "we did not test it in a running machine" in shown(text), p
    assert "switch off the `/vagrant` folder" in b.readme(D) and b.SHARE in b.readme(D)
    for r in D["rows"]:
        section = pages[b.PAGE_OF[r["family"]]].split(f'<h2 id="{b.anchor(r["box"])}">')[1].split("<h2")[0]
        assert section.count("This box switches off the") == sum(rep["kind"] == "catalog" for rep in r["replacements"]), r["box"]
        first = next(iter(r["replacements"]), None)
        copies = first and first["kind"] == "file" and r["match"] == "another build" and d_folder(first) == "rsync"
        assert ("in one direction, made when the machine starts" in section) == bool(copies), r["box"]
    assert sum(r["replacements"][0]["kind"] == "catalog" for r in D["rows"] if r["replacements"]) == 18


def d_folder(rep):
    return D["folder"][rep["files"]["virtualbox"]]
