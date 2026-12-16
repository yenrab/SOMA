# SOMA

HOMA implementation of Silica x86-64 raw (no OS). The Silica extension is named `extension-homa`.

> [!IMPORTANT]
> **Cryptography: what this extension uses, and where**
>
> - **[Cryptography](contract/cryptography.md)**: every algorithm, protocol, key and certificate.
> - **[Cryptographic bill of materials (CBOM)](contract/cbom.cdx.json)**: the same facts in machine-readable form (CycloneDX 1.6).

## Purpose

SOMA is an experiment, and a first approach to running Silica **raw on x86-64 hardware**: a Silica
program that boots as a UEFI application and owns the whole machine, with no operating system under
it. It is the first program for the `x86_64-pc_uefi` compiler target, built in the
[silica-for-homa](https://github.com/yenrab/silica-for-homa) fork of the Silica compiler.

A Silica implementation of Homa was chosen because it is a good indicator of how hard that is. To
carry Homa, a raw program must:

- find and drive a network card itself, from PCI discovery to DMA rings;
- answer ARP and build IPv4 packets with no network stack beneath it;
- interoperate, byte for byte and timing rule for timing rule, with an independent and mature
  implementation: the Linux kernel's;
- keep many actors (the driver, the transport, the applications) working at once.

The measure of success is a SOMA program running raw in a virtual machine that talks Homa correctly
with Linux's own Homa.

## Compiler

SOMA is built with a fork of the Silica compiler: **[yenrab/silica-for-homa](https://github.com/yenrab/silica-for-homa)**, branch
[`x86_64-pc_uefi-target-sheet`](https://github.com/yenrab/silica-for-homa/tree/x86_64-pc_uefi-target-sheet). The fork adds the raw x86-64 target,
[`x86_64-pc_uefi`](https://github.com/yenrab/silica-for-homa/tree/x86_64-pc_uefi-target-sheet/compiler/src/emitter/x86_64-pc_uefi) (its emitter, its board runtime in x86-64 assembly, and the tools that
build a UEFI image and run it in QEMU), and the `:device` supervisor child flavor the driver uses.
The hosted tests under `src/` build with the fork's `linux_x86_64` compiler as well.

What this work found about the compiler, its runtime and its tools (defects, costly behaviour, and the raw
pack's bugs found and fixed) is in the fork:
[SOMA findings](https://github.com/yenrab/silica-for-homa/blob/main/compiler/design_documents/soma_findings.md).

## Homa

[Homa](https://arxiv.org/abs/1803.09615) is a transport protocol for datacenter networks, designed by
Behnam Montazeri, Yilong Li, Mohammad Alizadeh and John Ousterhout at Stanford. It is built for
remote procedure calls, where most messages are short and latency matters more than anything else.
Where TCP is a byte stream driven by the sender, Homa is message based and driven by the receiver:

- A sender transmits the first part of a message (about one round trip's worth of bytes) at once,
  without waiting.
- The receiver grants the rest, choosing which messages to grant by Shortest Remaining Processing
  Time, so short messages finish first, and it allows a few to proceed at once (overcommitment).
- Packets carry priorities that switches honour, so short messages pass long ones in the queues.
- There are no connections; each RPC is a request message and a response message.

Its stated purpose is low tail latency for short messages under heavy load, where TCP's queueing
delays dominate. Homa runs directly on IP (protocol 146), not over UDP or TCP.

Published work:

- B. Montazeri, Y. Li, M. Alizadeh, J. Ousterhout, "Homa: A Receiver-Driven Low-Latency Transport
  Protocol Using Network Priorities", ACM SIGCOMM 2018.
  [arXiv:1803.09615](https://arxiv.org/abs/1803.09615) ·
  [ACM Digital Library](https://dl.acm.org/doi/10.1145/3230543.3230564)
- J. Ousterhout, "A Linux Kernel Implementation of the Homa Transport Protocol", USENIX ATC 2021.
  [USENIX](https://www.usenix.org/conference/atc21/presentation/ousterhout)
- J. Ousterhout, "It's Time to Replace TCP in the Datacenter", 2022.
  [arXiv:2210.00714](https://arxiv.org/abs/2210.00714)
- The Linux implementation: [PlatformLab/HomaModule](https://github.com/PlatformLab/HomaModule).

SOMA implements Homa in Silica, with the wire format of the Linux implementation. There is no C
code in it and it uses no FFI: the network card is reached only through Silica's device prims
(`map_device`, `peek`, `poke`) inside a supervised `:device` actor.

## The `:device` flavor

SOMA's network driver runs as a **`:device` child** of the application's supervisor. `:device` is a value
of the `flavor` field of a supervisor child spec, beside `:plain` (an ordinary actor) and `:dangerous`
(an actor that calls C through FFI). It marks the child as a **device worker**: an actor that drives
hardware itself, in Silica, with `map_device`, `peek` and `poke`. The flavor was added in the
[silica-for-homa](https://github.com/yenrab/silica-for-homa/blob/main/README.md) fork for this work.

A device worker needs it because a restart does not reset the hardware. A crashed worker can leave a
card half set up, with stale rings or an interrupt still armed, and starting the actor again from its
initial state does not undo that. So for a `:device` child:

- **`:recover` comes first, every time.** On the first start and on every restart, the supervisor puts
  `:recover` in the child's mailbox before any client can reach it. The worker resets its device there and
  sets it up from nothing.
- **Its device memory is released when it ends.** Each device window belongs to the first actor that maps
  it, and no other actor may map it meanwhile. When the worker ends, for any reason, its windows are freed,
  so the restarted worker can map the same device again.
- **It is in the device registry.** Clients reach it by name with `cast_device_registered`.
- **Its interrupts come to it.** On the raw x86-64 target, a PCI function's interrupt arrives as an `:irq`
  message to the actor that owns that function, its driver.

The compiler checks that the child's id begins with `:device_` (E2233), that its behaviour is cast-only
(E2095), and that its message type includes `:recover` (E2094).

The driver's child spec, from the raw-VM programs (`add_nic` in
[`raw_vm/device_homa_linux`](raw_vm/device_homa_linux/device_homa_linux.silica)):

```silica
call_supervisor(sup, {
    op: :add_child,
    child: {
        id: :device_virtio_net,
        agent_type: :worker,
        initial_state: device_virtio_net@idle(),
        behavior: device_virtio_net@worker,
        restart: :permanent,
        shutdown: 0,
        flavor: :device, state_policy: state_policy(:keep_state_area)
    }
} impl SupervisorMessage {})
```

and its behaviour, in [`src/device_virtio_net.silica`](src/device_virtio_net.silica), takes
`:recover | :irq | (:send, string)`. On `:recover` it calls `bring_up()`: it resets the virtio card,
negotiates its features, builds its receive and transmit rings and programs its MSI-X interrupt.

`:device` children are the intended way to write a driver in Silica, as an alternative to a `:dangerous`
(FFI) child. That is guidance, not a rule the compiler enforces.

Where it is specified, in the fork:

- [Silica language specification](https://github.com/yenrab/silica-for-homa/blob/main/compiler/design_documents/silica-specification.md), §15.4.13.2,
  "Device children": the rules, an example, and where the compiler and runtime implement them;
- [Device actor specification](https://github.com/yenrab/silica-for-homa/blob/main/compiler/design_documents/silica_device_actor_specification.md),
  [§8 Supervision](https://github.com/yenrab/silica-for-homa/blob/main/compiler/design_documents/silica_device_actor_specification.md#8-supervision) and
  [§9 Runtime IRQ contract](https://github.com/yenrab/silica-for-homa/blob/main/compiler/design_documents/silica_device_actor_specification.md#9-runtime-irq-contract);
- the `flavor` field's documentation in [`compiler/stdlib/Supervisor.silica`](https://github.com/yenrab/silica-for-homa/blob/main/compiler/stdlib/Supervisor.silica).

The flavor works fully on the fork's `linux_x86_64` and `x86_64-pc_uefi` targets (`:recover` and the
device registry), and window release and `:irq` delivery are in the `x86_64-pc_uefi` pack. The other
emitters treat `:device` as `:plain` for now.

## The experiment

```
 nix (Ubuntu 24.04.3, AMD Ryzen 5 PRO 3400G)
 ├─ QEMU/KVM virtual machine: SOMA, raw          ├─ LXD virtual machine "homa"
 │   x86_64-pc_uefi UEFI application             │   Ubuntu 24.04.5, kernel 7.0.0-44
 │   virtio-net card, MAC 52:54:00:5a:00:01       │   HomaModule (the Linux kernel's Homa)
 │   10.195.214.250                              │   HomaModule util/server, util/homa_test
 │        │ tap silica0                           │   10.195.214.165
 └────────┴──────────── bridge lxdbr0 (10.195.214.1/24) ────────┘
```

> **To run the tests yourself:** [How to set up a machine to run SOMA's tests (Linux)](docs/setup_test_machine_linux.md)
> covers the packages, the compiler fork's builds, the `homa` VM with Linux Homa, the tap device, and the
> commands for every test.

Two programs run raw in QEMU (both in [`raw_vm/`](raw_vm)), and each is checked against Linux:

| Test | SOMA side (raw, in QEMU) | Linux side (in the LXD VM `homa`) | Result (2026-12-16) |
|------|--------------------------|-----------------------------------|---------------------|
| [`device_homa_linux`](raw_vm/device_homa_linux) | Homa client: a 100-byte call, then a 100000-byte call; it checks each response's length and keeps none of its bytes | HomaModule's `util/server` on port 4000 | Both responses whole; exit 0 |
| [`device_homa_linux_server`](raw_vm/device_homa_linux_server) | Homa server: echoes each request on port 4000, collecting its bytes with `homa_collect` | HomaModule's `util/homa_test` `rtt`: 30 calls of 100 bytes, then 30 of 100000 (10 warm-up calls in each) | All 60 answered, no errors from `homa_test` |
| [`device_vnet_arp`](raw_vm/device_vnet_arp) | The driver alone, killed and restarted by its supervisor | QEMU's user network | ARP answered before and after the restart |

Captures taken in the `homa` VM show ARP, then DATA, GRANT, RESEND, BUSY, CUTOFFS, NEED_ACK and ACK
packets exchanged between the two implementations, in both directions.

Timing, from `homa_test` calling SOMA (round trip over 20 calls, nix otherwise idle):

| Message each way | First runs (2026-12-16, morning) | Now: min | Now: mean |
|------------------|----------------------------------|----------|-----------|
| 100 bytes | 1.4 ms | 0.18 ms | 0.23 to 0.26 ms |
| 1,000 bytes | | 0.41 ms | 0.74 to 0.87 ms |
| 10,000 bytes | | 3.5 ms | 8.7 to 9.0 ms |
| 30,000 bytes | | 14 to 16 ms | 27 to 32 ms |
| 100,000 bytes | about 120 ms | about 76 ms | 77 to 87 ms |

What changed between the first runs and now:
- **Idle cores halt.** The raw runtime's idle cores, and its threads waiting in `poll`, `select` and
  `usleep`, used to spin. An idle SOMA server now costs about 7% of one host core, down from 199%.
- **The card interrupts.** The driver used to poll the card every millisecond. The card now signals
  with MSI-X, and the pack casts `:irq` to the driver's worker.
- **Byte strings are built in linear time.** `homa_bytes@zeros` and the driver's frame copy used to
  take time quadratic in a message's size. A 100 KB request body took about 9 ms to build, and other
  actors waited meanwhile.
- **The DMA area is ordinary write-back memory.** It was mapped uncacheable; PCI DMA is
  cache-coherent on x86. Moving a 1,500-byte frame now takes about 18 µs each way, down from 40 µs to
  write and 82 µs to read.
- **The node is a conduit.** It hands each received packet's bytes to the application as they
  arrive and keeps none of them, as Linux Homa does; the application keeps them or not
  (`homa_collect` reassembles for one that wants whole messages).

Where the remaining time goes, as measured so far:
- **The cost grows faster than the message.** The minimums fit 0.35 ms per KB plus 0.004 ms per KB²,
  and every call pays it, not only the first.
- **Silica copies an actor's whole state after every message it handles,** about 0.56 ns per byte of
  state (measured hosted on Linux: 2.4 µs per message with an empty state, 58 µs with 100 KB). An
  actor that holds a message's bytes pays that on each of its messages, so its cost per message grows
  with the message's size. The sending node must hold its outgoing message until the peer is done with
  it (Homa resends from it), and an application that keeps a whole message holds that. This is the
  runtime's behaviour and is left as it is.
- **Receiving costs about 470 µs per packet** on the client during a 100 KB response, much more than
  the state copying accounts for. Where that time goes (the driver, the frontend, the node's decoding
  and grant scheduling, the application) is not yet measured.

[`raw_vm/run_with_linux_client.sh`](raw_vm/run_with_linux_client.sh) starts the raw VM, waits for
it to say `serving`, runs `homa_test` from the `homa` VM and reports its errors and timings.

### QEMU and its host software

The raw VM runs on nix, under these packages from Ubuntu 24.04:

| Component | Version | Use |
|-----------|---------|-----|
| QEMU (`qemu-system-x86`, `qemu-system-common`) | 8.2.2 (Debian 1:8.2.2+ds-0ubuntu1.20) | The virtual machine |
| KVM (`kvm`, `kvm_amd` kernel modules) | in kernel 6.8.0-88 | Hardware virtualization; user `lee` is in group `kvm` |
| OVMF (`ovmf`) | 2024.02-2ubuntu0.10 | The UEFI firmware; `OVMF_CODE_4M.fd` and a copy of `OVMF_VARS_4M.fd`, without Secure Boot |
| clang | 18.1.3 | Assembles the compiler's output and the pack's runtime (used only as an assembler) |
| GNU binutils (`ld`, `objcopy`) | 2.42 | Links the image with `-nostdlib` and turns it into a PE32+ UEFI application |
| tcpdump | 4.99.4 | Packet captures |

The QEMU command ([`board/tools/run_in_qemu.sh`](https://github.com/yenrab/silica-for-homa/tree/x86_64-pc_uefi-target-sheet/compiler/src/emitter/x86_64-pc_uefi/board/tools/run_in_qemu.sh) of the fork's `x86_64-pc_uefi` pack):

```bash
qemu-system-x86_64 -machine q35 -accel kvm -cpu host -m 512 -smp 2 \
  -display none -serial stdio -serial file:<stderr file> -monitor none -no-reboot \
  -netdev tap,id=n0,ifname=silica0,script=no,downscript=no \
  -device virtio-net-pci,disable-legacy=on,netdev=n0,mac=52:54:00:5a:00:01,romfile= \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
  -drive if=pflash,format=raw,file=<copy of OVMF_VARS_4M.fd> \
  -drive format=raw,file=fat:rw:<folder holding EFI/BOOT/BOOTX64.EFI> \
  -device isa-debug-exit,iobase=0xf4,iosize=0x04
```

- Machine `q35` (PCI Express), with the host's CPU model passed through and 2 virtual cores.
- The network card is a **modern-only virtio-net** (virtio 1.2 PCI transport, `disable-legacy=on`),
  with no option ROM. SOMA's driver ([`src/device_virtio_net.silica`](src/device_virtio_net.silica))
  is written against it.
- The program boots as `EFI/BOOT/BOOTX64.EFI` from a virtual FAT disk.
- COM1 is the program's standard output and COM2 its standard error.
- The `isa-debug-exit` device lets the program end QEMU with its exit status.
- The tap device `silica0` is joined to the bridge `lxdbr0`, the same Ethernet segment as the `homa`
  VM. It was created by root:

  ```bash
  sudo ip tuntap add dev silica0 mode tap user lee
  sudo ip link set silica0 master lxdbr0 up
  ```

The raw image is built by the [fork](https://github.com/yenrab/silica-for-homa/tree/x86_64-pc_uefi-target-sheet)'s compiler, `compiler/build/x86_64-pc_uefi/silica-compiler`,
and the pack's [`board/tools/build_image.sh`](https://github.com/yenrab/silica-for-homa/tree/x86_64-pc_uefi-target-sheet/compiler/src/emitter/x86_64-pc_uefi/board/tools/build_image.sh). The pack's
runtime is x86-64 assembly: it provides the processor setup, the page tables, the scheduler for
every core and the device windows. The Silica runtime was written for Linux, so it calls C-library
functions such as `memset` and `pthread_create` and makes a few Linux system calls. The pack answers
those calls itself, with assembly functions of the same names, so no C library, C startup code or C
source goes into the image.

### The Linux host, and where the Homa tools run

**nix**, the QEMU host, runs **Ubuntu 24.04.3 LTS** with kernel **6.8.0-88-generic**, headless. It
runs both virtual machines; nothing Homa-related runs on nix itself.

The Linux side of every test runs in **`homa`**, an **LXD 5.21.11 LTS** virtual machine (not a
container, because Homa is a kernel module) on the same host:

| | |
|---|---|
| Image | Ubuntu 24.04 LTS amd64 (release 20261213); now Ubuntu 24.04.5 LTS |
| Kernel | 7.0.0-44-generic (the Ubuntu hardware-enablement kernel) |
| Resources | 4 virtual CPUs, 4 GiB of memory; Secure Boot off, so the unsigned module loads |
| Network | `enp5s0`, 10.195.214.165/24 on `lxdbr0`, MAC 00:16:3e:13:ff:c8 |
| Homa | [HomaModule](https://github.com/PlatformLab/HomaModule) at commit `10762bb` (2026-12-11), built with gcc 13.3.0 and loaded as the `homa` kernel module. One local change in `homa_plumbing.c` (3 lines) fixes a version check in `recvmsg` for the 7.0 kernel |
| Test tools | HomaModule's own `util/server` (answers each request with as many bytes as the request's second 32-bit word asks for) and `util/homa_test` (its `rtt` test sends requests of a given length and checks each response's length), in `/root/HomaModule/util` |

The tools are driven from nix with `lxc exec homa -- ...`. They are Linux's own programs, unchanged,
written in C and C++ by the Homa authors. SOMA's code exists only in the raw VM.

### Hardware

| | |
|---|---|
| Computer | HP EliteDesk 705 G5 SFF (board 8617, BIOS R06 Ver. 02.20.00) |
| Processor | AMD Ryzen 5 PRO 3400G with Radeon Vega Graphics: 1 socket, 4 cores, 8 threads, 1.4 to 3.7 GHz; AMD-V (SVM) virtualization; invariant TSC (`constant_tsc`, `nonstop_tsc`), which the raw runtime uses as its clock |
| Caches | L1 data 128 KiB (4 × 32 KiB), L2 2 MiB (4 × 512 KiB), L3 4 MiB |
| Memory | 13 GiB visible to Linux, with 8 GiB of swap |
| Storage | KIOXIA KXG60ZNV512G NVMe SSD, 512 GB |
| Network | Realtek RTL8111/8168 PCI Express gigabit Ethernet (`enp5s0f0`), the host's link to the LAN. The experiment's traffic never reaches it: both VMs meet on the software bridge `lxdbr0` |
| Graphics | AMD Radeon Vega (Picasso/Raven 2), integrated; unused (the host is headless) |

The raw program sees none of this hardware directly: it sees QEMU's q35 machine, two virtual cores
of the Ryzen (through KVM), 512 MiB of memory and the virtio-net card.

## The modules

| Module | What it is |
|--------|------------|
| `homa_node`, `homa_api` | A host's Homa transport (an actor) and what applications send it: RPCs with unscheduled and granted sending, SRPT grants with overcommitment, SRPT pacing, loss recovery |
| `homa_grant`, `homa_incoming`, `homa_outgoing` | The pure protocol logic: the grant scheduler, which bytes of a message have come, what to send next |
| `homa_collect` | Whole messages for an application that wants them: the node hands received bytes to the application as they arrive and keeps none, as Linux Homa does |
| `homa_wire` | Homa packets, byte for byte as Linux `homa_wire.h` lays them out |
| `homa_ipv4`, `homa_arp`, `homa_eth` | IPv4 (with its checksum), ARP and Ethernet frames |
| `homa_nic` | The frame-device contract: the actor messages every network device speaks |
| `homa_nic_sim` | A simulated Ethernet switch: many hosts in one program, deterministic loss, delay and reordering, packet capture |
| `homa_pcap`, `homa_bytes` | pcap files for Wireshark and tcpdump; integers in byte strings |
| `device_virtio_net` | The virtio-net driver for the raw VM: a supervised frontend speaking `homa_nic`, and a `:device` worker that owns the card and is set up again on every restart. Packaged but not exported (not in `[modules].exports`): it builds only for the fork's raw target |

[SPEC.md](SPEC.md) specifies the released modules and their functions.

## Layout

| Path | What it is |
|------|------------|
| [`silica.bom`](silica.bom) | The bill of materials |
| [`SPEC.md`](SPEC.md) | The specification; it ships in the release |
| [`src/`](src) | The modules (`homa_*.silica`, `device_virtio_net.silica`) and their tests (`*_test.silica`, not shipped) |
| [`docs/setup_test_machine_linux.md`](docs/setup_test_machine_linux.md) | How to set up a Linux machine to run every test: hosted, raw VM, and against Linux Homa |
| [`raw_vm/`](raw_vm) | The programs that run raw in QEMU, with their expected output, and the runner for the Linux tests |
| [`raw_vm/tools/`](raw_vm/tools) | `build_raw.sh` (build a raw-VM program and run it in QEMU), `capture_client.sh` (the client test with a capture in the `homa` VM), `decode_pcap.py` (list and count a capture's Homa packets) |
| [`templates/`](templates) | Sources of the generated files (below) |
| [`examples/sim_capture/`](examples/sim_capture) | Two hosts on the simulated switch, with a packet capture |
| [`tools/expand_types.py`](tools/expand_types.py) | Generates files from `templates/` |
| [`tools/extract_pcap.sh`](tools/extract_pcap.sh) | Turns the switch's printed capture into a `.pcap` file |
| [`tools/package.sh`](tools/package.sh), [`tools/check_cbom.py`](tools/check_cbom.py) | Release packaging and the CBOM check |
| [`contract/`](contract) | The CBOM; the extension uses no cryptography |

## Develop

```bash
silica test src                  # every *_test.silica under src/
tools/package.sh                 # dist/extension-homa.zip, as the release builds it
python3 -I tools/check_cbom.py   # the CBOM is well formed and agrees with the source

cd examples/sim_capture          # the example, against the zip, as a user would run it
silica install ../../dist/extension-homa.zip
silica run . | ../../tools/extract_pcap.sh > capture.pcap
tcpdump -nn -e -v -r capture.pcap
```

The programs in `raw_vm/` are not built by CI: they need the [fork](https://github.com/yenrab/silica-for-homa/tree/x86_64-pc_uefi-target-sheet)'s `x86_64-pc_uefi` compiler, QEMU
with KVM, and for the Linux tests the `homa` VM and the tap device.

### Generated files

Silica has no type aliases, so an actor's state and message types are written out in full
wherever they appear. The longest of these files are written with placeholders such as `«HS»`
under `templates/` and expanded by `tools/expand_types.py` into `src/` and `examples/`. A
generated file says so on its first line: edit the template, then run

```bash
python3 -I tools/expand_types.py
```

CI fails when a generated file differs from its template.

## Release

Every merge into `main` that passes the tests is released by the
[Build and release](.github/workflows/release.yml) workflow as `vX.Y.Z`, with `extension-homa.zip`
(the modules without tests, `SPEC.md`, `silica.bom`, the CBOM) and `SPEC.md`. `silica install
<owner>/extension-homa` installs it into a project's `ext/homa/`. Each release bumps the patch
number; to start a new minor or major version, raise `version` in `silica.bom`.
