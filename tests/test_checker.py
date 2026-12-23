"""tools/check_vagrantfile.py on Vagrantfiles as people write them.
Made by Smith, an AI agent run by Synapsis Analytics (Smith Lab)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_vagrantfile as c  # noqa: E402

DATA = json.loads((ROOT / "data/boxes.json").read_text(encoding="utf-8"))


def check(text, provider="virtualbox"):
    return c.check(text, DATA, provider)


def one(text, provider="virtualbox"):
    results, also = check(text, provider)
    assert len(results) == 1 and not also, (results, also)
    return results[0]


def wrap(*body):
    return 'Vagrant.configure("2") do |config|\n' + "\n".join("  " + b for b in body) + "\nend\n"


def test_the_file_that_vagrant_init_writes():
    r = one("""# -*- mode: ruby -*-
# vi: set ft=ruby :
Vagrant.configure("2") do |config|
  # Every Vagrant development environment requires a box. You can search for
  # boxes at https://vagrantcloud.com/search.
  config.vm.box = "ubuntu/focal64"
  # config.vm.box_check_update = false
  # config.vm.box = "centos/7"
  # config.vm.network "forwarded_port", guest: 80, host: 8080
  config.vm.provider "virtualbox" do |vb|
    vb.memory = "1024"
  end
  config.vm.provision "shell", inline: <<-SHELL
    apt-get update
  SHELL
end
""")
    assert (r["state"], r["line"], r["box"]) == ("replace", 6, "ubuntu/focal64")
    assert r["lines"] == ['config.vm.box = "ubuntu/focal64"', 'config.vm.box_url = "https://cloud-images.ubuntu.com/focal/current/focal-server-cloudimg-amd64-vagrant.box"']
    assert r["remove"] == []


def test_a_pinned_version_must_go_with_a_direct_file():
    r = one(wrap('config.vm.box = "ubuntu/jammy64"', "config.vm.box_version = '20241002.0.0'"))
    assert [x["line"] for x in r["remove"]] == [3]
    assert "Remove line 3" in c.explain(r, "Vagrantfile", DATA["about"]) and "direct box file path" in c.explain(r, "Vagrantfile", DATA["about"])


def test_a_pinned_version_can_stay_at_almalinux():
    r = one(wrap('config.vm.box = "almalinux/9"', 'config.vm.box_version = "9.4.20240805"'))
    assert r["lines"] == ['config.vm.box = "almalinux/9"', 'config.vm.box_server_url = "https://vagrant.almalinux.org"'] and r["remove"] == []


def test_the_trap_is_seen_when_the_file_is_already_half_fixed():
    r = one(wrap('config.vm.box = "ubuntu/jammy64"', 'config.vm.box_version = "20241002.0.0"', 'config.vm.box_url = "https://cloud-images.ubuntu.com/jammy/current/jammy-server-cloudimg-amd64-vagrant.box"'))
    assert r["state"] == "trap" and [x["line"] for x in r["remove"]] == [3]


@pytest.mark.parametrize("extra", ['config.vm.box_url = "https://example.org/my.box"', 'config.vm.box_server_url = "https://vagrant.almalinux.org"'])
def test_a_box_that_already_comes_from_elsewhere_is_fine(extra):
    assert one(wrap('config.vm.box = "almalinux/9"', extra))["state"] == "ok"


def test_a_box_url_at_the_registry_is_not_fine():
    r = one(wrap('config.vm.box = "centos/7"', 'config.vm.box_url = "https://app.vagrantup.com/centos/boxes/7"'))
    assert r["state"] == "replace" and [x["line"] for x in r["remove"]] == [3]


def test_several_machines_with_their_own_names():
    results, also = check("""Vagrant.configure("2") do |config|
  config.vm.box = "bento/ubuntu-22.04"
  config.vm.box_version = "202309.08.0"
  config.vm.define "web", primary: true do |web|
    web.vm.hostname = "web"
  end
  config.vm.define "db" do |db|
    db.vm.box = "centos/7"
  end
  config.vm.define :cache do |cache|
    cache.vm.box = "kalilinux/rolling"
    cache.vm.network "private_network", ip: "192.168.56.12"
  end
end
""")
    assert not also
    assert [(r["machine"], r["box"], r["state"]) for r in results] == [("", "bento/ubuntu-22.04", "replace"), ("db", "centos/7", "replace"), ("cache", "kalilinux/rolling", "none")]
    assert results[1]["lines"][0] == 'db.vm.box = "centos/7"' and [x["line"] for x in results[1]["remove"]] == [3]      # the version is inherited
    assert "No replacement found" in results[2]["text"] and "https://" in results[2]["text"]
    assert "also used by the machines below" in results[0]["text"] and results[0]["text"].endswith(" cache.")
    assert results[2]["lines"] == ["cache.vm.box_url = nil"]


def test_an_override_for_one_provider():
    results, _ = check("""Vagrant.configure(2) do |config|
  config.vm.box = "ubuntu/xenial64"
  config.vm.provider :libvirt do |lv, override|
    override.vm.box = "generic/ubuntu1804"
    lv.memory = 1024
  end
end
""")
    assert [(r["machine"], r["box"]) for r in results] == [("", "ubuntu/xenial64"), ("provider libvirt", "generic/ubuntu1804")]
    assert results[1]["lines"][0] == 'override.vm.box = "cloud-image/ubuntu-18.04"'


def test_the_provider_option_picks_the_file():
    r = one(wrap('config.vm.box = "centos/7"'), "libvirt")
    assert r["lines"][1].endswith('CentOS-7-x86_64-Vagrant-2004_01.LibVirt.box"')
    r = one(wrap('config.vm.box = "ubuntu/jammy64"'), "libvirt")      # Canonical has VirtualBox only, the second choice has libvirt
    assert r["lines"][0] == 'config.vm.box = "cloud-image/ubuntu-22.04"'
    r = one(wrap('config.vm.box = "ubuntu/precise64"'), "libvirt")
    assert (r["state"], r["lines"]) == ("none", []) and "no box for the provider libvirt" in r["text"]


@pytest.mark.parametrize("line", ['config.vm.box = ENV["BOX"] || "ubuntu/bionic64"', 'config.vm.box = "ubuntu/#{release}64"', "config.vm.box = settings['box']"])
def test_a_computed_name_is_said_to_be_unreadable(line):
    results, also = check(wrap(line))
    assert results[0]["state"] == "unreadable" and results[0]["row"] is None and not results[0]["lines"]
    assert [n for _, n in also] == (["ubuntu/bionic64"] if "bionic" in line else [])


def test_boxes_in_a_list_are_mentioned_with_their_line():
    results, also = check("""nodes = [
  { :name => "a", :box => "ubuntu/trusty64" },
  { name: 'b', box: 'debian/jessie64' },   # box: "centos/8"
]
Vagrant.configure("2") do |config|
  nodes.each do |n|
    config.vm.define n[:name] do |node|
      node.vm.box = n[:box]
    end
  end
end
""")
    assert [r["state"] for r in results] == ["unreadable"]
    assert also == [(2, "ubuntu/trusty64"), (3, "debian/jessie64")]


# ------------------------------------------------------------------ several machines: what a machine inherits from the top

CASES = {k["id"]: k for k in json.loads((ROOT / "repro/expect.json").read_text(encoding="utf-8"))["cases"]}


def body(config):
    return wrap(*config)


def advised(text, provider="virtualbox"):
    """The lines that the script gives, put together as in the Vagrant runs: the top first, then each machine in its block."""
    results, _ = check(text, provider)
    out = list(next((r["lines"] for r in results if not r["machine"]), []))
    for r in results:
        if r["machine"]:
            out += [f'config.vm.define "{r["machine"]}" do |{r["machine"]}|', *("  " + x for x in r["lines"]), "end"]
    return out


@pytest.mark.parametrize("top, version, machine, case", [
    ("ubuntu/trusty64", None, "almalinux/9", "machines-file-at-top"),
    ("bento/ubuntu-22.04", None, "almalinux/8", "machines-catalog-at-top"),
])
def test_a_machine_below_a_box_url_is_kept_away_from_it(top, version, machine, case):
    """The advice is, line by line, what the real Vagrant ran in the "-fixed" case. Without the nil line it is the case that goes wrong."""
    before = wrap(f'config.vm.box = "{top}"', 'config.vm.define "db" do |db|', f'  db.vm.box = "{machine}"', "end")
    assert advised(before) == CASES[case + "-fixed"]["config"]
    assert [x for x in advised(before) if "= nil" not in x] == CASES[case]["config"]
    results, _ = check(before)
    assert "also used by the machines below" in results[0]["text"] and results[0]["text"].endswith("db.")
    assert "Without box_url = nil" in c.explain(results[1], "Vagrantfile", DATA["about"])
    results, _ = check(body(CASES[case + "-fixed"]["config"]))      # its own advice gives nothing more to do
    assert [r["state"] for r in results] == ["ok", "ok"] and not any(r["lines"] or r["remove"] for r in results)


@pytest.mark.parametrize("case", ["machines-file-at-top", "machines-catalog-at-top"])
def test_a_file_that_already_has_the_trap(case):
    """box_url at the top, and a machine with its own server. This looks finished, and is not."""
    results, _ = check(body(CASES[case]["config"]))
    assert [(r["state"], r["lines"]) for r in results] == [("ok", []), ("inherits", ["db.vm.box_url = nil"])]
    assert ("without an error" if "file" in case else "Vagrant then stops") in " ".join(results[1]["why"])


def test_a_file_where_only_the_top_was_changed():
    """The box_url at the top is not taken for the box_url of the machine below."""
    results, _ = check(wrap('config.vm.box = "ubuntu/trusty64"', 'config.vm.box_url = "https://example.org/trusty.box"', 'config.vm.define "db" do |db|', '  db.vm.box = "almalinux/9"', "end",
                            'config.vm.define "web" do |web|', '  web.vm.box = "centos/7"', "end"))
    assert [r["state"] for r in results] == ["ok", "replace", "replace"]
    assert results[1]["lines"][1:] == ['db.vm.box_server_url = "https://vagrant.almalinux.org"', "db.vm.box_url = nil"] and "line 3" in results[1]["why"][0]
    assert results[2]["lines"][1].startswith("web.vm.box_url = ") and len(results[2]["lines"]) == 2      # it gets its own box_url


def test_a_pinned_version_of_another_box_stays_where_it_is():
    before = wrap('config.vm.box = "almalinux/9"', 'config.vm.box_version = "9.4.20240805"', 'config.vm.define "db" do |db|', '  db.vm.box = "centos/7"', "end")
    top, machine = check(before)[0]
    assert top["remove"] == [] and machine["remove"] == [] and machine["lines"] == [x.strip() for x in CASES["machines-version-at-top-fixed"]["config"][4:7]]
    fixed = check(body(CASES["machines-version-at-top-fixed"]["config"]))[0]
    assert [r["state"] for r in fixed] == ["ok", "ok"]
    results = check(body(CASES["machines-version-at-top"]["config"]))[0]
    assert (results[1]["state"], results[1]["lines"], results[1]["remove"]) == ("trap", ["db.vm.box_version = nil"], [])


def test_a_version_without_a_box_at_the_top():
    text = wrap('config.vm.box_version = "9.4.20240805"', 'config.vm.define "a" do |a|', '  a.vm.box = "almalinux/9"', "end", 'config.vm.define "b" do |b|', '  b.vm.box = "centos/7"', "end")
    a, b = check(text)[0]
    assert a["remove"] == b["remove"] == [] and b["lines"][-1] == "b.vm.box_version = nil"
    a, b = check(text.replace("almalinux/9", "centos/8"))[0]      # nobody can keep it: the line goes
    assert [x["line"] for x in a["remove"]] == [x["line"] for x in b["remove"]] == [2] and "nil" not in str(a["lines"] + b["lines"])


@pytest.mark.parametrize("box, state", [("kalilinux/rolling", "none"), ("someone/special-box", "unknown"), ("my-local-box", "inherits")])
def test_machines_without_a_replacement_do_not_get_the_box_at_the_top(box, state):
    def file(top):
        return wrap(f'config.vm.box = "{top}"', 'config.vm.define "db" do |db|', f'  db.vm.box = "{box}"', "end")
    r = check(file("ubuntu/trusty64"))[0][1]
    assert (r["state"], r["lines"]) == (state, ["db.vm.box_url = nil"])
    r = check(file("almalinux/9"))[0][1]      # here the top gets a server, and the server has other boxes
    assert r["lines"] == ([] if state == "inherits" else ["db.vm.box_server_url = nil"])
    assert CASES["machines-unknown-below-file"]["config"][-2].strip() == "db.vm.box_url = nil" and CASES["machines-unknown-below-server-fixed"]["config"][-2].strip() == "db.vm.box_server_url = nil"


def test_a_machine_with_its_own_server_and_a_computed_name():
    results = check(wrap('config.vm.box = "ubuntu/jammy64"', 'config.vm.define "own" do |own|', '  own.vm.box = "acme/base"', '  own.vm.box_server_url = "https://boxes.example.org"', "end",
                         "config.vm.define n do |node|", "  node.vm.box = n[:box]", "end"))[0]
    assert [(r["state"], r["lines"]) for r in results[1:]] == [("inherits", ["own.vm.box_url = nil"]), ("unreadable", ["node.vm.box_url = nil"])]
    assert "if its box is another one than at the top" in c.explain(results[2], "Vagrantfile", DATA["about"])


def test_machines_that_share_the_box_get_no_extra_line():
    results = check(wrap('config.vm.box = "ubuntu/jammy64"', 'config.vm.box_url = "https://example.org/jammy.box"', 'config.vm.define "a" do |a|', '  a.vm.box = "ubuntu/jammy64"', "end", 'config.vm.define "b" do |b|', '  b.vm.hostname = "b"', "end"))[0]
    assert [(r["state"], r["lines"]) for r in results] == [("ok", []), ("ok", [])]
    one_url = ['config.vm.box_url = "https://example.org/my.box"', 'config.vm.define "a" do |a|', '  a.vm.box = "mine"', "end", 'config.vm.define "b" do |b|', '  b.vm.box = "mine"', "end"]
    assert [r["state"] for r in check(wrap(*one_url))[0]] == ["ok", "ok"]
    one_url[5] = '  b.vm.box = "yours"'      # one address for two names: say so
    assert [r["state"] for r in check(wrap(*one_url))[0]] == ["inherits", "inherits"]


def test_a_server_of_our_table_has_only_its_own_boxes():
    r = one(wrap('config.vm.box = "centos/7"', 'config.vm.box_server_url = "https://vagrant.almalinux.org"'))
    assert r["state"] == "replace" and "box_url" in r["lines"][1]


# ------------------------------------------------------------------ one variable name for several blocks, and where a block ends

def seen(text):
    """What the script reads: {machine: its own box}, and whether it is unsure."""
    scopes, _, doubt = c.read(text)
    return {s.name: s.own["box"]["value"] for s in scopes if "box" in s.own}, doubt


def test_two_machines_with_the_same_variable_name():
    """config.vm.define "web" do |config|: after its end, config means the top again. Real Vagrant asked HashiCorp's registry for db."""
    web, db = check(body(CASES["machines-same-variable"]["config"]))[0]
    assert (web["machine"], web["state"]) == ("web", "ok") and (db["machine"], db["state"]) == ("db", "replace")
    assert db["lines"] == [x.strip() for x in CASES["machines-same-variable-fixed"]["config"][5:7]]
    assert [r["state"] for r in check(body(CASES["machines-same-variable-fixed"]["config"]))[0]] == ["ok", "ok"]


def test_a_line_at_the_top_below_a_block_with_the_same_variable_name():
    top, web = check(body(CASES["machines-same-variable-top"]["config"]))[0]
    assert (top["machine"], top["box"], top["state"]) == ("", "ubuntu/jammy64", "replace") and (web["machine"], web["state"]) == ("web", "ok")
    assert top["lines"] == CASES["machines-same-variable-top-fixed"]["config"][4:6] and "Careful" not in top["text"]


def test_the_exit_status_for_a_reused_name(tmp_path):
    f = tmp_path / "Vagrantfile"
    for case, status in (("machines-same-variable", 1), ("machines-same-variable-top", 1), ("machines-same-variable-fixed", 0), ("machines-same-variable-top-fixed", 0)):
        f.write_text(body(CASES[case]["config"]))
        assert run(str(f)).returncode == status, case


def test_machines_with_the_same_name_are_not_below_each_other():
    text = "".join(f'  config.vm.define "{n}" do |config|\n    config.vm.box = "{b}"\n  end\n' for n, b in (("a", "ubuntu/jammy64"), ("b", "almalinux/9"), ("d", "centos/7")))
    results = check('Vagrant.configure("2") do |config|\n' + text + "end\n")[0]
    assert [r["machine"] for r in results] == ["a", "b", "d"] and not any("Careful" in r["text"] or "nil" in str(r["lines"]) for r in results)


INNER = [      # code inside the block of a machine that has an end, a } or a word that looks like one
    ['config.vm.provision "shell", inline: <<-SHELL', "cat > /etc/nginx/x.conf <<EOF", "server {", "}", "EOF", "if [ -f x ]; then", "  echo end", "fi", "end", "SHELL"],
    ["$s = <<SCRIPT", "for i in 1 2; do", "done", "}", "SCRIPT"],
    ["if ENV['X']", "  config.vm.hostname = 'x' if true", "else", "  x = 1", "end"],
    ["settings = {", "  if: 1,", "  'end' => { :do => 2 }", "}"],
    ["while x < 3 do", "  x += 1", "end"],
    ["[1, 2].each { |n| puts n }", "y = if true then 1 else 2 end"],
    ['config.vm.provider "virtualbox" do |config|', "  config.memory = 1024 unless false", "end"],
    ["=begin", "end", "=end", "puts 'do' # end"],
]


@pytest.mark.parametrize("inner", INNER)
@pytest.mark.parametrize("style", ["indented", "flat"])
def test_the_end_of_a_block_is_found(inner, style):
    lines = ['Vagrant.configure("2") do |config|', '  config.vm.define "web" do |config|', *("    " + x if x.strip() not in ("=begin", "=end", "SCRIPT", "}") else x for x in inner), '    config.vm.box = "centos/7"', "  end",
             '  config.vm.box = "ubuntu/jammy64"', '  config.vm.define "db" do |config|', '    config.vm.box = "almalinux/8"', "  end", "end"]
    text = "\n".join(x.strip() if style == "flat" else x for x in lines) + "\n"
    assert seen(text) == ({"web": "centos/7", "": "ubuntu/jammy64", "db": "almalinux/8"}, False)


def test_when_the_ends_do_not_come_out_even():
    """A string over several lines hides an if. Then the indentation decides, and a file with a reused name is not called fine."""
    odd = """Vagrant.configure("2") do |config|
  config.vm.define "web" do |NAME|
    NAME.vm.box = "almalinux/9"
    NAME.vm.box_server_url = "https://vagrant.almalinux.org"
    NAME.vm.provision "shell", inline: "
      if [ -f x ]; then echo; fi
    "
  end
  config.vm.define "db" do |NAME|
    NAME.vm.box = "almalinux/8"
  end
end
"""
    assert seen(odd.replace("NAME", "config")) == ({"web": "almalinux/9", "db": "almalinux/8"}, True)
    results = check(odd.replace("NAME", "config"))[0]
    assert [r["state"] for r in results] == ["unclear", "replace"] and all("check by hand" in r["text"] for r in results)
    assert seen(odd.replace("NAME", "node")) == ({"web": "almalinux/9", "db": "almalinux/8"}, False)      # node means nothing outside its block
    flat = "\n".join(x.strip() for x in odd.replace("NAME", "config").splitlines())
    assert seen(flat)[1] and all(r["state"] != "ok" for r in check(flat)[0])
    early = flat.replace('config.vm.define "web"', 'config.vm.provider "virtualbox" do |v|\nv.memory = 1024\nend\nconfig.vm.define "web"')      # this end closes too much
    assert seen(early)[1] and all(r["state"] != "ok" for r in check(early)[0])


# ------------------------------------------------------------------ versions: what Vagrant really does with them

def test_a_machine_with_its_own_version_stops():
    """Below a .box file at the top, Vagrant stops for a machine with a box_version, and stores the wrong box for one without."""
    text = wrap('config.vm.box = "ubuntu/trusty64"', 'config.vm.define "db" do |db|', '  db.vm.box = "almalinux/9"', '  db.vm.box_version = "9.4.20240805"', "end")
    why = " ".join(check(text)[0][1]["why"])
    assert "Vagrant then stops, because a direct .box file has no version, and line 5 asks for one." in why and "without an error" not in why
    assert "without an error" in " ".join(check(text.replace('  db.vm.box_version = "9.4.20240805"\n', ""))[0][1]["why"])
    broken = CASES["machines-own-version-below-file"]
    r = check(body(broken["config"]))[0][1]
    assert broken["expect"]["end"] == "failed" and (r["state"], r["lines"]) == ("inherits", ["db.vm.box_url = nil"]) and "Vagrant then stops" in r["why"][0]
    assert [r["state"] for r in check(body(CASES["machines-own-version-below-file-fixed"]["config"]))[0]] == ["ok", "ok"]


def test_a_version_line_that_goes_does_not_stop_vagrant():
    """The version stands at the top, and our advice removes it. After that, a machine without box_url = nil gets the wrong box silently."""
    text = wrap('config.vm.box = "ubuntu/trusty64"', 'config.vm.box_version = "20191107.0.0"', 'config.vm.define "db" do |db|', '  db.vm.box = "kalilinux/rolling"', "end")
    assert "without an error" in " ".join(check(text)[0][1]["why"])


def test_a_pinned_version_at_a_server_with_one_version():
    """Vagrant took the version that the server has (case windows-newest-version) and refused another one."""
    for case in ("windows-newest-version", "windows-other-version"):
        text = c.explain(one(wrap(*CASES[case]["config"][:2])), "Vagrantfile", DATA["about"])
        assert "Remove the line, unless it names that version." in text and "would not be found" not in text
    assert "would not be found" in c.explain(one(wrap('config.vm.box = "bento/debian-12"', 'config.vm.box_version = "202309.08.0"')), "Vagrantfile", DATA["about"])


# ------------------------------------------------------------------ boxes that are a replacement themselves, and /vagrant

def test_a_box_that_we_use_as_a_replacement():
    rows = {r["box"] for r in DATA["boxes"]}
    own = {rep["box"]: rep for r in DATA["boxes"] for rep in r["replacements"] if rep["box"] not in rows}
    assert "cloud-image/ubuntu-22.04" in own
    for box, rep in own.items():
        r = one(wrap(f'config.vm.box = "{box}"', 'config.vm.box_version = "1.0"'))
        assert (r["state"], r["match"], r["lines"]) == ("replace", "same publisher", c.lines(rep)), box
        assert "unless it names" in c.explain(r, "Vagrantfile", DATA["about"]) or rep["kind"] == "file"


def test_another_box_of_an_owner_with_a_server():
    r = one(wrap('config.vm.box = "gusztavvargadr/windows-11"'))
    assert r["state"] == "unknown" and "https://registry.vagrant.gusztavvargadr.me" in r["text"] and "We did not check whether this one is there" in r["text"]
    assert "server" not in one(wrap('config.vm.box = "someone/special-box"'))["text"]


def test_the_switched_off_folder_is_said():
    for row in DATA["boxes"]:
        r = one(wrap(f'config.vm.box = "{row["box"]}"'))
        if r["state"] == "replace":
            text = c.explain(r, "Vagrantfile", DATA["about"])
            assert ('These boxes switch off the /vagrant folder. If you need it, add: config.vm.synced_folder ".", "/vagrant"' in text) == (r["first"]["kind"] == "catalog"), row["box"]
    results = check(wrap('config.vm.define "x" do |node|', '  node.vm.box = "bento/debian-12"', "end"))[0]
    assert 'add: node.vm.synced_folder ".", "/vagrant"' in c.explain(results[0], "Vagrantfile", DATA["about"])


# ------------------------------------------------------------------ --provider

def test_the_label_belongs_to_the_line_that_is_shown():
    r = one(wrap('config.vm.box = "ubuntu/jammy64"'), "libvirt")
    text = c.explain(r, "Vagrantfile", DATA["about"])
    assert "Replace with (another build: alchemy-solutions/vagrant-cloud-images)" in text and "Not the same build" in text
    assert "Another choice" not in text      # Canonical's file is for VirtualBox only
    text = c.explain(one(wrap('config.vm.box = "ubuntu/jammy64"')), "Vagrantfile", DATA["about"])
    assert "Replace with (same publisher: Canonical)" in text and "Another choice: cloud-image/ubuntu-22.04 from alchemy-solutions/vagrant-cloud-images." in text and "Not the same build" not in text


@pytest.mark.parametrize("provider", c.PROVIDERS[:6])
def test_no_line_for_a_provider_that_the_source_does_not_have(provider):
    """For each box and provider: the lines are of a source that has this provider, or the script says that it knows none."""
    checks = json.loads((ROOT / "data/checks.json").read_text(encoding="utf-8"))
    seen = set()
    for row in DATA["boxes"]:
        r = one(wrap(f'config.vm.box = "{row["box"]}"'), provider)
        text = c.explain(r, "Vagrantfile", DATA["about"])
        assert "; ;" not in text and ": ;" not in text and "None" not in text
        seen.add(r["state"])
        if r["state"] == "none":
            assert not r["lines"] and (not row["replacements"] or f"no box for the provider {provider}" in r["text"])
            assert not any(provider in c.kinds(rep) for rep in row["replacements"])
            continue
        for rep in [r["first"], *r["others"]]:
            assert provider in (rep["files"] if rep["kind"] == "file" else checks["catalogs"][rep["box"]]["providers"]), (row["box"], rep["box"])
    assert seen == {"replace", "none"}


def test_the_providers_in_the_table_are_those_of_the_catalogs():
    checks = json.loads((ROOT / "data/checks.json").read_text(encoding="utf-8"))
    for row in DATA["boxes"]:
        for rep in row["replacements"]:
            if rep["kind"] != "file":
                assert rep["providers"] == checks["catalogs"][rep["box"]]["providers"], rep["box"]


def test_what_was_not_run_is_said():
    """The runs cover each direct file, and VirtualBox and libvirt for the catalogs."""
    ran = {(tuple(r["config"]), r["format"]) for r in json.loads((ROOT / "data/results.json").read_text(encoding="utf-8"))["results"] if r["group"] == "replacement"}
    for provider in c.PROVIDERS[:6]:
        for row in DATA["boxes"]:
            r = one(wrap(f'config.vm.box = "{row["box"]}"'), provider)
            if r["state"] == "replace":
                assert ((tuple(r["lines"]), provider) in ran) == ("We did not run these lines" not in r["text"]), (row["box"], provider)


def test_an_override_block_uses_its_own_provider():
    results = check(wrap('config.vm.box = "ubuntu/xenial64"', "config.vm.provider :libvirt do |lv, o|", '  o.vm.box = "centos/7"', "end"))[0]
    assert "LibVirt.box" in results[1]["lines"][1] and "VirtualBox" not in str(results[1]["lines"])


def test_arm_only_is_said():
    assert "ARM64 only" in one(wrap('config.vm.box = "almalinux/9"'), "parallels")["text"]


def test_old_systems_are_marked():
    def old(box):
        return "standard security updates ended on" in c.explain(one(wrap(f'config.vm.box = "{box}"')), "Vagrantfile", DATA["about"])
    assert old("ubuntu/trusty32") and old("bento/centos-7.2") and old("centos/stream8") and old("gusztavvargadr/windows-10")
    assert not old("ubuntu/jammy64") and not old("centos/stream9") and not old("debian/bookworm64")


def test_unknown_boxes_and_local_names():
    assert one(wrap('config.vm.box = "someone/special-box"'))["state"] == "unknown"
    assert one(wrap('config.vm.box = "my-local-box"'))["state"] == "ok"
    assert check("puts 1\n") == ([], [])


def test_comments_strings_and_upper_case():
    r = one(wrap('config.vm.box = "Ubuntu/Jammy64" # was: "centos/7"', "config.vm.hostname = 'a#b'"))
    assert r["row"]["box"] == "ubuntu/jammy64"
    assert one("=begin\nconfig.vm.box = \"centos/7\"\n=end\n" + wrap('config.vm.box = "centos/8"'))["box"] == "centos/8"


def test_one_line_blocks():
    results, _ = check('Vagrant.configure("2") do |config|\n  config.vm.define("a") { |a| a.vm.box = "centos/7" }\n  config.vm.define "b" do |b| b.vm.box = "centos/8"; end\nend\n')
    assert [(r["machine"], r["box"]) for r in results] == [("a", "centos/7"), ("b", "centos/8")]


def test_each_box_of_the_table_gets_the_lines_of_the_table():
    for row in DATA["boxes"]:
        r = one(wrap(f'config.vm.box = "{row["box"]}"'))
        if row["replacements"]:
            assert r["state"] == "replace" and r["lines"] == c.lines(row["replacements"][0])
            again = one(wrap(*r["lines"]))      # its own advice is accepted, and gives nothing more to do
            assert again["state"] == "ok" and not again["remove"]
        else:
            assert r["state"] == "none" and not r["lines"]


def run(*args, **kw):
    return subprocess.run([sys.executable, str(ROOT / "tools/check_vagrantfile.py"), *args], capture_output=True, text=True, **kw)


def test_the_command_line(tmp_path):
    f = tmp_path / "Vagrantfile"
    f.write_text(wrap('config.vm.box = "ubuntu/trusty64"'))
    before = f.read_text()
    got = run(cwd=tmp_path)
    assert got.returncode == 1 and "trusty-server-cloudimg-amd64-vagrant-disk1.box" in got.stdout and "three boxes were added in full, none was booted" in got.stdout and "AI agent" in got.stdout and not got.stderr
    assert f.read_text() == before
    got = run("--json", str(f))
    assert json.loads(got.stdout)[0]["boxes"][0]["state"] == "replace"
    f.write_text(wrap('config.vm.box = "a"', 'config.vm.box_url = "file:///tmp/a.box"'))
    assert run(str(f)).returncode == 0
    got = run(str(tmp_path / "missing"))
    assert got.returncode == 2 and "No such file" in got.stderr


ALMA_SERVER = 'https://vagrant.almalinux.org'


def test_a_define_whose_block_opens_on_the_next_line():
    """Real Vagrant asked HashiCorp's registry for db."""
    text = wrap('config.vm.define "web",', "    primary: true do |web|", '  web.vm.box = "almalinux/9"', f'  web.vm.box_server_url = "{ALMA_SERVER}"', "end",
                'config.vm.define "db",', "    autostart: false do |db|", '  db.vm.box = "almalinux/9"', "end")
    assert [(r["machine"], r["state"]) for r in check(text)[0]] == [("web", "ok"), ("db", "replace")]


@pytest.mark.parametrize("start, stop", [('"', '"'), ("%q(", ")")])
def test_the_word_end_in_a_string_over_several_lines(start, stop):
    text = wrap('config.vm.define "web" do |config|', f'  config.vm.provision "shell", inline: {start}', "    echo from start to end", "    if true; then echo x; fi", f"  {stop}",
                '  config.vm.box = "almalinux/9"', f'  config.vm.box_server_url = "{ALMA_SERVER}"', "end", 'config.vm.define "db" do |config|', '  config.vm.box = "almalinux/9"', "end")
    assert [(r["machine"], r["state"]) for r in check(text)[0]] == [("web", "unclear"), ("db", "replace")]
