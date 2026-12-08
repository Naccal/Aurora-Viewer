"""Exercise audit decisions and failure paths using synthetic data only.

These tests never access a headset, start ADB or connect to a Second Life grid.
The fixture resembles AOSP vkjson's documented structure; its favourable GPU
values are invented test inputs, not measurements of a Meta Quest device.
"""

from __future__ import annotations

import copy
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from quest import audit


ROOT = Path(__file__).resolve().parents[2]
POLICY = audit.read_json(ROOT / "quest/policy.json")


def synthetic_instance() -> dict:
    """Return independent, deliberately favourable vkjson data for decision tests."""
    return {"devices": [{
        "properties": {
            "deviceName": "SYNTHETIC TEST GPU — NOT A QUEST MEASUREMENT",
            "apiVersion": (1 << 22) | (3 << 12),
            "pipelineCacheUUID": "identifier-not-to-be-copied",
            "limits": {
                "maxPerStageDescriptorStorageBuffers": 8,
                "maxDescriptorSetStorageBuffers": 16,
            },
        },
        "features": {
            "drawIndirectFirstInstance": 1,
            "shaderSampledImageArrayDynamicIndexing": 1,
            "textureCompressionBC": 0,
            "textureCompressionASTC_LDR": 1,
            "textureCompressionETC2": 1,
        },
        "core12": {
            "features": {
                "shaderSampledImageArrayNonUniformIndexing": 1,
                "descriptorBindingSampledImageUpdateAfterBind": 1,
                "shaderStorageImageArrayNonUniformIndexing": 1,
                "descriptorBindingStorageImageUpdateAfterBind": 1,
                "shaderStorageBufferArrayNonUniformIndexing": 1,
                "descriptorBindingStorageBufferUpdateAfterBind": 1,
            },
            "properties": {
                "maxDescriptorSetUpdateAfterBindSampledImages": 64,
                "maxDescriptorSetUpdateAfterBindStorageImages": 64,
                "maxDescriptorSetUpdateAfterBindStorageBuffers": 64,
                "maxPerStageDescriptorUpdateAfterBindSampledImages": 64,
                "maxPerStageDescriptorUpdateAfterBindStorageImages": 64,
                "maxPerStageDescriptorUpdateAfterBindStorageBuffers": 64,
            },
        },
        "idProperties": {"deviceUUID": "private-device-identifier"},
    }]}


class GpuDecisionTests(unittest.TestCase):
    """Protect the evidence boundary and the pinned renderer's preconditions."""

    def test_favourable_report_never_certifies_application(self):
        """All necessary raw values still leave wgpu/OpenXR/application unverified."""
        report = audit.analyse_gpu(synthetic_instance(), POLICY)
        self.assertEqual(report["required_failures"], [])
        self.assertEqual(report["required_unknowns"], [])
        self.assertEqual(report["verdict"], "unverified")
        self.assertFalse(report["compatibility_confirmed"])
        self.assertEqual(len(report["pending_application_checks"]), 4)

    def test_missing_core12_is_unknown_not_false_or_supported(self):
        """An older system report lacking extended fields cannot answer their checks."""
        data = synthetic_instance()
        del data["devices"][0]["core12"]
        report = audit.analyse_gpu(data, POLICY)
        self.assertEqual(report["required_failures"], [])
        self.assertEqual(len(report["required_unknowns"]), 12)

    def test_one_grouped_feature_failure_blocks_preconditions(self):
        """Storage-image update-after-bind is required by wgpu's whole group."""
        data = synthetic_instance()
        data["devices"][0]["core12"]["features"]["descriptorBindingStorageImageUpdateAfterBind"] = 0
        report = audit.analyse_gpu(data, POLICY)
        self.assertIn("descriptorBindingStorageImageUpdateAfterBind", report["required_failures"])
        self.assertEqual(report["verdict"], "blocked-by-reported-preconditions")

    def test_array_boundary_and_smallest_limit(self):
        """A single array constituent below 64 fails, even if others are large."""
        data = synthetic_instance()
        values = data["devices"][0]["core12"]["properties"]
        for key in values:
            values[key] = 100000
        key = "maxDescriptorSetUpdateAfterBindStorageBuffers"
        values[key] = 63
        self.assertIn(key, audit.analyse_gpu(data, POLICY)["required_failures"])
        values[key] = 64
        self.assertEqual(audit.analyse_gpu(data, POLICY)["required_failures"], [])

    def test_raw_storage_stage_limit_is_not_enough(self):
        """Six raw stage buffers do not bypass the set bound divided across two stages."""
        data = synthetic_instance()
        data["devices"][0]["properties"]["limits"]["maxDescriptorSetStorageBuffers"] = 10
        self.assertIn("fragment-storage-set", audit.analyse_gpu(data, POLICY)["required_failures"])

    def test_malformed_values_remain_unknown(self):
        """Strings, floats and booleans must not invent numeric GPU limits."""
        data = synthetic_instance()
        device = data["devices"][0]
        device["features"]["drawIndirectFirstInstance"] = "true"
        device["properties"]["limits"]["maxPerStageDescriptorStorageBuffers"] = True
        device["properties"]["apiVersion"] = "1.3.0"
        report = audit.analyse_gpu(data, POLICY)
        self.assertIn("indirect-first-instance", report["required_unknowns"])
        self.assertIn("fragment-storage-stage", report["required_unknowns"])
        self.assertIn("vulkan-1.3", report["required_unknowns"])

    def test_lower_api_and_nonzero_variant_fail(self):
        """Vulkan 1.2 and a different API variant fail this exact bootstrap policy."""
        for version in [(1 << 22) | (2 << 12), (1 << 29) | (1 << 22) | (3 << 12)]:
            with self.subTest(version=version):
                data = synthetic_instance()
                data["devices"][0]["properties"]["apiVersion"] = version
                self.assertIn("vulkan-1.3", audit.analyse_gpu(data, POLICY)["required_failures"])

    def test_optional_bc_absence_does_not_block(self):
        """A GPU BC flag of zero records a failed optional check, not a hard blocker."""
        report = audit.analyse_gpu(synthetic_instance(), POLICY)
        bc = next(row for row in report["checks"] if row["id"] == "textureCompressionBC")
        self.assertEqual(bc["status"], "fail")
        self.assertFalse(bc["required"])
        self.assertNotIn("textureCompressionBC", report["required_failures"])

    def test_reports_omit_unrelated_device_identifiers(self):
        """System UUID fields must not leak through a whole-device copy."""
        text = json.dumps(audit.analyse_gpu(synthetic_instance(), POLICY))
        self.assertNotIn("private-device-identifier", text)
        self.assertNotIn("identifier-not-to-be-copied", text)

    def test_multiple_devices_require_explicit_selection(self):
        """Choose a GPU deliberately when a capture contains more than one device."""
        data = synthetic_instance()
        data["devices"].append(copy.deepcopy(data["devices"][0]))
        with self.assertRaises(audit.AuditError):
            audit.analyse_gpu(data, POLICY)
        self.assertEqual(audit.analyse_gpu(data, POLICY, 1)["device_index"], 1)
        with self.assertRaises(audit.AuditError):
            audit.analyse_gpu(data, POLICY, -1)

    def test_invalid_instance_shapes_are_rejected(self):
        """Malformed captures must fail instead of yielding an empty successful audit."""
        for data in [{}, {"devices": []}, {"devices": [3]}, {"devices": "gpu"}]:
            with self.subTest(data=data), self.assertRaises(audit.AuditError):
                audit.analyse_gpu(data, POLICY)


class CollectorTests(unittest.TestCase):
    """Check selection, read-only argv and error behaviour without running ADB."""

    def test_unauthorised_and_ambiguous_devices_are_rejected(self):
        """Never guess among headsets or use one awaiting USB authorisation."""
        with self.assertRaises(audit.AuditError):
            audit.select_serial("List of devices attached\nx\tunauthorized\n", None)
        with self.assertRaises(audit.AuditError):
            audit.select_serial("x\tdevice\ny\tdevice\n", None)
        self.assertEqual(audit.select_serial("x\tdevice\ny\tdevice\n", "y"), "y")

    def test_collection_uses_only_allowlisted_queries_and_hides_serial(self):
        """Collection requests five named properties and vkjson, with no device writes."""
        responses = ["List of devices attached\nPRIVATE-SERIAL\tdevice\n"]
        responses += ["Synthetic model\n", "14\n", "34\n", "arm64-v8a\n", "test-build\n"]
        responses += [json.dumps(synthetic_instance())]
        with patch.object(audit, "run_capture", side_effect=responses) as run:
            report = audit.collect_gpu("adb", None, POLICY, None)
        calls = [call.args[0] for call in run.call_args_list]
        self.assertEqual(calls[0], ["adb", "devices"])
        self.assertEqual(calls[-1], ["adb", "-s", "PRIVATE-SERIAL", "exec-out", "cmd", "gpu", "vkjson"])
        self.assertTrue(all(call[4] == "getprop" for call in calls[1:-1]))
        self.assertNotIn("PRIVATE-SERIAL", json.dumps(report))
        self.assertEqual(report["evidence"], "adb-system-gpu-query")

    def test_failed_query_is_not_retried_or_treated_as_gpu_support(self):
        """A missing GPU service aborts collection with an actionable audit error."""
        with patch.object(audit, "run_capture", side_effect=audit.AuditError("query failed")) as run:
            with self.assertRaises(audit.AuditError):
                audit.collect_gpu("adb", None, POLICY, None)
        self.assertEqual(run.call_count, 1)

    def test_subprocess_timeout_and_missing_tool_are_classified(self):
        """Expected execution failures must not expose argv containing a device serial."""
        for failure in [FileNotFoundError(), subprocess.TimeoutExpired(["PRIVATE-SERIAL"], 30)]:
            with self.subTest(failure=type(failure).__name__):
                with patch.object(audit.subprocess, "run", side_effect=failure):
                    with self.assertRaises(audit.AuditError) as caught:
                        audit.run_capture(["adb", "PRIVATE-SERIAL"])
                self.assertNotIn("PRIVATE-SERIAL", str(caught.exception))


class InventoryAndCliTests(unittest.TestCase):
    """Protect inventory honesty, source drift detection and report handling."""

    def test_target_conditions_aliases_and_lock_candidates_are_preserved(self):
        """The inventory must not pretend to resolve a Cargo edge or cfg expression."""
        rows = audit.declaration_rows("Cargo.toml", {"dependencies": {
            "renamed": {"package": "original", "version": "1", "optional": True},
        }}, 'cfg(target_os = "android")', {"original": ["1.0.0", "1.1.0"]})
        self.assertEqual(rows[0]["package"], "original")
        self.assertEqual(rows[0]["lock_candidates"], ["1.0.0", "1.1.0"])
        self.assertTrue(rows[0]["declaration"]["optional"])
        self.assertIn("android", rows[0]["target_condition"])

    def test_actual_source_inventory_matches_audited_anchors(self):
        """Inventory the real checkout and verify the frozen audit still describes it."""
        report = audit.dependency_inventory(ROOT, POLICY)
        self.assertEqual(report["source_policy_drift"], [])
        self.assertEqual(report["manifest_count"], 18)
        self.assertEqual(report["locked_package_count"], 804)
        self.assertFalse(report["android_compiled"])
        self.assertFalse(report["cargo_features_resolved"])

    def test_policy_hash_mismatch_demands_reaudit(self):
        """A changed source anchor must prevent an old review from looking current."""
        policy = copy.deepcopy(POLICY)
        policy["source_hashes"]["Cargo.toml"] = "0" * 64
        report = audit.dependency_inventory(ROOT, policy)
        self.assertIn("Cargo.toml", report["source_policy_drift"])

    def test_numeric_and_boolean_decoding(self):
        """VkJSON integer forms are supported without accepting ambiguous types."""
        self.assertEqual(audit.integer("0x40"), 64)
        for value in [True, -1, 4.5, "bad", 1 << 32]:
            self.assertIsNone(audit.integer(value))
        self.assertIs(audit.boolean(0), False)
        self.assertIsNone(audit.boolean(2))

    def test_output_is_not_overwritten(self):
        """Preserve existing evidence rather than replacing it on a repeat invocation."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            audit.write_report(path, {"original": True})
            with self.assertRaises(FileExistsError):
                audit.write_report(path, {"replacement": True})
            self.assertEqual(audit.read_json(path), {"original": True})

    def test_failed_report_write_does_not_leave_truncated_evidence(self):
        """A serialization error must remove only the newly created output."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "invalid.json"
            with self.assertRaises(TypeError):
                audit.write_report(path, {"not_json": object()})
            self.assertFalse(path.exists())

    def test_external_input_and_command_output_are_bounded(self):
        """Oversized captures and real subprocess stdout must be rejected."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "large.json"
            path.write_text('{"example": 123}')
            with patch.object(audit, "MAX_REPORT_BYTES", 8):
                with self.assertRaises(audit.AuditError):
                    audit.read_json(path)
                with self.assertRaises(audit.AuditError):
                    audit.run_capture([sys.executable, "-c", "print('synthetic long output')"])

    def test_cli_blocker_and_malformed_input_have_distinct_exit_codes(self):
        """Known missing features save an exit-1 report; invalid input returns exit 2."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = synthetic_instance()
            data["devices"][0]["features"]["drawIndirectFirstInstance"] = False
            source = root / "input.json"
            source.write_text(json.dumps(data))
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(audit.main(["gpu", "--input", str(source), "--output", str(root / "blocked.json")]), 1)
                source.write_text("not JSON")
                self.assertEqual(audit.main(["gpu", "--input", str(source), "--output", str(root / "invalid.json")]), 2)
            self.assertTrue((root / "blocked.json").exists())
            self.assertFalse((root / "invalid.json").exists())


if __name__ == "__main__":
    unittest.main()
