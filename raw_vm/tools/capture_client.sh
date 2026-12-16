#!/bin/bash
# capture_client.sh [timeout seconds]: runs raw_vm/device_homa_linux against HomaModule's util/server in the
# LXD VM homa, with tcpdump capturing ARP and Homa (IP protocol 146) on the VM's enp5s0, and copies the
# capture to $PCAP (default /tmp/soma.pcap). Read it with decode_pcap.py.
#
# Needs what build_raw.sh needs, the tap silica0 on lxdbr0, and the homa VM with HomaModule in
# /root/HomaModule and tcpdump.
set -u
here=$(cd "$(dirname "$0")" && pwd)
pcap=${PCAP:-/tmp/soma.pcap}
lxc exec homa -- bash -c 'pkill -x server; pkill -x tcpdump; rm -f /tmp/soma.pcap
    cd /root/HomaModule/util && (nohup ./server --port 4000 > /tmp/server.log 2>&1 &)
    (nohup tcpdump -i enp5s0 -w /tmp/soma.pcap "arp or ip proto 146" > /tmp/tcpdump.log 2>&1 &); sleep 1'
"$here/build_raw.sh" device_homa_linux "${1:-60}"
lxc exec homa -- bash -c 'sleep 1; pkill -INT tcpdump; sleep 1; pkill -x server'
lxc file pull homa/tmp/soma.pcap "$pcap" && echo "capture: $pcap"
