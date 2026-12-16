#!/bin/bash
# run_with_linux_client.sh <efi image> [count] [timeout seconds]
# Runs a SOMA raw-VM server image on the tap silica0 (bridge lxdbr0) and, once it prints "serving",
# runs HomaModule's util/homa_test rtt test against it from the LXD VM homa: <count> calls of 100 bytes,
# then <count> of 100000 bytes. Prints the raw VM's output, homa_test's output, and the VM's exit marker.
# Needs: the tap silica0, the LXD VM homa with HomaModule built in /root/HomaModule, and the
# x86_64-pc_uefi board tools of the silica-for-homa fork.
efi=$1; count=${2:-20}; secs=${3:-120}
B=${BOARD_TOOLS:-$HOME/silica-for-homa/compiler/src/emitter/x86_64-pc_uefi/board/tools}
out=$(mktemp); err=$(mktemp)
SILICA_STDERR_FILE=$err QEMU_NET=tap:silica0 "$B/run_in_qemu.sh" "$efi" "$secs" > "$out" 2>&1 &
vm=$!
for _ in $(seq 1 60); do grep -q "serving" "$out" && break; sleep 1; done
if ! grep -q "serving" "$out"; then echo "the raw VM never said serving"; kill $vm; cat "$out" | tr -d '\r' | tail -20; exit 1; fi
echo "--- homa_test (Linux client)"
for len in 100 100000; do
    r=$(lxc exec homa -- /root/HomaModule/util/homa_test 10.195.214.250:4000 --count "$count" --length "$len" rtt 2>&1)
    echo "$len bytes: $(echo "$r" | grep -c -E 'Expected|Error') errors"
    echo "$r" | grep -E 'Expected|Error' | head -5
    echo "$r" | tail -4
done
wait $vm
echo "--- raw VM"
tr -d '\r' < "$out" | cat -v | sed -n '/SILICA:START/,$p'
echo "--- raw VM stderr"
tr -d '\r' < "$err" | sed -n '/SILICA:START/,$p' | tail -30
rm -f "$out" "$err"
