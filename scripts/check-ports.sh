#!/usr/bin/env bash
set -euo pipefail

source_dir=${1:?pass the MilkFlint source directory}
ports=$source_dir/package/milkflint/milkflint-ui/files/features/tuning/bin/ports
fixture=$(mktemp -d)
trap 'rm -rf -- "$fixture"' EXIT

# Test the upstream helper against the topology defined in the two DTS files.
check_ports() {
    local name=$1 wan=$2 sysfs=$fixture/$1
    mkdir -p "$sysfs/class/net/eth0/dsa" "$sysfs/class/net/$wan" "$sysfs/class/net/lan1" \
        "$sysfs/class/devices/15100000.ethernet"
    ln -s ../../devices/15100000.ethernet "$sysfs/class/net/eth0/device"
    ln -s ../../devices/15100000.ethernet "$sysfs/class/net/$wan/device"
    local detected
    detected=$(SYSFS="$sysfs" sh "$ports" rss)
    if [[ $detected != "$wan" ]]; then
        printf '%s: expected RSS on %s, got %s\n' "$name" "$wan" "$detected" >&2
        return 1
    fi
    printf '%s: RSS selected %s\n' "$name" "$detected"
}

check_ports EX5601 wan
check_ports GL-MT6000 eth1
