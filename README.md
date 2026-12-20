# MilkFlint builds for the Zyxel EX5601-T0

## Upstream release

By default, the build script checks out the MilkFlint release that GitHub marks **Latest** in `OddBlueDog/openwrt`. If no MilkFlint release is marked **Latest**, it uses the most recently published `milkflint-*` release, including prereleases. The build records the selected tag and exact commit in `reports/upstream-ref.txt` and `reports/upstream-commit.txt`. [MilkFlint releases](https://github.com/OddBlueDog/openwrt/releases)

## EX5601 customizations

- Select `zyxel_ex5601-t0-ubootmod`, the EX5601-T0 profile for the **OpenWrt U-Boot layout**. [Device config](configs/zyxel-ex5601-ubootmod.config)
- Point the disabled default SQM queue at the EX5601's configured WAN interface on a fresh install. [SQM patch](patches/0004-select-ex5601-sqm-device.patch)
- Disable the upstream release feeds that are incompatible with this firmware's signing key, including stale feed entries carried over during an upgrade. [Feed patch](patches/0002-ex5601-package-feed.patch)

## Router and AP releases

Both images use the same MilkFlint commit. Each successful build produces separate router and AP draft prereleases.

| Release | Management IP | DHCP on LAN | Uplink |
| --- | --- | --- | --- |
| Router | `10.0.0.1/24` | `10.0.0.100`–`10.0.0.249` | Dedicated WAN |
| AP | `10.0.0.9/24` | The upstream router supplies DHCP | WAN joins the LAN bridge. Gateway and DNS are `10.0.0.1`. |

To apply the AP defaults, connect the upstream router to the EX5601's **WAN** port, ensure `10.0.0.9` is free, and flash the AP image with **Keep settings** unchecked. On a clean boot the EX5601 starts at `192.168.1.1/24` and waits for the WAN link. A late boot service calls MilkFlint's native **Operating mode** switch, which bridges WAN into LAN, disables local DHCP and IPv6 advertisements, and saves the temporary router settings. Reconnect at `10.0.0.9` after the switch. [AP provisioning script](files/ex5601-ap)

If the uplink is unavailable or MilkFlint rolls back, the EX5601 stays reachable from a LAN port at `192.168.1.1`. Connect the uplink and reboot to retry. Once AP setup succeeds, later boots keep the configured role. The recovery image retains its normal network defaults.

## Manual upgrades

Use LuCI to upgrade a router that already uses the **OpenWrt U-Boot layout**. From the MilkFlint dashboard, open **Advanced → Open LuCI**. MilkFlint's own upgrade page can offer Flint 2 images.

1. In LuCI, open **System → Backup / Flash Firmware** and back up your settings.
2. Verify the download against `SHA256SUMS`. Select **Flash image…** and upload the matching `router` or `ap` image in `firmware/` ending in `-zyxel_ex5601-t0-ubootmod-squashfs-sysupgrade.itb`.
3. Keep **Force upgrade** unchecked and continue only if LuCI accepts the image.

Use **Keep settings** for a routine upgrade. It preserves the current role and IP settings. Flash with **Keep settings** unchecked to apply the selected release's defaults.
