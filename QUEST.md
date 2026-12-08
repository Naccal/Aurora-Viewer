# Standalone Quest 3 port

This public fork explores running Aurora Viewer's Second Life client directly
on a Meta Quest 3. Development and builds use Linux; the headset target is
Android ARM64, packaged as an APK.

**Status: source audit and host-side audit tools implemented.** No Android entry
point, Quest renderer, controller integration, APK or updater has been
implemented or validated by this fork. The desktop code below is inherited
from Aurora; its presence is not evidence of standalone Quest compatibility.

## Start here

- [Development and documentation requirements](QUEST_DEVELOPMENT.md)
- [Upstream integration and application updates](QUEST_UPSTREAM.md)
- [Dependency audit and GPU collection tools](quest/README.md)
- [Android source audit findings](quest/DEPENDENCY_AUDIT.md)
- [Aurora architecture](ARCHITECTURE.md)
- [Aurora desktop VR implementation and limitations](docs/VR.md)
- [Copyright and attribution notices](NOTICE.md)
- [Licence](LICENSE) and [Aurora branding policy](TRADEMARKS.md)

## Source and branches

| Item | Value |
|---|---|
| Upstream | https://github.com/Aurora-Viewer/Aurora-Viewer |
| Fork | https://github.com/Naccal/Aurora-Viewer |
| Initial upstream commit | `692458bb6cae35ac872dfe681af9d77802f6aa71` |
| `main` | Upstream mirror; no Quest-specific commits |
| `quest` | Quest integration branch |
| Feature branches | Small, reviewable changes based on and targeting `quest` |

Preserve upstream history, licence files and copyright notices. Keep
Quest changes small, explicitly documented and easy to identify. A distributed
modified viewer needs its own product name and icon, or the upstream team's
written agreement; the application brand has not been selected.

## Architecture direction

This is a native Android/Quest port. The APK will contain code compiled for
the headset, rather than a desktop Linux executable.

| Layer | Intended responsibility | Current status |
|---|---|---|
| Aurora shared logic | Reuse networking, assets, world state and suitable renderer components | Initial source audit recorded; Android compilation unverified |
| Android platform adapter | Activity startup, lifecycle, storage, permissions and native library integration | Planned |
| Quest OpenXR integration | Android loader setup, stereo images, head tracking and controller actions | Planned; existing desktop OpenXR code is a reference |
| Quest interface and graphics adaptations | Readable panels, text entry, interaction and measured GPU/memory budgets | Planned |
| Build and release tooling | Linux-to-Android builds, signed APKs and provenance | Planned |
| Update delivery | Offer tested Quest releases and preserve application data | Planned |

A launcher may eventually offer settings and update installation. It cannot
make Aurora's existing Linux x64 package compatible with Android. Some changes
inside Aurora are expected; the size of that patch set is not yet established.

## First technical investigation

The first implementation task is a dependency and GPU capability audit,
followed by a minimal offline APK. In particular:

- Enumerate the Quest's Vulkan version, texture array and shader indexing
  features, indirect draw support, storage buffer limits and usable texture
  formats. Aurora currently requires particular features in
  [renderer device setup](crates/aurora-render/src/main_thread.rs).
- Audit Rust and native dependencies for Android ARM64 compilation, including
  desktop dialogs, input, credential storage, media processes and codecs.
- Adapt [OpenXR startup](crates/aurora-render/src/xr_device.rs) and frame
  ownership to Android's activity and loader requirements.
- Separate the desktop window assumptions from headset-only rendering.
- Measure device behaviour before committing to graphics presets or claims
  about real-world Second Life performance.

A successful compiler invocation, a successful APK installation, a working
OpenXR scene and a usable live-grid session are separate results.

## Milestones and acceptance evidence

| Milestone | Deliverable | Evidence needed before marking complete |
|---|---|---|
| Foundation | Public fork, branch layout and contributor requirements | Repository and documentation review |
| M1: platform probe | Linux-built APK with a simple local stereo scene | Clean build record; actual Quest 3 launch, head tracking, capability output and suspend/resume observations |
| M2: Aurora offline scene | Aurora's offline scene rendered locally on Quest | Repeated launches, correct stereo, frame-time and memory measurements, lifecycle checks |
| M3: essential interaction | Controls, menus and text entry; a basic viewer session | Offline tests; human-run login, movement, teleport, interaction and chat checks |
| M4: everyday use | Documented avatar, asset, audio and interface coverage | Feature matrix, representative regions, longer-session and regression results |
| M5: maintained releases | Tested upstream integration and APK updates | Provenance, signing continuity, data migration and interrupted-update tests |

M1 through M5 are planned. The foundation documents do not mark them complete.
Agents do not log in to Second Life or handle grid credentials; a human
performs every live-grid test.

## Task tracking

Keep fork-specific tasks here instead of rewriting Aurora's large upstream
task history. Status words mean: **planned**, **in progress**, **blocked**,
**implemented but unverified**, or **verified**.

| Task | State | Result or next action |
|---|---|---|
| Foundation documents | Verified | Public fork and branch setup inspected; documentation reviewed and relative paths checked; no runtime code changed |
| Android dependency source audit | Verified | 18 manifests, 255 declarations, 804 lock entries and 19 component groups reviewed; no Android compilation claimed |
| Host audit tooling | Verified | Python tests cover inventory, policy drift, GPU decision rules and collector failures; see quest/DEPENDENCY_AUDIT.md |
| Physical Quest capability audit | Implemented but unverified | Read-only ADB collector ready; actual Quest report and app-side wgpu/OpenXR tests remain pending |
| Android/OpenXR prototype | Planned | Implement after the audit and establish a reproducible Linux build |
| Automated upstream integration | Planned | Design recorded in QUEST_UPSTREAM.md; no workflow exists yet |

Update each task when evidence changes. Link its PR and any test record.
Record a blocker precisely; do not quietly remove a feature or mark an
untested implementation as verified.

## Reference documentation

- [Meta: native OpenXR support](https://developers.meta.com/vr/documentation/native/android/mobile-openxr/)
- [Meta: Horizon OS and Android](https://developers.meta.com/vr/documentation/android-apps/horizon-os-apps/)
- [Rust: Android targets](https://doc.rust-lang.org/rustc/platform-support/android.html)
- [Android: native library ABIs](https://developer.android.com/ndk/guides/abis)

Initial foundation recorded on 2026-12-08. Supported Quest builds: **none yet**.
