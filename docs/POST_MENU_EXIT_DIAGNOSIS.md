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


## v23 failure: static identification of the selected zero run

- The v23 runtime scanner began at `0x81300000` and selected the first 20 consecutive zero bytes in its scan range.
- The supplied SegaBoot disassembly shows the first such 20-byte run at `0x81300320` (the surrounding region `0x81300320..0x8130033C` is zero-filled). The preceding zero run at `0x81300304..0x8130030C` is only 12 bytes; words at `0x81300310` and `0x81300318` are nonzero.
- Thus v23's five-word handler was installed at `0x81300320`, not in the known padding at `0x8130EB40`. This is a zero-filled region adjacent to the early apploader startup code/data and was never established as disposable executable padding. Its all-zero contents were not sufficient evidence that it could be overwritten.
- The user's DSI PC `0x813001F4` maps to the apploader's optimized memory-fill helper. It faults while storing to `0x7C040378`, an invalid destination. The timing and overwritten location make corruption from the v23 handler placement a strong explanation, but the precise data dependency from `0x81300320` to the bad destination has not been traced. Keep the root cause qualified.
- The corrective rule is now explicit: do not search for arbitrary zero runs in the loader. Use only the fixed `0x8130EB20..0x8130EB9F` region whose full 128-byte zero fingerprint was checked by v19 at runtime and whose first trampoline placement was user-tested successfully.

## v24 fixed-address OSReboot diagnostic candidate

- Base implementation: v19 source and its user-confirmed TEST-to-System-Menu handoff. v23's dynamic cave finder is removed entirely.
- The original OSReboot state comparison at `0x81300638` and conditional branch at `0x8130063C` are left unchanged.
- The patch verifies the exact original instructions at the OSReboot callsite, state branch, and five-word unknown-state error path before modifying anything.
- The existing error-path entry at `0x81300810` is redirected with an unconditional relative branch to a fixed handler at `0x8130EB40`. Unlike the conditional branch at `0x8130063C`, this unconditional PPC branch has sufficient reach to the verified padding region.
- The six-instruction handler captures the state from `r0`, uses OSReboot's preserved `r29` base to address the format string at `0x8130EB60`, calls the existing OSReport routine at `0x81300444`, restores the original error-message pointer in `r3`, and branches back to `0x81300814`.
- Returning at `0x81300814` preserves the firmware's original UNKNOWN STATE report/fatal path. The diagnostic is additive; it does not replace the error handling.
- Layout within the runtime-verified padding: v19 trampoline `0x8130EB20..0x8130EB33`; handler `0x8130EB40..0x8130EB57`; format string begins at `0x8130EB60`.
- Added automated tests for all five PPC branch encodings, handler instruction encodings, and non-overlapping placement within the 128-byte region.
- CI: PASS — workflow run #475 (run ID `46985999249`); DOL validation, all seven Python tests, artifact creation and upload passed.
- Artifact: [triforce-hello-v24](https://github.com/cdmn1/triforce-ikrg/actions/runs/46985999249/artifacts/15662156346), artifact ID `15662156346`.
- DOL SHA-256: `5cef7790627fd803c926ba06c66feccd0ebbf1b1b0678eeb227a2d4be5400496`.
- ZIP SHA-256: `4232448498fd7d02d3882db3045e9b17c7803127b720a158d65784c216b61f41`.
- Functional result: pending Dolphin test. This is a diagnostic build, not a claimed fix for the post-menu-exit reboot.
- Test scope: Dolphin 2609b with Triforce Baseboard only. Do not test this experimental path on real Triforce hardware.


## v24 user test — 2026-12-02

- Result: **JVS TEST still enters the Triforce SYSTEM MENU.** The fixed-address diagnostic therefore preserves the v19 initial handoff.
- After exiting the menu and during the Triforce boot animation, Dolphin reports `Unhandled Media Board Command 52000000`.
- This message is Dolphin's decoded GC-AM DI command opcode `0x52`, not an OSReboot unknown-state diagnostic. The documented Dolphin DI command types are Inquiry `0x12`, Read `0xA8`, Write `0xAA`, and Execute `0xAB`; `0x52` is not one of those recognized command types. It may be an undocumented firmware command, or it may indicate that the command was decoded with a key state that is out of sync. The message alone does not distinguish these cases.
- No `OSReboot unknown state=XXXXXXXX` line was included in the user's report, so it is not yet established whether the redirected OSReboot error path ran. Do not assume the state diagnostic was absent until confirmed from the full log.
- Next discriminating observation: determine whether the OSReboot state diagnostic line appears anywhere around the `0x52` message. If it does, capture the eight-digit state value. If not, investigation should focus on the GC-AM DI command sequence/key state or a reboot path that bypasses the patched error path.
- v24 remains the current diagnostic candidate; v19 remains the uninstrumented known-good handoff reference. No new build should be issued until this distinction is resolved.
