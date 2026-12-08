# Quest dependency and GPU audit tools

These Linux-host tools audit Aurora's source declarations and collect initial
Vulkan facts from a connected Android headset. They do not install an APK or
run Aurora on the headset. They use Python 3.11+ and its standard library.

Read [the source audit](DEPENDENCY_AUDIT.md) for findings and
[the project overview](../QUEST.md) for the port's scope and milestones.

## What is implemented

- A manifest/lockfile inventory that retains target conditions, dependency
  features, optional flags, package aliases and workspace source patches.
- A frozen, source-linked audit policy with hashes that detect when reviewed
  source files or the workspace manifest set change.
- A read-only ADB collector using Android's system GPU service.
- Pass/fail/unknown evaluation of 17 necessary Vulkan preconditions and three
  optional compression facts, based on Aurora and its pinned wgpu backend.
- Tests for the evidence boundary, malformed reports, threshold boundaries,
  device selection, source drift and expected tool failures.

**Physical Quest results: not collected. Android viewer compilation: not run.**
The automated tests use explicitly synthetic GPU data. No APK exists yet.

## Linux prerequisites and checkout

Use Python 3.11 or newer. Check with `python3 --version`. Linux Mint 22.x
normally provides a suitable Python; these scripts install no Python packages.
The dependency inventory also needs Git. Device collection additionally needs
ADB from the Android SDK Platform Tools, USB debugging/developer mode and an
authorised connection to the headset.

Official instructions:

- [Android SDK Platform Tools](https://developer.android.com/tools/releases/platform-tools)
- [Meta: testing an app on a device](https://developers.meta.com/vr/documentation/android-apps/enable-developer-mode/)

If the project is not checked out already:

```bash
git clone --filter=blob:none --single-branch --branch quest https://github.com/Naccal/Aurora-Viewer.git aurora-quest
cd aurora-quest
```

All commands below run from that repository's root. Reports go in `.scratch/`,
which the repository ignores. Use a new output filename on each run: the tool
refuses to overwrite an existing report.

## Inventory the source dependencies

```bash
python3 quest/audit.py dependencies --output .scratch/quest-audit/dependencies.json
```

Expected: a JSON report and a message saying the inventory was saved. At the
audited baseline it contains 18 manifests, 255 dependency declarations and 804
Cargo.lock package entries, with an empty `source_policy_drift` list.

The report does not resolve Cargo features or target-specific dependency
selection. `lock_candidates` lists package versions with the same name; it is
not an exact Cargo graph edge. `android_compiled` and
`cargo_features_resolved` remain false. The tool does not invoke Cargo.

If an anchor changes, exit 1 and `source_policy_drift` name the files requiring
a new source review. The report still inventories the current declarations.
Update the policy after investigating those changes, rather than replacing its
hashes just to obtain a clean result.

## Collect the headset's initial GPU facts

1. Connect the Quest 3 to the Linux computer by USB, unlock the headset and
   accept the headset's USB debugging authorisation if prompted.
2. Run `adb devices`. An authorised headset should have state `device`.
   Do not post the device serial publicly.
3. From the repository root, run:

   ```bash
   python3 quest/audit.py collect --output .scratch/quest-audit/quest3-gpu.json
   ```

4. Open the JSON report and inspect `required_failures`, `required_unknowns`
   and `pending_application_checks`.

Expected: a saved report identifying the Android model/build and GPU, with a
separate result for every checked prerequisite. This is the intended device
procedure; it has not been exercised on a physical headset in this project.

If more than one authorised device is connected, either disconnect the others
or select the intended device explicitly:

```bash
python3 quest/audit.py collect --serial YOUR_DEVICE_SERIAL --output .scratch/quest-audit/quest3-gpu-2.json
```

The serial is used to route ADB commands and is not saved in the report. The
report includes the raw vendor-specific driver version, the collection time
in UTC and hashes of the audit tool/policy used. Use
`--adb /path/to/adb` if ADB is not on PATH. If the GPU report itself lists
multiple Vulkan devices, rerun with an explicit zero-based `--device-index`.

The collector only runs these queries:

- `adb devices` to identify an authorised device.
- `getprop` for five explicit model/OS/ABI properties.
- `cmd gpu vkjson` through `adb exec-out` to query Vulkan capabilities.

It does not request root, install packages, change settings, read account data
or access a Second Life grid. It does not save raw device/driver UUIDs, the
full property list, serials or raw driver output. Raw shell and native app
driver selection can differ, so an APK must later query its own adapter.

## Analyse an existing Android vkjson capture

If a Vulkan report was collected separately:

```bash
python3 quest/audit.py gpu --input /path/to/vkjson.json --output .scratch/quest-audit/analysed-gpu.json
```

Input must be an AOSP-style JSON object with a nonempty `devices` array. This
parser deliberately does not guess at unrelated VulkanInfo/Vulkan Profiles
schemas. Android's `core12.features` and `core12.properties` fields supply the
extended descriptor-indexing values when the system report includes them.
An older report without those fields produces unknown results.

## Understand results and exit codes

| Result | Meaning |
|---|---|
| Check `pass` | The reported field meets one necessary prerequisite |
| Check `fail` | A known value does not meet that prerequisite |
| Check `unknown` | The field is absent or wrongly typed |
| Verdict `blocked-by-reported-preconditions` | At least one required raw precondition fails |
| Verdict `unverified` | No known required failure, but application compatibility remains unverified |
| Exit 0 | Report completed without a known prerequisite failure/source drift; unknowns can remain |
| Exit 1 | Report completed and found a required failure or source policy drift |
| Exit 2 | No complete report: input, tool, device, output or query error |

`compatibility_confirmed` is always false in this tool. Optional BC/ASTC/ETC2
checks never determine the overall verdict. Aurora's GPU BC fallback does not
prove its native encoder will compile, and ASTC/ETC2 are not implemented
replacement compression paths in Aurora.

The checked-in `policy.json` explains each field, threshold, source baseline,
wgpu revision, source hash and dependency review. The six array limits are
checked separately because the pinned backend takes their minimum. Raw storage
buffer bounds are necessary only: wgpu applies additional combined-resource
adjustments that this tool does not reproduce.

## Troubleshooting

| Symptom | Next action |
|---|---|
| Required executable missing | Install Git/ADB as needed, or provide the correct ADB path |
| No authorised device | Unlock the headset; check USB debugging, authorisation, cable and `adb devices` |
| Multiple devices | Disconnect others or use `--serial` |
| GPU service/query unavailable | Record that limitation; do not interpret it as support or invent missing values |
| Unknown extended features | Retain the unknowns; a native app-side probe will be needed |
| Query timeout | Check the device and driver state before a deliberate retry |
| Output already exists | Choose a new output filename |
| Source policy drift | Review the changed code and dependencies before updating policy |

Queries have a 30-second timeout and a 16 MiB stdout/input limit. A failed
query is not retried automatically. Error reports avoid echoing raw ADB data.

## Run the tests

```bash
python3 -m unittest discover -s quest/tests -v
```

The suite exercises the Python tooling and source-policy consistency. It does
not build Rust, compile Android libraries, submit OpenXR frames or measure a
headset. See the audit report for the actual validation record.

## Implementation map

| File | Responsibility |
|---|---|
| `audit.py` | CLI, bounded input/process handling, manifest inventory, ADB queries and three-state GPU checks |
| `__init__.py` | Explicit host-only Python package for predictable test imports |
| `policy.json` | Reviewed source hashes, 20 GPU rules and 19 dependency review groups |
| `tests/test_audit.py` | Synthetic decision/failure tests and real-checkout inventory checks |
| `DEPENDENCY_AUDIT.md` | Findings, source baseline, port order and validation record |

## Primary references

- [AOSP GPU service command](https://android.googlesource.com/platform/frameworks/native/+/main/services/gpuservice/GpuService.cpp)
- [AOSP vkjson schema/serialization](https://android.googlesource.com/platform/frameworks/native/+/refs/heads/main/vulkan/vkjson/vkjson.cc)
- [Pinned wgpu Vulkan backend](https://github.com/Aurora-Viewer/wgpu/blob/508b1796093e69670c4262d0fc8754064e905946/wgpu-hal/src/vulkan/adapter.rs)
- [Vulkan version encoding](https://docs.vulkan.org/refpages/latest/refpages/source/VK_MAKE_API_VERSION.html)

The code is an original host-side audit implementation. These sources establish
command names, field semantics and required behaviour; their implementation
code is not copied into the tool. The repository's GPL-3.0-or-later licence
applies to the new files.
