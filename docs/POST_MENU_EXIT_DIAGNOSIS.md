# Post-menu exit diagnosis

## v19 user test — 2026-11-30

- Emulator: Dolphin 2609b with Triforce Baseboard enabled.
- Result: **JVS TEST enters the Triforce SYSTEM MENU.** Exiting the menu plays the Triforce boot animation, then reaches an exception.
- The supplied OSREPORT shows `OSReboot for GC-AM`, then decoded unhandled media-board command values `0x5E000000` and `0x7E000000`, followed by an instruction fetch from address zero.
- Exception details: `SRR0=0x00000000`, `LR=0x81300818`, stack return addresses `0x81300380` and `0x81300028`.
- Trailer disassembly maps `0x81300818` to the OSReboot unknown-state reporting path. At `0x81300630`, OSReboot loads its state from `-0x7F58(r13)`; values greater than `0x12` branch to `0x81300810`, which reports `OSReboot(): ERROR >>> UNKNOWN STATE`.
- Important correction: the exception context's `r13=0x81320C40` is captured while the firmware is executing the panic/reporting routine. It does not establish the value of r13 at OSReboot entry and must not be used by itself to claim the SDA trampoline failed.
- The actual state value at the OSReboot check is not present in the supplied log. The unknown-state branch establishes that the value tested there exceeded `0x12`, but not whether that came from an incorrect SDA base, state corruption, a bad transition, or an emulator/media-board behavior difference.
- Dolphin logs unhandled decoded GC-AM DI opcodes. The log alone does not distinguish a valid but unsupported Triforce command from a command decoded with a desynchronized key state.

## v20 diagnostic build

- Source commit: `714bc0eee915e54abdb53397a22da232b585bd29`.
- Workflow/artifact-label commit: `d45f8f8a98e3e47d1f0189ede8562d3ef902dc77`.
- CI run #459 (run ID `46334537115`): PASS — build, DOL validation, packager unit tests, artifact creation and upload.
- Artifact: `triforce-hello-v20`, ID `15338499735`.
- DOL SHA-256: `67ef38433e9abf12f58801509421712880961bf733475bd85575d484a1d5e1d1`.
- Runtime behavior retains the v19 JVS TEST-to-System-Menu handoff and SegaBoot trailer trampoline.
- Diagnostic addition: patch the OSReboot conditional branch at `0x8130063C` (expected original instruction `0x418101D4`) to a small handler in the same verified 128-byte zero-filled trailer padding. If the tested state exceeds `0x12`, the handler reports `OSReboot unknown state=%08X` through the firmware's report routine, then continues into the original panic path. This captures the state value before the report routine changes register context.
- If the new diagnostic line appears after menu exit, its hex value identifies the state observed by OSReboot. If the original panic occurs without the diagnostic line, the modified branch was not active at that point; possible explanations include a firmware reload or overwritten trailer, which would need separate verification.
- v20 is a diagnostic build, not a claimed fix for menu exit.
- Test scope: Dolphin 2609b with Triforce Baseboard only. Do not test this experimental path on real Triforce hardware.

## v23 user test — 2026-12-02

- Artifact: `triforce-hello-v23`, workflow run #466 (run ID `46971491631`), artifact ID `15655316806`.
- Result: **DSI exception while pressing JVS TEST; the System Menu handoff did not complete.** This is a regression relative to v19.
- Exception: `PC=0x813001F4`, `DAR=0x7C040378`, `DSISR=0x42000000`.
- Faulting instruction: `stw r7,4(r3)` (`0x90E30004`), with `r3=0x7C040374` and `r7=0`. The following instructions store zero to successive offsets and advance the destination pointer, consistent with a memory-clear loop. The loop was given an invalid destination address.
- v23's only relevant runtime addition over v19 was the diagnostic handler installation and conditional-branch patch. Its new handler finder accepted the first 20 consecutive zero words anywhere in the loaded SegaBoot trailer, except for the known trampoline block. A zero-filled run is not proof of an unused code cave: it may be live data, reserved storage, or a region the apploader later initializes or reuses.
- The early DSI is consistent with that overly broad cave selection corrupting apploader state, but the exact overwritten location has not been captured; therefore this is a strong working hypothesis, not a proven root cause.
- **v23 is rejected and must not be used for further tests.** Do not reuse its unrestricted zero-run scanner.
- Next implementation should preserve v19's proven initial handoff and place diagnostics only in statically verified unused firmware space, or use a branch-island arrangement whose occupied instructions and fall-through behavior are explicitly disassembled and preserved.
- Test scope: Dolphin 2609b with Triforce Baseboard only. Do not test this experimental path on real Triforce hardware.
