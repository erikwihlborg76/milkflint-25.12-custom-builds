#!/usr/bin/env python3
"""Exercise the boot script with fixture UCI and mode-switch commands."""

import copy
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BOARD = "zyxel,ex5601-t0-ubootmod"
PORTS = ["lan1", "lan2", "lan3", "lan4"]
AP_ARGS = ["provision-ap", "10.0.0.9", "255.255.255.0", "10.0.0.1", "10.0.0.1"]


def run_uci(state, args):
    operation, key = [arg for arg in args if arg != "-q"]
    failures = state["failures"]
    if f"{operation} {key}" in failures:
        return 1
    key, _, value = key.partition("=")
    cfg, *parts = key.split(".")
    disk = state["config"]
    delta = state["delta"]
    if operation == "commit":
        if cfg in delta:
            disk[cfg] = delta.pop(cfg)
        return 0
    if operation == "revert":
        delta.pop(cfg, None)
        return 0
    section = parts[0].replace("@device[0]", "bridge")
    package = delta.get(cfg, disk.get(cfg, {}))
    option = parts[1] if len(parts) == 2 else ".type"
    if operation == "get":
        result = package.get(section, {}).get(option)
        if result is None:
            return 1
        print(" ".join(result) if isinstance(result, list) else result)
        return 0
    package = delta.setdefault(cfg, copy.deepcopy(package))
    if operation == "set":
        package.setdefault(section, {})[option] = value
    elif operation == "delete":
        if option not in package.get(section, {}):
            return 1
        del package[section][option]
    elif operation == "add_list":
        package[section].setdefault(option, []).append(value)
    else:
        raise AssertionError(f"Unexpected UCI command {args}")
    return 0


def run_helper(state, args):
    # This fixture models the helper's output and interruptions. The Rust
    # unit tests independently exercise the real native transformation.
    assert args == AP_ARGS, args
    config = state["config"]
    delta = state["delta"]
    if "helper" in state["failures"]:
        print("injected helper failure", file=sys.stderr)
        return 1
    if "milkflint_router" not in config:
        router = copy.deepcopy(delta["network"]["lan"])
        leases = copy.deepcopy(delta["dhcp"]["lan"])
        assert router["ipaddr"] == ["10.0.0.1/24"]
        assert (leases["ignore"], leases["start"], leases["limit"]) == ("0", "100", "150")
        config["milkflint_router"] = {"mode": {"port": "wan"}, "network_lan": router, "dhcp_lan": leases}
    if "interrupted" in state["failures"]:
        state["delta"]["network"] = {"lan": {"ipaddr": "192.0.2.1"}}
        return 1
    for package in ("network", "dhcp"):
        if package in delta:
            config[package] = delta.pop(package)
    config["network"]["lan"].update(proto="static", ipaddr="10.0.0.9", netmask="255.255.255.0",
                                   gateway="10.0.0.1", dns=["10.0.0.1"])
    config["network"]["bridge"]["ports"] = PORTS + ["wan"]
    for section in ("wan", "wan6"):
        config["network"][section] = {"proto": "none", "auto": "0"}
    config["dhcp"]["lan"].update(ignore="1", dhcpv6="disabled", ra="disabled", ndp="disabled")
    config["sqm"]["wan"]["enabled"] = config["upnpd"]["config"]["enabled"] = "0"
    config["milkflint"]["mode"] = {"mode": "ap"}
    if "incorrect-result" in state["failures"]:
        config["network"]["lan"]["gateway"] = "10.0.0.2"
    return 0


def fixture_command(filename, program, args):
    path = Path(filename)
    state = json.loads(path.read_text(encoding="utf-8"))
    state["calls"].append([program, *args])
    if program == "uci":
        result = run_uci(state, args)
    elif program == "mode-switch":
        result = run_helper(state, args)
    else:
        assert program in ("dnsmasq", "odhcpd") and args == ["disable"], (program, args)
        state["services"][program] = False
        result = 0
    path.write_text(json.dumps(state), encoding="utf-8")
    return result


class BootFixture:
    def __init__(self, path):
        self.path = path
        self.shell = os.environ.get("EX5601_TEST_SHELL") or shutil.which("sh")
        if not self.shell:
            raise RuntimeError("A POSIX shell is required for the role-default tests")
        self.state_file = path / "state.json"
        self.state = {
            "config": {
                "network": {"bridge": {"name": "br-lan", "ports": PORTS},
                            "lan": {"proto": "static", "ipaddr": ["192.168.1.1/24"]},
                            "wan": {"device": "wan", "proto": "dhcp"}, "wan6": {"proto": "dhcpv6"}},
                "dhcp": {"lan": {"ignore": "0", "ra": "server", "dhcpv6": "server"}},
                "sqm": {"wan": {"enabled": "1"}}, "upnpd": {"config": {"enabled": "1"}},
                "milkflint": {},
            },
            "delta": {}, "calls": [], "failures": [], "services": {"dnsmasq": True, "odhcpd": True},
        }
        program = (ROOT / "files/ex5601-defaults").read_text(encoding="utf-8")
        # Only the fixture copy is redirected. Production keeps fixed boot paths.
        for absolute in (
            "/rom/etc/ex5601-role", "/tmp/sysinfo/board_name", "/tmp/sysupgrade.tar",
            "/sysupgrade.tgz", "/usr/libexec/milkflint/mode-switch", "/dev/log", "/dev/kmsg",
            "/etc/ex5601-ap.pending", "/etc/init.d/", "/etc/rc.d/",
        ):
            program = program.replace(absolute, "." + absolute)
        self.put("defaults.sh", program)
        entry = Path(__file__).resolve().as_posix()
        for command in ("bin/uci", "usr/libexec/milkflint/mode-switch", "etc/init.d/dnsmasq", "etc/init.d/odhcpd"):
            args = [Path(sys.executable).as_posix(), entry, "--fixture", self.state_file.as_posix(), Path(command).name]
            script = "#!/bin/sh\nexec " + shlex.join(args) + ' "$@"\n'
            self.put(command, script).chmod(0o755)
        for name in ("ubus", "ip", "ping", "sleep"):
            self.put(f"bin/{name}", "#!/bin/sh\necho 'unexpected network or wait command' >&2\nexit 99\n").chmod(0o755)
        self.role("router")
        self.put("tmp/sysinfo/board_name", BOARD + "\n")

    def put(self, name, content):
        dest = self.path / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8", newline="\n")
        return dest

    def role(self, value):
        self.put("rom/etc/ex5601-role", value + "\n")

    def boot(self):
        self.state_file.write_text(json.dumps(self.state), encoding="utf-8")
        env = os.environ.copy()
        env["PATH"] = str(self.path / "bin") + os.pathsep + env["PATH"]
        result = subprocess.run([self.shell, "./defaults.sh"], cwd=self.path, env=env,
                                text=True, capture_output=True, timeout=30, check=False)
        self.state = json.loads(self.state_file.read_text(encoding="utf-8"))
        return result


class RoleDefaultsTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.fixture = BootFixture(Path(self.directory.name).resolve())

    def test_router_defaults(self):
        result = self.fixture.boot()
        self.assertEqual(result.returncode, 0, result.stderr)
        config = self.fixture.state["config"]
        self.assertEqual(config["network"]["lan"]["ipaddr"], ["10.0.0.1/24"])
        self.assertEqual(config["network"]["bridge"]["ports"], PORTS)
        self.assertEqual(config["network"]["wan"]["device"], "wan")
        self.assertEqual(config["milkflint"]["mode"]["mode"], "router")
        self.assertEqual({key: config["dhcp"]["lan"][key] for key in ("ignore", "start", "limit")},
                         {"ignore": "0", "start": "100", "limit": "150"})

    def test_ap_defaults_are_independent_of_link_and_gateway(self):
        for scenario in ("offline", "lan2-only", "wan-connected", "unreachable-gateway"):
            with self.subTest(scenario=scenario):
                fixture = BootFixture(self.fixture.path / scenario)
                fixture.role("ap")
                for port in ("lan2", "wan"):
                    carrier = (port, scenario) in (("lan2", "lan2-only"), ("wan", "wan-connected"),
                                                     ("wan", "unreachable-gateway"))
                    fixture.put(f"sys/class/net/{port}/carrier", str(int(carrier)))
                result = fixture.boot()
                self.assertEqual(result.returncode, 0, result.stderr)
                config = fixture.state["config"]
                self.assertEqual(config["milkflint"]["mode"]["mode"], "ap")
                self.assertEqual(config["network"]["lan"]["ipaddr"], "10.0.0.9")
                self.assertEqual(config["network"]["lan"]["gateway"], "10.0.0.1")
                self.assertEqual(config["network"]["bridge"]["ports"], PORTS + ["wan"])
                self.assertEqual(config["network"]["wan"]["proto"], "none")
                self.assertEqual(config["network"]["wan6"]["proto"], "none")
                self.assertEqual(config["dhcp"]["lan"]["ignore"], "1")
                self.assertNotIn(["uci", "commit", "dhcp"], fixture.state["calls"])
                self.assertEqual(config["milkflint_router"]["network_lan"]["ipaddr"], ["10.0.0.1/24"])
                self.assertEqual([call for call in fixture.state["calls"] if call[0] == "mode-switch"],
                                 [["mode-switch", *AP_ARGS]])

    def test_preserved_router_ap_and_custom_settings(self):
        for name, mode, ip, archive in (("router", "router", "10.0.0.1", "sysupgrade.tgz"),
                                        ("ap", "ap", "10.0.0.9", "tmp/sysupgrade.tar"),
                                        ("custom", "router", "192.0.2.2", "sysupgrade.tgz")):
            with self.subTest(name=name):
                fixture = BootFixture(self.fixture.path / name)
                fixture.role("ap" if mode == "router" else "router")
                fixture.state["config"]["milkflint"]["mode"] = {"mode": mode}
                fixture.state["config"]["network"]["lan"]["ipaddr"] = [ip + "/24"]
                before = copy.deepcopy(fixture.state["config"])
                fixture.put(archive, "restore fixture")
                legacy = fixture.put("etc/ex5601-ap.pending", "")
                result = fixture.boot()
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(fixture.state["config"], before)
                self.assertEqual(fixture.state["calls"], [])
                self.assertFalse(legacy.exists())

    def test_recovery_and_other_boards_are_untouched(self):
        self.fixture.put("tmp/sysinfo/board_name", "different,board\n")
        self.assertEqual(self.fixture.boot().returncode, 0)
        self.fixture.put("tmp/sysinfo/board_name", BOARD + "\n")
        (self.fixture.path / "rom/etc/ex5601-role").unlink()
        self.assertEqual(self.fixture.boot().returncode, 0)
        self.assertEqual(self.fixture.state["calls"], [])

    def test_invalid_firmware_role(self):
        self.fixture.role("invalid")
        self.assertNotEqual(self.fixture.boot().returncode, 0)
        self.assertEqual(self.fixture.state["calls"], [])

    def test_ap_failure_suppresses_lan_dhcp_and_preserves_local_access(self):
        for scenario in ("missing", "helper", "incorrect-result", "set dhcp.lan.start=100"):
            with self.subTest(scenario=scenario):
                fixture = BootFixture(self.fixture.path / scenario.replace(" ", "-"))
                fixture.role("ap")
                if scenario == "missing":
                    (fixture.path / "usr/libexec/milkflint/mode-switch").unlink()
                else:
                    fixture.state["failures"] = [scenario]
                result = fixture.boot()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("retry on the next boot", result.stderr)
                self.assertEqual(fixture.state["config"]["network"]["lan"]["ipaddr"], ["10.0.0.9/24"])
                dhcp = fixture.state["config"]["dhcp"]["lan"]
                self.assertEqual([dhcp[key] for key in ("ignore", "dhcpv6", "ra", "ndp")],
                                 ["1", "disabled", "disabled", "disabled"])

    def test_uci_write_and_commit_failures_disable_dhcp_startup(self):
        for failure in ("set dhcp.lan.ignore=1", "commit dhcp"):
            with self.subTest(failure=failure):
                fixture = BootFixture(self.fixture.path / failure.replace(" ", "-"))
                fixture.role("ap")
                fixture.state["failures"] = ["helper", failure]
                self.assertNotEqual(fixture.boot().returncode, 0)
                self.assertEqual(fixture.state["services"], {"dnsmasq": False, "odhcpd": False})
                self.assertEqual(fixture.state["config"]["network"]["lan"]["ipaddr"], ["10.0.0.9/24"])

    def test_interrupted_and_repeated_ap_boots_preserve_router_snapshot(self):
        self.fixture.role("ap")
        self.fixture.state["failures"] = ["interrupted"]
        self.assertNotEqual(self.fixture.boot().returncode, 0)
        saved = copy.deepcopy(self.fixture.state["config"]["milkflint_router"])
        self.assertEqual(saved["network_lan"]["ipaddr"], ["10.0.0.1/24"])
        self.assertEqual(saved["dhcp_lan"]["ignore"], "0")
        self.fixture.state["failures"] = []
        for _ in range(2):
            result = self.fixture.boot()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.fixture.state["config"]["milkflint_router"], saved)
            self.assertEqual(self.fixture.state["config"]["network"]["bridge"]["ports"], PORTS + ["wan"])


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--fixture":
        sys.exit(fixture_command(sys.argv[2], sys.argv[3], sys.argv[4:]))
    unittest.main(verbosity=2)
