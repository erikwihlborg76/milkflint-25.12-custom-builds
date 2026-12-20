#!/usr/bin/env python3
"""Verify an EX5601 OpenWrt U-Boot build and stage its artifacts."""

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import tempfile
import zlib
from pathlib import Path

from configure import PROFILE, device_packages, settings

BOARD = "zyxel,ex5601-t0-ubootmod"
UPGRADE = f"-{PROFILE}-squashfs-sysupgrade.itb"
RECOVERY = f"-{PROFILE}-initramfs-recovery.itb"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def run(*command):
    return subprocess.check_output(command, text=True).strip()


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def only(paths, description):
    matches = list(paths)
    require(len(matches) == 1, f"Expected one {description}, found {matches}")
    return matches[0]


def fdt(file, node, key, kind="s"):
    return run("fdtget", "-t", kind, file, node, key)


def children(file, node):
    return run("fdtget", "-l", file, node).splitlines()


def check_layout(dtb, length):
    require(fdt(dtb, "/", "compatible").split()[0] == BOARD, "Wrong FIT device tree")
    pending = ["/"]
    while pending:
        parent = pending.pop()
        if parent.endswith("/partition@580000"):
            break
        pending.extend(parent.rstrip("/") + "/" + node for node in children(dtb, parent))
    else:
        raise ValueError("Missing EX5601 U-Boot UBI partition")
    reg = [int(value, 16) for value in fdt(dtb, parent, "reg", "x").split()]
    require(reg == [0x580000, 0x1DA80000], f"Unexpected UBI geometry: {reg}")
    require(fdt(dtb, parent, "label") == "ubi", "Wrong UBI partition label")
    volume = parent + "/volumes/ubi-volume-fit"
    require(fdt(dtb, volume, "volname") == "fit", "Missing FIT UBI volume")
    require(fdt(dtb, volume, "phandle", "x") == fdt(dtb, "/chosen", "rootdisk", "x"),
            "The device tree does not boot from the FIT UBI volume")
    peb, page = 256 * 1024, 4096
    leb = peb - 2 * page
    # Reserve 2% for bad blocks, four UBI service PEBs, two 1 MiB environment
    # volumes, 5 extra PEBs from the factory recipe, and a 16 MiB overlay.
    blocks = reg[1] // peb
    reserved = math.ceil(blocks * 0.02) + 4 + 2 * math.ceil(1024**2 / leb) + 5
    needed = math.ceil(length / leb) + math.ceil(16 * 1024**2 / leb)
    require(needed <= blocks - reserved, "FIT and overlay exceed conservative UBI budget")
    print(f"EX5601 DTB verified, FIT {length} bytes, UBI budget {(blocks - reserved) * leb} bytes")


def check_fit(source, image, scratch, recovery=False):
    require(image.stat().st_size > 0, f"Empty image: {image.name}")
    mkimage = source / "staging_dir/host/bin/mkimage"
    dumpimage = only(source.glob("build_dir/host/u-boot-*/tools/dumpimage"), "host FIT dumpimage")
    print(run(mkimage, "-l", image))
    config = "/configurations/" + fdt(image, "/configurations", "default")
    kernel = fdt(image, config, "kernel")
    dt = fdt(image, config, "fdt")
    nodes = children(image, "/images")
    required = {kernel: "kernel", dt: "flat_dt"}
    if recovery:
        if "ramdisk" in run("fdtget", "-p", image, config).splitlines():
            required[fdt(image, config, "ramdisk")] = "ramdisk"
    else:
        rootfs = only(fdt(image, config, "loadables").split(), "FIT root filesystem")
        required[rootfs] = "filesystem"
    require(set(nodes) == set(required), f"Unexpected FIT components: {nodes}")
    result = {}
    for node, kind in required.items():
        path = f"/images/{node}"
        require(fdt(image, path, "type") == kind, f"Unexpected type for {node}")
        payload = scratch / f"{kind}.bin"
        run(dumpimage, "-T", "flat_dt", "-p", str(nodes.index(node)), "-o", payload, image)
        data = payload.read_bytes()
        hash_types = set()
        for child in children(image, path):
            entry = path + "/" + child
            algorithm = fdt(image, entry, "algo")
            value = bytes(int(part, 16) for part in fdt(image, entry, "value", "bx").split())
            calculated = (zlib.crc32(data).to_bytes(4, "big") if algorithm == "crc32"
                          else hashlib.new(algorithm, data, usedforsecurity=False).digest())
            require(value == calculated, f"FIT {node} {algorithm} mismatch")
            hash_types.add(algorithm)
        require("crc32" in hash_types and bool(hash_types - {"crc32"}), f"Missing FIT hashes for {node}")
        result[kind] = payload
    check_layout(result["flat_dt"], image.stat().st_size)
    return result


def metadata(source, image, scratch):
    destination = scratch / "sysupgrade-metadata.json"
    run(source / "staging_dir/host/bin/fwtool", "-i", destination, image)
    data = json.loads(destination.read_text())
    require(data["supported_devices"] == [BOARD], f"Unexpected firmware metadata: {data}")
    require(data["version"]["target"] == "mediatek/filogic", "Wrong firmware target")
    return destination


def check_role(source, root, role):
    overlay = source / "files"
    for path in ("etc/ex5601-role", "etc/uci-defaults/98-ex5601-role"):
        require((root / path).read_bytes() == (overlay / path).read_bytes(),
                f"Wrong firmware contents for {path}")
    require((root / "etc/ex5601-role").read_text().strip() == role, "Wrong firmware role")
    defaults = root / "etc/uci-defaults/98-ex5601-role"
    require(defaults.is_file() and (defaults.stat().st_mode & 0o777) == 0o755,
            "Role defaults script must have permissions 0755")
    helper = root / "usr/libexec/milkflint/mode-switch"
    target = root / "usr/sbin/milkflintd"
    require(helper.is_symlink() and helper.readlink() == Path("/usr/sbin/milkflintd"),
            "MilkFlint mode-switch must link to the firmware's milkflintd binary")
    require(target.is_file() and not target.is_symlink() and target.stat().st_mode & 0o111,
            "MilkFlint mode-switch target is missing or not executable")
    for path in ("etc/init.d/ex5601-ap", "etc/rc.d/S94ex5601-ap", "etc/ex5601-ap.pending"):
        legacy = root / path
        require(not legacy.exists() and not legacy.is_symlink(), f"Obsolete AP provisioning entry {path}")


def check_rootfs(source, squashfs, scratch, reports, expected, manifest_name, role):
    with squashfs.open("rb") as file:
        require(file.read(4) == b"hsqs", "FIT rootfs is not SquashFS")
    root = scratch / "root"
    # Check defaults and installed components in the actual firmware filesystem.
    run("unsquashfs", "-no-progress", "-processors", "1", "-d", root, squashfs,
        "etc", "lib/apk/db/installed", "sbin/sysupgrade", "usr/libexec/milkflint/mode-switch", "usr/sbin/milkflintd")
    check_role(source, root, role)
    installed = {}
    for stanza in (root / "lib/apk/db/installed").read_text().strip().split("\n\n"):
        fields = dict(line.split(":", 1) for line in stanza.splitlines() if ":" in line)
        installed[fields["P"]] = fields["V"]
    require(expected <= installed.keys(), f"Packages missing from rootfs: {sorted(expected - installed.keys())}")
    require(not {"wpad-basic-mbedtls", "dnsmasq"} & installed.keys(), "Unexpected provider in rootfs")
    (reports / manifest_name).write_text(
        "".join(f"{name} - {version}\n" for name, version in sorted(installed.items()))
    )
    (reports / "kernel-abi.txt").write_text(installed["kernel"] + "\n")
    print(f"Verified manifest packages: {', '.join(sorted(expected))}")
    apk_dir = root / "etc/apk"
    key = apk_dir / "keys/public-key.pem"
    require(key.read_bytes() == (source / "public-key.pem").read_bytes(),
            "Firmware does not trust this build's APK verification key")
    require((root / "sbin/sysupgrade").is_file(), "Firmware is missing OpenWrt sysupgrade")
    lists = sorted((apk_dir / "repositories.d").glob("*.list"))
    require(lists, "Missing APK distribution repositories")
    for path in lists:
        for line in path.read_text().splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                require("/kmods/" not in line, f"Unexpected external kmod repository in {path.name}")
    shutil.copytree(apk_dir / "repositories.d", reports / "apk-repositories")
    shutil.copytree(apk_dir / "keys", reports / "apk-public-keys")


def checksums(root):
    checksumfile = root / "SHA256SUMS"
    # Keep mutable logs outside this inventory so tee can finish writing
    # after validation.
    files = sorted(path for dirname in ("firmware", "recovery", "installation")
                   for path in (root / dirname).rglob("*") if path.is_file())
    checksumfile.write_text("".join(f"{digest(path)}  {path.relative_to(root)}\n" for path in files))
    subprocess.run(["sha256sum", "--check", checksumfile.name], cwd=root, check=True)


def collect(source, root):
    target = source / "bin/targets/mediatek/filogic"
    reports = root / "reports"
    final = settings((source / ".config").read_text().splitlines())
    role = (reports / "role.txt").read_text().strip()
    version = (reports / "upstream-version.txt").read_text().strip()
    require(role in ("router", "ap") and final.get("CONFIG_EXTRA_IMAGE_NAME") == f'"{role}"',
            "Build role and image configuration disagree")
    require(version and final.get("CONFIG_VERSION_NUMBER") == f'"{version}"',
            "Reported MilkFlint version and image configuration disagree")
    image = only(target.glob(f"*{UPGRADE}"), "EX5601 sysupgrade FIT")
    require(image.name.endswith(f"-{role}-mediatek-filogic{UPGRADE}"), "Image name omits the firmware role")
    require(list(target.glob("*sysupgrade*")) == [image], "Unexpected sysupgrade image in build output")
    profiles_path = target / "profiles.json"
    profiles = json.loads(profiles_path.read_text()) if profiles_path.exists() else {}
    if profiles:
        require(set(profiles["profiles"]) == {PROFILE}, "Unexpected device in profiles.json")
        profile = profiles["profiles"][PROFILE]
        require(profile["supported_devices"] == [BOARD], "Incorrect profile supported devices")
        info = only((item for item in profile["images"] if item["name"] == image.name), "sysupgrade entry")
        require(info["sha256"] == digest(image), "profiles.json checksum mismatch")
    manifest_name = image.name.removesuffix("-squashfs-sysupgrade.itb") + ".manifest"
    expected = set(device_packages(source)) | {
        "milkflint-ui", "milkflint-daemon", "luci", "luci-mod-system", "sqm-scripts", "wpad-mbedtls",
        "kmod-sched-cake", "ethtool",
    }
    if final.get("CONFIG_PACKAGE_milkflint-dns") == "y":
        expected.add("milkflint-dns")
    upstream_sums = target / "sha256sums"
    expected_sums = {}
    for line in upstream_sums.read_text().splitlines():
        checksum, name = line.split(maxsplit=1)
        expected_sums[name.removeprefix("*").removeprefix("./")] = checksum
    require(expected_sums.get(image.name) == digest(image), "OpenWrt sysupgrade checksum mismatch")
    with tempfile.TemporaryDirectory(prefix="ex5601-") as work:
        scratch = Path(work)
        shutil.copy2(metadata(source, image, scratch), reports)
        payloads = check_fit(source, image, scratch)
        check_rootfs(source, payloads["filesystem"], scratch, reports, expected, manifest_name, role)
        recovery_images = list(target.glob(f"*{RECOVERY}"))
        if final.get("CONFIG_TARGET_ROOTFS_INITRAMFS") == "y" or recovery_images:
            recovery = only(recovery_images, "EX5601 recovery FIT")
            require(expected_sums.get(recovery.name) == digest(recovery), "Recovery checksum mismatch")
            check_fit(source, recovery, scratch, recovery=True)
            (root / "recovery").mkdir()
            shutil.copy2(recovery, root / "recovery")
    for pattern in ("*.buildinfo", "profiles.json", upstream_sums.name):
        for path in target.glob(pattern):
            shutil.copy2(path, reports)
    if upstream_manifests := list(target.glob("*.manifest")):
        (reports / "upstream-manifests").mkdir()
        for path in upstream_manifests:
            shutil.copy2(path, reports / "upstream-manifests")
    installation = [path for path in target.glob(f"*-{PROFILE}-*")
                    if path.name.endswith(("-preloader.bin", "-bl31-uboot.fip", "-initramfs-factory.ubi"))]
    if installation:
        (root / "installation").mkdir()
        for path in installation:
            require(expected_sums.get(path.name) == digest(path), f"Checksum mismatch: {path.name}")
            shutil.copy2(path, root / "installation")
    (root / "firmware").mkdir()
    shutil.copy2(image, root / "firmware")
    checksums(root)
    print("EX5601 build artifact validation passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        collect(args.source.resolve(), args.output.resolve())
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"{error}\n")
