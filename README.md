# MilkFlint builds for the Zyxel EX5601-T0

Builds MilkFlint firmware for the **Zyxel EX5601-T0 with the OpenWrt U-Boot layout**. The image includes the kernel modules its packages require and supports manual firmware uploads through LuCI.

## Build on GitHub Actions

Open the **Build EX5601 firmware** workflow and select **Run workflow**. Choose `main` to use the current build scripts in this repository. Leave `upstream_ref` at `latest` to build the MilkFlint release that GitHub marks **Latest** in `OddBlueDog/openwrt`. If that repository has no MilkFlint release marked **Latest**, the workflow picks the most recently published `milkflint-*` release, including prereleases. [Build workflow](https://github.com/erikwihlborg76/milkflint-25.12-custom-builds/actions/workflows/build.yml) · [MilkFlint releases](https://github.com/OddBlueDog/openwrt/releases)

### Find the revision used by a run

The run's **Summary** shows the resolved upstream ref, the exact MilkFlint commit used to build the firmware, and the commit of this build repository. Download the firmware and checksums from **Artifacts**. The bundle's `reports/` directory also records the revisions and the build configuration.

| Report | What it identifies |
| --- | --- |
| `upstream-ref.txt` | The resolved MilkFlint release tag, or the branch, tag or SHA entered in `upstream_ref` |
| `upstream-commit.txt` | The exact `OddBlueDog/openwrt` commit checked out for the build |
| `build-repo-commit.txt` | The commit in this repository that supplied the workflow, build scripts and EX5601 overrides |

To rebuild from the same MilkFlint source, enter the full SHA from `upstream-commit.txt` in `upstream_ref`. The previous validated run used `014f4df1a10d62377f8c3fbf318e6950a41329fe`, the commit tagged `milkflint-1.0.0b9`. In that run's firmware filename, `r33513-2781973f34` identifies the OpenWrt base revision. [Validated run](https://github.com/erikwihlborg76/milkflint-25.12-custom-builds/actions/runs/50450634367) · [MilkFlint release](https://github.com/OddBlueDog/openwrt/releases/tag/milkflint-1.0.0b9) · [OpenWrt base commit](https://github.com/openwrt/openwrt/commit/2781973f34246c3ec4a06977e5f974c200c397b4)

## EX5601 packages

The OpenWrt U-Boot device profile automatically includes `kmod-mt7915e`, `kmod-mt7986-firmware` and `mt7986-wo-firmware` for Wi-Fi and `kmod-usb3` for USB. The build checks that all four are installed in the image. [Device profile](https://github.com/OddBlueDog/openwrt/blob/014f4df1a10d62377f8c3fbf318e6950a41329fe/target/linux/mediatek/image/filogic.mk#L3830-L3847)

The Filogic kernel config includes the MediaTek switch, MaxLinear Ethernet PHY, SPI-NAND and UBI drivers. The previous image manifest also confirms `fitblk`, `uboot-envtools`, `ubi-utils`, and `luci-mod-system` for the LuCI firmware upload page. No extra package selections are needed for Wi-Fi, Ethernet, USB host or manual LuCI upgrades. [Filogic kernel config](https://github.com/OddBlueDog/openwrt/blob/014f4df1a10d62377f8c3fbf318e6950a41329fe/target/linux/mediatek/filogic/config-6.12)

## Upgrade

On a router already using the OpenWrt U-Boot layout, back up the configuration and retain a working recovery method. Verify the download with `sha256sum -c SHA256SUMS` and select the image in `firmware/` ending in `-zyxel_ex5601-t0-ubootmod-squashfs-sysupgrade.itb`. Open **Advanced → Open LuCI → System → Backup / Flash Firmware** and select **Flash image…**. Proceed only after the router accepts the image, with **Force upgrade** unchecked. From the command line, use `sysupgrade -T` for the preflight. MilkFlint's own upgrade page can point to the author's Flint 2 images. The recovery image and installation files are in their own directories. Physical boot and network testing are pending. [Previous validated build](https://github.com/erikwihlborg76/milkflint-25.12-custom-builds/actions/runs/50450634367/artifacts/17299021241) · [Hardware checklist](https://github.com/erikwihlborg76/milkflint-25.12-custom-builds/blob/36f49295a70b73aceb646ebe869974992a65a3cd/docs/hardware-testing.md)

## Licensing

The local build automation is GPL-2.0-only. The patches follow the licenses of the source they modify. Preserve the upstream notices and the matching source references in the build reports when redistributing firmware. [License](LICENSE) · [MilkFlint](https://github.com/OddBlueDog/openwrt) · [OpenWrt](https://github.com/openwrt/openwrt)
