#!/usr/bin/env python3
"""Turn a capture of Linux Homa traffic into a Silica test of homa_wire against real packets.

    python3 -I tools/pcap_to_silica_test.py capture.pcap "<provenance>" > src/homa_linux_capture_test.silica

The capture is a classic pcap file of Ethernet frames carrying IPv4 protocol 146 (tcpdump -w on a Linux
host running the HomaModule kernel module, with net.homa.hijack_tcp = 0). One packet of each kind is
picked: each packet type, and DATA packets of each size seen. For each, the test checks that

  1. homa_ipv4 and homa_wire decode the frame, with the fields this script reads from the same bytes, and
  2. homa_wire's encoder, given those fields, produces Linux's bytes exactly, except the common header's
     checksum field (bytes 16-17), where Linux leaves a checksum-offload value that no receiver checks.

The packets are embedded as hex, so the test needs no file I/O.
"""
import struct
import sys

NAMES = {0x10: "data", 0x11: "grant", 0x12: "resend", 0x13: "rpc_unknown", 0x14: "busy",
         0x15: "cutoffs", 0x16: "freeze", 0x17: "need_ack", 0x18: "ack"}


def packets(path):
    data = open(path, "rb").read()
    magic, = struct.unpack("<I", data[:4])
    if magic != 0xA1B2C3D4:
        sys.exit("not a little-endian microsecond pcap file")
    link, = struct.unpack("<I", data[20:24])
    if link != 1:
        sys.exit("link type %d is not Ethernet" % link)
    off = 24
    while off < len(data):
        _sec, _usec, incl, _orig = struct.unpack("<IIII", data[off:off + 16])
        off += 16
        yield data[off:off + incl]
        off += incl


def homa_of(frame):
    if len(frame) < 34 or frame[12:14] != b"\x08\x00":
        return None
    ip = frame[14:]
    ihl = (ip[0] & 15) * 4
    total, = struct.unpack(">H", ip[2:4])
    if ip[9] != 146:
        return None
    return ip, ip[ihl:total]


def pick(path):
    chosen = {}
    for frame in packets(path):
        found = homa_of(frame)
        if not found:
            continue
        _ip, h = found
        kind = NAMES.get(h[11])
        if kind is None:
            continue
        key = (kind, len(h)) if kind == "data" else kind
        chosen.setdefault(key, frame)
    return list(chosen.values())


def be(b, i, n):
    return int.from_bytes(b[i:i + n], "big")


def common(h):
    return "{ sport: %d, dport: %d, sender_id: %d }" % (be(h, 0, 2), be(h, 2, 2), be(h, 20, 8))


def check_for(n, frame):
    ip, h = homa_of(frame)
    kind = NAMES[h[11]]
    wire = bytearray(h)
    wire[16:18] = b"\x00\x00"
    lines = []
    lines.append("// Packet %d: %s, %d bytes of Homa header and data." % (n, kind, len(h)))
    lines.append("fn frame_%d() -> string {\n    unhex(\"%s\")\n}\n" % (n, frame.hex()))
    lines.append("fn wire_%d() -> string {\n    unhex(\"%s\")\n}\n" % (n, bytes(wire).hex()))
    c = common(h)
    if kind == "data":
        d = ("{ msg_length: %d, incoming: %d, ack_client_id: %d, ack_server_port: %d, cutoff_version: %d, "
             "retransmit: %s, offset: %d }" % (be(h, 28, 4), be(h, 32, 4), be(h, 36, 8), be(h, 44, 2),
                                               be(h, 46, 2), "true" if h[48] else "false", be(h, 52, 4)))
        payload_hex = h[56:].hex()
        decoded = ("        (:data, c: { sport: int64, dport: int64, sender_id: int64 }, d: { msg_length: int64, incoming: int64, ack_client_id: int64, ack_server_port: int64, cutoff_version: int64, retransmit: boolean, offset: int64 }, body: string) -> "
                   "same_common(c, %s) and d.msg_length == %d and d.incoming == %d and d.ack_client_id == %d and d.offset == %d and length_bytes(body) == %d;"
                   % (c, be(h, 28, 4), be(h, 32, 4), be(h, 36, 8), be(h, 52, 4), len(h) - 56))
        encoded = "homa_wire@encode_data(%s, %s, unhex(\"%s\"))" % (c, d, payload_hex)
    elif kind == "grant":
        decoded = ("        (:grant, c: { sport: int64, dport: int64, sender_id: int64 }, g: { offset: int64, priority: int64 }) -> "
                   "same_common(c, %s) and g.offset == %d and g.priority == %d;" % (c, be(h, 28, 4), h[32]))
        encoded = "homa_wire@encode_grant(%s, { offset: %d, priority: %d })" % (c, be(h, 28, 4), h[32])
    elif kind == "resend":
        length = be(h, 32, 4)
        length = -1 if length == 0xFFFFFFFF else length
        lit = "0 - 1" if length < 0 else str(length)
        decoded = ("        (:resend, c: { sport: int64, dport: int64, sender_id: int64 }, r: { offset: int64, length: int64, priority: int64 }) -> "
                   "same_common(c, %s) and r.offset == %d and r.length == %s and r.priority == %d;" % (c, be(h, 28, 4), lit, h[36]))
        encoded = "homa_wire@encode_resend(%s, { offset: %d, length: %s, priority: %d })" % (c, be(h, 28, 4), lit, h[36])
    elif kind == "cutoffs":
        cuts = [be(h, 28 + 4 * i, 4) for i in range(8)]
        decoded = ("        (:cutoffs, c: { sport: int64, dport: int64, sender_id: int64 }, k: { cutoffs: List[int64, mem(normal)], cutoff_version: int64 }) -> "
                   "same_common(c, %s) and k.cutoff_version == %d and sum_list(k.cutoffs) == %d;" % (c, be(h, 60, 2), sum(cuts)))
        encoded = "cutoffs_packet_%d()" % n
        lines.append("fn cutoffs_packet_%d() -> string {\n    sequence proc[mem(normal)]\n        cuts: List[int64, mem(normal)] <- [%s]\n    produces\n        pure homa_wire@encode_cutoffs(%s, { cutoffs: cuts, cutoff_version: %d })\n    end\n}\n"
                     % (n, ", ".join(str(x) for x in cuts), c, be(h, 60, 2)))
    elif kind == "ack":
        count = be(h, 28, 2)
        acks = [(be(h, 30 + 10 * i, 8), be(h, 38 + 10 * i, 2)) for i in range(count)]
        decoded = ("        (:ack, c: { sport: int64, dport: int64, sender_id: int64 }, acks: List[{ client_id: int64, server_port: int64 }, mem(normal)]) -> "
                   "same_common(c, %s) and count_acks(acks) == %d;" % (c, count))
        encoded = "ack_packet_%d()" % n
        entries = ", ".join("{ client_id: %d, server_port: %d }" % a for a in acks)
        lines.append("fn ack_packet_%d() -> string {\n    sequence proc[mem(normal)]\n        acks: List[{ client_id: int64, server_port: int64 }, mem(normal)] <- [%s]\n    produces\n        pure homa_wire@encode_ack(%s, acks)\n    end\n}\n"
                     % (n, entries, c))
    else:
        decoded = ("        (:control, k: atom, c: { sport: int64, dport: int64, sender_id: int64 }) -> k == :%s and same_common(c, %s);" % (kind, c))
        encoded = "homa_wire@encode_control(:%s, %s)" % (kind, c)
    lines.append("fn decodes_%d(homa: string) -> boolean {\n    case homa_wire@decode(homa) of {\n%s\n        _: atom -> false\n    }\n}\n" % (n, decoded))
    lines.append("fn packet_%d() -> boolean {\n    a: boolean <- check(\"packet %d (%s) decodes\", case ip_payload(frame_%d()) of { (:ok, homa: string) -> decodes_%d(homa); :bad -> false });\n"
                 "    b: boolean <- check(\"packet %d (%s) re-encodes to Linux's bytes\", %s == wire_%d());\n    a and b\n}\n"
                 % (n, n, kind, n, n, n, kind, encoded, n))
    return "\n".join(lines), kind


HEADER = '''// Generated by tools/pcap_to_silica_test.py from a capture of the Linux Homa kernel module: edit the
// script, not this file. Capture: %s
//
// For each packet: homa_ipv4 and homa_wire decode it with the fields read independently from its bytes,
// and homa_wire's encoder rebuilds Linux's exact bytes (the common header's checksum field excepted:
// Linux leaves a checksum-offload value there that no receiver checks).

use homa_eth;
use homa_ipv4;
use homa_wire;
use homa_bytes;

fn check(name: string, ok: boolean) -> boolean {
    case ok of {
        true -> true;
        false -> {
            sequence proc[device_io]
                _: atom <- print("FAIL ");
                _: atom <- println(name)
            produces
                pure false
            end
        }
    }
}

fn hex_digit(c: int64) -> int64 {
    case c >= 97 of {
        true -> c - 87;
        false -> c - 48
    }
}

fn unhex_list(s: string, i: int64) -> List[int64, mem(normal)] {
    case i + 1 >= length_bytes(s) of {
        true -> {
            sequence proc[mem(normal)]
                none: List[int64, mem(normal)] <- empty[int64, mem(normal)]()
            produces
                pure none
            end
        };
        false -> {
            sequence proc[mem(normal)]
                out: List[int64, mem(normal)] <- prepend[int64, mem(normal)](hex_digit(homa_bytes@at(s, i)) * 16 + hex_digit(homa_bytes@at(s, i + 1)), unhex_list(s, i + 2))
            produces
                pure out
            end
        }
    }
}

fn unhex(s: string) -> string {
    sequence proc[mem(normal), transport]
        out: string <- bytes_of(unhex_list(s, 0))
    produces
        pure out
    end
}

fn sum_list(xs: List[int64, mem(normal)]) -> int64 {
    case xs of {
        []: List[int64, mem(normal)] -> 0;
        [x: int64, rest: List[int64, mem(normal)]] -> x + sum_list(rest)
    }
}

fn count_acks(acks: List[{ client_id: int64, server_port: int64 }, mem(normal)]) -> int64 {
    case acks of {
        []: List[{ client_id: int64, server_port: int64 }, mem(normal)] -> 0;
        [_a: { client_id: int64, server_port: int64 }, rest: List[{ client_id: int64, server_port: int64 }, mem(normal)]] -> 1 + count_acks(rest)
    }
}

fn same_common(c: { sport: int64, dport: int64, sender_id: int64 }, want: { sport: int64, dport: int64, sender_id: int64 }) -> boolean {
    c.sport == want.sport and c.dport == want.dport and c.sender_id == want.sender_id
}

// The Homa packet in an Ethernet frame, through homa_eth and homa_ipv4 (whose checksum check runs).
fn ip_payload(frame: string) -> (:ok, string) | :bad {
    case homa_eth@decode(frame) of {
        (:frame, h: { dst: int64, src: int64, ethertype: int64 }, payload: string) -> case h.ethertype == homa_eth@type_ipv4() of {
            false -> :bad;
            true -> case homa_ipv4@decode(payload) of {
                (:packet, ih: { tos: int64, ident: int64, ttl: int64, protocol: int64, src: int64, dst: int64 }, homa: string) -> case ih.protocol == homa_ipv4@proto_homa() of {
                    true -> (:ok, homa);
                    false -> :bad
                };
                (:rejected, _why: atom) -> :bad
            }
        };
        (:rejected, _why: atom) -> :bad
    }
}
'''


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    frames = pick(sys.argv[1])
    out = [HEADER % sys.argv[2]]
    kinds = []
    for n, frame in enumerate(frames, 1):
        text, kind = check_for(n, frame)
        out.append(text)
        kinds.append(kind)
    calls = "\n".join("    p%d: boolean <- packet_%d();" % (n, n) for n in range(1, len(frames) + 1))
    conj = " and ".join("p%d" % n for n in range(1, len(frames) + 1))
    out.append("fn main() -> atom {\n%s\n    case %s of {\n        true -> :ok;\n        false -> :fail\n    }\n}\n" % (calls, conj))
    sys.stdout.write("\n".join(out))
    sys.stderr.write("packets: %s\n" % ", ".join(kinds))


main()
