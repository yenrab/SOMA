#!/usr/bin/env python3
"""decode_pcap.py <capture.pcap> [packets to list] [SOMA's IPv4 address]

Lists a capture's ARP and Homa packets in order, each with its time from the first packet, its sender
(soma or linux), its Homa type and id, and for DATA, GRANT, RESEND and CUTOFFS their main fields; then
counts each sender's packets by type. Header offsets follow Linux homa_wire.h, as src/homa_wire.silica
does: the type at byte 11, the sender id at 20.
"""
import struct
import sys
from collections import Counter

NAMES = {0x10: 'DATA', 0x11: 'GRANT', 0x12: 'RESEND', 0x13: 'RPC_UNKNOWN', 0x14: 'BUSY', 0x15: 'CUTOFFS',
         0x16: 'FREEZE', 0x17: 'NEED_ACK', 0x18: 'ACK'}


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    data = open(sys.argv[1], 'rb').read()
    show = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    soma = bytes(int(x) for x in (sys.argv[3] if len(sys.argv) > 3 else '10.195.214.250').split('.'))
    off, t0, rows, count = 24, None, [], Counter()
    while off + 16 <= len(data):
        sec, usec, incl, _ = struct.unpack('<IIII', data[off:off + 16])
        p = data[off + 16:off + 16 + incl]
        off += 16 + incl
        t = sec + usec / 1e6
        t0 = t if t0 is None else t0
        at = f'{(t - t0) * 1000:9.2f} ms'
        if struct.unpack('>H', p[12:14])[0] != 0x0800:
            rows.append(f'{at} ARP')
            continue
        ip = p[14:]
        h = ip[(ip[0] & 15) * 4:]
        who = 'soma ' if ip[12:16] == soma else 'linux'
        kind = NAMES.get(h[11], hex(h[11]))
        count[f'{who} {kind}'] += 1
        rid = struct.unpack('>Q', h[20:28])[0]
        extra = ''
        if h[11] == 0x10:
            length, incoming = struct.unpack('>II', h[28:36])
            extra = (f'len={length} incoming={incoming} off={struct.unpack(">I", h[52:56])[0]} '
                     f'retx={h[48]} cutoff_version={struct.unpack(">H", h[46:48])[0]}')
        elif h[11] == 0x11:
            extra = f'offset={struct.unpack(">I", h[28:32])[0]} prio={h[32]}'
        elif h[11] == 0x12:
            o, n = struct.unpack('>II', h[28:36])
            extra = f'offset={o} length={n}'
        elif h[11] == 0x15:
            extra = f'version={struct.unpack(">H", h[60:62])[0]}'
        rows.append(f'{at} {who} {kind:11} id={rid} {extra}')
    for row in rows[:show]:
        print(row)
    print(f'{len(rows)} packets')
    for key, n in sorted(count.items()):
        print(f'  {key:20} {n}')


if __name__ == '__main__':
    main()
