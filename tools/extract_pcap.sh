#!/usr/bin/env bash
# Reads a program's output on standard input and writes the pcap file that homa_nic_sim printed
# between "-----BEGIN PCAP-----" and "-----END PCAP-----" (in hex) to standard output.
#
#   silica run examples/sim_capture | tools/extract_pcap.sh > capture.pcap
set -euo pipefail
sed -n '/^-----BEGIN PCAP-----$/,/^-----END PCAP-----$/p' \
  | sed '1d;$d' \
  | xxd -r -p
