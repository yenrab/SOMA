#!/bin/bash
# build_raw.sh <test> [timeout seconds]: builds raw_vm/<test>/<test>.silica with the fork's x86_64-pc_uefi
# compiler into an image, and runs it in QEMU with the network its <test>.qemu_net names (none, user or
# tap:<interface>). A timeout of 0 builds the image only. The image is left at $OUT (default
# /tmp/<test>.efi); the program's standard error at $OUT.err.
#
# Needs: the silica CLI (~/.silica/bin), the silica-for-homa fork built for x86_64-pc_uefi in $FORK
# (default ~/silica-for-homa), clang, GNU ld and objcopy, QEMU with KVM and OVMF.
set -u
name=${1:?usage: build_raw.sh <test under raw_vm/> [timeout seconds]}
secs=${2:-60}
soma=$(cd "$(dirname "$0")/../.." && pwd)
fork=${FORK:-$HOME/silica-for-homa}
out=${OUT:-/tmp/$name.efi}
tools=$fork/compiler/src/emitter/x86_64-pc_uefi/board/tools
export PATH=$HOME/.silica/bin:$PATH SILICA_SKIP_UPDATE_CHECK=1 SILICA_SKIP_CLI_UPDATE=1
export SILICA_COMPILER=$fork/compiler/build/x86_64-pc_uefi/silica-compiler

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp "$soma/raw_vm/$name/$name.silica" "$work/"
for m in "$soma"/src/*.silica; do case $m in *_test.silica) ;; *) cp "$m" "$work/" ;; esac; done
(cd "$work" && silica build "$name.silica" > build.log 2>&1)
if ! ls "$work/.silica-build/$name/"*.o > /dev/null 2>&1; then
    grep -a -A12 "Compilation error" "$work/build.log" | head -30
    echo "build_raw: $name did not compile (log: kept in $out.build.log)"
    cp "$work/build.log" "$out.build.log"
    exit 1
fi
"$tools/build_image.sh" "$work/.silica-build/$name" "$out" 2>&1 | tail -1
[ "$secs" = 0 ] && exit 0
net=$(cat "$soma/raw_vm/$name/$name.qemu_net" 2>/dev/null || echo none)
SILICA_STDERR_FILE=$out.err QEMU_NET=$net "$tools/run_in_qemu.sh" "$out" "$secs" | tr -d '\r' | cat -v | sed -n '/SILICA:START/,$p'
echo "--- standard error"
tr -d '\r' < "$out.err" | sed -n '/SILICA:START/,$p' | tail -40
