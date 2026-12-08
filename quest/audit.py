#!/usr/bin/env python3
"""Inspect Aurora manifests and Android Vulkan facts without running the viewer.

Python 3.11+ and its standard library are sufficient. The dependency command
preserves Cargo declarations; it does not resolve Cargo features or compile
Android code. The GPU commands evaluate necessary Vulkan preconditions from
Android's vkjson report. They never certify wgpu, OpenXR or application support.

The collector uses only an explicit allowlist of read-only ADB commands. Device
serials and raw vkjson identifiers are deliberately absent from saved reports.
See README.md for the evidence boundary, JSON formats and command examples.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# Limit external reports and subprocess output to 16 MiB. This bounds parsing
# memory, while a timeout bounds a driver query that never returns.
MAX_REPORT_BYTES = 16 * 1024 * 1024
COMMAND_TIMEOUT_SECONDS = 30
POLICY_PATH = Path(__file__).with_name("policy.json")
DEPENDENCY_KINDS = ("dependencies", "build-dependencies", "dev-dependencies")
DEVICE_PROPERTIES = {
    "model": "ro.product.model",
    "android_release": "ro.build.version.release",
    "android_sdk": "ro.build.version.sdk",
    "abis": "ro.product.cpu.abilist",
    "os_incremental": "ro.build.version.incremental",
}


class AuditError(Exception):
    """An expected input, tool or environment failure suitable for CLI output."""


def read_json(path: Path) -> dict[str, Any]:
    """Read a bounded UTF-8 JSON object; reject invalid or oversized input.

    Only the caller-selected file is read. JSON is data, never executable code.
    A second size check covers a file that grows after its initial stat call.
    """
    if path.stat().st_size > MAX_REPORT_BYTES:
        raise AuditError("JSON input exceeds the 16 MiB limit")
    with path.open("rb") as stream:
        raw = stream.read(MAX_REPORT_BYTES + 1)
    if len(raw) > MAX_REPORT_BYTES:
        raise AuditError("JSON input exceeds the 16 MiB limit")
    value = json.loads(raw.decode("utf-8"))
    if not isinstance(value, dict):
        raise AuditError("JSON input must be an object")
    return value


def run_capture(command: list[str]) -> str:
    """Run argv without a shell and return bounded UTF-8 stdout.

    Temporary files keep potentially large driver output out of memory until
    its size has been checked. They close on success, failure and timeout.
    Error messages omit argv/stderr because an ADB serial can occur in either.
    This function never interprets device output or retries a failed command.
    """
    try:
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            result = subprocess.run(
                command, stdout=out, stderr=err, check=False,
                timeout=COMMAND_TIMEOUT_SECONDS,
            )
            if result.returncode != 0:
                raise AuditError(
                    f"External query failed (exit {result.returncode}); "
                    "check the tool, device authorisation and command availability"
                )
            out.seek(0)
            data = out.read(MAX_REPORT_BYTES + 1)
    except FileNotFoundError as exc:
        raise AuditError("Required executable is not installed or not on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise AuditError("External query exceeded the 30-second timeout") from exc
    if len(data) > MAX_REPORT_BYTES:
        raise AuditError("External query exceeded the 16 MiB output limit")
    return data.decode("utf-8")


def integer(value: Any) -> int | None:
    """Return an unsigned 32-bit value from a JSON integer or numeric string.

    All fields evaluated here are Vulkan uint32 values. Booleans, floats,
    out-of-range values and malformed strings are unknown rather than facts.
    """
    if type(value) is int:
        return value if 0 <= value <= 0xFFFFFFFF else None
    if isinstance(value, str):
        try:
            parsed = int(value, 16 if value.startswith("0x") else 10)
            return parsed if 0 <= parsed <= 0xFFFFFFFF else None
        except ValueError:
            return None
    return None


def boolean(value: Any) -> bool | None:
    """Decode Vulkan Bool32 (0/1) or a JSON boolean; all other values are unknown."""
    if type(value) is bool:
        return value
    if type(value) is int and value in (0, 1):
        return bool(value)
    return None


def lookup(document: dict[str, Any], path: str) -> Any:
    """Look up an explicit dot-separated object path; return None if absent.

    Paths come from the checked-in policy, not from the device. No recursive
    key search is used: a similarly named field in a different structure must
    not be mistaken for the required Vulkan feature or limit.
    """
    value: Any = document
    for key in path.split("."):
        if not isinstance(value, dict) or key not in value:
            return None
        value = value[key]
    return value


def evaluate_rule(device: dict[str, Any], rule: dict[str, Any]) -> dict[str, Any]:
    """Evaluate one policy rule as pass, fail or unknown without side effects.

    A pass means only that the reported necessary precondition is present.
    Missing/wrongly typed fields remain unknown. An explicit false or a known
    numeric value below the threshold fails a required precondition.
    """
    raw = lookup(device, rule["path"])
    if rule["kind"] == "bool":
        observed = boolean(raw)
        passed = observed
    elif rule["kind"] in ("minimum", "api_version"):
        observed = integer(raw)
        passed = None if observed is None else observed >= rule["minimum"]
        if rule["kind"] == "api_version" and observed is not None:
            # Vulkan API variants are distinct APIs; a nonzero variant is not
            # evidence of ordinary Vulkan 1.3 support (VK_API_VERSION_VARIANT).
            passed = passed and (observed >> 29) == 0
    else:
        raise AuditError("Unsupported rule kind in the audit policy")
    return {
        "id": rule["id"], "required": rule["required"],
        "path": rule["path"], "observed": observed,
        "minimum": rule.get("minimum"),
        "status": "unknown" if passed is None else "pass" if passed else "fail",
        "meaning": rule["meaning"],
    }


def analyse_gpu(
    instance: dict[str, Any], policy: dict[str, Any], device_index: int | None = None,
) -> dict[str, Any]:
    """Select one vkjson device and report necessary Vulkan preconditions.

    A multi-GPU capture requires an explicit zero-based index. Even a capture
    satisfying every rule produces an unverified verdict: the shell's driver
    report does not establish the app's driver, wgpu limits or an XR session.
    Raw UUIDs, memory dumps and unrelated JSON fields are never copied out.
    """
    devices = instance.get("devices")
    if not isinstance(devices, list) or not devices:
        raise AuditError("Expected a vkjson object with a nonempty devices array")
    if device_index is None:
        if len(devices) != 1:
            raise AuditError("Multiple Vulkan devices reported; supply --device-index")
        device_index = 0
    if device_index < 0 or device_index >= len(devices):
        raise AuditError("Device index is outside the Vulkan devices array")
    device = devices[device_index]
    if not isinstance(device, dict):
        raise AuditError("Selected Vulkan device must be an object")
    checks = [evaluate_rule(device, rule) for rule in policy["gpu_rules"]]
    failed = [row["id"] for row in checks if row["required"] and row["status"] == "fail"]
    unknown = [row["id"] for row in checks if row["required"] and row["status"] == "unknown"]
    # Always retain these separate gates, even when every raw feature passes.
    pending = [
        "Actual Android wgpu adapter features, adjusted limits and device creation",
        "Required texture/depth formats, shaders and pipeline creation",
        "Android OpenXR loader, runtime-selected GPU, session and stereo submission",
        "Application memory, sustained frame times, controls and lifecycle",
    ]
    name = lookup(device, "properties.deviceName")
    driver_name = lookup(device, "core12.properties.driverName")
    return {
        "schema_version": 1, "report_kind": "vulkan-preconditions",
        "evidence": "provided-vkjson", "policy_upstream_commit": policy["upstream_commit"],
        "policy_wgpu_commit": policy["wgpu_commit"], "device_index": device_index,
        "gpu_name": name[:256] if isinstance(name, str) else None,
        # Driver version encoding is vendor-specific; retain its numeric value
        # rather than incorrectly decoding it as another Vulkan API version.
        "driver_version_raw": integer(lookup(device, "properties.driverVersion")),
        "driver_name": driver_name[:256] if isinstance(driver_name, str) else None,
        "vendor_id": integer(lookup(device, "properties.vendorID")),
        "device_id": integer(lookup(device, "properties.deviceID")),
        "device_api_version": integer(lookup(device, "properties.apiVersion")),
        "verdict": "blocked-by-reported-preconditions" if failed else "unverified",
        "required_failures": failed, "required_unknowns": unknown,
        "checks": checks, "pending_application_checks": pending,
        "compatibility_confirmed": False,
    }


def select_serial(listing: str, requested: str | None) -> str:
    """Select a unique authorised ADB device; never return a guessed device.

    Serial numbers remain process-local. Offline/unauthorised devices are not
    usable, and multiple usable devices require the user's explicit selection.
    """
    devices: dict[str, str] = {}
    for line in listing.splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[1] in ("device", "offline", "unauthorized"):
            devices[fields[0]] = fields[1]
    if requested is not None:
        if devices.get(requested) != "device":
            raise AuditError("Selected ADB device is absent, offline or unauthorised")
        return requested
    usable = [serial for serial, state in devices.items() if state == "device"]
    if len(usable) != 1:
        raise AuditError("Connect one authorised headset, or select it with --serial")
    return usable[0]


def collect_gpu(
    adb: str, serial: str | None, policy: dict[str, Any], device_index: int | None,
) -> dict[str, Any]:
    """Collect allowlisted Android properties and vkjson over an existing ADB link.

    No application, package, setting, file or credential on the device is
    changed. The system GPU query may be absent on a particular Horizon OS
    build; that is an audit failure, never a positive capability result.
    """
    selected = select_serial(run_capture([adb, "devices"]), serial)
    command = [adb, "-s", selected, "exec-out"]
    metadata = {
        key: run_capture(command + ["getprop", prop]).strip()[:256] or None
        for key, prop in DEVICE_PROPERTIES.items()
    }
    raw = json.loads(run_capture(command + ["cmd", "gpu", "vkjson"]))
    if not isinstance(raw, dict):
        raise AuditError("Android GPU service returned a non-object report")
    result = analyse_gpu(raw, policy, device_index)
    result["evidence"] = "adb-system-gpu-query"
    result["collected_at_utc"] = datetime.now(timezone.utc).isoformat()
    result["android"] = metadata
    # Do not retain the serial, adb output, device/driver UUIDs or full getprop.
    return result


def read_toml(path: Path) -> dict[str, Any]:
    """Read a Cargo TOML file as data; errors propagate to the CLI handler."""
    with path.open("rb") as stream:
        return tomllib.load(stream)


def declaration_rows(
    manifest: str, document: dict[str, Any], target: str,
    lock_versions: dict[str, list[str]],
) -> list[dict[str, Any]]:
    """Preserve declarations in one dependency table without resolving cfg.

    lock_candidates are every package version with that name in Cargo.lock;
    they are deliberately not labelled as an exact per-edge Cargo resolution.
    """
    rows = []
    for kind in DEPENDENCY_KINDS:
        for alias, declaration in sorted(document.get(kind, {}).items()):
            details = {"version": declaration} if isinstance(declaration, str) else dict(declaration)
            package = details.get("package", alias)
            rows.append({
                "manifest": manifest, "target_condition": target, "kind": kind,
                "alias": alias, "package": package, "declaration": details,
                "lock_candidates": lock_versions.get(package, []),
            })
    return rows


def dependency_inventory(repo: Path, policy: dict[str, Any]) -> dict[str, Any]:
    """Inventory workspace manifests and lock candidates, and detect policy drift.

    This reads Cargo files and Git HEAD only. It does not call Cargo, access
    the network or determine whether a dependency is selected on Android.
    It supports Aurora's current crates/* workspace layout and explicitly
    rejects a changed layout so a partial inventory cannot look complete.
    """
    workspace = read_toml(repo / "Cargo.toml")
    if workspace.get("workspace", {}).get("members") != ["crates/*"]:
        raise AuditError("Workspace layout changed; update the manifest inventory first")
    packages = read_toml(repo / "Cargo.lock").get("package", [])
    versions: dict[str, list[str]] = {}
    for package in packages:
        versions.setdefault(package["name"], []).append(package["version"])
    manifests = [repo / "Cargo.toml", *sorted((repo / "crates").glob("*/Cargo.toml"))]
    if len(manifests) < 2:
        raise AuditError("Workspace crate manifests are missing; check the checkout")
    rows = []
    hashes = {}
    for path in manifests:
        relative = path.relative_to(repo).as_posix()
        hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
        document = read_toml(path)
        rows.extend(declaration_rows(relative, document, "all", versions))
        for target, table in sorted(document.get("target", {}).items()):
            rows.extend(declaration_rows(relative, table, target, versions))
    drift = []
    for relative, expected in policy["source_hashes"].items():
        path = repo / relative
        actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        if actual != expected:
            drift.append(relative)
    if set(hashes) != set(policy["manifest_paths"]):
        drift.append("workspace-manifest-set")
    head = run_capture(["git", "-C", str(repo), "rev-parse", "HEAD"]).strip()
    return {
        "schema_version": 1, "report_kind": "dependency-source-inventory",
        "checkout_commit": head, "policy_upstream_commit": policy["upstream_commit"],
        "evidence": "manifest-and-source-inspection", "android_compiled": False,
        "cargo_features_resolved": False, "locked_package_count": len(packages),
        "manifest_count": len(manifests), "source_policy_drift": sorted(drift),
        "manifest_hashes": hashes, "declarations": rows,
        "workspace_patches": workspace.get("patch", {}),
        "review": policy["dependency_reviews"],
    }


def write_report(path: Path, report: dict[str, Any]) -> None:
    """Create a UTF-8 JSON report without overwriting an existing file.

    Parent folders are created as needed. The output is deleted if writing
    fails, so a truncated report is not left looking like a completed result.
    Existing reports require a new output filename and are never removed.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    created = False
    try:
        with path.open("x", encoding="utf-8") as stream:
            created = True
            json.dump(report, stream, indent=2, ensure_ascii=True, allow_nan=False)
            stream.write("\n")
    except BaseException:
        if created:
            path.unlink(missing_ok=True)
        raise


def parser() -> argparse.ArgumentParser:
    """Describe explicit audit operations and their inputs; perform no work."""
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="operation", required=True)
    deps = sub.add_parser("dependencies", help="Inventory Cargo declarations; no compilation")
    deps.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    deps.add_argument("--output", type=Path, required=True)
    gpu = sub.add_parser("gpu", help="Analyse an existing Android vkjson file")
    gpu.add_argument("--input", type=Path, required=True)
    collect = sub.add_parser("collect", help="Read a connected Android device through ADB")
    collect.add_argument("--adb", default="adb", help="ADB executable or its path")
    collect.add_argument("--serial", help="Explicit ADB device; never stored in the report")
    for command in (gpu, collect):
        command.add_argument("--device-index", type=int, help="Explicit zero-based Vulkan device index")
        command.add_argument("--output", type=Path, required=True)
    return cli


def main(argv: list[str] | None = None) -> int:
    """Run one operation; return 0 for a report, 1 for a blocker, 2 for an error.

    Exit 0 never means application compatibility. For GPU reports it can still
    contain unknown fields and always contains unverified application gates.
    Dependency exit 1 means reviewed source anchors need a fresh audit.
    """
    args = parser().parse_args(argv)
    try:
        if args.output.exists():
            raise AuditError("Output already exists; choose a new report filename")
        policy = read_json(POLICY_PATH)
        if args.operation == "dependencies":
            result = dependency_inventory(args.repo.resolve(), policy)
            blocked = bool(result["source_policy_drift"])
        elif args.operation == "gpu":
            result = analyse_gpu(read_json(args.input), policy, args.device_index)
            blocked = bool(result["required_failures"])
        else:
            result = collect_gpu(args.adb, args.serial, policy, args.device_index)
            blocked = bool(result["required_failures"])
        # Record the exact policy and tool bytes used, including local changes,
        # so a report remains attributable after branches or thresholds move.
        result["policy_sha256"] = hashlib.sha256(POLICY_PATH.read_bytes()).hexdigest()
        result["audit_tool_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        write_report(args.output, result)
        print(f"Saved {result['report_kind']}. Android application compatibility remains unverified.")
        return 1 if blocked else 0
    except (AuditError, OSError, ValueError, UnicodeError, RecursionError) as exc:
        # JSON/type failures are reported without echoing raw external data.
        message = str(exc) if isinstance(exc, AuditError) else type(exc).__name__
        print(f"Audit could not complete: {message}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
