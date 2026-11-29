# Triforce JVS TEST → SYSTEM MENU hand-off milestone

**Status: achieved in Dolphin; title relaunch remains a separate unresolved issue.**

This document records the first user-confirmed implementation milestone for a reusable Triforce TEST-button-to-System-Menu hand-off. It is intended as a reference for future Triforce homebrew and porting projects. It describes what has actually been demonstrated, the reference firmware/game sequence, and the boundaries that must not be overstated.

## Verified outcome

- Project: `cdmn1/triforce-ikrg`
- Candidate: `triforce-hello-v13`
- Source commit: `59fc27bc17c2fca0503a5503f9bf178bb7cec728`
- CI run: [#415](https://github.com/cdmn1/triforce-ikrg/actions/runs/46266270625)
- Artifact: [triforce-hello-v13](https://github.com/cdmn1/triforce-ikrg/actions/runs/46266270625/artifacts/15311822525)
- Artifact ID: `15311822525`
- Artifact ZIP SHA-256: `5c373732d81cb2c9e1c8d0bd551d70f5cde1b96fa721da57d47f0c5a605aec8e`
- Emulator: Dolphin 2609b, Triforce Baseboard enabled.
- User-confirmed behavior: pressing the JVS TEST button in the v13 candidate enters the Triforce SYSTEM MENU.

**This is a functional pass for the TEST → SYSTEM MENU transition.** It is not a full game-launch/relaunch pass and is not a real-hardware validation.

## What v13 demonstrated

The v13 DOL detects JVS TEST and performs a Triforce-specific hand-off rather than calling the generic libogc `SYS_ResetSystem` API.

At a high level, the implementation:

1. Detects JVS system-input bit `0x80` (TEST).
2. Writes a 256-byte wake/saved-region block at `0x811FFF00`, with the first word set to `1`.
3. Publishes saved-region bounds at `0x812FDFF0` and `0x812FDFEC`.
4. Sets low-memory flag `0x800030E2 = 1`.
5. Performs read-only GC-AM DI reads using the decoder-key words at `0x80000000`, `0x80000004`, and `0x80000008` (v13's read helper uses seed 1).
6. Reads the SegaBoot apploader header from media-board byte offset `0x2440`.
7. Uses the header values to load the secondary loader from byte offset `0x3CE0` into `0x81300000` (body size `0x11568`, aligned transfer `0x11580`).
8. Invalidates/synchronizes instruction cache state and transfers control to the loaded secondary loader.

The v13 implementation reproduces the final header/body-load-and-branch stage of the VS2002 game-side helper at `0x801CB724`. It does **not** reproduce the full original shutdown-manager/callback chain.

## Reference sequence recovered from Virtua Striker 2002

Static analysis of the original VS2002 DOL established this reference path:

- JVS TEST is read from system-input bit `0x80` and mapped to an internal TEST-pending state.
- Gameplay handler `0x80054620` sees TEST pending while the game's Test Menu is inactive.
- The handler constructs a 256-byte saved-region structure, sets its first word to `1`, and calls `0x801C6598`.
- `0x801C6598` copies the block to `0x811FFF00`, registers the interval `[0x811FFF00, 0x81200000)` through `0x801CB8E4`, and calls the reset/shutdown manager `0x801CBA40(0,0,0)`.
- The shutdown manager eventually reaches `0x801CB724`. That routine sets `0x800030E2 = 1`, submits GC-AM DI reads beginning at offset `0x2440`, loads the apploader body at `0x81300000`, invalidates code cache, and branches to the loaded code through `0x801CB6D8`.
- The marker and registered range preserve the 256-byte hand-off region across startup memory clearing. SegaBoot restores the saved region into its CApp boot configuration; a first word of `1` selects its test-mode child path.

This sequence is a valuable implementation reference, but game-side helpers and callback ordering may differ between titles. Do not assume every Triforce game uses the same addresses or exactly the same input policy.

## Why the generic reset attempt was rejected

v12 detected the TEST input but called libogc `SYS_ResetSystem(SYS_RESTART, 0, TRUE)`. Its observed reset code did not produce the GC-AM reboot/apploader/SegaBoot sequence. The original game's path uses saved-region registration plus the Triforce media-board apploader hand-off; a generic GameCube reset call is not an equivalent substitute.

For future projects, treat the GC-AM hand-off as a distinct platform operation. Do not replace it with a generic console reset API unless independently proven for the target environment.

## Important distinction: menu entry vs. title relaunch

The user confirmed that v13 pressing JVS TEST enters the Triforce SYSTEM MENU. After exiting the menu, the Triforce boot animation played, but Dolphin then reported an unhandled exception during title launch:

- GC-AM log included `Unhandled Media Board Command:26000000` and later `Unhandled Media Board Command:0e000000`.
- Exception: instruction fetch from address `0x00000000`, with `SRR0=0x00000000` and `LR=0x81300818`.
- Stack addresses included `0x81300380` and `0x81300028`, within the secondary loader loaded at `0x81300000`.

This failure occurs after the System Menu has been entered, in the subsequent selected-title launch path. It does not undo the demonstrated TEST → SYSTEM MENU milestone. The precise cause is still under investigation; DI decoder-key/state synchronization and differences caused by bypassing the original shutdown callbacks are investigation hypotheses, not established root causes.

## Post-menu relaunch investigation: confirmed implementation differences

Static analysis of the original Virtua Striker 2002 DOL shows that the game does more than issue two direct DI reads before branching:

- The reset manager at `0x801CBA40` calls the DSP shutdown helper at `0x801C95DC`, processes its registered shutdown callback list at `-0xA30(r13)` in two passes (callback argument 0, then 1), waits for callback completion, and performs cache/thread cleanup before invoking the apploader loader.
- The game-side apploader loader at `0x801CB724` prepares saved-region state, performs additional subsystem/queue setup, and submits its header and trailer reads through the asynchronous DI request path at `0x8022DDE0`. That request path queues descriptors through `0x8022EBF4` and is advanced by the state machine at `0x8022D0A0`.
- The GC-AM DI completion handler at `0x801C6A20` acknowledges the DI cover/status register at `0xCC006004` by reading and writing it back when handling a completed request.

v13's helper instead polls the DI DMA control register directly. It clears the cover/status register before starting a read but did not acknowledge it after completion. This is a confirmed difference from the original interrupt-driven path.

### v14 targeted experiment

v14 adds the missing post-completion read/write acknowledgement of `0xCC006004` after each successful polled DI read. It deliberately leaves the read-only command, seed-1 key behavior, saved-region marker, and SegaBoot trailer hand-off unchanged.

- CI run: [#426](https://github.com/cdmn1/triforce-ikrg/actions/runs/46270203452), PASS.
- Artifact: [triforce-hello-v14](https://github.com/cdmn1/triforce-ikrg/actions/runs/46270203452/artifacts/15314175278), artifact ID `15314175278`.
- DOL SHA-256: `76e6572f372e4b0a34aa9cb901bcbd5035c60d46673d0a0fb1e0e3cde817fcd4`.
- Functional Dolphin test: user-tested; same post-menu exception as v13. The `0xCC006004` acknowledgement change did not resolve it.

This was a narrow, evidence-based experiment, not a complete port of the VS2002 asynchronous DI queue or shutdown manager. The two-pass callbacks, DSP shutdown, thread cleanup, and full request-queue behavior remain differences from the original.

### Important correction: the unhandled values are post-decryption DI opcodes

Dolphin 2609b's `AMMediaboard::ExecuteCommand` first XOR-decodes all three DI command words with its evolving GC-AM key triple (`s_gcam_key_a/b/c`), then extracts the opcode from the decoded first word. The logged `0xC6`, `0xBE`, and `0x3E` values are therefore decoded DI opcodes, not raw encrypted command words.

Dolphin's current dispatcher handles Inquiry (`0x12`), Read (`0xA8`), Write (`0xAA`), and Execute (`0xAB`). These three decoded values fall through its unhandled-command branch. This proves only that Dolphin does not handle the values it decoded. It does **not** tell us whether the Triforce bootrom is issuing valid but unsupported commands or whether the decoder key state has become desynchronized and produced incorrect decoded opcodes.

The original VS2002 DI encoder at `0x801C744C` obtains an odd pseudo-random seed from `0x801C7928`, multiplies each of the three key words by that seed, writes the evolved keys back to the key triple, XORs the three command words, and writes them to the DI registers. v13/v14 instead use seed `1` and cache the three key words once for both direct reads. Seed `1` is odd and leaves the key triple unchanged, so it is a valid no-op evolution step; nevertheless, it differs from the original random-seed sequence and is a concrete area to trace across the handoff and the later OSReboot.

The DI command messages remain unresolved: they may be valid but unsupported commands, or incorrectly decoded commands. They are not sufficient to establish a DI-key root cause.

## v14 crash analysis: SegaBoot OSReboot SDA context

The crash addresses `0x81300818`, `0x81300380`, and `0x81300028` map to the SegaBoot secondary apploader trailer loaded at `0x81300000`, not to IPL ROM file offsets. The IPL and apploader reuse RAM addresses at different boot stages.

SegaBoot trailer startup sets `r2=0x81317FA0` and `r13=0x81317FE0`. The routine at `0x81300604` is `OSReboot`; it reads its state from `-0x7F58(r13)`, accepts values `0..0x12`, and reports `OSReboot(): ERROR >>> UNKNOWN STATE` for larger values. With the startup r13, the state variable is at `0x81310088`, inside the trailer data region.

The v14 exception context instead reports `r2=0x81320F20` and `r13=0x81320C40`. That r13 makes the same state read resolve to `0x81318CE8`, outside the loaded trailer data region. This is strong evidence that the OSReboot routine is entered with a different module/thread SDA pair from the one established by SegaBoot startup. The reason for that context change is not yet proven; bypassing the original reset manager, callback processing, and thread cleanup remains a plausible contributor.

The only direct call to this OSReboot routine in the analyzed trailer is at `0x81300384`, instruction `0x48000281` (`BL 0x81300604`).

### v15 diagnostic experiment

v15 patches that one call through a wrapper at `0x817FF000`. The wrapper saves the caller's r2/r13, temporarily sets them to SegaBoot's startup values (`0x81317FA0` / `0x81317FE0`), calls `0x81300604`, and restores the original registers. It verifies the expected callsite instruction before patching and checks for at least 24 MiB MEM1 before using the final MEM1 page.

This is a targeted SDA-context experiment, not a complete implementation of the original reset manager. No DI command, key, read offset, or menu-entry behavior is otherwise changed. v15 built successfully in CI, but the user-tested Dolphin result was a regression: the screen became garbled and froze before System Menu entry, with repeated ISI exceptions at `0x01000000`. The wrapper occupied `0x817FF000`, the final MEM1 page, without reserving it from framebuffer/runtime allocations. A framebuffer or heap collision is a plausible explanation, but is not confirmed. Do not test on real Triforce hardware.
### v16 BSS-backed wrapper experiment

v16 retained the v15 SDA-context experiment but moved the 64-byte wrapper from the fixed address `0x817FF000` into a 32-byte-aligned static array in the DOL's own BSS. It calculated the PPC relative branches from the runtime BSS address. The user tested v16 in Dolphin 2609b with Triforce Baseboard enabled; it produced the same garbled screen/freeze and `ISI exception at 0x01000000` as v15, before System Menu entry.

The v16 DOL's BSS begins at `0x80024D60` (size `0x25E60`). Static decoding confirms the two relative branches target the intended BSS stub and `0x81300604`, and both displacements fit the PPC relative-branch range. This makes an out-of-range branch calculation unlikely. The v15 framebuffer-collision explanation is therefore not sufficient: relocating the stub to BSS did not fix the regression. The precise failure point remains unknown. v15 and v16 are rejected; v13 remains the known-good menu-entry candidate.

### v17 LR-preserving SDA tail-call experiment

v17 keeps the BSS-backed storage but replaces the 16-instruction save/call/restore wrapper with a five-instruction tail-call stub:

1. The patched SegaBoot callsite remains a `BL` to the stub, so LR is set to the original return address `0x81300388`.
2. The stub sets `r2=0x81317FA0` and `r13=0x81317FE0`.
3. The stub branches to `OSReboot` without linking, preserving the original LR rather than creating a second return address inside the wrapper.

This more closely preserves the original direct-call semantics and avoids introducing a wrapper stack frame or a second link operation. It changes no DI commands, decoder keys, read offsets, saved-region markers, or JVS input handling. The BSS stub remains experimental; it is not assumed to fix the issue until tested. Dolphin 2609b with Triforce Baseboard only; do not test on real Triforce hardware.

## Reuse guidance for future projects

- Use JVS system TEST bit `0x80` as the input signal when the title's JVS mapping confirms it.
- Preserve the 256-byte saved-region marker and publish the correct bounds when using the saved-region hand-off model.
- Treat `0x800030E2`, the saved-region pointer globals, and the media-board DI/apploader sequence as a coordinated protocol, not unrelated magic writes.
- Use GC-AM encoded DI commands and the correct evolving decoder-key state. Do not substitute ordinary DVD reads.
- Read the apploader header and use its fields; do not hard-code a loader body size/address for unrelated firmware or title versions.
- Preserve cache invalidation and execution synchronization before branching to freshly loaded PowerPC code.
- Prefer the original title's shutdown manager and callback chain when porting an existing game. The direct loader-stage reproduction is proven to reach the menu, but post-menu relaunch remains unproven.
- Preserve the original evolving GC-AM key triple when reproducing DI requests. A valid odd seed changes all three key words multiplicatively; a custom seed of 1 leaves them unchanged. Do not assume the decoded opcodes in Dolphin's unhandled-command log are authentic until the key state has been checked.
- Validate in Dolphin Triforce Baseboard mode first. This milestone has **not** been tested on real Triforce hardware; do not treat it as hardware certification.

## Evidence and related records

- Detailed chronological evidence: [docs/TEST_LOG.md](TEST_LOG.md), entries dated 2026-11-28 and 2026-11-29.
- v13 source commit: [59fc27bc17c2fca0503a5503f9bf178bb7cec728](https://github.com/cdmn1/triforce-ikrg/commit/59fc27bc17c2fca0503a5503f9bf178bb7cec728).
- v13 CI run and artifact: [Actions run #415](https://github.com/cdmn1/triforce-ikrg/actions/runs/46266270625).


### v17 Dolphin result and v18 diagnostic build

The user tested v17. It no longer produces the previous `ISI exception at 0x01000000`, but the display glitches and the System Menu does not appear. Dolphin OSREPORT confirms `OSReboot for GC-AM` and `Apploader Initialized`, followed by `Unhandled Exception 2` (DSI): `SRR0=0x80024EC8`, `DAR=0x00001122`, `DSISR=0x40000000`. The captured `r2=0x81317FA0`, `r13=0x81317FE0`, and `LR=0x81300388` match the v17 intended context.

The fault PC is within the DOL BSS range, and `r30=0x80024EC0`; this makes the BSS object layout particularly important, but the exact object/instruction at the fault address is not yet established. v18 is a diagnostic rebuild of the v17 runtime logic that publishes its ELF, linker map, sorted symbols and disassembly. It is for static diagnosis, not a new functional test candidate.
