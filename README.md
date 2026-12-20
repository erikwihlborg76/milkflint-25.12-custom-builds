# MilkFlint builds for the Zyxel EX5601-T0

## Upstream release

By default, the build script checks out the MilkFlint release that GitHub marks **Latest** in `OddBlueDog/openwrt`. If no MilkFlint release is marked **Latest**, it uses the most recently published `milkflint-*` release, including prereleases. The build records the selected tag and exact commit in `reports/upstream-ref.txt` and `reports/upstream-commit.txt`. [MilkFlint releases](https://github.com/OddBlueDog/openwrt/releases)

## EX5601 customizations

- Select `zyxel_ex5601-t0-ubootmod`, the EX5601-T0 profile for the **OpenWrt U-Boot layout**. [Device config](configs/zyxel-ex5601-ubootmod.config)
- Point the disabled default SQM queue at the EX5601's configured WAN interface on a fresh install. [SQM patch](patches/0004-select-ex5601-sqm-device.patch)
- Disable the upstream release feeds that are incompatible with this firmware's signing key, including stale feed entries carried over during an upgrade. [Feed patch](patches/0002-ex5601-package-feed.patch)

## Manual upgrades

Use LuCI to upgrade a router that already uses the **OpenWrt U-Boot layout**. From the MilkFlint dashboard, open **Advanced → Open LuCI**. MilkFlint's own upgrade page can offer Flint 2 images.

1. In LuCI, open **System → Backup / Flash Firmware** and back up your settings.
2. Verify the download against `SHA256SUMS`. Select **Flash image…** and upload the file in `firmware/` ending in `-zyxel_ex5601-t0-ubootmod-squashfs-sysupgrade.itb`.
3. Keep **Force upgrade** unchecked and continue only if LuCI accepts the image.
