# The extension-homa Specification

## Related Documents

| Document | Purpose |
|----------|---------|
| [README.md](README.md) | What the extension is, how to build, test and release it |
| [silica.bom](silica.bom) | The bill of materials: name, version, supported compilers and targets, exported modules, dependencies |
| Silica language specification (`silica spec --path`) | The language itself. This document cites it as "Silica §N.M" |
| [Homa (SIGCOMM 2018)](https://arxiv.org/abs/1803.09615) and [HomaModule](https://github.com/PlatformLab/HomaModule) | The protocol and the Linux implementation whose wire format §4.5 follows |

---

## How to Read This Document

- §1 says what the extension is for and what it needs. Read it first.
- §2 lists every module you may `use`. §3 gives the inline types they pass around, which you copy exactly. §4 gives every function, with its exact signature, effects and failure behaviour. Code that calls a function not listed in §4 is wrong.
- §6 defines the actor messages of the frame-device contract and the simulated switch.
- §9 lists what must not be done. Check generated code against it.
- Calls from another module are qualified with `@` (Silica §19.3): `homa_wire@decode(p)`.

---

## 1. Introduction

### 1.1 Overview

`extension-homa` is an implementation of Homa, the receiver-driven datacenter RPC transport of Montazeri, Li, Alizadeh and Ousterhout, written in Silica. It runs Homa directly on IPv4 as protocol 146, not over UDP, and uses the Linux implementation's wire format, so that a Silica node and a Linux node running the Homa kernel module can talk.

It is meant for Silica programs that own their machine, with no operating system: the network card is driven by Silica code, and the transport is a set of actors above it. This release provides the layers that do not depend on hardware:

- the Homa transport: a host actor (`homa_node`) that carries RPCs for applications (`homa_api`), with unscheduled and granted sending, the SRPT grant scheduler with overcommitment (`homa_grant`), SRPT pacing, the record of each incoming and outgoing message (`homa_incoming`, `homa_outgoing`), and recovery from loss with RESEND, BUSY, RPC_UNKNOWN, ACK and NEED_ACK;
- received bytes handed to the application as they arrive, as the Linux implementation does: the node keeps none of them, and `homa_collect` puts them together for an application that wants whole messages;
- the packet formats: Ethernet (`homa_eth`), ARP (`homa_arp`), IPv4 (`homa_ipv4`) and Homa (`homa_wire`);
- the frame-device contract (`homa_nic`), the actor messages every network device speaks;
- a simulated Ethernet switch (`homa_nic_sim`) that speaks the contract, with deterministic loss, delay and reordering, and packet capture (`homa_pcap`).

Drivers for real network cards come in later releases (§10.3).

### 1.2 Design Principles

- **Wire-exact.** Every packet is built byte for byte as its standard defines it. Homa packets follow `homa_wire.h` of the Linux implementation (§4.5).
- **Pure packet code.** Every encode and decode function is pure: no effects, callable anywhere (Silica §9). Effects live only in the actors of §6.
- **Device independence.** The protocol layers talk to a network device only through the contract of §6.1, so a simulated switch and a hardware driver are interchangeable.
- **Fail soft, never fail silent.** Every decoder answers `(:rejected, reason)` for a malformed packet instead of failing the actor (§7).
- **Bytes as strings.** Packets are `string` values, because a buffer cannot be part of an actor message (Silica §12.1.6) and the wire builtins work on strings (Silica §22.19).

### 1.3 Supported Compilers and Targets

| Item | Value |
|------|-------|
| Oldest compiler release tested | 999887 |
| Host targets | `macos-applesilicon`, `linux-aarch64`, `linux-x86_64` |
| OS-free targets | The intended home (§1.1). The packet modules use no platform feature; no OS-free target has been tested yet |
| Dependencies | None |

### 1.4 Installation

#### 1.4.1 Installing with the CLI

```bash
silica install <owner>/extension-homa              # the latest release, into ./ext/homa/
silica install <owner>/extension-homa -v v0.1.0    # a given release
```

#### 1.4.2 Module Resolution

A folder build compiles every `.silica` file under the project folder, `ext/` included, so after installation `use homa_wire;` resolves with no further setup. Every module name starts with `homa_`; a project must not have its own modules with these names.

---

## 2. Modules

### 2.1 Module Summary

| Module | Purpose | Effects of its exports | Section |
|--------|---------|------------------------|---------|
| `homa_node` | A host's Homa transport (an actor) | none outside (a behaviour) | §4.9, §6.3 |
| `homa_api` | What applications send to `homa_node` | none outside (casts inside) | §4.10, §6.4 |
| `homa_grant` | The receiver's grant scheduler (SRPT, overcommitment) | none | §4.11 |
| `homa_incoming` | An incoming message: which bytes have come (the node), or the bytes too (an application) | none | §4.12 |
| `homa_collect` | Whole messages for an application, from the segments the node delivers | none | §4.14, §6.4 |
| `homa_outgoing` | An outgoing message and what to send next | none | §4.13 |
| `homa_wire` | Homa packets (Linux layout) | none | §4.5 |
| `homa_ipv4` | IPv4 headers and checksum | none | §4.4 |
| `homa_arp` | ARP packets and an address cache | none | §4.3 |
| `homa_eth` | Ethernet II frames | none | §4.2 |
| `homa_bytes` | Integers in byte strings | none | §4.1 |
| `homa_pcap` | pcap capture file format | none | §4.6 |
| `homa_nic` | The frame-device contract (helpers that cast its messages) | none outside (casts inside) | §4.7, §6.1 |
| `homa_nic_sim` | A simulated Ethernet switch | none outside (a behaviour) | §4.8, §6.2 |

### 2.2 Dependencies Between Modules

`homa_bytes` uses nothing. `homa_eth`, `homa_arp`, `homa_ipv4`, `homa_wire`, `homa_pcap`, `homa_incoming` and `homa_outgoing` use `homa_bytes`. `homa_nic`, `homa_api` and `homa_grant` use nothing. `homa_collect` uses `homa_incoming`. `homa_nic_sim` uses `homa_eth`, `homa_bytes`, `homa_nic` and `homa_pcap`. `homa_node` uses `homa_eth`, `homa_arp`, `homa_ipv4`, `homa_wire`, `homa_nic`, `homa_incoming`, `homa_outgoing` and `homa_grant`.

---

## 3. Types and Shapes

Silica has no type aliases (Silica §3.4.2). These are the inline types the API passes around; copy them exactly.

### 3.1 Scalars

| Value | Representation |
|-------|----------------|
| Ethernet address | `int64` holding the 48-bit value, first byte most significant. `02:00:00:00:00:01` is `homa_eth@mac(2, 0, 0, 0, 0, 1)` |
| IPv4 address | `int64` holding the 32-bit value in host order. `10.0.0.1` is `homa_ipv4@addr(10, 0, 0, 1)` |
| Unsigned wire field | `int64` holding the value. A 64-bit field must be below 2^63 (§4.5.4) |
| Packet, frame, payload | `string` of bytes (Silica §4.1.6) |

### 3.2 Records

| Name used here | Type |
|----------------|------|
| Ethernet header | `{ dst: int64, src: int64, ethertype: int64 }` |
| ARP fields | `{ sha: int64, spa: int64, tha: int64, tpa: int64 }` |
| ARP cache | `List[{ ip: int64, mac: int64 }, mem(normal)]` |
| IPv4 header | `{ tos: int64, ident: int64, ttl: int64, protocol: int64, src: int64, dst: int64 }` |
| Homa common header | `{ sport: int64, dport: int64, sender_id: int64 }` |
| Homa DATA fields | `{ msg_length: int64, incoming: int64, ack_client_id: int64, ack_server_port: int64, cutoff_version: int64, retransmit: boolean, offset: int64 }` |
| Homa GRANT fields | `{ offset: int64, priority: int64 }` |
| Homa RESEND fields | `{ offset: int64, length: int64, priority: int64 }` |
| Homa CUTOFFS fields | `{ cutoffs: List[int64, mem(normal)], cutoff_version: int64 }` |
| Homa ack entry | `{ client_id: int64, server_port: int64 }` |

### 3.3 The Homa Decode Result

`homa_wire@decode` answers this sum; match it with a `case` that has an arm per variant you need and a catch-all `_: atom` arm.

```silica
(:data, { sport: int64, dport: int64, sender_id: int64 }, { msg_length: int64, incoming: int64, ack_client_id: int64, ack_server_port: int64, cutoff_version: int64, retransmit: boolean, offset: int64 }, string)
| (:grant, { sport: int64, dport: int64, sender_id: int64 }, { offset: int64, priority: int64 })
| (:resend, { sport: int64, dport: int64, sender_id: int64 }, { offset: int64, length: int64, priority: int64 })
| (:control, atom, { sport: int64, dport: int64, sender_id: int64 })
| (:cutoffs, { sport: int64, dport: int64, sender_id: int64 }, { cutoffs: List[int64, mem(normal)], cutoff_version: int64 })
| (:ack, { sport: int64, dport: int64, sender_id: int64 }, List[{ client_id: int64, server_port: int64 }, mem(normal)])
| (:rejected, atom)
```

The atom of `:control` is `:rpc_unknown`, `:busy`, `:freeze` or `:need_ack`.

---

## 4. Functions

### 4.1 `homa_bytes`

Unsigned integers to and from byte strings. Each writer takes the value and answers its bytes; each reader takes the string and a byte offset.

| Function | Result |
|----------|--------|
| `u8(n: int64) -> string` | 1 byte, `n % 256` |
| `be16`, `be32`, `be48`, `be64` `(n: int64) -> string` | 2, 4, 6 or 8 bytes, big-endian |
| `le16`, `le32` `(n: int64) -> string` | 2 or 4 bytes, little-endian |
| `zeros(n: int64) -> string` | `n` zero bytes; `""` when `n <= 0` |
| `join(parts: List[string, mem(normal)]) -> string` | the parts in order, one allocation |
| `join2(a: string, b: string) -> string` | `a` then `b` |
| `at(s: string, i: int64) -> int64` | the byte at `i` (0 to 255) |
| `rd16`, `rd32`, `rd48`, `rd64` `(s: string, i: int64) -> int64` | the big-endian value at `i` |
| `slice(s: string, start: int64, stop: int64) -> string` | bytes `start` to `stop - 1` |
| `from(s: string, start: int64) -> string` | bytes `start` to the end |

**Failure.** A read outside the string ends the calling actor (Silica §22.19); check lengths first, as the decoders of §4.2 to §4.5 do. `rd64` needs the first byte below 128.

### 4.2 `homa_eth`

Ethernet II frames without the frame check sequence: the network card adds and strips the CRC, and pcap files leave it out.

```
 0  6 bytes  destination address
 6  6 bytes  source address
12  u16      EtherType
14  ..       payload, padded with zeros to 60 bytes in all
```

| Function | Meaning |
|----------|---------|
| `header_size() -> int64` | 14 |
| `min_frame() -> int64` | 60 |
| `max_payload() -> int64` | 1500, the IP MTU |
| `broadcast() -> int64` | `ff:ff:ff:ff:ff:ff` |
| `type_ipv4() -> int64`, `type_arp() -> int64` | `0x0800`, `0x0806` |
| `mac(a, b, c, d, e, f: int64) -> int64` | the address `a:b:c:d:e:f` |
| `is_group(m: int64) -> boolean` | true for a multicast or broadcast address |
| `encode(dst: int64, src: int64, ethertype: int64, payload: string) -> string` | a frame, padded to `min_frame()` |
| `decode(frame: string) -> (:frame, { dst: int64, src: int64, ethertype: int64 }, string) \| (:rejected, atom)` | the header and the payload, padding included |

`decode` rejects `:too_short` (under 14 bytes). The payload keeps any padding: the protocol above knows its own length (IPv4 does, §4.4).

### 4.3 `homa_arp`

ARP for IPv4 over Ethernet (RFC 826): 28-byte packets carried with EtherType `homa_eth@type_arp()`.

| Function | Meaning |
|----------|---------|
| `size() -> int64` | 28 |
| `encode_request(sha: int64, spa: int64, tpa: int64) -> string` | "who has `tpa`? tell `spa` at `sha`", sent to `homa_eth@broadcast()` |
| `encode_reply(sha: int64, spa: int64, tha: int64, tpa: int64) -> string` | "`spa` is at `sha`", sent to the requester `tha`, `tpa` |
| `decode(s: string) -> (:request, F) \| (:reply, F) \| (:rejected, atom)` | `F` is `{ sha: int64, spa: int64, tha: int64, tpa: int64 }` |
| `empty_cache() -> List[{ ip: int64, mac: int64 }, mem(normal)]` | a cache with no entries |
| `lookup(cache, ip: int64) -> (:found, int64) \| :missing` | the address known for `ip` |
| `learn(cache, ip: int64, mac: int64) -> List[{ ip: int64, mac: int64 }, mem(normal)]` | the cache with `ip` at `mac`, replacing an older entry |

`decode` rejects `:too_short`, `:not_ipv4_ethernet` (another hardware or protocol type) and `:bad_oper`. Padding after the 28 bytes is ignored. The cache never expires entries; an owner that needs expiry keeps the time itself.

### 4.4 `homa_ipv4`

IPv4 headers without options (RFC 791). Every packet is sent with Don't Fragment set; Homa never fragments.

```
 0 u8  0x45 (version 4, 5 words)   1 u8 type of service   2 u16 total length   4 u16 identification
 6 u16 flags and fragment offset   8 u8 time to live      9 u8 protocol        10 u16 header checksum
12 u32 source address             16 u32 destination address                                   (20 bytes)
```

| Function | Meaning |
|----------|---------|
| `header_size() -> int64` | 20 |
| `proto_homa() -> int64` | 146 |
| `addr(a, b, c, d: int64) -> int64` | the address `a.b.c.d` |
| `tos_for_priority(p: int64) -> int64` | the type-of-service byte for Homa priority `p` (0 to 7): `p` in the three precedence bits, `p * 32` |
| `checksum(s: string, start: int64, stop: int64) -> int64` | the Internet checksum (RFC 1071) of bytes `start` to `stop - 1`; 0 over a header that holds a correct checksum |
| `encode(h: IPv4 header, payload: string) -> string` | a packet with its total length and checksum filled in |
| `decode(s: string) -> (:packet, IPv4 header, string) \| (:rejected, atom)` | the header and the payload cut to the total length |

`decode` skips options and ignores bytes after the total length (Ethernet padding). It rejects `:too_short`, `:not_ipv4`, `:bad_header_length`, `:bad_length`, `:bad_checksum` and `:fragmented` (the More Fragments flag or a fragment offset is set). The caller keeps a payload within `homa_eth@max_payload() - 20` bytes; `encode` does not check it.

### 4.5 `homa_wire`

Homa packets, the payload of IPv4 protocol 146, laid out exactly as `homa_wire.h` of the Linux implementation lays them out. All integers are big-endian.

#### 4.5.1 The Common Header (28 bytes)

| Offset | Field | Value sent |
|--------|-------|------------|
| 0 | u16 sport | the sender's Homa port |
| 2 | u16 dport | the receiver's Homa port |
| 4 | u32 sequence, 8 u8[3] ack | 0 (TCP fields Homa does not use) |
| 11 | u8 type | `0x10` DATA, `0x11` GRANT, `0x12` RESEND, `0x13` RPC_UNKNOWN, `0x14` BUSY, `0x15` CUTOFFS, `0x16` FREEZE, `0x17` NEED_ACK, `0x18` ACK |
| 12 | u8 doff | header length in 4-byte words in the high 4 bits: `0xD0` for DATA (the header without its segment header), `0x50` for the others |
| 13 | u8 flags | `0x06` |
| 14 | u16 window, 16 u16 checksum | 0 (Linux leaves an offload value in the checksum; no receiver checks it) |
| 18 | u16 urgent | `0xB97D` (`HOMA_HIJACK_URGENT`), the mark by which Linux recognises its own packets |
| 20 | u64 sender_id | the RPC's id on the sender; a set low bit means the sender is the RPC's server |

The layout mimics a TCP header so that network cards can segment large DATA packets as if they were TCP.

#### 4.5.2 The Packets

| Type | Bytes | Fields after the common header |
|------|-------|--------------------------------|
| DATA | 56 + data | 28 u32 msg_length, 32 u32 incoming, 36 u64 ack client_id, 44 u16 ack server_port, 46 u16 cutoff_version, 48 u8 retransmit, 49 3 bytes pad, 52 u32 offset, 56 the message bytes |
| GRANT | 33 | 28 u32 offset, 32 u8 priority |
| RESEND | 37 | 28 u32 offset, 32 u32 length (`0xFFFFFFFF`: everything sent so far), 36 u8 priority |
| CUTOFFS | 62 | 28 8 × u32 unscheduled cutoffs, 60 u16 cutoff_version |
| ACK | 80 | 28 u16 num_acks, 30 5 × { u64 client_id, u16 server_port } |
| RPC_UNKNOWN, BUSY, FREEZE, NEED_ACK | 28 | none |

What the fields mean, as the Linux implementation defines them:

- **incoming** (DATA): the sender will send every byte below this offset without further grants.
- **ack** (DATA, ACK): a client RPC the receiver may now free; `client_id` 0 means none.
- **cutoff_version** (DATA): the version of the last CUTOFFS packet the sender received from the receiver, 0 if none.
- **retransmit** (DATA): the packet answers a RESEND.
- **offset, priority** (GRANT): the sender may send everything below `offset`, at `priority` (larger is more urgent).
- **cutoffs** (CUTOFFS): `cutoffs[i]` is the largest message that uses unscheduled priority `i`; 0 means priority `i` is not used for unscheduled bytes. Linux's default is `0 0 0 0 1000000 15000 2800 200`.

#### 4.5.3 Functions

| Function | Meaning |
|----------|---------|
| `common_size() -> int64` | 28 |
| `data_header_size() -> int64` | 56 |
| `max_acks() -> int64` | 5 |
| `max_priorities() -> int64` | 8 |
| `local_id(sender_id: int64) -> int64` | the receiver's id for the RPC: `sender_id` with the low bit flipped |
| `is_client_id(id: int64) -> boolean` | true for an even (client) id |
| `type_code(kind: atom) -> int64` | the type byte of `:data` .. `:ack`; 0 for another atom |
| `encode_data(c: common, d: DATA fields, payload: string) -> string` | one DATA packet carrying the bytes of the message from `d.offset` |
| `encode_grant(c: common, g: GRANT fields) -> string` | |
| `encode_resend(c: common, r: RESEND fields) -> string` | `r.length` -1 asks for everything (sent as `0xFFFFFFFF`) |
| `encode_control(kind: atom, c: common) -> string` | `kind` is `:rpc_unknown`, `:busy`, `:freeze` or `:need_ack` |
| `encode_cutoffs(c: common, k: CUTOFFS fields) -> string` | `k.cutoffs` holds 8 values, `cutoffs[i]` for priority `i`; a shorter list is padded with zeros, a longer one cut |
| `encode_ack(c: common, acks: List[ack entry, mem(normal)]) -> string` | always 80 bytes; entries past the fifth are left out, unused entries are zero |
| `decode(s: string) -> the result of §3.3` | one packet |

The record types are those of §3.2.

#### 4.5.4 Failure Behaviour

`decode` rejects `:too_short` (shorter than the common header or than its type's header), `:unknown_type`, `:bad_id` (a `sender_id` at or above 2^63, which an `int64` cannot hold), `:bad_ack_id` (the same for an ack's `client_id`) and `:bad_count` (an ACK whose `num_acks` exceeds 5 or the bytes present). It never fails the actor. The Linux implementation allocates ids from a counter that starts small, so `:bad_id` does not occur between real peers.

### 4.6 `homa_pcap`

The classic libpcap file format (little-endian, microsecond timestamps, link type 1, Ethernet), which Wireshark and tcpdump read.

| Function | Meaning |
|----------|---------|
| `file_header() -> string` | the 24-byte file header |
| `record(time_ns: int64, frame: string) -> string` | one frame, `time_ns` nanoseconds after the capture began |

A capture file is `file_header()` followed by the records in order.

### 4.7 `homa_nic`

Helpers that cast the messages of the frame-device contract (§6.1). Each answers what `cast` answers (Silica §16.1.2). Their effects are internal: a caller needs no `concurrency` of its own.

| Function | Casts |
|----------|-------|
| `attach(device: actor_ref, owner: actor_ref, mac: int64) -> boolean` | `(:attach, owner, mac)` to the device |
| `transmit(device: actor_ref, frame: string, from: actor_ref) -> boolean` | `(:tx, frame, from)` to the device |
| `link_up(owner: actor_ref, mac: int64, mtu: int64) -> boolean` | `(:link_up, mac, mtu)` to the owner |
| `tx_credit(owner: actor_ref, n: int64) -> boolean` | `(:tx_credit, n)` to the owner |
| `deliver(owner: actor_ref, frame: string) -> boolean` | `(:rx, frame)` to the owner |
| `link_down(owner: actor_ref, reason: atom) -> boolean` | `(:link_down, reason)` to the owner |

### 4.8 `homa_nic_sim`

| Function | Meaning |
|----------|---------|
| `initial(credit: int64) -> S` | the switch's initial state; every port starts with `credit` transmit credits |
| `switch(msg: M, st: S) -> (:no_reply, S)` | the switch's behaviour (§6.2) |

`S` and `M` are long inline types; spawn the switch without writing them:

```silica
sim: actor_ref <- spawn(homa_nic_sim@initial(8), homa_nic_sim@switch, stack_policy(0, :keep_last_message), state_policy(:keep_state_area));
```

### 4.9 `homa_node`

| Function | Meaning |
|----------|---------|
| `default_config() -> C` | `{ rtt_bytes: 10000, overcommit: 8, max_sched_prio: 5, tick_ms: 5, resend_ticks: 3, timeout_ticks: 60, need_ack_ticks: 4 }` |
| `initial(cfg: C, dev: actor_ref, mac: int64, ip: int64) -> S` | the state of a node on device `dev` with Ethernet address `mac` and IPv4 address `ip` |
| `node(msg: M, st: S) -> (:no_reply, S)` | the node's behaviour (§6.3) |

`C` is `{ rtt_bytes: int64, overcommit: int64, max_sched_prio: int64, tick_ms: int64, resend_ticks: int64, timeout_ticks: int64, need_ack_ticks: int64 }`:

| Field | Meaning |
|-------|---------|
| `rtt_bytes` | bytes a message sends before any grant, and bytes a grant keeps outstanding |
| `overcommit` | how many incoming messages are granted at once |
| `max_sched_prio` | the highest scheduled priority (0 to 7); the best ranked message gets it |
| `tick_ms` | the timer period |
| `resend_ticks` | ticks of silence before a RESEND (and between RESENDs and NEED_ACKs) |
| `timeout_ticks` | ticks of silence before an RPC is abandoned |
| `need_ack_ticks` | ticks a server waits after sending a whole response before asking for its ACK |

Spawn a node and attach it to its device:

```silica
n: actor_ref <- spawn(homa_node@initial(homa_node@default_config(), dev, mac, ip), homa_node@node, stack_policy(0, :keep_last_message), state_policy(:keep_state_area));
_: boolean <- homa_nic@attach(dev, n, mac);
```

### 4.10 `homa_api`

| Function | Casts to the node |
|----------|-------------------|
| `bind(node: actor_ref, port: int64, app: actor_ref) -> boolean` | requests to `port` go to `app` |
| `call(node: actor_ref, dst_ip: int64, dst_port: int64, src_port: int64, body: string, app: actor_ref, tag: int64) -> boolean` | send `body` as a request; the response or failure comes back to `app` with `tag` |
| `reply(node: actor_ref, peer: int64, peer_port: int64, id: int64, body: string) -> boolean` | answer the request `(peer, peer_port, id)` |

### 4.11 `homa_grant`

```silica
fn plan(candidates: List[{ key: int64, length: int64, received: int64, granted: int64 }, mem(normal)], rtt_bytes: int64, overcommit: int64, max_sched_prio: int64) -> List[{ key: int64, offset: int64, priority: int64 }, mem(normal)]
```

Ranks the candidates by bytes left to receive, fewest first (ties: smaller key first), and for each of the first `overcommit` answers a grant up to `min(length, received + rtt_bytes)` when that exceeds `granted`. The candidate of rank `r` gets priority `max(0, max_sched_prio - r)`. The grants come best first.

### 4.12 `homa_incoming`

The value is `{ length: int64, granted: int64, prio: int64, ranges: List[{ start: int64, stop: int64 }, mem(normal)], segs: List[{ offset: int64, data: string }, mem(normal)] }`; `length` -1 means no message.

| Function | Meaning |
|----------|---------|
| `none()`, `fresh(length, granted)`, `is_none(m)` | no message; a message of `length` bytes granted to `granted` |
| `add(m, offset, data) -> (boolean, M)` | the segment at `offset`, kept; `true` when it brought new bytes. Duplicates, empty segments and bytes past the length change nothing |
| `note(m, offset, data) -> (string, M)` | the segment's range recorded, its bytes not kept (the node's bookkeeping); the bytes it brought that are new, `""` for none |
| `received(m)`, `complete(m)` | distinct bytes received; all of them |
| `gap(m) -> (:gap, int64, int64) \| :none` | the first missing range below the grant |
| `assemble(m) -> string` | the bytes in order, once complete |
| `with_grant(m, offset, prio)` | the grant raised to `offset` (never lowered), at `prio` |

### 4.13 `homa_outgoing`

The value is `{ data: string, length: int64, sent: int64, granted: int64, prio: int64, rexmit: List[{ start: int64, stop: int64 }, mem(normal)] }`; `length` -1 means no message.

| Function | Meaning |
|----------|---------|
| `none()`, `fresh(data, unscheduled)`, `is_none(m)` | no message; a message whose first `unscheduled` bytes may go at once |
| `unsent(m)` | bytes not yet sent once: the pacer's SRPT key |
| `has_work(m)`, `fully_sent(m)` | a packet can go now; everything has gone and nothing waits for retransmission |
| `next_chunk(m, max_seg) -> (:chunk, { offset, stop, retransmit }, M) \| :idle` | the next packet's range: a retransmission first, then new granted bytes |
| `payload(m, offset, stop)` | the bytes of a range |
| `grant(m, offset, prio)` | after a GRANT |
| `resend(m, offset, length)` | after a RESEND (`length` -1: everything sent); the part already sent is queued again, and the RESEND grants what it asks for |
| `restart(m, unscheduled)` | send again from the start |

### 4.14 `homa_collect`

The value is `List[{ k1: int64, k2: int64, k3: int64, m: M }, mem(normal)]`, `M` a `homa_incoming` value: the messages still arriving, each under a key. A response's key is `(tag, 0, 0)`; a request's is `(peer, peer_port, id)`.

| Function | Meaning |
|----------|---------|
| `put(c, k1, k2, k3, total, offset, data) -> C` | the segment at `offset` of the message with that key, `total` bytes long; a segment it already has changes nothing |
| `take(c, k1, k2, k3) -> (string, C)` | the message's bytes in order (`""` for a key it does not hold), and `c` without it |

---

## 5. Effects and Capabilities

No exported function declares an effect. `homa_nic`, `homa_api` and `homa_node` cast, and `homa_node` and `homa_nic_sim` set timers and `homa_nic_sim` prints, inside their own sequences (Silica §9.3.1, rule 4: effects are local to their sequence). The extension has no `dangerous_*` modules and links no C code.

---

## 6. Actors and Messages

### 6.1 The Frame-Device Contract

Every network device, the simulated switch of §6.2 or a driver for a real network card, is an actor that speaks these cast-only messages. The protocol layers above know nothing else about the device.

| Direction | Message | Meaning |
|-----------|---------|---------|
| owner to device | `(:attach, owner: actor_ref, mac: int64)` | bind `owner` to the device's port with address `mac` |
| owner to device | `(:tx, frame: string, from: actor_ref)` | send one Ethernet frame (no FCS); uses one transmit credit |
| device to owner | `(:link_up, mac: int64, mtu: int64)` | the port is up; `mtu` is the largest payload |
| device to owner | `(:tx_credit, n: int64)` | the device can take `n` more frames |
| device to owner | `(:rx, frame: string)` | one received frame (no FCS) |
| device to owner | `(:link_down, reason: atom)` | the port is down |

**Credits.** An owner sends no more `:tx` messages than the credits it has received. Credits bound the frames queued in the device, as a network card's transmit ring does. Homa's pacer uses them to keep that queue short, so that Homa's own priorities, not the device's queue, decide what goes on the wire next.

**The owner's message type.** The owner's behaviour takes a sum that includes the four device-to-owner messages, for example:

```silica
(:link_up, int64, int64) | (:tx_credit, int64) | (:rx, string) | (:link_down, atom) | ...
```

### 6.2 The Simulated Switch

`homa_nic_sim@switch` is a device of §6.1 with many ports. Each `:attach` adds a port. A frame goes to the port with its destination address; a group address, or a unicast address no port holds, goes to every port except the sender's. The sender gets one credit back for each frame, whatever happens to the frame.

Besides `:attach` and `:tx`, it accepts:

| Message | Effect |
|---------|--------|
| `(:impair, drop_every: int64, delay_ms: int64, reorder_every: int64)` | set the impairments below; 0 turns one off |
| `(:capture, on: boolean)` | `true` starts a new capture, `false` stops it |
| `(:dump_pcap, reply_to: actor_ref)` | print the capture (below), then cast `(:dumped, size_in_bytes)` to `reply_to` |
| `(:stats, reply_to: actor_ref)` | cast `(:sim_stats, seen, forwarded, dropped)` to `reply_to` |

**Impairments.** Counting the frames sent to the switch from 1: with `drop_every` k, frames k, 2k, ... are lost. With `reorder_every` k, frame k (2k, ...) is held and delivered just after the frame that follows it. With `delay_ms` d, every frame is delivered d milliseconds late. A frame longer than 1514 bytes is lost. Loss and reordering are deterministic, so a test can state exactly what arrives.

**Counters.** `seen` counts frames sent to the switch, `forwarded` the frames delivered to at least one port, `dropped` the frames lost. A frame held for reordering or delayed is counted when it is delivered.

**Capture.** While capture is on, every frame sent to the switch is recorded, before any impairment, with the time it arrived. `:dump_pcap` prints the pcap file (§4.6) to standard output in hex, 32 bytes a line, between the lines `-----BEGIN PCAP-----` and `-----END PCAP-----`. `tools/extract_pcap.sh` turns that output into a file. (The switch prints instead of writing a file because the current compiler release does not link the file built-ins, Silica §5.2.)

**Supervision.** The switch fails only on a bug. Supervise it as a `:permanent` child; a restart loses its ports, and every owner must attach again.

### 6.3 The Homa Node

`homa_node@node` is a host's transport. It speaks the contract of §6.1 to its device, and these messages to applications (§6.4):

| Message to the node | From | Meaning |
|---------------------|------|---------|
| `(:link_up, mac, mtu)`, `(:tx_credit, n)`, `(:rx, frame)`, `(:link_down, reason)` | the device | §6.1 |
| `(:bind, port: int64, app: actor_ref)` | an application | `homa_api@bind` |
| `(:call, dst_ip, dst_port, src_port, body, app, tag)` | an application | `homa_api@call` |
| `(:reply, peer, peer_port, id, body)` | an application | `homa_api@reply` |
| `:tick` | itself | the timer, every `tick_ms` |

What it does:

- **Addresses.** It answers ARP requests for its address, asks ARP for a peer it has data for (once a tick), and learns the address of every peer that sends it a Homa packet.
- **Sending.** A message's first `rtt_bytes` go at once; the rest as grants arrive. Whenever the device has credit, control packets go first, then the DATA packet of the message with the fewest bytes left to send (SRPT). DATA packets carry at most 1424 message bytes (1500 less the IPv4 and DATA headers).
- **Receiving.** Each DATA packet is reassembled. After every packet the grant scheduler (§4.11) grants the best `overcommit` messages.
- **Priorities.** Unscheduled packets of a one-packet message use priority 7, of a longer message 6; scheduled packets use their grant's priority; control packets 7. No CUTOFFS packets are sent.
- **Loss.** An RPC silent for `resend_ticks` sends a RESEND for its first missing range; a client waiting for any of its response asks for its first `rtt_bytes`. A peer still receiving or serving answers BUSY. A peer that does not know the RPC answers RPC_UNKNOWN; the client then sends its request again from the start, and a server drops the RPC.
- **Ending.** A client with its whole response sends an ACK. A server keeps the RPC until the ACK, answering RESENDs for the response meanwhile, and sends NEED_ACK after `need_ack_ticks`. A client answers NEED_ACK for an RPC it no longer has with an ACK.
- **Timeouts.** After `timeout_ticks` of silence a client RPC fails and a server RPC is dropped. An RPC waiting for its application's reply never times out.

**Limits of this release.** The RPC table is a list searched in order. Acks are not piggybacked on DATA packets. A late duplicate of a request's first packet, arriving after the server freed the RPC, starts it again.

### 6.4 Applications

An application is an actor whose behaviour takes a sum that includes the messages the node sends it. The node keeps none of the bytes it receives: each packet's new bytes go to the application at once, in any order, and an end message follows the last. The application keeps them, or not, as it chooses; `homa_collect` (§4.14) puts them together for one that wants whole messages.

| Message to the application | Meaning |
|----------------------------|---------|
| `(:homa_response_data, tag: int64, total: int64, offset: int64, data: string)` | bytes of the response to the call with `tag`: `total` in all, these from `offset` |
| `(:homa_response_end, tag: int64)` | the whole response has come |
| `(:homa_failed, tag: int64, reason: atom)` | the call failed; `reason` is `:timeout` |
| `(:homa_request_data, peer: int64, peer_port: int64, id: int64, total: int64, offset: int64, data: string)` | bytes of a request to a bound port |
| `(:homa_request_end, peer: int64, peer_port: int64, id: int64)` | the whole request has come; answer with `homa_api@reply(node, peer, peer_port, id, response)` |

A response sent again from its start (after RPC_UNKNOWN) delivers its bytes again; `homa_collect@put` ignores bytes it already has.

An echo server, which needs whole requests and keeps their bytes in `homa_collect`:

```silica
fn echo(msg: (:homa_request_data, int64, int64, int64, int64, int64, string) | (:homa_request_end, int64, int64, int64) | (:homa_response_data, int64, int64, int64, string) | (:homa_response_end, int64) | (:homa_failed, int64, atom), st: { node: actor_ref, col: C }) -> (:no_reply, { node: actor_ref, col: C }) {
    case msg of {
        (:homa_request_data, peer: int64, peer_port: int64, id: int64, total: int64, offset: int64, data: string) ->
            (:no_reply, { node: st.node, col: homa_collect@put(st.col, peer, peer_port, id, total, offset, data) });
        (:homa_request_end, peer: int64, peer_port: int64, id: int64) -> {
            (body: string, col: C) <- homa_collect@take(st.col, peer, peer_port, id);
            sequence
                _: boolean <- homa_api@reply(st.node, peer, peer_port, id, body)
            produces
                pure (:no_reply, { node: st.node, col: col })
            end
        };
        _: atom -> (:no_reply, st)
    }
}
```

`C` is `homa_collect`'s list type (§4.14), written out in full: Silica has no type aliases.

---

## 7. Error Handling

### 7.1 Failure Model

No decoder fails the calling actor on bad input: every malformed packet is a `(:rejected, reason)` value. The byte readers of `homa_bytes` do fail the actor when asked to read past the end of a string; the decoders check lengths before reading.

### 7.2 Failure Table

| Function | Rejection reasons |
|----------|-------------------|
| `homa_eth@decode` | `:too_short` |
| `homa_arp@decode` | `:too_short`, `:not_ipv4_ethernet`, `:bad_oper` |
| `homa_ipv4@decode` | `:too_short`, `:not_ipv4`, `:bad_header_length`, `:bad_length`, `:bad_checksum`, `:fragmented` |
| `homa_wire@decode` | `:too_short`, `:unknown_type`, `:bad_id`, `:bad_ack_id`, `:bad_count` |

---

## 8. Examples

### 8.1 A Homa Packet in IPv4 in Ethernet

```silica
use homa_eth;
use homa_ipv4;
use homa_wire;

fn grant_frame(src_mac: int64, dst_mac: int64) -> string {
    homa: string <- homa_wire@encode_grant({ sport: 40000, dport: 99, sender_id: 8 }, { offset: 20000, priority: 6 });
    ip: string <- homa_ipv4@encode({ tos: homa_ipv4@tos_for_priority(6), ident: 1, ttl: 64, protocol: homa_ipv4@proto_homa(), src: homa_ipv4@addr(10, 0, 0, 1), dst: homa_ipv4@addr(10, 0, 0, 2) }, homa);
    homa_eth@encode(dst_mac, src_mac, homa_eth@type_ipv4(), ip)
}
```

### 8.2 Two Hosts on the Simulated Switch

`examples/sim_capture/main.silica` attaches a client and a server to `homa_nic_sim`. The client resolves the server with ARP, then sends a Homa DATA packet; the server checks it and has the switch print its capture:

```console
$ silica run examples/sim_capture | tools/extract_pcap.sh > capture.pcap
$ tcpdump -nn -e -v -r capture.pcap
02:00:00:00:00:01 > ff:ff:ff:ff:ff:ff, ethertype ARP (0x0806), length 60: ... Request who-has 10.0.0.2 tell 10.0.0.1
02:00:00:00:00:02 > 02:00:00:00:00:01, ethertype ARP (0x0806), length 60: ... Reply 10.0.0.2 is-at 02:00:00:00:00:02
02:00:00:00:00:01 > 02:00:00:00:00:02, ethertype IPv4 (0x0800), length 94: (tos 0xe0, ttl 64, id 1, offset 0, flags [DF], proto unknown (146), length 80)
```

### 8.3 Testing Code That Uses the Extension

A test is a `*_test.silica` file whose `main` returns `:ok` (`silica test <folder>`). A test with actors spawns a failure reporter first (Silica §15.4.13.4), starts the switch and the hosts, waits in `wait_for_exit()` and turns the exit value into `:ok` or `:fail`. Give the test a watchdog: a host that sets `send_after(3000, self(), :timeout ...)` and ends the test with a failure code when it fires. `src/homa_nic_sim_test.silica`, `src/homa_nic_sim_impair_test.silica` and `src/homa_rpc_test.silica` (RPCs of 100, 30000 and 200000 bytes, with and without loss) are complete examples.

---

## 9. Anti-Patterns (Must Not)

| Must not | Instead |
|----------|---------|
| Read a field of a decoded packet without matching the decode result | `case homa_wire@decode(p) of { (:grant, c: ..., g: ...) -> ...; _: atom -> ... }` |
| Read bytes with `homa_bytes@at` past the end of a string | Check `length_bytes(s)` first, or use the decoders |
| Put a `buf` or a view in a frame message | Frames are `string` (Silica §12.1.6) |
| Reply to a request with anything but the peer, peer_port and id of its `:homa_request_end` | `homa_api@reply(node, peer, peer_port, id, body)` |
| Expect a message's bytes in order, or each only once | Place each segment by its `offset` (`homa_collect@put` does) |
| Send more `:tx` messages than the credits received | Count `(:tx_credit, n)` and stop at zero (§6.1) |
| Treat `sender_id` as the receiver's id | `homa_wire@local_id(sender_id)` |
| Strip Ethernet padding by hand before IPv4 | `homa_ipv4@decode` cuts the payload to the total length |
| Name a project module `homa_<anything>` | Choose another name: module names must be unique in a build |
| Edit a generated test (it says so on its first line) | Edit its template under `templates/` and run `tools/expand_types.py` |

---

## 10. Versioning and Compatibility

### 10.1 Version Numbers

Releases are tagged `vMAJOR.MINOR.PATCH`. Every merge into `main` releases the next patch. A release that removes or changes an export raises MAJOR; one that adds an export raises MINOR. The version of an installed copy is in `ext/homa/silica.bom`.

### 10.2 Stability of Exports

Before 1.0.0 an export may change in a MINOR release. The wire formats of §4.2 to §4.6 are fixed by their standards and by the Linux implementation; they change only to follow those.

### 10.3 Roadmap

| Stage | Contents |
|-------|----------|
| Next | Many-host tests on `homa_nic_sim` (incast, priorities); CUTOFFS; piggybacked acks; faster RPC tables |
| Then | Spreading a node over several actors and cores (receive path, grant scheduler, pacer) |
| Hardware | Drivers that speak §6.1 on OS-free targets: the Raspberry Pi 5's Ethernet controller (needs a Pi 5 board pack in the compiler), and others |

### 10.4 Changelog

| Version | Change |
|---------|--------|
| 0.2.0 | Received bytes go to the application as they arrive (`:homa_response_data`/`:homa_response_end`, `:homa_request_data`/`:homa_request_end` replace `:homa_response` and `:homa_request`); the node keeps none of them. `homa_incoming@note`; `homa_collect` |
| 0.1.0 | First release: the Homa transport (`homa_node`, `homa_api`, `homa_grant`, `homa_incoming`, `homa_outgoing`), the packet formats (`homa_wire`, `homa_ipv4`, `homa_arp`, `homa_eth`, `homa_bytes`, `homa_pcap`), the device contract (`homa_nic`) and the simulated switch (`homa_nic_sim`) |

---

## Appendix A. Quick Reference

```silica
homa_eth@encode(dst, src, ethertype, payload)        // -> string                       §4.2
homa_eth@decode(frame)                               // -> (:frame, hdr, payload) | (:rejected, atom)
homa_arp@encode_request(sha, spa, tpa)               // -> string                       §4.3
homa_arp@decode(p)                                   // -> (:request, f) | (:reply, f) | (:rejected, atom)
homa_ipv4@encode(hdr, payload)                       // -> string                       §4.4
homa_ipv4@decode(p)                                  // -> (:packet, hdr, payload) | (:rejected, atom)
homa_wire@encode_data(common, data, bytes)           // -> string                       §4.5
homa_wire@decode(p)                                  // -> §3.3
homa_nic@attach(device, owner, mac)                  // -> boolean                      §4.7
homa_nic@transmit(device, frame, from)               // -> boolean
spawn(homa_nic_sim@initial(8), homa_nic_sim@switch, ...)                               // §4.8
spawn(homa_node@initial(homa_node@default_config(), dev, mac, ip), homa_node@node, ...) // §4.9
homa_api@bind(node, port, app)                       // -> boolean                      §4.10
homa_api@call(node, dst_ip, dst_port, src_port, body, app, tag)
homa_api@reply(node, peer, peer_port, id, body)
```
