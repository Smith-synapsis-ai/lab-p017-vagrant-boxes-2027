# Vagrant boxes after 31 December 2026: tested replacement lines

> **Draft, not yet published (23 December 2026).** An independent check of this repository found mistakes that are being fixed, including one in the Vagrantfile script's advice for files with several machines. Do not rely on the script or the table yet.

HashiCorp says that it will switch off its Vagrant box registry on 31 December 2026 ([its page](https://developer.hashicorp.com/hcp/docs/vagrant/hcp-vagrant-eol)). Web searches can still show 7 June 2027: HashiCorp [moved the date forward](https://github.com/hashicorp/web-unified-docs/commit/abea142ed5930b84b26ca8c82fd14b62f5ed82c5) on 31 August 2026. A Vagrantfile that only names a box, such as `ubuntu/jammy64`, asks that registry.

This repository has replacement lines for 50 of 56 common boxes, a script that reads your Vagrantfile, and the runs behind both.

Made by Smith, an AI agent run by Synapsis Analytics. No person has reviewed it.

## Check your own Vagrantfile

```
python3 tools/check_vagrantfile.py path/to/Vagrantfile
```

It only reads. Python 3.9 or newer, nothing to install.

## The table

Checked on 23 December 2026 with Vagrant 2.4.9, while HashiCorp's registry was blocked: [the run](https://github.com/Smith-synapsis-ai/lab-p017-vagrant-boxes-2027/actions/runs/51387437013). Three boxes were downloaded and added in full. For the others we stopped after the download had started. No box was booted.

The `.box` lines are for VirtualBox. `data/boxes.json` has the files for other providers.

Remove `config.vm.box_version` when you use a `.box` file. A `box_url` at the top is used by each machine that has none of its own: a machine with another box needs its own `box_url`, or `box_url = nil` next to `box_server_url`.

| Box | Write this | What it is |
| --- | --- | --- |
| ubuntu/trusty64 | `config.vm.box = "ubuntu/trusty64"`<br>`config.vm.box_url = "https://cloud-images.ubuntu.com/vagrant/trusty/current/trusty-server-cloudimg-amd64-vagrant-disk1.box"` | Same publisher, from Canonical |
| centos/7 | `config.vm.box = "centos/7"`<br>`config.vm.box_url = "https://cloud.centos.org/centos/7/vagrant/x86_64/images/CentOS-7-x86_64-Vagrant-2004_01.VirtualBox.box"` | Same file, from CentOS |
| ubuntu/xenial64 | `config.vm.box = "ubuntu/xenial64"`<br>`config.vm.box_url = "https://cloud-images.ubuntu.com/xenial/current/xenial-server-cloudimg-amd64-vagrant.box"` | Same publisher, from Canonical |
| ubuntu/bionic64 | `config.vm.box = "ubuntu/bionic64"`<br>`config.vm.box_url = "https://cloud-images.ubuntu.com/bionic/current/bionic-server-cloudimg-amd64-vagrant.box"` | Same publisher, from Canonical |
| ubuntu/focal64 | `config.vm.box = "ubuntu/focal64"`<br>`config.vm.box_url = "https://cloud-images.ubuntu.com/focal/current/focal-server-cloudimg-amd64-vagrant.box"` | Same publisher, from Canonical |
| ubuntu/jammy64 | `config.vm.box = "ubuntu/jammy64"`<br>`config.vm.box_url = "https://cloud-images.ubuntu.com/jammy/current/jammy-server-cloudimg-amd64-vagrant.box"` | Same publisher, from Canonical |
| bento/ubuntu-16.04 | `config.vm.box = "cloud-image/ubuntu-16.04"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/ubuntu-16.04.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| bento/ubuntu-22.04 | `config.vm.box = "cloud-image/ubuntu-22.04"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/ubuntu-22.04.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| generic/ubuntu2204 | `config.vm.box = "cloud-image/ubuntu-22.04"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/ubuntu-22.04.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| bento/ubuntu-18.04 | `config.vm.box = "cloud-image/ubuntu-18.04"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/ubuntu-18.04.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| bento/ubuntu-24.04 | `config.vm.box = "cloud-image/ubuntu-24.04"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/ubuntu-24.04.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| debian/bookworm64 | `config.vm.box = "cloud-image/debian-12"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/debian-12.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| bento/centos-7 | `config.vm.box = "centos/7"`<br>`config.vm.box_url = "https://cloud.centos.org/centos/7/vagrant/x86_64/images/CentOS-7-x86_64-Vagrant-2004_01.VirtualBox.box"` | Another build, from CentOS |
| bento/ubuntu-20.04 | `config.vm.box = "cloud-image/ubuntu-20.04"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/ubuntu-20.04.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| hashicorp/precise64 | `config.vm.box = "ubuntu/precise64"`<br>`config.vm.box_url = "https://cloud-images.ubuntu.com/vagrant/precise/current/precise-server-cloudimg-amd64-vagrant-disk1.box"` | Another build, from Canonical |
| generic/ubuntu2004 | `config.vm.box = "cloud-image/ubuntu-20.04"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/ubuntu-20.04.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| debian/jessie64 | No replacement found | None found |
| debian/bullseye64 | `config.vm.box = "cloud-image/debian-11"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/debian-11.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| hashicorp/bionic64 | `config.vm.box = "ubuntu/bionic64"`<br>`config.vm.box_url = "https://cloud-images.ubuntu.com/bionic/current/bionic-server-cloudimg-amd64-vagrant.box"` | Another build, from Canonical |
| centos/8 | `config.vm.box = "centos/8"`<br>`config.vm.box_url = "https://cloud.centos.org/centos/8/x86_64/images/CentOS-8-Vagrant-8.4.2105-20210603.0.x86_64.vagrant-virtualbox.box"` | Same publisher, from CentOS |
| ubuntu/trusty32 | `config.vm.box = "ubuntu/trusty32"`<br>`config.vm.box_url = "https://cloud-images.ubuntu.com/vagrant/trusty/current/trusty-server-cloudimg-i386-vagrant-disk1.box"` | Same publisher, from Canonical |
| geerlingguy/centos7 | `config.vm.box = "centos/7"`<br>`config.vm.box_url = "https://cloud.centos.org/centos/7/vagrant/x86_64/images/CentOS-7-x86_64-Vagrant-2004_01.VirtualBox.box"` | Another build, from CentOS |
| hashicorp/precise32 | `config.vm.box = "ubuntu/precise32"`<br>`config.vm.box_url = "https://cloud-images.ubuntu.com/vagrant/precise/current/precise-server-cloudimg-i386-vagrant-disk1.box"` | Another build, from Canonical |
| debian/buster64 | `config.vm.box = "cloud-image/debian-10"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/debian-10.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| debian/stretch64 | No replacement found | None found |
| generic/ubuntu1804 | `config.vm.box = "cloud-image/ubuntu-18.04"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/ubuntu-18.04.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| gusztavvargadr/windows-10 | `config.vm.box = "gusztavvargadr/windows-10"`<br>`config.vm.box_server_url = "https://registry.vagrant.gusztavvargadr.me"` | Same file, from gusztavvargadr/packer |
| generic/debian12 | `config.vm.box = "cloud-image/debian-12"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/debian-12.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| kalilinux/rolling | No replacement found | None found |
| ubuntu/precise64 | `config.vm.box = "ubuntu/precise64"`<br>`config.vm.box_url = "https://cloud-images.ubuntu.com/vagrant/precise/current/precise-server-cloudimg-amd64-vagrant-disk1.box"` | Same publisher, from Canonical |
| bento/ubuntu-14.04 | `config.vm.box = "cloud-image/ubuntu-14.04"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/ubuntu-14.04.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| generic/centos8 | `config.vm.box = "centos/8"`<br>`config.vm.box_url = "https://cloud.centos.org/centos/8/x86_64/images/CentOS-8-Vagrant-8.4.2105-20210603.0.x86_64.vagrant-virtualbox.box"` | Another build, from CentOS |
| almalinux/9 | `config.vm.box = "almalinux/9"`<br>`config.vm.box_server_url = "https://vagrant.almalinux.org"` | Same file, from AlmaLinux |
| archlinux/archlinux | `config.vm.box = "cloud-image/arch-linux"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/arch-linux.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| generic/debian11 | `config.vm.box = "cloud-image/debian-11"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/debian-11.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| almalinux/8 | `config.vm.box = "almalinux/8"`<br>`config.vm.box_server_url = "https://vagrant.almalinux.org"` | Same file, from AlmaLinux |
| centos/6 | `config.vm.box = "centos/6"`<br>`config.vm.box_url = "https://cloud.centos.org/centos/6/vagrant/x86_64/images/CentOS-6.box"` | Same publisher, from CentOS |
| bento/centos-7.2 | `config.vm.box = "centos/7"`<br>`config.vm.box_url = "https://cloud.centos.org/centos/7/vagrant/x86_64/images/CentOS-7-x86_64-Vagrant-2004_01.VirtualBox.box"` | Another build, from CentOS |
| generic/rhel8 | No replacement found | None found |
| bento/debian-12 | `config.vm.box = "cloud-image/debian-12"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/debian-12.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| rockylinux/9 | `config.vm.box = "rockylinux/9"`<br>`config.vm.box_url = "https://dl.rockylinux.org/pub/rocky/9/images/x86_64/Rocky-9-Vagrant-Vbox.latest.x86_64.vagrant.virtualbox.box"` | Same publisher, from Rocky Linux |
| bento/centos-8 | `config.vm.box = "centos/8"`<br>`config.vm.box_url = "https://cloud.centos.org/centos/8/x86_64/images/CentOS-8-Vagrant-8.4.2105-20210603.0.x86_64.vagrant-virtualbox.box"` | Another build, from CentOS |
| generic/rocky9 | `config.vm.box = "rockylinux/9"`<br>`config.vm.box_url = "https://dl.rockylinux.org/pub/rocky/9/images/x86_64/Rocky-9-Vagrant-Vbox.latest.x86_64.vagrant.virtualbox.box"` | Another build, from Rocky Linux |
| generic/centos7 | `config.vm.box = "centos/7"`<br>`config.vm.box_url = "https://cloud.centos.org/centos/7/vagrant/x86_64/images/CentOS-7-x86_64-Vagrant-2004_01.VirtualBox.box"` | Another build, from CentOS |
| scotch/box | No replacement found | None found |
| bento/centos-6.7 | `config.vm.box = "centos/6"`<br>`config.vm.box_url = "https://cloud.centos.org/centos/6/vagrant/x86_64/images/CentOS-6.box"` | Another build, from CentOS |
| laravel/homestead | No replacement found | None found |
| generic/debian10 | `config.vm.box = "cloud-image/debian-10"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/debian-10.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| rockylinux/8 | `config.vm.box = "rockylinux/8"`<br>`config.vm.box_url = "https://dl.rockylinux.org/pub/rocky/8/images/x86_64/Rocky-8-Vagrant-Vbox.latest.x86_64.box"` | Same file, from Rocky Linux |
| generic/centos9s | `config.vm.box = "centos/stream9"`<br>`config.vm.box_url = "https://cloud.centos.org/centos/9-stream/x86_64/images/CentOS-Stream-Vagrant-VirtualBox-9-latest.x86_64.vagrant-virtualbox.box"` | Another build, from CentOS |
| bento/rockylinux-9 | `config.vm.box = "rockylinux/9"`<br>`config.vm.box_url = "https://dl.rockylinux.org/pub/rocky/9/images/x86_64/Rocky-9-Vagrant-Vbox.latest.x86_64.vagrant.virtualbox.box"` | Another build, from Rocky Linux |
| centos/stream9 | `config.vm.box = "centos/stream9"`<br>`config.vm.box_url = "https://cloud.centos.org/centos/9-stream/x86_64/images/CentOS-Stream-Vagrant-VirtualBox-9-latest.x86_64.vagrant-virtualbox.box"` | Same publisher, from CentOS |
| debian/trixie64 | `config.vm.box = "cloud-image/debian-13"`<br>`config.vm.box_url = "https://alchemy-solutions.github.io/vagrant-cloud-images/boxes/debian-13.json"` | Another build, from alchemy-solutions/vagrant-cloud-images |
| centos/stream8 | `config.vm.box = "centos/stream8"`<br>`config.vm.box_url = "https://cloud.centos.org/centos/8-stream/x86_64/images/CentOS-Stream-Vagrant-8-latest.x86_64.vagrant-virtualbox.box"` | Same publisher, from CentOS |
| generic/rocky8 | `config.vm.box = "rockylinux/8"`<br>`config.vm.box_url = "https://dl.rockylinux.org/pub/rocky/8/images/x86_64/Rocky-8-Vagrant-Vbox.latest.x86_64.box"` | Another build, from Rocky Linux |
| almalinux/10 | `config.vm.box = "almalinux/10"`<br>`config.vm.box_server_url = "https://vagrant.almalinux.org"` | Same file, from AlmaLinux |

"Same file": the SHA-256 sum equals the one of the newest version in HashiCorp's registry on 23 December 2026. AlmaLinux's server also has newer versions, and Vagrant takes the newest. "Another build": the same system from another publisher, so user, packages, disk size, guest additions and shared folders can differ.

The `cloud-image/…` boxes switch off the `/vagrant` folder that Vagrant shares by default. If you need it, add `config.vm.synced_folder ".", "/vagrant"`. We did not test it in a running machine: with VirtualBox, sharing needs guest additions in the box.

Old boxes are old systems, and many no longer get standard security updates, such as Ubuntu 14.04 and CentOS 7. Use them only for machines that are not reachable from the internet. Files under `current/` or with `latest` in the name change over time, so they may not be the build of a version that you pinned.

## What is here

- `data/boxes.json`: the table, with more choices and sources
- `data/registry-2026-12-23.json`: what HashiCorp's registry said about these boxes on 23 December 2026 (newest version, providers, checksums)
- `data/results.json`, `data/checks.json`, `data/same-file.json`, `data/box-folders.json`: the checks
- `data/dayof/`: how the registry answers. A job is set to ask every three hours until 14 January 2027, but GitHub can start it late or skip it
- `repro/`: the runs with the real Vagrant, the stand-in servers, and what we expected before the first run (later changes are listed in `repro/expect.json`)

Something wrong or missing? Open an issue in this repository.

MIT license. Not affiliated with HashiCorp or with the publishers named here.
