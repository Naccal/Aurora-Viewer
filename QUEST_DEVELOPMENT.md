# Quest development and documentation requirements

These requirements apply to every new or modified part of this fork's Quest
work: Rust, Kotlin/Java, native glue, shaders, build files, scripts, workflows,
tests and configuration. Documentation is part of the implementation and its
review, not a separate task deferred until release.

See [project scope and current status](QUEST.md) and the root
[agent instructions](AGENTS.md).

## Documentation that must accompany code

| Code or configuration | Required explanation |
|---|---|
| Module or source file | Purpose, responsibilities, dependencies, platform assumptions and how it fits the application |
| Function or method | Behaviour, inputs and outputs, relevant units/ranges, failure modes and side effects |
| Type and interface | Meaning, invariants, ownership and lifetime rules; fields whose meaning is not self-evident |
| Platform boundary | Android/OpenXR requirements, thread affinity, lifecycle, ownership and cleanup |
| Shader or graphics path | Data layout, coordinate spaces, resource requirements, synchronisation and fallback behaviour |
| Build script or workflow | Prerequisites, inputs, outputs, environment, failure handling and how to reproduce it |
| Setting or permission | Purpose, accepted values, default, persistence, user-visible effects and justification |
| Test | Behaviour being protected, fixture meaning, expected result and the limits of the test |

Use Rust module documentation (`//!`) and item documentation (`///`) for
Rust interfaces. Use KDoc/Javadoc for corresponding Android code. Give private
helpers a useful purpose/contract comment too; internal code is not exempt.
Explain each build step and non-obvious configuration choice near its use.

For each function, document which inputs it consumes or borrows, which values
it returns, and relevant error/cleanup behaviour. State when details such as
units, threading or side effects are not applicable rather than inventing
requirements. Readable names and concise comments should make a small helper
easy to understand without burying it in duplicated prose.

Every unsafe operation needs a nearby `SAFETY:` explanation naming the
invariants that make it valid. Document allocation, resource release and
error paths at JNI, native window, Vulkan and OpenXR boundaries.

## Explain decisions and assumptions

Comments must explain why a choice exists, its constraints and what would
make it invalid. They must not merely restate the following statement.

For platform-specific behaviour, link the relevant official specification or
upstream code. Record the relevant version or commit when behaviour depends
on it. Distinguish measured facts from assumptions awaiting a device test.

A workaround records its cause, affected environment, alternative considered,
test coverage and condition for removal. A TODO records the missing behaviour
and a task link or identifier. A placeholder must not report success for work
it has not performed.

Keep comments, examples and guides in English and plain language. Define
abbreviations on first use. Document units explicitly, especially metres,
radians/degrees, bytes, milliseconds and per-eye dimensions.

## Build and setup guide

The first APK implementation must add instructions that have actually been
run on a clean Linux environment. Record:

- Host distribution and relevant system packages.
- Rust toolchain and target, Android SDK/NDK and Java/Gradle versions.
- Where each dependency comes from and why it is needed.
- Exact commands from checkout through build, including working directories.
- Debug and release output paths and how to identify the built version.
- Device installation, launching, collecting useful diagnostics and uninstalling.
- Expected output, common failures and their remedies.

Pin tool versions and dependency resolution where possible. An unsupported
command must not be presented as a working build recipe. This foundation
contains no verified Android build sequence yet.

## Architecture and behavioural changes

Update QUEST.md and the relevant guide in the same PR as the code. Describe:

1. The user's action and the resulting behaviour.
2. Which layer owns the change and how data crosses its boundaries.
3. State transitions, cancellation and cleanup.
4. Error handling and recovery visible to the user.
5. Desktop regression risks and any deliberate Quest-specific differences.
6. Any upstream patch and why it is necessary.

Record a significant design decision with its context, chosen approach,
alternatives, consequences and validation evidence. Keep compatibility
records tied to exact upstream commits.

## Validation and test records

Choose tests that establish behaviour, including realistic failure cases.
Record the exact command, environment, commit and observed outcome.

Separate these claims in every report:

- Source inspection or design review.
- Compilation and static checks.
- Automated tests.
- Offline rendering.
- Physical Quest testing.
- Human live-grid validation.

Passing one level does not prove another. Do not label unrun checks as passed.
Do not claim smooth performance without measurements and a named workload.
Publish useful, reviewed diagnostic summaries rather than unredacted logs.

Platform tests should cover repeated startup/shutdown, headset removal,
suspend/resume, focus loss, cancellation and interrupted work where relevant.
Keep unit-testable logic independent of the headset where practical.

## Upstream and licensing

Keep the original history, copyright and licence notices. Document borrowed
code at its point of use and update attribution files when required.
Quest-specific changes must be identifiable in the diff and in their guide.

Use the existing Aurora behaviour and permission checks for shared Second
Life functionality. Record any deliberate differences and their reasons.
Do not bypass creator permissions, authentication or application signing.

## Review checklist

Every Quest code PR must answer these items; mark an item not applicable
only with a reason.

- [ ] Each changed module, function, type, script and configuration has the
      required explanation.
- [ ] Platform assumptions, resource ownership, threading and error paths
      are documented.
- [ ] Official references and the upstream origin are linked where relevant.
- [ ] Build, configuration and user-facing guides match the implementation.
- [ ] Tests describe the behaviour they verify and include meaningful failures.
- [ ] Actual check results and any untested paths are listed separately.
- [ ] Upstream compatibility and desktop regression risks are recorded.
- [ ] Copyright, licence and dependency notices are preserved.
- [ ] The task status and known limitations match the available evidence.

A documentation-only PR does not need viewer compilation or headset tests.
It does need a review of paths, links, technical statements and status claims.
Code must not be described as production-ready merely because it compiles.
