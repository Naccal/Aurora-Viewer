# Upstream integration and Quest application updates

**This document is a design. The integration automation and Quest updater
are not implemented.**

See [project status](QUEST.md) and
[documentation requirements](QUEST_DEVELOPMENT.md).

## Source layout and branch policy

The upstream source is
https://github.com/Aurora-Viewer/Aurora-Viewer.

- `main` preserves upstream commits without Quest changes.
- `quest` contains the reviewed Quest port.
- Each feature branch starts from `quest` and targets `quest`.
- An integration branch merges a selected upstream commit into `quest`
  without changing the published application.

Preserve full Git ancestry. A source snapshot copied without history makes
future integration harder. Document Quest modifications near their code and
record the reason for each patch. Prefer reusable platform abstractions to
repeated checks scattered across the viewer.

Upstream organisation boards, maintainer assignments, release credentials
and official distribution channels belong to the upstream project. Fork
automation must operate on Naccal/Aurora-Viewer and must not modify or publish
to those upstream services.

## Proposed source update process

1. Detect a selected upstream release, and resolve it to an exact commit.
   Use release/tag semantics appropriate to Aurora; do not assume the newest
   arbitrary commit is a tested release.
2. Fetch the upstream history. Advance the fork's `main` only with upstream
   commits and without overwriting unreviewed work.
3. Create an integration branch from the current `quest` head and merge the
   selected upstream commit.
4. Stop on conflicts or changed platform assumptions. Explain the affected
   paths; do not silently discard either side.
5. Run the applicable desktop checks, Android ARM64 compilation and automated
   tests. Produce a candidate APK with recorded source provenance.
6. Validate the relevant offline and physical-headset behaviours. A human
   performs any required live-grid test.
7. Review the complete change, then merge to `quest`. A release is a
   separate action after its release criteria are met.

An automatic workflow may detect, prepare and check an update. It must not
publish a failed or unvalidated build as stable. Keep the last tested Quest
release available while compatibility work continues.

A small patch set reduces maintenance; it does not guarantee compatibility
with every future upstream version. Reusing Aurora's protocol logic does not
by itself establish feature parity on the headset.

## Build provenance

Each APK release must identify:

- The fork commit and upstream release/tag plus exact upstream commit.
- The Rust toolchain, dependency lockfile and Android SDK/NDK/build tools.
- APK application id, version name and increasing version code.
- Android minimum/target API levels and supported ABI.
- The signing certificate fingerprint, without publishing private key material.
- Build/check results and the device/runtime used for headset validation.
- Known limitations, migrations and any omitted desktop features.

The release's source must reproduce the documented build procedure. Record
differences that prevent a byte-for-byte reproducible package rather than
claiming that property without checking it.

## Installing application updates

Source integration runs during development. The headset receives compiled,
tested Quest packages; it does not fetch Aurora's desktop executable or
compile arbitrary upstream source when the viewer launches.

Prefer a single application package for the initial port. A separate launcher
is optional and must justify its additional version and interface management.
An update screen inside the viewer can be considered once the base app works.

For an in-app updater design:

1. Read a bounded, authenticated release manifest for this fork's Quest builds.
2. Offer only compatible packages and show their version and release notes.
3. Check the downloaded package against trusted release metadata. Preserve
   the Android signing identity and increasing version code.
4. Hand installation to the supported Android/package distribution mechanism.
   Handle required system confirmation; do not assume silent installation.
5. Preserve user data where compatible and run documented, tested migrations.
   Report interrupted downloads/installations accurately.

The exact distribution mechanism and rollback/recovery procedure remain open
design decisions. Android signing/version rules constrain downgrades; retaining
an older APK is not by itself a working rollback implementation.

## Release gates

Do not publish a stable Quest release until its record shows:

- Required compile, static and automated checks passed.
- A physical Quest 3 ran the supported offline and interactive features.
- Relevant lifecycle, failure and data migration cases were checked.
- The supported feature matrix and limitations are accurate.
- Licence, attribution and corresponding source requirements are met.
- The modified product's name/icon follow Aurora's branding policy.

Headset performance and full feature coverage remain unverified at this stage.
