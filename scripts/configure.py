#!/usr/bin/env python3
"""Merge and check OpenWrt Kconfig files."""

import argparse
import re
from pathlib import Path

PROFILE = "zyxel_ex5601-t0-ubootmod"
PROFILE_SYMBOL = f"CONFIG_TARGET_DEVICE_mediatek_filogic_DEVICE_{PROFILE}"
REQUIRED = (
    "TARGET_mediatek", "TARGET_mediatek_filogic", "TARGET_MULTI_PROFILE",
    "TARGET_PER_DEVICE_ROOTFS", "TARGET_ROOTFS_SQUASHFS", "USE_APK",
    "SIGNED_PACKAGES", "PACKAGE_milkflint-ui", "PACKAGE_milkflint-daemon",
    "PACKAGE_wpad-mbedtls", "PACKAGE_sqm-scripts",
)
PROFILE_DEFAULT_PROVIDERS = {"CONFIG_PACKAGE_dnsmasq", "CONFIG_PACKAGE_wpad-basic-mbedtls"}


def setting(line):
    disabled = re.fullmatch(r"# (CONFIG_[^\s=]+) is not set", line)
    if disabled:
        return disabled[1], "n"
    enabled = re.fullmatch(r"(CONFIG_[^\s=]+)=(.*)", line)
    if enabled:
        return enabled[1], enabled[2]
    return None


def settings(lines):
    result = {}
    for line in lines:
        entry = setting(line)
        if entry:
            name, value = entry
            if name in result:
                raise ValueError(f"duplicate config symbol: {name}")
            result[name] = value
    return result


def merged(source, repo, full):
    base = (source / "milkflint/diffconfig").read_text().splitlines()
    settings(base)
    overrides = [
        line
        for name in ("zyxel-ex5601-ubootmod", "repositories")
        for line in (repo / f"configs/{name}.config").read_text().splitlines()
    ]
    if not full:
        overrides.append("# CONFIG_ALL_KMODS is not set")
    changed = settings(overrides)
    return [line for line in base if not setting(line) or setting(line)[0] not in changed] + overrides


def device_packages(source):
    definition = (source / "target/linux/mediatek/image/filogic.mk").read_text()
    profile = re.search(rf"^define Device/{PROFILE}\s*\n(.*?)^endef$", definition, re.M | re.S)
    if not profile or not re.search(rf"^TARGET_DEVICES\s*\+=\s*{PROFILE}$", definition, re.M):
        raise ValueError(f"Missing enabled device definition for {PROFILE}")
    packages = re.search(r"^\s*DEVICE_PACKAGES\s*:=\s*([^\n]+)", profile[1], re.M)
    required = {"kmod-mt7915e", "kmod-mt7986-firmware", "mt7986-wo-firmware", "kmod-usb3"}
    if not packages or not required.issubset(packages[1].split()):
        raise ValueError("EX5601 device package definition has changed")
    return sorted(item for item in packages[1].split() if not item.startswith("-"))


def validate(source, wanted, full):
    actual = settings((source / ".config").read_text().splitlines())
    problems = []
    for name in REQUIRED:
        if actual.get(f"CONFIG_{name}") != "y":
            problems.append(f"required CONFIG_{name}=y")
    for name, value in wanted.items():
        if name in PROFILE_DEFAULT_PROVIDERS and value == "n" and actual.get(name) == "m":
            # MODULE_DEFAULT selects profile defaults as build-only packages.
            # The manifest and the embedded APK database check their exclusion.
            print(f"{name}=m (available to the build, excluded from the image)")
            continue
        if actual.get(name, "n") != value:
            problems.append(f"{name}: expected {value}, got {actual.get(name, 'unset')}")
    profiles = [
        name for name, value in actual.items()
        if re.fullmatch(r"CONFIG_TARGET_DEVICE_.+_DEVICE_.+", name) and value in ("y", "m")
    ]
    if profiles != [PROFILE_SYMBOL]:
        problems.append(f"expected only {PROFILE_SYMBOL}, got {profiles}")
    if (actual.get("CONFIG_ALL_KMODS") == "y") != full:
        problems.append("CONFIG_ALL_KMODS does not match the requested mode")
    if actual.get("CONFIG_BUILDBOT") in ("m", "y"):
        problems.append("CONFIG_BUILDBOT enables an external OpenWrt kmod feed")
    for package in device_packages(source):
        if actual.get(f"CONFIG_PACKAGE_{package}") not in ("m", "y"):
            problems.append(f"missing EX5601 package {package}")
    if problems:
        raise ValueError("\n".join(problems))
    print(f"Configuration verified for {PROFILE} ({'full' if full else 'firmware-only'})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("merge", "validate"))
    parser.add_argument("source", type=Path)
    parser.add_argument("mode", choices=("firmware", "full"))
    args = parser.parse_args()
    source = args.source
    full = args.mode == "full"
    try:
        lines = merged(source, Path(__file__).resolve().parents[1], full)
        if args.command == "merge":
            device_packages(source)
            (source / ".config").write_text("\n".join(lines) + "\n", newline="\n")
        else:
            validate(source, settings(lines), full)
    except ValueError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
