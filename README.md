# MilkFlint builds for the Zyxel EX5601-T0

Builds MilkFlint firmware for the **Zyxel EX5601-T0 with the OpenWrt U-Boot layout**. The image includes the kernel modules its packages require and the **System → Upgrade** page.

## Build on GitHub Actions

Select **Run workflow** on `main` and leave the upstream revision at `latest`. The workflow uses GitHub's Latest MilkFlint release when available and otherwise uses the most recently published MilkFlint release, including prereleases. To reproduce a previous build, enter its recorded commit SHA. [Build workflow](https://github.com/erikwihlborg76/milkflint-25.12-custom-builds/actions/workflows/build.yml) · [Upstream releases](https://github.com/OddBlueDog/openwrt/releases)

Download the firmware and checksums from the run's **Artifacts**. The report bundle records the release ref, exact source and build commits, feeds, patches, configuration, package manifest, and build and image checks.

## Build locally

Use Ubuntu 24.04 x86-64 with at least 24 GiB free on a case-sensitive filesystem. Install Rustup and make Node.js 24 and Corepack available for the upgrade UI. Under WSL, use the distribution's native filesystem.

```bash
bash scripts/install-deps.sh
corepack enable
mkdir -p artifacts/reports
set -o pipefail
bash scripts/build.sh all latest 2>&1 | tee artifacts/reports/local-build.log
```

Set `MILKFLINT_WORK_DIR` and `MILKFLINT_ARTIFACTS_DIR` to fresh directories for each run. The build applies the EX5601 patches and configuration override to the selected upstream source and rebuilds the patched upgrade UI using upstream's frozen pnpm install and packaging script.

## Upgrade

On a router already using the OpenWrt U-Boot layout, back up the configuration and retain a working recovery method. Verify the download with `sha256sum -c SHA256SUMS` and select the image in `firmware/` ending in `-zyxel_ex5601-t0-ubootmod-squashfs-sysupgrade.itb`. In MilkFlint, upload it under **System → Upgrade** and proceed only after the router accepts the image. From the command line, use `sysupgrade -T` for the preflight. The recovery image and installation files are in their own directories. Physical boot and network testing are pending. [Previous validated build](https://github.com/erikwihlborg76/milkflint-25.12-custom-builds/actions/runs/50450634367/artifacts/17299021241) · [Hardware checklist](https://github.com/erikwihlborg76/milkflint-25.12-custom-builds/blob/36f49295a70b73aceb646ebe869974992a65a3cd/docs/hardware-testing.md)

## Licensing

The local build automation is GPL-2.0-only. The patches follow the licenses of the source they modify. Preserve the upstream notices and the matching source references in the build reports when redistributing firmware. [License](LICENSE) · [MilkFlint](https://github.com/OddBlueDog/openwrt) · [OpenWrt](https://github.com/openwrt/openwrt)
