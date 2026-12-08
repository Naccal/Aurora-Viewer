# Android dependency and initial GPU audit

**Finding:** Aurora provides reusable components, but the current desktop
application cannot be packaged unchanged as a standalone Quest APK. Android
startup, desktop service boundaries, native dependency builds and the graphics
path need explicit porting and validation. No source inspection proves a
working or performant Quest viewer.

This audit adds tested host-side tools and a device collection procedure. It
does not add the Android viewer or complete the physical GPU assessment.

## Audited baseline and method

| Item | Value |
|---|---|
| Upstream source commit | `692458bb6cae35ac872dfe681af9d77802f6aa71` |
| Fork foundation commit | `224dd3ad89dd31713abb3e89b5c74bebe4a897fd` |
| Pinned wgpu fork commit | `508b1796093e69670c4262d0fc8754064e905946` |
| Rust version declared by upstream | `1.100.0` |
| Planned Android target | `aarch64-linux-android` / APK ABI `arm64-v8a` |
| Manifests inspected | 18 (workspace plus 17 crates) |
| Dependency declarations inventoried | 255, including build/dev/target tables |
| Cargo.lock package entries | 804; not a resolved Android dependency count |
| Manually reviewed component groups | 19 |
| New tool dependencies | Python 3.11+ standard library; Git; ADB for device collection |

The inventory retains feature/default-feature declarations, aliases, optional
dependencies, target conditions and source patches. It does not evaluate Cargo
cfg expressions or resolve a target feature graph. Every Android compile state
is explicitly unverified. Source hashes in [policy.json](policy.json) detect
when the review needs refreshing.

## Source findings and required actions

The versions below are locked package versions, which can differ from the
minimum version in a manifest. The state is a source-review classification,
not an observed compiler result.

| Component | Locked version / source | Finding and port action |
|---|---|---|
| winit / egui-winit | 0.30.13 / 0.37.0 | Viewer starts at desktop `main` with no Android activity feature. Add Android entry point, window/lifecycle integration and one compatible activity glue version. |
| OpenXR | 0.22.0 | Manifest and XR module cfg gates exclude Android. Add Android loader/instance context and activity lifecycle handling. |
| wgpu / ash / naga | wgpu fork above | Reuse the pinned fork initially. Measure required features/limits and test actual Android device/pipeline creation. |
| gilrs-core / hidapi | 0.6.8 / 2.6.7 | Desktop joystick/HID objects are used directly. Gate that backend and implement OpenXR Touch actions. |
| rfd | 0.17.2 | File dialogs are unconditional dependencies in viewer/media. Add a platform interface and Android selection flow or explicitly defer affected features. |
| softbuffer | 0.4.8 | Splash/crash windows assume desktop surfaces. Provide Android-appropriate startup/error presentation. |
| keyring | 4.2.0 | Login/proxy secrets and cache key call it directly. Establish an Android credential/Keystore boundary; preserve protected persistence. |
| intel_tex_2 / ispc_rt | 0.5.0 / 2.0.4 | Unconditional native BC7 encoder. Prove NDK ARM64 support or gate it behind a documented alternative. BC GPU fallback alone does not remove this build dependency. |
| openjpeg-sys / vorbis_rs / meshopt | 1.0.12 / 0.5.6 / 0.7.0 | Native codec/mesh code requires exact-version Android cross-build and data compatibility tests. |
| VHACD / cc | bundled C++ bridge / cc build dependency | Asset build.rs always compiles C++17. Configure NDK C++ compiler/runtime and test the resulting bridge. |
| cpal / sonora | 0.18.2 / source manifest | Audio enables realtime/PulseAudio features. Audit target backend selection, Android lifecycle and microphone permissions. |
| rustls-platform-verifier | 0.7.1 | Establish Android/JVM verification setup for streamed audio without weakening certificate checks. |
| webrtc / rtc / rusty-opus | 0.21.1 / 0.21.1 / 1.1.0 | Reuse candidates, subject to Android compilation, audio, permissions and human-run voice tests. |
| rustls / aws-lc-rs / ring | 0.23.46 / 1.18.1 / 0.17.14 | Native cryptography/toolchain and feature selections require cross-build checks. Preserve TLS behaviour. |
| mimalloc / libmimalloc-sys | 0.1.50 / 0.1.47 | Pinned native allocator needs ARM64 build/ownership validation. |
| Media / SLPlugin / CEF / GStreamer | Aurora desktop plugin architecture | Separate processes and POSIX shared-memory calls sit behind cfg(unix), which also matches Android. Port/gate the whole boundary. |
| aurora-updater | local crate | Feed/install logic handles desktop archives/executables. Design signed Quest APK distribution separately. |
| trash / sysinfo / desktop integrations | 5.3.0 / 0.39.6 | Filesystem, system probes, identity and notifications need Android contracts or documented unavailable states. |
| Protocol/data/geometry crates | local crates | Candidates for reuse, not Android-certified. Preserve protocol and creator permission behaviour. |

Exact source paths and per-group findings are also recorded in policy.json.
Key inspected files include:

- [Viewer dependency declarations](../crates/aurora-viewer/Cargo.toml)
- [Viewer startup](../crates/aurora-viewer/src/main.rs)
- [Renderer declarations](../crates/aurora-render/Cargo.toml)
- [Desktop joystick/HID backend](../crates/aurora-viewer/src/joystick/backend.rs)
- [Credential interface](../crates/aurora-viewer/src/credentials.rs)
- [Native BC7 encoder](../crates/aurora-render/src/bc7.rs)
- [Asset native build](../crates/aurora-assets/build.rs)
- [Audio declarations](../crates/aurora-audio/Cargo.toml)
- [Media shared-memory implementation](../crates/aurora-media/src/shm.rs)
- [Desktop update feed](../crates/aurora-updater/src/feed.rs)

## GPU preconditions derived from the source

[Aurora device setup](../crates/aurora-render/src/main_thread.rs) requires:

- `TEXTURE_BINDING_ARRAY` and
  `SAMPLED_TEXTURE_AND_STORAGE_BUFFER_ARRAY_NON_UNIFORM_INDEXING`.
- `max_binding_array_elements_per_shader_stage >= 64`.
- `INDIRECT_FIRST_INSTANCE`.
- At least six storage buffers per shader stage.

[Current XR bootstrap](../crates/aurora-render/src/xr_device.rs) requests
Vulkan 1.3. It also requires `XR_KHR_vulkan_enable2` and compatible stereo
images; the system Vulkan JSON report does not query those XR requirements.

The pinned wgpu Vulkan backend exposes its bindless feature group only when
six related fields are supported: non-uniform indexing and update-after-bind
for sampled images, storage images and storage buffers. Its binding-array
element count is the minimum of six descriptor-set/per-stage update-after-bind
limits. The collector checks all six fields and all six limits, not an
extension-name string or a single sampled-texture count.

The backend also initially limits storage buffers using the descriptor-set
bound divided across two shader stages, then applies combined-resource
adjustments. The collector checks necessary raw bounds of six per stage and
twelve per set. It does not reproduce the full adjustment algorithm. An
app-side wgpu adapter query and device creation are still mandatory.

BC compression is optional at the GPU feature-selection level: Aurora can use
RGBA8 texture pages. That can increase memory pressure and does not make the
native encoder portable. ASTC and ETC2 capability observations are recorded
as possible future options, not existing Aurora texture paths.

## What the device query can establish

`adb exec-out cmd gpu vkjson` is an AOSP GPU-service query. Its report can
include device API version, core features, Vulkan 1.2 descriptor-indexing
features and relevant limits. Horizon OS command availability and report
coverage must be checked on the actual headset.

The saved report is a selected, reduced set of hardware/OS facts. Missing
fields stay unknown. A known failed necessary precondition is a blocker for
the current renderer path; it may motivate a rendering change, rather than
proving that every possible Quest port is impossible.

Even a favourable report leaves these gates unverified:

1. Android application startup and the exact native dependency build.
2. The app's own driver selection, wgpu feature/limit exposure and device setup.
3. Required formats, shader translation and pipeline creation.
4. Android OpenXR loader, runtime-selected graphics device and frame submission.
5. Memory pressure, sustained frame times, controls, UI and lifecycle recovery.

## Recommended implementation order

1. Collect and review the real Quest GPU report with the instructions in
   [README.md](README.md). Keep unknowns explicit.
2. Set up the exact Rust/Android NDK toolchain and resolve an Android Cargo
   feature graph. Build the reusable data/asset components and record actual
   errors for each native dependency.
3. Isolate/gate desktop-only boundaries and establish a minimal Android
   activity/OpenXR capability probe using the pinned wgpu fork.
4. Implement any necessary bindless or texture-format adaptations based on
   the measured results, then render Aurora's offline scene.
5. Add the interactive viewer and maintained APK updates in later milestones.

No desktop feature is silently dropped by this audit. Deferred features need
explicit status and documentation when the port changes their implementation.

## Validation record

Performed on 2026-12-08 in the Linux worktree:

- Python 3.12 host tooling: the 23-test unittest suite passed.
- Dependency command: inventoried 18 manifests, 255 declarations and 804 locked
  packages; all reviewed source hashes matched and policy drift was empty.
- CLI help: displayed the three explicit operations and arguments.
- Missing-ADB path: returned exit 2 with a clear executable error and no
  capability report.
- Git diff/whitespace and documentation-link checks: performed before merge.

Not performed: Cargo feature resolution, Rust compilation/static checks,
NDK/Android compilation, APK installation, physical ADB collection, wgpu
adapter/device queries inside Android, OpenXR sessions or live-grid tests.
The environment had no Rust toolchain, Android SDK/NDK or ADB installed. Those
are not requirements for running the pure Python audit tests.

The GPU tests use synthetic data and mocked ADB responses. Their passing
results do not establish any real Quest capability. The physical audit stays
pending until a headset report is available.
