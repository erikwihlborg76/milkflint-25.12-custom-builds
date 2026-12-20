#!/usr/bin/env python3
"""Check the native AP interface and offline provisioning entry point."""

import argparse
import re
from pathlib import Path

MODE_SERVICE = Path("milkflint/rust/crates/milkflint-network/src/mode/service.rs")
MODE_SWITCH = MODE_SERVICE.with_name("switch.rs")
MODE_MODEL = MODE_SERVICE.with_name("model.rs")
TOOLS = Path("package/milkflint/milkflint-daemon/files/tools")
DISPATCHER = Path("milkflint/rust/crates/milkflintd/src/main.rs")
AP_ARGUMENTS = {
    "mode": "String",
    "proto": "String",
    "ipaddr": "String",
    "netmask": "String",
    "gateway": "String",
    "dns": "Array",
}


def check(source):
    registration = re.search(
        r'\bObject::new\s*\(\s*"milkflint\.mode"\s*\)(.*?)(?=\bObject::new\s*\(|\Z)',
        source, re.S,
    )
    if not registration:
        raise ValueError("could not find the milkflint.mode ubus object")
    methods = registration[1]
    if not re.search(r'\.method\s*\(\s*"status"\s*,\s*NO_ARGS\b', methods):
        raise ValueError("could not find the no-argument status method")
    switch = re.search(r'\.method\s*\(\s*"switch"\s*,\s*(\w+)', methods)
    if not switch:
        raise ValueError("could not find the switch method and its argument policy")
    policy = re.search(rf'\bconst\s+{switch[1]}\s*:\s*&Policy\s*=\s*&\[(.*?)\]', source, re.S)
    if not policy:
        raise ValueError("could not read the switch argument policy")
    arguments = dict(re.findall(r'\(\s*"(\w+)"\s*,\s*ArgType::(\w+)\s*,?\s*\)', policy[1]))
    for name, kind in AP_ARGUMENTS.items():
        if arguments.get(name) != kind:
            raise ValueError(f"switch argument {name} must be {kind}, found {arguments.get(name, 'missing')}")

    handler = re.search(r'(?ms)^(?P<indent>[ \t]*)pub\s+fn\s+switch\s*\(.*?^(?P=indent)\}', source)
    if not handler:
        raise ValueError("could not find the switch handler")
    for value in ("ap", "static"):
        if not re.search(rf'\bmatches!\s*\([^,]+,\s*[^)]*"{value}"', handler[0]):
            raise ValueError(f'could not verify that switch accepts "{value}"')
    if not re.search(r'"started"\s*:\s*true\b', handler[0]):
        raise ValueError('could not verify the switch reply contains "started": true')

    status = re.search(r'(?ms)^(?P<indent>[ \t]*)pub\s+async\s+fn\s+status\s*\(.*?^(?P=indent)\}', source)
    if not status:
        raise ValueError("could not find the status handler")
    for field in ("mode", "switching", "wan_port", "lan_now", "last"):
        if not re.search(rf'"{field}"\s*:', status[0]):
            raise ValueError(f"could not verify the status reply contains {field}")


def check_provisioning(root, patched):
    def read(path):
        return (root / path).read_text(encoding="utf-8")

    switch = read(MODE_SWITCH)
    for function in ("main", "to_ap", "to_router", "keep_router_mode", "lan_for_ap", "join_bridge", "set_mode"):
        if not re.search(rf'\bfn\s+{function}\b', switch):
            raise ValueError(f"native mode-switch function {function} is unavailable")
    if not re.search(r'\bfn\s+static_error\b', read(MODE_MODEL)):
        raise ValueError("native static address validation is unavailable")
    if "mode-switch" not in read(TOOLS).splitlines() or not re.search(
        r'\("mode-switch"\s*,.*?\bmode\s*::\s*switch\s*::\s*main\b', read(DISPATCHER), re.S
    ):
        raise ValueError("milkflintd no longer packages or dispatches the mode-switch helper")
    if patched:
        module = read(MODE_SWITCH.with_name("provision.rs"))
        if not re.search(r'"provision-ap".*?provision\s*::\s*run\s*\(', switch, re.S):
            raise ValueError("the offline command is missing from the patched dispatcher")
        if not all(re.search(rf'\b{name}\s*\(', module) for name in ("static_error", "apply_ap", "persist")):
            raise ValueError("the patched helper is missing native configuration or persistence checks")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="upstream MilkFlint checkout")
    parser.add_argument("--patched", action="store_true", help="verify the applied offline provisioning patch")
    args = parser.parse_args()
    try:
        check((args.source / MODE_SERVICE).read_text(encoding="utf-8"))
        check_provisioning(args.source, args.patched)
    except (OSError, ValueError) as error:
        parser.exit(1, f"MilkFlint AP interface needs review: {error}\n")
    print(f"MilkFlint AP interface verified in {'patched' if args.patched else 'upstream'} source")


if __name__ == "__main__":
    main()
