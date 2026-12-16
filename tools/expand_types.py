#!/usr/bin/env python3
"""Expand the type placeholders of templates/<path>.silica.in into <path>.silica.

Silica has no type aliases (language spec §3.4.2): every record and message type is written out in full
wherever it is used. To keep those long types consistent, a few sources are written with placeholders
under templates/ and expanded here. The .silica file is the one that builds; edit the template and run

    python3 -I tools/expand_types.py                  # every template
    python3 -I tools/expand_types.py templates/src/<name>.silica.in

The templates live outside src/ so that tools/package.sh does not ship them.
"""
import glob
import os
import sys

TYPES = {
    # homa_node: a byte range, the incoming and outgoing messages, an RPC, the configuration, the node's
    # state and its messages. Placeholders may hold placeholders; expansion repeats until none is left.
    "«R»": "{ start: int64, stop: int64 }",
    "«IN»": "{ length: int64, granted: int64, prio: int64, ranges: List[«R», mem(normal)], segs: List[{ offset: int64, data: string }, mem(normal)] }",
    "«OUT»": "{ data: string, length: int64, sent: int64, granted: int64, prio: int64, rexmit: List[«R», mem(normal)] }",
    "«RPC»": "{ slot: int64, id: int64, client: boolean, peer: int64, peer_port: int64, port: int64, app: actor_ref, tag: int64, phase: atom, silent: int64, out: «OUT», inn: «IN» }",
    "«RPCS»": "List[«RPC», mem(normal)]",
    "«CFG»": "{ rtt_bytes: int64, overcommit: int64, max_sched_prio: int64, tick_ms: int64, resend_ticks: int64, timeout_ticks: int64, need_ack_ticks: int64 }",
    "«NS»": "{ cfg: «CFG», dev: actor_ref, mac: int64, ip: int64, up: boolean, credits: int64, arp: List[{ ip: int64, mac: int64 }, mem(normal)], asked: List[int64, mem(normal)], ctrl: List[string, mem(normal)], ident: int64, next_id: int64, next_slot: int64, ports: List[{ port: int64, app: actor_ref }, mem(normal)], rpcs: «RPCS», cutoffs: List[{ ip: int64, version: int64 }, mem(normal)] }",
    "«NM»": "(:link_up, int64, int64) | (:tx_credit, int64) | (:rx, string) | (:link_down, atom) | (:bind, int64, actor_ref) | (:call, int64, int64, int64, string, actor_ref, int64) | (:reply, int64, int64, int64, string) | :tick",
    "«COL»": "List[{ k1: int64, k2: int64, k3: int64, m: «IN» }, mem(normal)]",
    "«APP»": "{ role: atom, scenario: atom, node: actor_ref, judge: actor_ref, pending: int64, done: boolean, col: «COL» }",
    "«AM»": "(:homa_response_data, int64, int64, int64, string) | (:homa_response_end, int64) | (:homa_failed, int64, atom) | (:homa_request_data, int64, int64, int64, int64, int64, string) | (:homa_request_end, int64, int64, int64) | (:go, int64) | :timeout",

    "«HS»": "{ role: atom, sim: actor_ref, mac: int64, ip: int64, peer_ip: int64, cache: List[{ ip: int64, mac: int64 }, mem(normal)] }",
    "«IS»": "{ scenario: atom, role: atom, sim: actor_ref, judge: actor_ref, mac: int64, peer_mac: int64, credits: int64, next: int64, total: int64, order: string, want_order: string, want_sum: int64, want_stats: { seen: int64, forwarded: int64, dropped: int64 } }",
    "«IM»": "(:link_up, int64, int64) | (:tx_credit, int64) | (:rx, string) | (:link_down, atom) | (:sim_stats, int64, int64, int64) | (:dumped, int64) | :timeout",
    "«HM»": "(:link_up, int64, int64) | (:tx_credit, int64) | (:rx, string) | (:link_down, atom) | (:sim_stats, int64, int64, int64) | (:dumped, int64) | :timeout",
}

def expand(src: str) -> None:
    if not (src.startswith("templates/") and src.endswith(".silica.in")):
        sys.exit("expected templates/<path>.silica.in, got " + src)
    text = open(src, encoding="utf-8").read()
    for _ in range(10):
        for key, value in TYPES.items():
            text = text.replace(key, value)
    if "\u00ab" in text:
        sys.exit("unexpanded placeholder left in " + src)
    dest = src[len("templates/"): -len(".in")]
    with open(dest, "w", encoding="utf-8") as out:
        out.write("// Generated from " + src + " by tools/expand_types.py: edit that file, not this one.\n")
        out.write(text)


def main() -> None:
    os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    sources = sys.argv[1:] or sorted(glob.glob("templates/**/*.silica.in", recursive=True))
    for src in sources:
        expand(src)


main()
