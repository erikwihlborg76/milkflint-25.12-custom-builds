# MilkFlint builds for the Zyxel EX5601-T0

Experimental MilkFlint firmware for the **Zyxel EX5601-T0 with the OpenWrt U-Boot layout**, targeting `mediatek/filogic`. Start with [Hardware testing](docs/hardware-testing.md) before flashing. The [compatibility review](docs/hardware-compatibility.md) records the source evidence and the tests that require a physical router.

## Build on GitHub Actions

Open [Actions → Build EX5601 firmware](https://github.com/erikwihlborg76/milkflint-25.12-custom-builds/actions/workflows/build.yml) and select **Run workflow**. The default `latest` follows the upstream repository's GitHub Latest release. When GitHub has no Latest MilkFlint release, the build selects the most recently published MilkFlint release, including prereleases. The workflow resolves the tag to a commit and records both in the build reports. Supply a branch, tag or full commit SHA to build another revision. Use `refs/heads/…` or `refs/tags/…` to disambiguate a name. [Upstream releases](https://github.com/OddBlueDog/openwrt/releases)

The default **firmware-only** build compiles the modules needed by the selected firmware. **Full** adds the optional kmods selected by upstream `CONFIG_ALL_KMODS` and keeps the upstream mt76 exclusions. **Experimental prerelease** is opt-in on the default branch. The prerelease job requires successful image validation.

Download the artifact from the successful run. Use the original `firmware/*-zyxel_ex5601-t0-ubootmod-squashfs-sysupgrade.itb` filename. `recovery/` contains the initramfs FIT if the build generates it. `installation/` contains any factory UBI, preloader and bootloader outputs for existing recovery procedures. Prerelease upgrade downloads exclude those installation files. Run `sha256sum -c SHA256SUMS` from the artifact root.

`reports/` includes the upstream and local commit IDs, feed revisions, applied patch checksums, requested and final configurations, generated diffconfig, package manifest, upstream build information, FIT metadata and validation logs. Failed runs upload available diagnostics. Download cache keys cover the exact upstream revision, feeds, resolved config and local build inputs.

## Build locally

Use Ubuntu 24.04 x86-64 on a case-sensitive Linux filesystem. Under WSL use the distribution's native filesystem. Have Bash, Python 3.12+, Rustup and Git available, with Node.js and Corepack on PATH when a patch changes the UI. Allow at least 24 GiB free for firmware-only and 35 GiB for full builds. The checks use available RAM and CPU count to size the make job pool. Set `MILKFLINT_JOBS` to override it.

```bash
bash scripts/install-deps.sh
corepack enable
mkdir -p artifacts/reports
set -o pipefail
bash scripts/build.sh all latest firmware 2>&1 | tee artifacts/reports/local-build.log
```

Replace `firmware` with `full` for the larger build. Set `MILKFLINT_WORK_DIR` and `MILKFLINT_ARTIFACTS_DIR` to fresh directories for each run. Commit local changes for an exact reproducible reference. The build records Git status when working from an edited tree. The generated APK signing key is specific to the checkout.

The build follows the upstream procedure and applies `patches/*.patch` in filename order after feed installation. The EX5601 profile overrides live in `configs/zyxel-ex5601-ubootmod.config`. `configs/repositories.config` sets the repository policy and firmware release URL. The merge replaces each overridden Kconfig symbol. Validation checks the resulting values after `make defconfig`, including explicit upstream selections and exclusions. Upstream's prebuilt UI is reused when patches leave the UI sources untouched. The upgrade page patch triggers the upstream frozen pnpm install and `pnpm package` checks.

## Matching kernel modules

Use the **full** artifact from the same build as the firmware. The directory `kmods/` contains the signed `packages.adb`, matching APKs and the public key. The firmware already trusts that build's public key. Leave APK signature verification enabled. Compare `apk info -v kernel` on the router with `kmods/kernel-abi.txt` before using the repository.

For example, copy `kmods/` to a mounted drive or serve the entire directory through an HTTP server you control. With the drive mounted at `/mnt/packages`, run the following on the router using the desired package's actual name.

```sh
apk --repositories-file /dev/null --repository file:///mnt/packages/kmods/packages.adb add kmod-example
```

The APK index and package files need to be accessible at the same path. Keep any required dependencies available from the same build. The generated firmware uses no external kmod feed. The tagged MilkFlint userspace feed for AdGuard Home and banIP also requires the MilkFlint release signing key. These packages ship in the firmware and are updated through a matching firmware build.

## Upstream and licensing

This project builds [OddBlueDog's MilkFlint](https://github.com/OddBlueDog/openwrt/tree/milkflint-25.12) on [OpenWrt](https://github.com/openwrt/openwrt). The original projects and package authors retain their copyrights. Local patches are distributed under their respective upstream source licenses. The local automation is GPL-2.0-only. See the [license text](LICENSE).

For each binary, consult `upstream-commit.txt`, `build-repo-commit.txt`, `feed-revisions.tsv` and `applied-patches.sha256`. These identify the OpenWrt and MilkFlint tree, package recipes and source hashes, local patches and build scripts. Preserve the upstream and per-package license notices and provide access to the matching corresponding source when redistributing images or APKs. [OpenWrt license texts](https://github.com/openwrt/openwrt/tree/main/LICENSES)
