# SOMA

HOMA implementation of Silica x86-64 raw (no OS). The Silica extension is named `extension-homa`.

> [!IMPORTANT]
> **Cryptography: what this extension uses, and where**
>
> - **[Cryptography](contract/cryptography.md)**: every algorithm, protocol, key and certificate.
> - **[Cryptographic bill of materials (CBOM)](contract/cbom.cdx.json)**: the same facts in machine-readable form (CycloneDX 1.6).

[Homa](https://arxiv.org/abs/1803.09615), the receiver-driven datacenter RPC transport of Montazeri,
Li, Alizadeh and Ousterhout, written in Silica. It runs directly on IPv4 as protocol 146, with the
wire format of the [Linux implementation](https://github.com/PlatformLab/HomaModule), and is meant
for Silica programs that own their machine, with no operating system between Homa and the network
card. There is no C code in it.

This release has the layers that do not depend on hardware:

| Module | What it is |
|--------|------------|
| `homa_node`, `homa_api` | A host's Homa transport (an actor) and what applications send it: RPCs with unscheduled and granted sending, SRPT grants with overcommitment, SRPT pacing, loss recovery |
| `homa_grant`, `homa_incoming`, `homa_outgoing` | The pure protocol logic: the grant scheduler, reassembly, what to send next |
| `homa_wire` | Homa packets, byte for byte as Linux `homa_wire.h` lays them out |
| `homa_ipv4`, `homa_arp`, `homa_eth` | IPv4 (with its checksum), ARP and Ethernet frames |
| `homa_nic` | The frame-device contract: the actor messages every network device speaks |
| `homa_nic_sim` | A simulated Ethernet switch: many hosts in one program, deterministic loss, delay and reordering, packet capture |
| `homa_pcap`, `homa_bytes` | pcap files for Wireshark and tcpdump; integers in byte strings |

[SPEC.md](SPEC.md) specifies every module and function. Drivers for real network cards come next
(SPEC §10.3).

## Layout

| Path | What it is |
|------|------------|
| [`silica.bom`](silica.bom) | The bill of materials |
| [`SPEC.md`](SPEC.md) | The specification; it ships in the release |
| [`src/`](src) | The modules (`homa_*.silica`) and their tests (`*_test.silica`, not shipped) |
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
