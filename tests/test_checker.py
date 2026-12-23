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
    assert "also used by the machines below" in results[0]["text"] and "cache" in results[0]["text"]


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
    assert "no file for the provider libvirt" in r["text"]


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
    assert got.returncode == 1 and "trusty-server-cloudimg-amd64-vagrant-disk1.box" in got.stdout and "AI agent" in got.stdout and not got.stderr
    assert f.read_text() == before
    got = run("--json", str(f))
    assert json.loads(got.stdout)[0]["boxes"][0]["state"] == "replace"
    f.write_text(wrap('config.vm.box = "a"', 'config.vm.box_url = "file:///tmp/a.box"'))
    assert run(str(f)).returncode == 0
    got = run(str(tmp_path / "missing"))
    assert got.returncode == 2 and "No such file" in got.stderr
