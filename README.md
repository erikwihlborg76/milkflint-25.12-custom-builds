# MilkFlint builds for the Zyxel EX5601-T0

## Upstream release

By default, the build checks out the MilkFlint release marked **Latest** in `OddBlueDog/openwrt`. If none is marked **Latest**, it uses the most recently published `milkflint-*` release, including prereleases. Both roles use the same commit, and the bundle records the release ref, version and exact commit in `reports/`. [MilkFlint releases](https://github.com/OddBlueDog/openwrt/releases)

Pushes to `main` and manual starts build both variants. A daily check at 04:17 UTC builds the selected upstream release only when its router or AP release bundle is missing.

## Router and AP releases

Each successful build produces two draft prereleases and versioned bundles such as `milkflint-ex5601-ubootmod-router-1.0.0b9` and `milkflint-ex5601-ubootmod-ap-1.0.0b9`.

| Setting | Router release | AP release |
| --- | --- | --- |
| Operating mode | Router | Access point |
| Management IPv4 | `10.0.0.1/24` | Static `10.0.0.9/24` |
| Gateway and DNS | Learned from the WAN by default | `10.0.0.1` for both |
| LAN DHCPv4 | `10.0.0.100`–`10.0.0.249` | Disabled. The upstream router supplies leases when connected. |
| Ports in `br-lan` | `lan1`–`lan4` | `lan1`–`lan4` and `wan` |
| WAN | Dedicated uplink | Bridged into LAN. Dedicated WAN and WAN6 interfaces are disabled. |
| IPv6 router advertisements | MilkFlint router defaults | Disabled, along with LAN DHCPv6 and NDP proxying |
| Uplink during first boot | Optional | Optional |

## Boot sequence

```mermaid
flowchart TD
    A[OpenWrt restores settings or generates defaults] --> B[MilkFlint defaults run]
    B --> C[EX5601 first-boot script]
    C --> D{Preserved settings restored?}
    D -->|Yes| E[Keep current configuration]
    D -->|No| F{Firmware role}
    F -->|Router| G[Apply and verify router settings]
    F -->|AP| H[Save router settings for later restoration]
    H -->|Success| I[Apply and verify native offline AP settings]
    H -->|Failure| J[Suppress DHCP and RA, retain script for retry]
    I -->|Failure| J
    E --> K[Start normal network services]
    G --> K
    I -->|Success| K
    J --> K
```

Role provisioning runs before netifd and the DHCP services start. The first-boot script stages the router defaults in UCI, then calls the same MilkFlint AP configuration function used by **Operating mode**. The helper commits the router snapshot before applying AP settings. The AP comes up at `10.0.0.9/24` with no Ethernet cable, upstream DHCP server or reachable gateway. Recovery boot retains OpenWrt's recovery defaults.

## Installation and offline access

Use LuCI on an EX5601 already using the **OpenWrt U-Boot layout**. From MilkFlint, open **Advanced → Open LuCI**. MilkFlint's own upgrade page can offer Flint 2 images.

1. In LuCI, open **System → Backup / Flash Firmware** and back up your settings.
2. Verify the download against `SHA256SUMS`. Select **Flash image…** and upload the matching `router` or `ap` image in `firmware/` ending in `-zyxel_ex5601-t0-ubootmod-squashfs-sysupgrade.itb`.
3. Uncheck **Keep settings** to apply the selected release's defaults. Leave **Force upgrade** unchecked and continue only if LuCI accepts the image.

To reach an offline AP, connect a laptop to a LAN port, set its IPv4 address to `10.0.0.10` with netmask `255.255.255.0`, leave the laptop gateway empty, and open `http://10.0.0.9`. The static laptop address is needed because an offline AP has no DHCP server to assign it one. Configure Wi-Fi normally in MilkFlint for either role.

## Upgrades and role changes

- **Clean flash, flash with Keep settings unchecked, or factory reset.** Apply the firmware's default role and addressing.
- **Upgrade with Keep settings checked.** Preserve the current role, address and DHCP settings. Normal reboots also retain those settings.
- **Interactive mode changes.** Use MilkFlint's **Operating mode** page. Its normal connectivity checks and rollback still apply. Before switching an AP back to router mode, disconnect it from any LAN where another router already uses `10.0.0.1` and serves DHCP.

## Troubleshooting and verification

```sh
cat /rom/etc/ex5601-role
ubus call milkflint.mode status
uci show network.lan
uci show dhcp.lan
ip -4 addr show br-lan
ip -4 route
ls /sys/class/net/br-lan/brif/
logread | grep ex5601-role
```

Compare the reported mode, address, DHCP settings and bridge ports with the table. The image role in `/rom` can differ from the current mode after a preserved upgrade or an interactive switch. For early messages, use `dmesg | grep ex5601-role` if the system log is empty.

If AP provisioning fails, the script attempts to leave `10.0.0.9/24` reachable on LAN with DHCP and IPv6 advertisements suppressed. If it cannot save that suppression, it attempts to disable DHCP service startup. The defaults script retries on the next boot. Use the serial console or OpenWrt recovery if configuration storage fails and LAN access is unavailable.

## Customizations

- [EX5601 U-Boot device config](configs/zyxel-ex5601-ubootmod.config), [SQM WAN default](patches/0004-select-ex5601-sqm-device.patch), and [release feed compatibility](patches/0002-ex5601-package-feed.patch).
- [First-boot role defaults](files/ex5601-defaults) and the [offline native AP patch](patches/0005-ex5601-offline-ap-provisioning.patch).
- [Source compatibility check](scripts/check-ap-interface.py) and [role regression tests](scripts/test-role-defaults.py). Physical device validation is pending.
