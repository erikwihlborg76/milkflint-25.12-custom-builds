# Hardware testing

Use a spare Zyxel EX5601-T0 already running the OpenWrt U-Boot layout. Keep a wired management client and working recovery access throughout testing. Record the board revision, existing firmware, artifact and its SHA-256, upstream and build-repository SHAs, country code, cabling, and client link speeds. Save observations and timestamps for each test.

## Mandatory checks before a persistent flash

1. On the existing firmware, inspect the board and flash layout. The board identifier must be `zyxel,ex5601-t0-ubootmod`. Verify `bl2`, `u-boot-env`, `factory`, `fip`, `zloader` and `ubi` against your known-working configuration. The UBI partition starts at `0x580000` and is `0x1da80000` bytes in the reviewed DTS. Identify the `fit` and writable data volumes with `ubinfo -a`.

   ```sh
   ubus call system board
   cat /tmp/sysinfo/board_name /proc/mtd
   ubinfo -a
   mount
   ```

2. Save `sysupgrade -b /tmp/ex5601-before.tar.gz` to a separate client. Preserve a matching, known-working sysupgrade firmware image and follow your existing recovery procedure far enough to confirm the loader and access method work. Save the baseline system log, kernel log, Ethernet and radio MAC addresses, and board/network settings.
3. If your working loader supports RAM boot and the run produced a recovery FIT, test it non-persistently before any flash. Use your established recovery procedure. Preloader, bootloader and factory UBI assets are for distinct installation or recovery procedures and require explicit identification.
4. On the client, verify the artifact checksums with `sha256sum -c SHA256SUMS`. Transfer the exact `*-zyxel_ex5601-t0-ubootmod-squashfs-sysupgrade.itb` to `/tmp/` on the router. Verify its SHA-256 again on the router. Define `IMAGE` as its full path on the router and run the test below.

   ```sh
   sha256sum "$IMAGE"
   sysupgrade -T "$IMAGE"
   ```

   Require exit status 0. Stop on any mismatch or rejection. Never use `sysupgrade -F`. Use a clean test configuration for the first persistent installation. The existing firmware's CLI command for flashing a validated image without carrying forward settings is `sysupgrade -n "$IMAGE"`.

## Mandatory initial boot and reboot

```sh
ubus call system board
cat /etc/os-release
uname -r
cat /proc/mtd
ubinfo -a
df -h /overlay
mount
dmesg
logread
ip -br link
iw dev
ubus call service list '{"name":"milkflintd"}'
```

- Check the expected board name, MilkFlint version and kernel against the build metadata. Check for the FIT root and writable UBI overlay. Write a small marker under `/root`, reboot, verify the marker and then remove it.
- Compare Ethernet and radio MACs with the known-good firmware. Check for calibration or EEPROM errors, fallback/random MAC addresses, UBI attach errors, uncorrectable ECC errors and kernel warnings. Keep calibration partition contents and unique addresses out of public reports.
- Verify SSH, the MilkFlint web interface at the router address and LuCI under **Advanced**. Set an admin password. Check the daemon's procd instances and logs for exits or repeated restarts. Confirm a second clean boot and that the configured password and network survive reboot.

## Functional tests

| Priority | Test | Expected observation |
|---|---|---|
| Mandatory | Plug into every physical jack. Compare `ip -br link`, `ubus call network.interface dump`, and `ethtool lan1`, `ethtool lan2`, `ethtool lan3`, `ethtool lan4`, `ethtool wan`. | Four LAN jacks, one dedicated WAN jack and the separate DSA conduit. Confirm 1 Gbit/s links and test 2.5 Gbit/s on `lan1` and `wan` with capable peers. Record carrier, speed and error counters. |
| Mandatory | Verify router mode with a LAN client and an upstream WAN network. Use `ubus call network.interface.wan status`, `ubus call network.interface.wan6 status`, `ip route`, `ip -6 route`, `nslookup openwrt.org` and `nft list ruleset`. | DHCP, DNS, IPv4 routing/NAT, IPv6 and expected firewall isolation work. Exercise DHCP renewals and IPv6 prefix delegation if available. |
| Mandatory | Switch router → access point → router, using the MilkFlint Operating Mode page. Verify the management address and upstream DHCP after each switch. | AP clients get addresses from the upstream router. Router mode restores separate WAN and LAN and its firewall. Wired management remains reachable using the active address. |
| Mandatory | Move WAN to a LAN jack and test the dedicated WAN jack with the assigned LAN role. Test tagged and untagged VLANs on an isolated port with `bridge vlan show` and a VLAN-capable client or switch. Test guest Wi-Fi isolation. | Netifd and the UI identify the correct devices and ports. VLAN memberships and PVIDs match the configured topology. Guest traffic can reach permitted services while client and management isolation remain in force. |
| Mandatory | Associate clients on 2.4 GHz and 5 GHz, with WPA2 and WPA3, using both automatic and legal manual channels. Compare `iw dev`, `iw phy`, `iw reg get` and `logread -e hostapd`. | Radios, configured country, channel widths and advertised/operational power match the allowed domain. Check association, forwarding, reconnect and Wi-Fi persistence after reboot. |
| Mandatory when available | Exercise DFS on a legal channel such as channel 100 where permitted. Observe `logread -f` while starting the AP. | CAC and subsequent AP start follow the regulatory timing, and the AP can serve a client after CAC. Radar-response testing needs an appropriate authorized environment and equipment. |
| Mandatory | Observe power, LAN, WAN and both radio LEDs. Test WLAN/WPS buttons if enabled. Verify reset-button behavior on a backup-ready test unit. | LEDs follow link and radio activity. Button events agree with the board definitions and configured behavior. A factory reset removes existing settings. |
| Mandatory | Upload the exact EX5601 U-Boot image to the upgrade page and stop at its preflight. Test a Flint 2 or stock-layout image using only the non-flashing validation paths. | The page describes the EX5601 U-Boot ITB. The matching image passes and mismatched images fail. No force control is offered for this board. |
| Optional | Test usteer roaming with a second managed AP, and mesh11sd with an appropriate second mesh node. | Roaming and mesh peer establishment work without breaking the configured bridge or guest isolation. |
| Optional | If a matching full artifact is available, install and remove a harmless optional module using the signed local APK index. | The matching repository passes signature and ABI checks. Check `apk info -v kernel` before installation. |

Save relevant portions of `logread`, the netifd interface dump, and the switch and radio outputs. Repeat network tests after reboot.

## Performance and stability tests

Use the same physical EX5601, clients, firmware settings and link rates for the known-working baseline and MilkFlint. Required equipment for throughput comparison includes two test hosts, wired NICs and cables that support the desired speed, and a suitable Wi-Fi client. Use a test WAN isolated from the production network. Start with one change at a time and repeat tests to compare median and worst samples.

1. Run `iperf3 -s` on a test host. Use `iperf3 -c SERVER -P 4 -t 60`, repeat with `-R`, then use `--bidir` with a modern iperf3. Measure LAN-to-LAN switching, LAN-to-WAN routing and Wi-Fi-to-LAN. Use both 1 and 2.5 Gbit/s peers where supported. Confirm the LAN-to-WAN clients traverse routing and NAT.
2. Capture a run with both flow offload options off, software on, and hardware on. For WED, use a supported Wi-Fi client and exercise a forwarded wired-to-Wi-Fi flow after Wi-Fi is restarted. Inspect `nft list ruleset`, `conntrack -L` when available, `dmesg | grep -Ei 'wed|ppe|mt76'` and firmware-exposed debug counters. Flowtable configuration alone does not establish hardware packet forwarding.
3. Verify steering on wired WAN with multiple independent flows and compare IRQ deltas during each trial. The role helpers should return `wan` on the default EX5601 setup. With RSS active, expect four RX rings and traffic on rings 1–3 for suitable flows. Test RSS off and inspect the RPS masks. With automatic steering and a PPPoE uplink, compare RPS behavior.

   ```sh
   /usr/libexec/milkflint/ports rss
   /usr/libexec/milkflint/ports wan
   ethtool -x wan
   ethtool -S wan
   grep -E '15100000.ethernet|mtk_eth|mt76' /proc/interrupts
   grep . /sys/class/net/wan/queues/rx-*/rps_cpus
   ```

4. Enable SQM on the live WAN interface. Compare standard CAKE and multi-queue CAKE at identical shaper rates, with hardware and software offload individually disabled and enabled. Verify the qdisc and IFB traffic counters with `tc -s qdisc show` and identify the actual ingress IFB with `ip -br link`. With a Netperf server reachable across the test WAN, run `flent rrul -H SERVER -l 60 -o rrul.png` or measure concurrent upload/download and ping latency. Record throughput, latency, jitter and drops for each configuration.
5. During sustained bidirectional traffic, observe CPU, interrupts, memory and temperatures. For example, use `top`, `cat /proc/meminfo`, `cat /proc/softirqs` and `grep . /sys/class/thermal/thermal_zone*/{type,temp}` from a shell with brace expansion, or read each file separately. Watch `logread -f` for retries, firmware resets, DMA timeouts and service restarts.
6. Leave the router under representative concurrent wired and wireless load for an extended trial, including idle periods, DHCP renewal, radio reconnect and a reboot. Record duration and conditions. Check temperature plateaus, error-counter deltas and actual service availability.

Report source review, resolved configuration, clean compile, image validation, physical boot, functionality, and performance/stability as individual results. Record the configuration and observed evidence for each physical pass.
