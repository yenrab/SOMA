# How to set up a machine to run SOMA's tests (Linux)

This document sets up one Linux computer to run all of SOMA's tests:

1. the **hosted tests** (`silica test src`), which run SOMA's modules as ordinary Linux programs, against
   a simulated network;
2. the **raw-VM tests** (`raw_vm/`), which boot SOMA with no operating system in a QEMU/KVM virtual
   machine;
3. the **tests against Linux Homa**, where SOMA in the raw VM and the Linux kernel's Homa, in a second
   virtual machine, call each other over a virtual Ethernet bridge.

Each part needs the parts before it. The machine the tests were developed on is described in the
README ("The experiment"): an HP EliteDesk 705 G5 (AMD Ryzen 5 PRO 3400G) running Ubuntu 24.04.3.

> **How these steps were written.** They are assembled from that machine as it stands: its packages,
> its builds, and the `homa` VM's kernel, module and settings, read on 2026-12-16. They have not been
> replayed on a fresh machine. Where a step's exact original command is not known, the document says
> so.

## What the machine needs

| Need | Why |
|------|-----|
| An x86-64 processor with hardware virtualization (AMD-V or Intel VT-x), turned on in the firmware | KVM, for both virtual machines |
| Ubuntu 24.04 (or another Linux with KVM, LXD and the same packages) | the packages named below |
| About 8 GB of memory or more; 13 GB was used | the compiler builds (several GB each), the `homa` VM (4 GB), the raw VM (512 MB) |
| About 20 GB of free disk | the compiler fork and its builds, the `homa` VM's image |
| `sudo` | packages, the KVM group, the tap device |

Check virtualization:

```bash
grep -c -E 'svm|vmx' /proc/cpuinfo      # more than 0
```

## 1. Packages

```bash
sudo apt update
sudo apt install build-essential clang git make python3 perl \
                 qemu-system-x86 ovmf tcpdump
sudo usermod -aG kvm "$USER"            # then log out and in again
ls -l /dev/kvm                          # crw-rw---- root kvm; `id -nG` lists kvm
```

The versions the tests ran with: clang 18.1.3, GNU binutils 2.42, GNU Make 4.3, QEMU 8.2.2, OVMF 2024.02,
Python 3.12.3, tcpdump 4.99.4. The raw VM's firmware is `/usr/share/OVMF/OVMF_CODE_4M.fd` with a copy of
`/usr/share/OVMF/OVMF_VARS_4M.fd` (the `ovmf` package installs both).

## 2. The `silica` command

The tests are built with the `silica` command, from
[silica-cli](https://github.com/Silica-Language-and-Compiler/silica-cli). Install it as that
repository's README says; it lives in `~/.silica/bin`. It downloads a published compiler, but these tests
use the fork's compilers instead (next step), named through `SILICA_COMPILER`.

Two settings keep it from updating itself or the compiler while the tests run; every command below uses
them:

```bash
export PATH="$HOME/.silica/bin:$PATH" SILICA_SKIP_UPDATE_CHECK=1 SILICA_SKIP_CLI_UPDATE=1
```

## 3. The compiler fork

SOMA is built with [yenrab/silica-for-homa](https://github.com/yenrab/silica-for-homa), a fork of the
Silica compiler. Two compilers are built from it: `linux_x86_64` (the hosted tests) and `x86_64-pc_uefi`
(the raw VM). The scripts expect the fork in `~/silica-for-homa`; set `FORK` to use another place.

```bash
git clone https://github.com/yenrab/silica-for-homa.git ~/silica-for-homa
cd ~/silica-for-homa/compiler/src

# The Linux compiler, built by a published Linux compiler from the fork's binaries/ (about 25 minutes)
make build TARGET=linux_x86_64 \
     SILICA_COMPILER=$HOME/silica-for-homa/binaries/silica-999918-linux-x86_64 \
     JOBS=3 INSTALL_SELFHOST=0 SILICA_RAM_PROFILE=0 SILICA_PROGRESS=off SILICA_TARGET_PROMPT=0

# The raw x86-64 compiler, built by the Linux compiler just built (about 15 to 40 minutes)
make build TARGET=x86_64-pc_uefi \
     SILICA_COMPILER=$HOME/silica-for-homa/compiler/build/linux_x86_64/silica-compiler \
     JOBS=3 INSTALL_SELFHOST=0 SILICA_RAM_PROFILE=0 SILICA_PROGRESS=off SILICA_TARGET_PROMPT=0
```

The results are `compiler/build/linux_x86_64/silica-compiler` and
`compiler/build/x86_64-pc_uefi/silica-compiler`. `JOBS=3` keeps the builds within 8 to 13 GB of memory;
raise it on a larger machine. `INSTALL_SELFHOST=0` leaves the fork's `binaries/` untouched.

## 4. SOMA, and the hosted tests

```bash
git clone https://github.com/yenrab/SOMA.git ~/SOMA
cd ~/SOMA
SILICA_COMPILER=$HOME/silica-for-homa/compiler/build/linux_x86_64/silica-compiler silica test src
```

Expect `7 passed, 0 failed`.

## 5. The raw VM

The raw-VM programs are built with the `x86_64-pc_uefi` compiler into a UEFI image and booted in QEMU by
[`raw_vm/tools/build_raw.sh`](../raw_vm/tools/build_raw.sh) (it uses the fork's
`board/tools/build_image.sh` and `run_in_qemu.sh`). The first test needs no second machine: the driver,
on QEMU's own user network, asks QEMU's gateway for its Ethernet address, is killed and restarted by its
supervisor, and asks again.

```bash
cd ~/SOMA
raw_vm/tools/build_raw.sh device_vnet_arp 60
```

Expect:

```
link up: 52:54:00:5a:00:01
arp reply: 10.0.2.2 is 52:55:0a:00:02:02
link down: :device_restarted
link up: 52:54:00:5a:00:01
arp reply: 10.0.2.2 is 52:55:0a:00:02:02
```

then the exit marker with status 0. The FailureReporter's report of the killed worker,
`(:explicit, :killed)`, on standard error is expected.

## 6. The Linux peer: an LXD virtual machine running Linux Homa

Linux Homa is a kernel module, so it runs in a virtual machine, not a container. The tests use an LXD VM
named `homa` on LXD's bridge `lxdbr0`.

### 6.1 LXD and its bridge

```bash
sudo snap install lxd                   # the tests used LXD 5.21.11 LTS
sudo usermod -aG lxd "$USER"            # then log out and in again
lxd init --auto                         # a default storage pool and the bridge lxdbr0
```

**The addresses are fixed in the tests.** The bridge is `10.195.214.1/24`, the `homa` VM
`10.195.214.165`, and SOMA's raw VM `10.195.214.250`. `lxd init --auto` picks a random subnet, so either
give the bridge the tests' subnet:

```bash
lxc network set lxdbr0 ipv4.address 10.195.214.1/24
```

or change the addresses where they are written: `my_ip()` and `linux_ip()` in
`raw_vm/device_homa_linux/device_homa_linux.silica`, `my_ip()` in
`raw_vm/device_homa_linux_server/device_homa_linux_server.silica`, and `10.195.214.250` in
`raw_vm/run_with_linux_client.sh`.

### 6.2 The `homa` VM

```bash
lxc launch ubuntu:24.04 homa --vm \
    -c limits.cpu=4 -c limits.memory=4GiB -c security.secureboot=false
lxc config device override homa eth0 ipv4.address=10.195.214.165
lxc restart homa
```

Secure Boot is off so the unsigned Homa module loads. The fixed address is what the tests call; check it
with `lxc list homa`.

Inside the VM, a kernel recent enough for HomaModule (the tests used Ubuntu's hardware-enablement kernel,
`7.0.0-44-generic`), the build tools and the module:

```bash
lxc exec homa -- bash -c 'apt update && apt install -y linux-generic-hwe-24.04 build-essential git tcpdump'
lxc restart homa                        # boots the new kernel
lxc exec homa -- uname -r               # 7.0.0-44-generic, or the HWE kernel of the day
lxc exec homa -- apt install -y "linux-headers-$(lxc exec homa -- uname -r)"   # if not already there
```

HomaModule, at the commit the tests used, with one local change: it switches to the `recvmsg` interface
of kernels from 7.0 (the code tests for 7.1), and without it the module does not work on 7.0:

```bash
lxc exec homa -- bash -c '
  cd /root &&
  git clone https://github.com/PlatformLab/HomaModule.git &&
  cd HomaModule &&
  git checkout 10762bb &&
  sed -i "s/LINUX_VERSION_CODE < KERNEL_VERSION(7, 1, 0)/LINUX_VERSION_CODE < KERNEL_VERSION(7, 0, 0)/" homa_plumbing.c &&
  make &&
  make -C util'
```

The change is three lines (`git diff` shows `KERNEL_VERSION(7, 1, 0)` turned into `KERNEL_VERSION(7, 0, 0)`
three times). A later HomaModule may not need it, or may need another.

Load the module. It is loaded by hand, not installed, so **load it again after every boot of the VM**:

```bash
lxc exec homa -- insmod /root/HomaModule/homa.ko
lxc exec homa -- bash -c 'lsmod | grep homa'
```

The two programs the tests use are `/root/HomaModule/util/server` (answers each request with as many bytes
as the request's second 32-bit word asks for) and `/root/HomaModule/util/homa_test` (its `rtt` test sends
requests of a given length and checks each response's length).

### 6.3 The tap device

SOMA's raw VM joins the bridge through a tap device, `silica0`, which only root can create. It does not
survive a reboot of the host: create it again after each one.

```bash
sudo ip tuntap add dev silica0 mode tap user "$USER"
sudo ip link set silica0 master lxdbr0 up
ip -br link show silica0                # NO-CARRIER until QEMU opens it
```

## 7. The tests against Linux Homa

**SOMA calls Linux.** Start Linux's test server, then the raw client:

```bash
lxc exec homa -- bash -c 'cd /root/HomaModule/util && (nohup ./server --port 4000 > /tmp/server.log 2>&1 &)'
cd ~/SOMA
raw_vm/tools/build_raw.sh device_homa_linux 60
lxc exec homa -- pkill -x server
```

Expect `response 1: 100 bytes`, `response 2: 100000 bytes` and exit status 0.

**Linux calls SOMA.** Build the server image without running it (a timeout of 0), then
[`raw_vm/run_with_linux_client.sh`](../raw_vm/run_with_linux_client.sh) boots it, waits for `serving`, and
runs `homa_test` in the `homa` VM: 20 calls of 100 bytes and 20 of 100,000 bytes, each after 10 warm-up
calls.

```bash
raw_vm/tools/build_raw.sh device_homa_linux_server 0
raw_vm/run_with_linux_client.sh /tmp/device_homa_linux_server.efi 20 180
```

Expect `0 errors` for both sizes, and from the raw VM
`requests: 30 of 100 bytes, 30 of 100000 bytes, 0 others`. The server exits two seconds after its 60th
request, so give it exactly that run.

**A packet capture.** [`raw_vm/tools/capture_client.sh`](../raw_vm/tools/capture_client.sh) runs the client
test with tcpdump in the `homa` VM and copies the capture out;
[`raw_vm/tools/decode_pcap.py`](../raw_vm/tools/decode_pcap.py) lists and counts its Homa packets:

```bash
PCAP=/tmp/soma.pcap raw_vm/tools/capture_client.sh 60
python3 -I raw_vm/tools/decode_pcap.py /tmp/soma.pcap 40
```

## 8. The compiler's own trials on the raw target (optional)

The fork runs its trial suites on `x86_64-pc_uefi` in the same QEMU/KVM setup. The pack's own suite:

```bash
cd ~/silica-for-homa
python3 compiler/src/emitter/x86_64-pc_uefi/board/tools/run_suite.py trials/platform_conformance_addition
```

and chosen suites of the tree through `make integrate`. Name the suites: the whole tree takes hours.

```bash
cd ~/silica-for-homa/trials
make integrate TRIAL_TARGET=x86_64-pc_uefi SILICA_BOARD_EMULATOR=qemu \
     BOARD_SILICA_COMPILER=$HOME/silica-for-homa/compiler/build/x86_64-pc_uefi/silica-compiler \
     SILICA_TARGET_PROMPT=0 JOBS=3 \
     TRIAL_SUITES="supervisors_addition actor_registration_addition actors_addition timers_addition"
```

A `make integrate` run on Linux repoints the fork's `binaries/silica-compiler` link at the Linux binary in
the working tree; leave that change uncommitted.

## After a reboot

| What | Again after |
|------|-------------|
| `sudo ip tuntap add dev silica0 ...` and `sudo ip link set silica0 master lxdbr0 up` | every host reboot |
| `lxc exec homa -- insmod /root/HomaModule/homa.ko` | every boot of the `homa` VM |
| `lxc start homa` | a host reboot, if the VM does not start by itself |
