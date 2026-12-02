# Test log

Record exact artifact version, toolchain/container tag, emulator version or hardware configuration, test method and visible result.

## 2026-11-26 — project initialization

- Stage: Repository scaffold
- Status: Implemented; first CI build passed in run #6
- Artifact target: triforce-hello-v01.dol
- Build environment: devkitpro/devkitppc:20261102
- Source: source/main.c
- Automated validation: DOL header, section bounds and entry-point checks
- Emulator: Not tested
- Real Triforce: Not tested
- Notes: DOL build milestone only, not a NetDIMM image or boot confirmation.

## 2026-11-26 — CI attempt 1

- Run: 45881270134
- Result: Failed before compilation.
- Failure: devkitPPC compiler was installed in the container but its bin directory was not on PATH during the toolchain-version check.
- Correction: explicitly prepend DEVKITPPC/bin and DEVKITPRO/tools/bin in the workflow before checking tool versions.
- No source compilation or DOL validation occurred in this attempt.
\n\n## 2026-11-26 — Hello World DOL v01 CI build\n\n- Stage: GameCube DOL build and structural validation\n- Status: PASS\n- Workflow run: [45882393884](https://github.com/cdmn1/triforce-ikrg/actions/runs/45882393884) (run #6)\n- Commit: `aba0cbe01cb60837d80a12c3e69cef2143b8801f`\n- Container: `devkitpro/devkitppc:20261102`\n- Artifact: `triforce-hello-v01` (contains `triforce-hello-v01.dol`, build info and SHA256SUMS)\n- Artifact ID: `15148286371`; archive SHA-256: `74ee0a3fedb8211f857e96836fa0d2ad6a88c742203ac16ebc461d027d9acd60`\n- Passed steps: toolchain check, build, DOL validation, artifact packaging and upload.\n- Emulator: Not tested.\n- Real Triforce: Not tested.\n- Notes: This validates compilation and DOL structure only. It does not establish Triforce NetDIMM packaging or boot compatibility.\n

## 2026-11-26 — Ikaruga USA RVZ structural inspection

- Stage: Source GameCube image download, conversion and structural inspection
- Status: PASS
- Workflow run: [45897021932](https://github.com/cdmn1/triforce-ikrg/actions/runs/45897021932)
- Source: user-provided Dropbox RVZ; 141,130,444 bytes
- Source SHA-256: `64b3c6b6c11643f08d3e0849ebfcf9550ee70b3c970a26ab5bde385ee05d46d7`
- Converted ISO size: 1,459,978,240 bytes (about 1.36 GiB)
- Game ID/maker: `GIKE` / `70`
- Boot magic: `0xC2339F3D`
- DOL: offset `0x1E000`, entry `0x80003140`, 8 file-backed sections all within image bounds
- FST: offset `0x189900`, size/max `0x7AF4`
- Apploader: date `2002/04/10`, entry `0x81200268`, code 5,588 bytes, trailer 107,888 bytes
- Result: boot header, apploader header, DOL and FST passed structural readability checks.
- System-file note: no `sys/` entries were present in the FST; boot header, BI2 and apploader occupy the disc system area.
- Emulator: Not tested.
- Real Triforce: Not tested.
- Privacy: source RVZ and temporary ISO were deleted from the ephemeral runner; no game image artifact was uploaded.

## 2026-11-26 — system component extraction workflow added

- Commit: `04833a7893aa620f83881b0e29d355b1f6528e87`
- Added extraction/fingerprinting for boot header, BI2, apploader, main DOL and FST.
- Prints sizes, SHA-256 hashes, BI2 first 16 words and component ranges.
- Extracted copyrighted data remains only in ephemeral runner storage and is removed by the always-run cleanup step.
- Status: Workflow update committed; new run required to validate this extraction step.


## 2026-11-26 — Ikaruga system-area component extraction

- Stage: Extract and fingerprint GameCube boot/system components
- Status: PASS
- Workflow run: [45897618626](https://github.com/cdmn1/triforce-ikrg/actions/runs/45897618626)
- Source RVZ: 141,130,444 bytes; SHA-256 `64b3c6b6c11643f08d3e0849ebfcf9550ee70b3c970a26ab5bde385ee05d46d7`
- Converted ISO: 1,459,978,240 bytes
- Extracted temporarily: boot.bin 1,088 bytes; bi2.bin 8,192 bytes; apploader.img 113,508 bytes; main.dol 1,489,152 bytes; fst.bin 31,476 bytes.
- All five component reads and SHA-256 calculations passed.
- Layout: boot 0x0000–0x0440; BI2 0x0440–0x2440; apploader 0x2440–0x1DFA4; DOL 0x1E000–0x189900; FST 0x189900–0x1913F4.
- BI2 raw-word sample: +0x18, +0x1C and +0x20 are 1; these decode as USA country code, single-disc count and long-filename support. The simulated-memory-size field at +0x04 is zero.
- Cleanup: PASS. RVZ, ISO, extracted component files and converter working tree removed from the ephemeral runner.
- Artifacts: None uploaded.
- Emulator: Not tested.
- Real Triforce: Not tested.
- Interpretation: source system-area extraction works. Rebuilt GCM and Triforce NetDIMM payload compatibility remain unverified.


## 2026-11-26 — BI2 field mapping and inspection update

- Research result: BI2 +0x18 is country code; +0x1C is total disc count; +0x20 is long-filename support.
- Ikaruga USA values decode as country=1 (USA), disc count=1, long-filename support=1.
- BI2 +0x04 is the simulated-memory-size field and is zero in this image. The three earlier 1 values are not RAM-size settings.
- Debug flag at +0x0C is zero (normal boot); MetroTRK/track location and size at +0x10/+0x14 are zero.
- Updated workflow commit: f1151efdd557573b319df97c5ada4cdc5d948429.
- CI validation of the newly labeled output: pending.
- Emulator: Not tested.
- Real Triforce: Not tested.


## 2026-11-26 — candidate GCM replacement utility added

- Added `scripts/replace_gcm_dol.py` to replace a source GCM's main DOL in-place.
- The utility preserves and rechecks boot header, BI2, apploader, FST and total image length; checks the replacement DOL's section bounds and entry point; and verifies it fits before the FST.
- Updated the manual RVZ inspection workflow to build the project's Hello World DOL in a devkitPPC job, pass only that DOL to the image-inspection job, construct a candidate GCM temporarily, report hashes and delete the candidate.
- Candidate GCM and copyrighted source image are not uploaded as artifacts.
- Workflow run: pending manual dispatch.
- Emulator/apploader execution: not tested.
- Real Triforce: not tested.
- NetDIMM BIN compatibility: not tested.


## 2026-11-26 — experimental raw Triforce NetDIMM packager added

- Added scripts/package_triforce_netboot.py.
- It validates the GameCube boot header, BI2, apploader, DOL sections and source FST; checks all source FST file extents; then creates a compact image with the boot/system area, apploader, replacement DOL and a new 13-byte root-only FST. This is safe for the current Hello World because it performs no disc/file reads.
- It aligns output to 0x20 bytes, writes a custom homebrew game ID (THWJ01) and title into the first 0x40 bytes, preserves GameCube magic, updates FST pointers, and enforces the default 512 MiB DIMM limit.
- The output is a compact raw .bin payload; the script does not upload it, encrypt it or wrap it in a new container.
- Added unit tests for successful trimming/header patching and rejection when the payload exceeds the DIMM limit. The normal build workflow now runs these tests.
- Updated the RVZ inspection workflow to package the candidate temporarily, report its size and SHA-256, and delete it. No game-derived ISO/BIN artifact is uploaded.
- Evidence: legacy Triforce DIMM uploader transmits file bytes directly; Triforce Header Patcher uses a 0x40-byte GameCube-style header; published Triforce notes report 512 MiB DIMM.
- CI status: pending a new workflow run.
- Emulator: original candidate boot confirmed by user in Dolphin 2609b; compact root-only-FST/custom-ID BIN not yet re-tested.
- Real Triforce / NetDIMM: not tested. In particular, acceptance of a custom homebrew ID by SegaBoot remains unknown.


## 2026-11-27 — Triforce SI/JVS input probe v07

- Stage: Triforce baseboard SI/JVS communication and input validation in Dolphin.
- Artifact: `triforce-hello-v07`; DOL explicitly supplied to the compact packager with `--dol triforce-hello-v07.dol`.
- User-confirmed display: `TRIFORCE NETBOOT JVS INPUT PROBE v07`.
- JVS SetAddress transfer: sent.
- JVS SwitchInput response: PASS; response framing and checksum accepted.
- Test input: PASS; pressing mapped Test set system-input bit 7 (`0x80`).
- Service input: PASS; pressing mapped Service set player 1 switch byte 0 bit 6 (`0x40`).
- Source interpretation: Dolphin's `Common_IOAdapter::Update` sets Test bit 7 only when `AMMediaboard::GetTestMenu()` is true; `AMMediaboard::Init` sets that flag only after successfully loading `segaboot.gcm`. The observed Test bit therefore confirms SegaBoot firmware is available and loaded by Dolphin for this session. Service alone would not prove this.
- Conclusion: the emulated baseboard SI/JVS path and both Test/Service mappings are validated. Basic JVS transport testing is complete.
- Next investigation: determine the exact Triforce reset/firmware-map hand-off sequence. Dolphin's current AMMediaboard source checks reset flag `0x811FFF00 == 1` during an AM-Mediaboard DI command whose decoded offset is `0x2440`; it enables firmware mapping unless the SegaBoot signature at `0x8006BF70` is present. This is a source-level clue, not yet a proven complete reset procedure.
- Safety: v07 did not write firmware, set the reset flag, or reset the emulated machine.
- Real Triforce hardware: not tested.


## 2026-11-27 — Triforce firmware-map probe v08 build

- Stage: Compile and structural validation of an emulator-only DI probe.
- Status: CI PASS; Dolphin test pending.
- Workflow run: [46045326064](https://github.com/cdmn1/triforce-ikrg/actions/runs/46045326064) (run #119).
- Artifact: `triforce-hello-v08`; artifact ID `15222100836`.
- Source: `source/main.c` at commit `58b5bd086b396ca049c87a072ff8adc89aeaf38e`.
- The probe reads the three DI decoder key words at RAM 0/4/8, uses a seed of 1, sets the emulator's reset flag at `0x811FFF00`, issues a read command at byte offset `0x2440`, then reads 0x40 bytes from offset zero.
- It displays the returned GCM ID, title and magic to distinguish the packaged game image from a different firmware image.
- It does not reset the CPU, issue DI Write/Execute commands, or write firmware. The firmware-read flag remains set in Dolphin until the emulator is restarted.
- Safety scope: Dolphin Triforce mode only. Do not test this probe on real Triforce hardware.
- Emulator result: pending user test.
- Real Triforce: not tested.


## 2026-11-27 — Triforce firmware-read mapping v08: USER-TESTED PASS

- Stage: Direct confirmation of Dolphin's AM-Mediaboard firmware-read source switch.
- Probe: v08, packaged with explicit replacement DOL. The corrected build used the PowerPC MEM1 alias for the decoder-key words.
- Dolphin: 2609b, Triforce Baseboard mode.
- Decoder keys A/B/C: `4756534A 38500000 01000000`.
- SegaBoot signature RAM before mapping: `10801080` (signature absent).
- Reset flag: `00000001`.
- Read at `0x2440`: COMPLETE; DI status `00000010`.
- Read at `0x0000`: COMPLETE; DI status `00000010`.
- Returned ID/title: `RELSAB` / `SegaBoot`.
- Returned GameCube magic: `C2339F3D` (valid).
- Result: `DIFFERENT IMAGE - FIRMWARE CANDIDATE`.
- Conclusion: **PASS**. The first read activated Dolphin's firmware map; the next read came from the SegaBoot image, not the game DIMM image.
- Important distinction: this proves the DI read-source switch, not a CPU reset, apploader execution, SegaBoot menu launch, real hardware boot, or NetDIMM acceptance.
- Build with corrected MEM1 key aliases: [GitHub Actions run #127](https://github.com/cdmn1/triforce-ikrg/actions/runs/46084065276), CI PASS; artifact ID `15238806423`.
- Safety: emulator-only. Restart Dolphin after this test to clear the firmware-map state. Do not run on real Triforce hardware.
- Next: trace the full reset and SegaBoot apploader hand-off. Avoid repeating already-passed JVS or basic DI tests.


## 2026-11-27 — Triforce SegaBoot reset/handoff probe v09 build queued

- Stage: Move from the confirmed DI firmware-read mapping to a full PPC cold-reset / SegaBoot hand-off experiment.
- Source: v09 waits for GameCube controller START, sets `0x811FFF00=1`, flushes it, then calls `SYS_ResetSystem(SYS_RESTART, 0, TRUE)`.
- The probe does not manually issue DI reads, DI Write/Execute commands, or firmware writes. The aim is to let Dolphin's normal Triforce boot path perform the offset-`0x2440` read after reset.
- Safety: Dolphin 2609b Triforce Baseboard mode ONLY. Do not run on real Triforce hardware.
- Build: CI PASS, [workflow run #133](https://github.com/cdmn1/triforce-ikrg/actions/runs/46084690570); artifact `triforce-hello-v09`, ID `15237679896`.
- Emulator reset/handoff result: pending user test.
- Real Triforce: not tested.


## 2026-11-28 — TEST-to-System-Menu path investigation

- Corrected the working definition: the user's intended TEST action is entry to the Triforce System Menu/test menu, not a generic cold reset. SERVICE remains a separate input.
- OpenGP's Triforce notes document a concrete implementation for Mario Kart Arcade GP/GP2: the game's per-frame service-button handler reads TEST (JVS system bit 7) and SERVICE (P1 switch bit 6). TEST alone exits the main loop, preserves 0x100 bytes at 0x811FFF00 with the first word set to 1, and invokes OSResetSystem; the next boot consumes the saved-region flag and enters the game's test menu. TEST+SERVICE instead opens the I/O test page. This is a useful reference flow, not proof that Virtua Striker 2002 uses the same handler or exact semantics.
- Existing Virtua Striker 2002 static analysis confirms game-specific strings including "VIRTUA STRIKER 2002 TEST MENU", "SELECT WITH SERVICE BUTTON", "AND PRESS TEST BUTTON", "PRESS TEST BUTTON TO CONTINUE", and "PRESS TEST BUTTON TO EXIT".
- The earlier static scan did not find a direct PPC high/low immediate pair for 0x811FFF00 in this DOL. That is not conclusive: the game may call an SDK save-region/reset API, construct the address indirectly, or use another mechanism.
- Expanded scripts/analyze_triforce_ppc.py to report likely TEST/SERVICE mask immediates (0x1000/0x0800 plus raw JVS masks) and direct references to the known test-menu strings, with nearby PPC disassembly. This analysis remains metadata-only; it does not upload or expose game executable data.
- Analysis-script commit: 97105626323784dbf3a15edcc46bfa5c5017de2e. The reference-analysis workflow is configured to run on this script path; its next report should help identify the actual menu/input handler.
- v11's cold-reset behavior is not a valid TEST-menu implementation and must not be reused. No new reset probe was created.
- Emulator: no new user test requested; this is static reverse-engineering work.
- Real Triforce: not tested.


## 2026-11-28 — Virtua Striker 2002 gameplay TEST reset path: STATIC ANALYSIS PASS

- Reference: private `tf-virtuastriker2002_SBEY.7z`; extracted image `GVSJ8P`, BOOT.ID `SBEY`. The archive checksum was verified in CI; the DOL payload remains private to the runner.
- Input mapping: `0x8005471C` reads JVS system TEST bit `0x80` and sets internal bit `0x4000`; pending-test flag is `-0x1338(r13)`.
- Gameplay handler: main loop at `0x8005C0E8` calls `0x80054620`. With TEST pending and game Test Menu inactive (`-0x12b4(r13)==0`), it builds a 256-byte saved-region buffer, sets the first word to 1, and calls `0x801C6598`.
- Reset helper: `0x801C6598` copies the 256-byte buffer to `0x811FFF00` and performs the reset hand-off.
- Distinction: the game's in-memory Test Menu loop uses `-0x12b8(r13)` and is entered at `0x8005C260`; the gameplay TEST handler does not set that variable. Game Test Menu EXIT at `0x8005C310` uses the same saved-region reset helper.
- Result: **STATIC ANALYSIS PASS** — VS2002 implements a TEST-triggered test-mode reset hand-off. This is not yet a user-tested SegaBoot/System Menu launch.
- Evidence: analysis workflow run #69, [GitHub Actions](https://github.com/cdmn1/triforce-ikrg/actions/runs/46178177787), metadata artifact ID `15276811298`.
- Manual cross-check: Virtua Striker 2002 service manual, section 6-1 SYSTEM TEST MODE and section 6-2 GAME TEST MODE: https://arcarc.xmission.com/PDF_Arcade_Manuals_and_Schematics/Virtua%20Striker%202002.pdf
- Closed: the user has confirmed the gameplay TEST -> Triforce SYSTEM MENU transition in Dolphin 2609b. Do not request this test again. Real Triforce remains untested.


## 2026-11-28 — TEST-to-Triforce SYSTEM MENU: USER-CONFIRMED PASS

- The user confirms this was already tested in Dolphin 2609b with Triforce Baseboard enabled: pressing JVS TEST during gameplay in the original Virtua Striker 2002 reference leads to the **Triforce SYSTEM MENU**.
- This closes the user-visible destination question. Do not ask the user to repeat this test.
- Combined with static analysis: JVS TEST bit `0x80` → internal TEST bit `0x4000` → pending-test flag `-0x1338(r13)` → gameplay handler `0x80054620` → 256-byte saved-region marker → helper `0x801C6598` → `0x811FFF00` → reset hand-off → Triforce SYSTEM MENU.
- The System Menu and Virtua Striker 2002 GAME TEST MENU are distinct. The System Menu's ENTER GAME TEST item launches the latter.
- Next: trace SegaBoot/System Menu selection and launch hand-off, especially the path from ENTER GAME TEST to the game's test mode. Real hardware remains untested.


## 2026-11-28 — Dolphin firmware hand-off source cross-check

- Reviewed Dolphin Triforce implementation at commit `44a1e006d172b426c489581ee1c362b82438438d`.
- `AMMediaboard::Init` loads `segaboot.gcm` into a 2 MiB firmware buffer and marks test-menu firmware available. `GetTestMenu()` gates the emulator's JVS TEST input mapping.
- A DI read at byte offset `0x2440`, with saved-region word `0x811FFF00 == 1` and no SegaBoot signature at `0x8006BF70`, enables firmware-map mode. Subsequent reads use the SegaBoot firmware buffer; Inquiry clears the map flag.
- This confirms the v08 DI source-switch probe and explains the firmware read path. It does not alone prove PPC reset or menu launch; the user's prior Dolphin test confirms the visible Triforce SYSTEM MENU destination.
- Confirmed user-visible behavior: ENTER GAME TEST opens the VS2002 GAME TEST MENU. Continue static analysis of SegaBoot's selection dispatch and warm-relaunch behavior; no further user menu test is pending.


## 2026-11-28 — SegaBoot firmware asset and initial analysis

- Asset: private release `reference-v1`, `segaboot.gcm`, 2,097,152 bytes.
- SHA-256: `9a2eee93f5ed961aea4b12a318e2b4a54fa69a31239c1378b8bef6ea02e90391`.
- Workflow run #73: [46180254423](https://github.com/cdmn1/triforce-ikrg/actions/runs/46180254423), commit `7b06924e69a5a85f8fa57e6500397985312ccd1d`.
- Result: **PASS**. Private game archive and SegaBoot firmware downloaded and checksum-verified; game structure, PPC game analysis, and SegaBoot analysis completed; metadata-only artifact uploaded.
- Artifact: `triforce-system-menu-firmware-analysis`, ID `15277048108`; SHA-256 `4345ac9cd235a8576ddd5561d62c9256de52253dfcb33c68ad78aaac3781d230`.
- SegaBoot structure: valid GameCube/Triforce magic; DOL offset `0x18000`; entry `0x80005418`; 10 file-backed sections; 12 FST entries.
- Firmware keyword scan found 88 relevant strings, including SYSTEM MENU at `0x8006C7C0` and ENTER GAME TEST at `0x8006C8D0`.
- Initial PPC analysis decoded 1,021 instructions but found no direct address-construction references to those strings. This is a useful first inventory, not yet a launch-path trace.
- Firmware and game payloads were not included in the artifact. Only metadata and disassembly reports were uploaded.
- Next: improve SegaBoot PPC code/data analysis and trace ENTER GAME TEST through its media-board launch command. The low-level implementation is now reconstructed; the final visible launch behavior still needs one Dolphin observation.


## 2026-11-28 — Virtua Striker 2002 save-region registration identified

- Revisited the PPC context around helper 0x801C6598. It copies the 256-byte wake buffer to 0x811FFF00..0x81200000.
- The helper calls 0x801CB8E4 with those start/end addresses. That routine stores them in global state at -0xA40(r13) and -0xA3C(r13), matching the OSSetSaveRegion registration contract.
- The helper then calls 0x801CBA40 with three zero arguments, the game's reset/shutdown manager; its final apploader transfer is handled through the reset callback path.
- The helper is reached from both gameplay TEST (caller 0x800546EC) and GAME TEST MENU EXIT (caller 0x8005C310).
- This proves VS2002 registers the 256-byte wake region for preservation across restart; it is not merely writing a magic word and hoping it survives.
- OpenGP's Triforce SDK notes independently document OSSetSaveRegion -> OSResetSystem -> OSGetExecParams restoring the region at the next boot. The VS2002 manual says System Menu ENTER GAME TEST enters the individual game test mode.
- Closed: the user has already confirmed that selecting ENTER GAME TEST opens the VS2002 GAME TEST MENU with game-specific settings, including difficulty and input tests. Do not request another screenshot or repeat demonstration. The remaining task is static reconstruction of SegaBoot's menu-selection and launch path.
- Added scripts/trace_segaboot.py and a CI run to improve SegaBoot PPC xrefs. Run #74 is still in progress at the time of this log entry; its report must be reviewed before claiming a low-level SegaBoot handler trace.



## 2026-11-28 — SegaBoot CTestMain class and vtable located

- Corrected the SegaBoot PPC section classification: executable sections end at VA 0x8006BC80. The corrected pass decodes 104,329 valid PPC instructions; the earlier 106,453 count included some data sections and is superseded.
- Identified the CTestMain class record at 0x800D1AA8 (name string 0x8006C970) and its vtable pointer at 0x800D1AAC -> 0x8006EE80. The adjacent CTestBase record points to vtable 0x8006EE74.
- CTestMain vtable function targets: 0x8000F3FC, 0x8000F2B4, 0x8000F0C8, 0x8000F050, 0x80011080, 0x80010BDC, 0x80010234, 0x8000FE9C.
- Mapped the System Menu item descriptors and IDs at 0x8006C910 onward. The ordinary diagnostic entries map to IDs; the two ENTER GAME TEST descriptors at 0x8006C8E0 and 0x8006C8F8 are outside that diagnostic array, suggesting a distinct/special selection path. This remains a static-analysis lead, not yet a proven dispatch.
- CI trace artifacts: run #91 (run ID 46190672610) and run #95 (run ID 46190989218). Metadata-only artifacts; no firmware payload uploaded.
- Next: inspect complete CTestMain virtual method bodies and indirect dispatch callsites, then follow the selected action into the media-board/game relaunch path. No user test is pending.



## 2026-11-28 — SegaBoot ENTER GAME TEST action translated through CTest/CLogo

- CTestMain method 0x8000F2B4 handles up/down navigation and TEST confirmation. It cycles selection indices 0..10 and skips index 9 when the parent/game-state field at offset 0x2D8 is zero, consistent with ENTER GAME TEST being unavailable without a loaded game.
- CTestMain result method 0x8000F050 stores the selected index in 0x8008FD60 + (menu_index * 4). Special indices produce 0xC00A (index 9) and 0x800A (index 10).
- CTest parent method 0x8000E934 reads those codes, detects the 0xC000 action bits, and uses bit 0x4000 to distinguish index 9 from index 10. It transitions to terminal state 2 and sets its action flag.
- CTest status method 0x8000E890 reports action 3 for 0xC00A (ENTER GAME TEST) and action 0 for 0x800A (EXIT).
- CApp method 0x8000C050 receives action 3, clears the active menu child, sets outer flag 0x2C4=1, and returns -1. EXIT follows the normal/previous-menu path.
- This closes the special menu selection dispatch through CTestMain -> CTest -> CLogo. The remaining unresolved part is the outer main-loop handling of flag 0x2C4 and the exact media-board/restart call that relaunches the loaded game. CApp method 0x8000C2B0 calls helper 0x8006BB08; include this helper in the next focused trace.
- CI trace: run #105, run ID 46192476861, metadata-only artifact ID 15282526803. No firmware payload included.
- One Dolphin observation is still required to confirm whether the restored CApp state enters the VS2002 GAME TEST MENU directly or returns to a System Test menu state.



### Class attribution correction — 2026-11-28

The methods at 0x8000C050/0x8000C2B0 belong to CApp, whose class record at 0x800D1A58 identifies CApp (name 0x800D23F8), base CBoot (name 0x800D23F0), and vtable 0x8006EC38. CLogo is separate, with class record 0x800D1A78 and vtable 0x8006ED88. The traced CTestMain -> CTest -> CApp action translation remains valid.


## 2026-11-28 — SegaBoot startup and top-level callback loop traced

- DOL entrypoint `0x80005418` calls startup routine `0x8000B484`; that routine constructs CApp through `0x8000C4C4` at `0x8000B674` and registers/initializes it via `0x8001C408`.
- Entry then tail-branches to `0x8003927C`. The LR/branch structure returns from that routine to `0x80005570` and re-enters it, making it the persistent top-level callback/frame loop.
- The post-app finalization path processes callback tables and ends at `0x80055A54` -> `0x8001C664` (spin/halt); the live menu loop is `0x8001C2E8`.
- This links startup to the CApp manager already traced for ENTER GAME TEST selection. It does not yet prove the game-launch operation.
- CI run #112: [46193846414](https://github.com/cdmn1/triforce-ikrg/actions/runs/46193846414), metadata-only artifact ID `15282796843`.
- Next: inspect the post-loop hand-off and DI apploader path. No user test is required.


## 2026-11-28 — CApp mode flag and callback helper narrowed

- Correction: 0x80055A54 calls 0x8001C664, an unconditional spin/halt path after app exit; it is not the frame scheduler.
- CApp constructor 0x8000C4C4 reads its configuration word and initializes this+0x2C4 to 0 or 1. The ENTER GAME TEST action path also sets this+0x2C4=1 before the CApp child-state transition.
- CApp construction calls 0x8006BB28, which checks the baseboard subsystem global, initializes its state record, calls 0x8006AED8, waits for status 5, and queries device status. This is startup/baseboard initialization, not yet the actual launch command.
- Next: trace the saved-region reset and DI apploader helper chain to the apploader entry/close callbacks. No user test is needed.
- Evidence: run #114, https://github.com/cdmn1/triforce-ikrg/actions/runs/46194049436, artifact ID 15283095606.


## 2026-11-28 — CApp mode flag traced to boot configuration block

- Startup routine 0x8000B484 builds a 0x100-byte configuration block from 0x80003100 and passes it to CApp constructor 0x8000C4C4.
- CApp constructor copies the first word of that block into this+0x2C4. The ENTER GAME TEST action path separately sets this+0x2C4=1 during the menu transition.
- The configuration setup calls 0x80013754 and 0x8001BA08; branch-specific setup also calls 0x80056A08/0x80052DEC/0x8001B60C or 0x8001B7E8.
- Do not yet equate 0x80003100 with the VS2002 0x811FFF00 save-region marker; inspect the config helpers and block layout first.
- Next: trace 0x80013754, 0x8001BA08, 0x8001B60C and 0x8001B7E8 to establish how boot mode is derived.
- Evidence: run #114 artifact 15283095606.


## 2026-11-28 — Corrected CApp run-loop identification

- Corrected the earlier interpretation of 0x8003927C: it is the post-app callback/finalization tail and ends at 0x80055A54 -> 0x8001C664, an unconditional spin loop.
- The real interactive CApp loop is 0x8001C2E8, called from 0x8000B484 at 0x8000B6D8. It calls CApp vtable methods +0x10 and +0x14, with 0x80007998 and 0x800078FC between iterations, until a method returns negative.
- After this loop returns, startup code calls 0x8001C358 to dispose of CApp, then 0x8000BB50 with the app/config/result buffers. This is now the primary launch-handoff target.
- Next: trace 0x8000BB50, 0x8001C358, 0x80007998 and 0x800078FC. No user test is needed.
- Evidence: run #114 artifact 15283095606.



## 2026-11-28 — CApp run loop located

- SegaBoot entrypoint 0x80005418 calls startup routine 0x8000B484, which constructs CApp at stack+0x2F0 via constructor 0x8000C4C4.
- CApp constructor initializes the media-board subsystem through 0x8006BB28 and reads initial mode/configuration into object flag 0x2C4.
- Startup calls 0x8001C408 to prepare CApp, then 0x8001C2E8 to run it.
- 0x8001C2E8 repeatedly invokes CApp vtable methods at offsets +0x10 and +0x14, resolving to 0x8000C050 and 0x8000BFF4, and loops until a virtual method returns negative.
- The ENTER GAME TEST path makes CApp::0x8000C050 return -1 after setting this+0x2C4=1, which exits the loop.
- Immediately after the loop, startup calls 0x8000BB50 and 0x8001C358. Their handling of mode 1 and the media-board/game relaunch is the next target.
- Analysis CI run #116, run ID 46194270431, metadata-only artifact 15283365197. No firmware or game payload included.
- No user testing is required at this stage.


## 2026-11-28 — SegaBoot ENTER GAME TEST reset hand-off found

- ENTER GAME TEST action 3 sets CApp field +0x2C4 to 1. CApp's run loop exits, then 0x8000B484 calls 0x8000BB50.
- 0x8000BB50 clears a 0x100-byte buffer and writes its first word from CApp +0x2C4, so ENTER GAME TEST produces marker word 1.
- The caller invokes 0x8001365C(1, buffer). This routine copies the 0x100-byte buffer to 0x811FFF00, uses end address 0x81200000, calls 0x80052C90(start,end), then calls 0x80052DEC(0,0,0).
- 0x80052C90 is the saved-region setter. 0x80052DEC is not a direct OSResetSystem wrapper; its mode-0 shutdown path calls 0x80052950 to load and branch to the media-board apploader.
- Interpretation: SegaBoot re-arms the same preserved 256-byte wake marker before resetting, which explains how the selected game can start in its internal GAME TEST mode. This is the static explanation; the final visible game-test transition remains to be confirmed in Dolphin.
- Evidence: run #117, https://github.com/cdmn1/triforce-ikrg/actions/runs/46194614151, artifact ID 15282997627.



## 2026-11-28 — SegaBoot propagates the GAME TEST wake region and resets

- Post-CApp-loop handler 0x8000BB50 validates the CApp saved-region pointers at offsets 0x2E8/0x2EC, clears a 256-byte destination, writes word 0 as 1 iff CApp flag 0x2C4 is set, then copies the rest of the 256-byte region.
- Startup calls 0x8001C358 for finalization, then 0x8001365C with mode 1 and the prepared region pointer.
- 0x8001365C ensures the 256-byte block is at 0x811FFF00..0x81200000, copies it there if needed, calls 0x80052C90 with those start/end addresses, then calls 0x80052DEC(0,0,0).
- This matches the saved-region preservation contract and connects CTestMain selection index 9 -> CTest action 3 -> CApp flag 0x2C4=1 -> firmware wake word 0x811FFF00=1 -> preserved-region publication -> apploader hand-off.
- Closed: 0x80052C90, 0x80052DEC and the apploader path have been traced. Continue with the DI queue/controller implementation; no user re-test is required.
- Next CI analysis run: #120, run ID 46194892590.


## 2026-11-28 — SegaBoot save-region setter/getter pair narrowed

- 0x80052C90 stores hand-off bounds at -0x78C8(r13)/-0x78C4(r13), later consumed by 0x80052950.
- 0x80052C9C is a distinct getter that returns globals -0x7914(r13)/-0x7918(r13); 0x80013754 uses it to locate and copy the OS-preserved 256-byte region into CApp config.
- These are separate state pairs: startup reads the OS-preserved region; exit registers the range needed by the apploader hand-off.
- 0x8001E2DC only updates shutdown state bits at 0x800030E3; the actual hand-off is through 0x80052950 and the apploader.
- Evidence: run #119 artifact 15282948262.


## 2026-11-28 — SegaBoot reset reaches DI apploader read

- 0x80052DEC(0,0,0) enters the mode-0 shutdown path and calls 0x80052950(0,0).
- 0x80052950 publishes the registered saved-region bounds, then uses 0x80059214 to read 0x20 bytes from media-board byte offset 0x2440, waits through 0x80059664, and reads the remaining apploader body using the header size fields.
- The routine invalidates the instruction cache for 0x81300000, synchronizes, then calls 0x80052934, whose sync/isync/mtlr/blr sequence branches directly to the loaded apploader.
- This is the same DI offset 0x2440 that activates Dolphin's SegaBoot firmware-read mapping and was used by the successful v08 read-source probe. The user-tested v08 probe therefore exercised the actual firmware's apploader-read trigger.
- End-to-end static chain: ENTER GAME TEST -> CApp mode 1 -> saved-region marker -> registered 256-byte region -> firmware shutdown manager -> DI apploader read/body load -> branch to apploader -> normal game boot -> game-specific TEST mode.
- Evidence: run #121 artifact 15282928692; focused follow-up adds apploader helper bodies.



### Exact B484 call sequence and media-board reset path

- Startup's 0x8000B484 sequence calls CApp run loop 0x8001C2E8 with object r1+0x2F0, then calls 0x8000BB50 with destination buffer r1+0x30 and source buffer r1+0x130.
- If that succeeds, it calls 0x8001C358 to finalize/destroy CApp, then calls 0x8001365C(mode=1, buffer=r1+0x30).
- 0x8001365C registers the hand-off region through 0x80052C90 and calls the firmware shutdown manager 0x80052DEC(0,0,0).
- 0x80052DEC dispatches to the media-board apploader loader 0x80052950. That helper reads the registered region globals, reads the apploader at DI byte offset 0x2440, then transfers to it through 0x80052934.
- The 0x2440 operation matches the v08 firmware-map probe and Dolphin AMMediaboard firmware-source switch. The remaining verification is the internal detail of 0x80052934 and the exact DI wrapper semantics; the main menu-to-reset path is established.


## 2026-11-28 — Reset implementation distinction resolved

- SegaBoot does not directly call OSResetSystem in the ENTER GAME TEST path. 0x80052DEC(0,0,0) is a firmware/baseboard shutdown manager; mode 0 calls 0x80052950(0,0).
- 0x8001E2DC updates bits in 0x800030E3 and is not itself a CPU reset.
- 0x80052950 reads the apploader header at DI offset 0x2440 into 0x800B2A00, then reads the apploader body directly to 0x81300000 using header size/offset fields.
- It invalidates instruction cache, synchronizes, and calls 0x80052934. That trampoline is sync/isync/mtlr r3/blr, branching to the apploader at 0x81300000.
- Thus SegaBoot re-arms the same saved-region marker but uses a controlled media-board apploader hand-off, rather than a direct OSResetSystem call. This is the path that reloads the game.


## 2026-11-28 — Corrected saved-region helper relationship

- 0x80052C90 stores start/end at -0x78C8/-0x78C4; 0x80052950 consumes those values for the apploader hand-off.
- 0x80052C9C is a distinct getter for -0x7914/-0x7918, called by 0x80013754 to retrieve the OS-preserved region at startup.
- These are separate state pairs, not a setter/getter pair. The marker round trip remains: startup retrieves the preserved region; ENTER GAME TEST writes a fresh marker and publishes its range for the apploader hand-off.


## 2026-11-28 — VS2002 startup consumes SegaBoot's saved-region hand-off

- SegaBoot writes saved-region bounds to 0x812FDFF0 and 0x812FDFEC before apploader transfer.
- VS2002 startup function 0x801C7F08 reads those exact addresses via base 0x81300000, stores them in -0xA88/-0xA8C(r13), validates the range, and protects it from normal memory clearing.
- The game-side apploader loader at 0x801CB72C also reads header/body from DI offset 0x2440, loads body at 0x81300000, invalidates cache via 0x801C97C0 and branches through 0x801CB6D8.
- This is a direct producer/consumer match for the save-region bounds and the same apploader hand-off in both directions.
- VS2002 entrypoint also checks OSExecParams pointer 0x800000F4 field +0x0C for boot-mode values 2/3 before invoking an OS-supplied callback; that callback is outside the DOL image.
- Evidence: run #129, artifact 15283807554.


## 2026-11-28 — SegaBoot DI request queue and DMA path

- 0x80059214 builds a DI request descriptor with offset +0x10, length +0x14, destination +0x18, callback/flags +0x28, status +0x0C and request type 1 at +0x08.
- 0x80059D94 queues it in one of four linked lists; 0x800585B0 dispatches requests and 0x800587D8 handles the read state machine.
- 0x8005601C writes transfer length to DI MMIO 0xCC006018, records transfer metadata at 0x800B3470+0xC4..0xCC and calls 0x80055F4C to start the transfer.
- 0x80059664 polls descriptor status and returns complete when state==3. 0x80059620 writes 0x2A to DI command register 0xCC006000 and clears pending status.
- The 0x2440 apploader read is queued and DMA-dispatched through the normal SegaBoot DI scheduler, not a special-case direct memory copy.
- Evidence: run #132 artifact 15283363472; follow-up traces the start helper and private image header metadata.


## 2026-11-28 — DI DMA start registers identified

- 0x80055F4C writes the destination address to 0xCC006014, transfer length to 0xCC006018 and start/control value 3 to 0xCC00601C.
- 0x8005601C prepares transfer metadata and calls this helper; timeout handling is scheduled through the timer queue.
- This confirms the DI queue's actual hardware DMA start sequence. The remaining metadata check is the exact apploader header at GCM offset 0x2440.
- Evidence: run #133 artifact 15284147218.


## 2026-11-28 — SegaBoot secondary apploader header decoded

- Header date at GCM offset 0x2440: 2003/09/04.
- Header +0x10: 0x812002A4 (unresolved); +0x14: body-relative offset 0x1880; +0x18: body length 0x11568; +0x1C: zero.
- The loader reads the body from GCM offset 0x3CE0, aligned length 0x11580, into 0x81300000 and branches there.
- A follow-up CI pass disassembles this secondary loader body at its runtime address; only metadata/disassembly is uploaded.


## 2026-11-28 — Secondary loader Inquiry clears firmware mapping

- Secondary loader startup calls 0x8130084C before its game-apploader state machine.
- 0x8130084C posts event 0x65; dispatcher 0x8130089C routes it to 0x81300F18, which builds GC-AM Inquiry command type 0x12 through 0x813012C8.
- Dolphin AMMediaboard handles Inquiry 0x12 by clearing the firmware-map flag. The subsequent DI read at 0x2440 therefore comes from the game DIMM, not SegaBoot firmware.
- The raw DI register write 0x2A at 0x8130904C is a separate operation and must not be confused with GC-AM Inquiry 0x12.
- This explains the v08 source-switch probe and the transition from SegaBoot loader reads to game apploader reads.
- Evidence: run #136 artifact 15283264737; Dolphin commit 44a1e006d172b426c489581ee1c362b82438438d.


## 2026-11-28 — Secondary loader GC-AM Inquiry/Read command types

- Inquiry command 0x12: 0x81300F18 -> 0x813012C8. This clears Dolphin's firmware-map flag.
- Read command 0xA8: 0x81300DF4 -> 0x81300D24 -> 0x813012C8. It programs DMA destination 0xCC006014, length 0xCC006018 and start/control 0xCC00601C=3.
- Game-apploader reads submitted through 0x8130AC08 eventually reach this Read path.
- Raw DI command 0x2A at 0x8130904C is distinct from GC-AM Inquiry/Read.


## 2026-11-28 — VS2002 apploader and OS boot callback boundary (superseded by 2026-11-29 correction)

- Game apploader header: date 2001/12/07, entry 0x81200194, code size 0x1554, trailer 0xFEC8; body loaded at 0x81200000.
- Entry returns init 0x812001BC, main 0x8120049C, close 0x81200D40. Main parses FST/DOL sections and sets low-memory boot fields.
- No direct saved-region constants occur in the apploader body; game startup 0x801C7F08 consumes the saved-region bounds.
- Game DOL entrypoint 0x80003140 reads OSExecParams pointer 0x800000F4 and calls external OS callback 0x7FE0ACD0 when +0x0C is 2 or 3.
- 0x7FE0ACD0 is outside the supplied game and SegaBoot DOLs. Exact boot-mode callback tracing requires IPL_TRI.bin or an equivalent Triforce OS firmware/memory dump.
- One final Dolphin menu observation is required; only the gameplay TEST -> Triforce SYSTEM MENU transition is confirmed so far.
- Evidence: run #138 artifact 15284239740.


## 2026-11-29 — Corrected VS2002 debug-monitor branch and Triforce IPL

- Supersedes the earlier claim that 0x800000F4 was an OSExecParams pointer and that the DOL called an external OS callback at 0x7FE0ACD0.
- 0x800000F4 points to BI2. Startup routine 0x801C7F08 copies BI2 DebugMonitorSize at +0x00 into low-memory 0x800030E8. The entrypoint at 0x80003140 tests that low-memory value; values 2/3 call the DOL-local routine 0x801EABD0.
- The lis/addi pair at 0x800031C0/0x800031C4 computes 0x801EABD0. The routine saves processor context to 0x805652F8, calls 0x801EAD10 to capture segment registers/BATs/SPR state, then 0x801EB440 installs MetroTRK exception-handler configurations. Embedded strings identify GDEV and AMC DDH hardware.
- Supplied VS2002 BI2 (GCM offset 0x440): DebugMonitorSize=0, DebugFlag=0, TotalDisc=1, LongFileNameSupport=1. The debug-monitor branch is inactive for this image.
- 0x7FE0ACD0 is a separate IPL ROM address. MAME's Triforce map places the 2 MiB IPL at 0x7FE00000, so the address corresponds to file offset 0xACD0. The descrambled code there is a string/path-matching helper, not the game entrypoint target.
- IPL_TRI.bin is in the same private release as segaboot.gcm. Verified: 2,097,152 bytes; SHA-256 01bbee75b0dbbd615263850f9a0534e4aa73c00346fa93a5ea6aef578f906132; SHA-1 c3cb7227e4dbc2af861e76d00cb59726105a2e4c; CRC32 D1883221. These SHA-1/CRC32 values match the known Triforce IPL reference.
- Dolphin CEXIIPL::Descrambler applied to file+0x100 for 0x1AFE00 bytes produces coherent PowerPC code and strings including GCAM BOOTROM v0.2 and media-board boot diagnostics.
- The System Menu ENTER GAME TEST route remains the separate saved-region marker and media-board apploader reload chain already traced and user-confirmed. Do not conflate it with this dormant debug-monitor path.
- Evidence: IPL runs #144-#145, https://github.com/cdmn1/triforce-ikrg/actions/runs/46214600420 and https://github.com/cdmn1/triforce-ikrg/actions/runs/46214755063; DOL target/routine runs #146-#149, https://github.com/cdmn1/triforce-ikrg/actions/runs/46214962025 and https://github.com/cdmn1/triforce-ikrg/actions/runs/46215097381; BI2 report #147, https://github.com/cdmn1/triforce-ikrg/actions/runs/46215021616; IPL checksum run #150, https://github.com/cdmn1/triforce-ikrg/actions/runs/46215213129.


## 2026-11-29 — Saved-region memory preservation and media-board firmware remap

- Game-side apploader loader 0x801CB72C reads the registered region bounds from -0xA40(r13)/-0xA3C(r13), publishes them to 0x812FDFF0/0x812FDFEC, sets low-memory 0x800030E2=1, and loads the 0x20-byte apploader header from DI offset 0x2440 before loading the body at 0x81300000.
- Startup memory-clear routine 0x801C7DAC calls 0x801CBCB8. If 0x800030E2 is nonzero, the helper returns 0x80000000 and the routine reads the published bounds, then clears memory before/after the interval while preserving the 256-byte saved region. The alternate path clears the whole available memory region.
- The separate OS-init routine 0x801C7F08 reads BI2 fields; it is not the memory-clear consumer. Its DebugMonitorSize copy to 0x800030E8 feeds the unrelated MetroTRK debug-monitor branch.
- Dolphin AMMediaboard::Init loads segaboot.gcm (up to 2 MiB) into its firmware buffer and requires it for test menus. ExecuteCommand checks DI offset 0x2440; if 0x811FFF00==1 and 0x8006BF70 does not contain the SegaBoot signature 0x0A536567, it enables firmware mapping. A subsequent DI Read is served from the segaboot firmware buffer instead of the DIMM image; Inquiry clears the mapping flag.
- Dolphin's Triforce IPL boot path runs FirmwareMap(true); the normal game apploader path later runs FirmwareMap(false). The saved-region marker can re-enable firmware mapping on the next 0x2440 read. This explains the firmware re-entry path used by System Menu ENTER GAME TEST.
- The IPL is independently confirmed by the known Triforce checksum pair (CRC32 D1883221, SHA-1 c3cb7227e4dbc2af861e76d00cb59726105a2e4c), and the exact Dolphin descrambler reveals GCAM BOOTROM v0.2.
- Static evidence: saved-region helper analysis run #151, https://github.com/cdmn1/triforce-ikrg/actions/runs/46215317918; IPL hash run #150, https://github.com/cdmn1/triforce-ikrg/actions/runs/46215213129; BI2/debug routine runs #146-#149, https://github.com/cdmn1/triforce-ikrg/actions/runs/46214962025 and https://github.com/cdmn1/triforce-ikrg/actions/runs/46215097381.


## 2026-11-29 — CApp boot-config restoration closes ENTER GAME TEST loop

- SegaBoot startup routine at 0x8000B5F8 calls 0x80013754 with a 256-byte stack buffer.
- 0x80013754 clears the buffer, calls 0x80052C9C to retrieve the preserved-region start/end pointers, and copies 0x100 bytes from the saved region into the buffer when the interval is valid.
- Startup passes that buffer as the second argument to the CApp constructor at 0x8000C4C4.
- The constructor reads the first word from the buffer at 0x8000C76C. If it equals 1, it writes 1 to CApp+0x2C4; otherwise it writes 0. This is the same CApp mode flag set by the ENTER GAME TEST action.
- Therefore the saved-region marker has two linked roles: it triggers the AMMediaboard firmware remap on the DI read at 0x2440, and after SegaBoot reloads it is restored as CApp boot configuration. CApp initialization sees this+0x2C4=1 and selects the CTestMain child path at 0x8000EE7C instead of the normal child at 0x8000DF68, restoring the test-mode state requested by ENTER GAME TEST. The final visible transition still needs one Dolphin observation to distinguish direct game-test launch from returning to a System Test menu state.
- Evidence: SegaBoot constructor/boot-config run #155, https://github.com/cdmn1/triforce-ikrg/actions/runs/46215699852; the updated per-word DOL disassembly run #156 will provide full routine windows.


## 2026-11-29 — v12 TEST-button System Menu candidate built

- User reconfirmed that selecting the specific SegaBoot menu item ENTER GAME TEST launches the Virtua Striker 2002 game-specific GAME TEST mode. This observation is closed; do not ask for it again.
- User-confirmed gameplay input behavior remains: JVS TEST (`system_inputs` bit `0x80`) is the input that should return to the Triforce SYSTEM MENU.
- Updated `source/main.c` so the JVS TEST bit, not Player 1 START, triggers the reset path. The code writes `1` to `0x811FFF00`, flushes the marker, executes `sync`, and calls `SYS_ResetSystem(SYS_RESTART, 0, TRUE)`.
- Updated the build workflow artifact to `triforce-hello-v12` and updated the RVZ candidate workflow to embed the v12 DOL.
- CI run #401 (run ID `46264376175`) passed devkitPPC compilation, DOL structural validation, packager unit tests, and artifact upload. Artifact ID `15311675329`.
- This confirms the v12 DOL builds; it does not yet confirm that its cold reset lands in the Triforce SYSTEM MENU. The remaining validation is the Dolphin 2609b boot test of the v12 candidate image. Do not run this experimental reset candidate on real Triforce hardware.


## 2026-11-29 — v12 clean rebuild

- Removed an unused local pointer reported by the first v12 compiler pass.
- Final clean CI run #405 (run ID `46264598213`) completed successfully with no compiler warnings, DOL validation PASS, all four packager unit tests PASS, and artifact upload PASS.
- Artifact ID `15312010147`; SHA-256 of uploaded ZIP: `e6a37c113bf04db8162295a086ec1a9685400a9666d0ad31f6a80122a796cab5`.
- Functional reset-to-System-Menu behavior remains untested until the v12 candidate is run in Dolphin 2609b.


## 2026-11-29 — v12 TEST input detected, but reset hand-off failed

- User-tested in Dolphin 2609b with Triforce Baseboard enabled: pressing JVS TEST in v12 enters the probe's TEST action, but no System Menu transition occurs.
- v12 log at the button press: `PI_RESET_CODE: 00000003`, followed by `PI_RESET_CODE: 00000000`; the excerpt contains no `OSReboot for GC-AM`, apploader initialization, or SegaBoot entry.
- User's known-good VS2002 TEST sequence logs a full GC-AM reboot: `OSReboot for GC-AM`, apploader initialization, `PI_RESET_CODE: 00000007`, then `Entering Sega Boot` / SegaBoot startup. JVS TEST detection is therefore not the failing part; the v12 post-input reset mechanism is.
- Correction: v12 incorrectly used libogc `SYS_ResetSystem(SYS_RESTART, 0, TRUE)` as a substitute for the game's Triforce-specific reset manager. That API invokes libogc's generic GameCube reset path; it does not reproduce the VS2002 saved-region registration, GC-AM media-board apploader reads, and apploader execution.
- Reference DOL disassembly confirms the VS2002 path: `0x801C6598` creates/copies the 256-byte wake region to `0x811FFF00`, registers `[0x811FFF00, 0x81200000)` via `0x801CB8E4`, then calls `0x801CBA40(0,0,0)`. The reset manager eventually invokes `0x801CB724`, which sets low-memory `0x800030E2=1`, obtains the registered bounds, and submits asynchronous GC-AM DI reads beginning at byte offset `0x2440` (first 0x20-byte apploader header, then the aligned apploader body). It invalidates the loaded code and transfers execution to the loaded apploader at `0x81300000` via `0x801CB6D8`.
- The DI command encoder at `0x801C744C` XOR-encodes command words using evolving keys and writes them to DI registers `0xCC006008`, `0xCC00600C`, and `0xCC006010`. The generic libogc DVD read API is not equivalent to this Triforce command path.
- Next implementation must reproduce the GC-AM encoded DI/apploader hand-off, not try another generic `SYS_ResetSystem` reset-code variant. No real-hardware testing is authorized for this experimental path.


## 2026-11-29 — v13 GC-AM SegaBoot apploader hand-off build

- Source commit: `59fc27bc17c2fca0503a5503f9bf178bb7cec728`.
- Final versioned CI run: [#415](https://github.com/cdmn1/triforce-ikrg/actions/runs/46266270625), run ID `46266270625`.
- Result: PASS — devkitPPC build, DOL structural validation, all four packager unit tests, and artifact upload. No compiler warnings or errors were reported.
- Artifact: [triforce-hello-v13](https://github.com/cdmn1/triforce-ikrg/actions/runs/46266270625/artifacts/15311822525), artifact ID `15311822525`; archive SHA-256 `5c373732d81cb2c9e1c8d0bd551d70f5cde1b96fa721da57d47f0c5a605aec8e`.
- v13 removes the failed generic `SYS_ResetSystem` call. On JVS TEST it writes the 256-byte wake marker, saved-region bounds and low-memory flag; performs the user-validated read-only GC-AM DI reads; reads the SegaBoot header at `0x2440`; reads the `0x11568`-byte secondary loader trailer from `0x3CE0` (aligned to `0x11580`) to `0x81300000`; invalidates caches; and transfers execution to the loaded secondary loader.
- This reproduces the specific VS2002 `0x801CB724` trailer-load/branch stage. It does not yet establish the user-visible menu transition until tested in Dolphin 2609b. Emulator only; do not test this experimental path on real Triforce hardware.


## 2026-11-29 — v13 JVS TEST → Triforce SYSTEM MENU: USER-CONFIRMED MILESTONE

- **Functional result: PASS.** User tested `triforce-hello-v13` in Dolphin 2609b with Triforce Baseboard enabled and confirmed that pressing JVS TEST enters the Triforce SYSTEM MENU.
- This is the first user-confirmed implementation of the TEST-button-to-System-Menu hand-off in the custom candidate. It closes the core TEST → SYSTEM MENU objective for this milestone.
- Candidate source commit: `59fc27bc17c2fca0503a5503f9bf178bb7cec728`.
- CI run #415 (run ID `46266270625`): build, DOL validation, four packager unit tests and artifact upload PASS. Artifact `triforce-hello-v13`, ID `15311822525`; ZIP SHA-256 `5c373732d81cb2c9e1c8d0bd551d70f5cde1b96fa721da57d47f0c5a605aec8e`.
- v13 detects JVS TEST bit `0x80`, writes the 256-byte wake marker at `0x811FFF00`, publishes saved-region bounds, sets `0x800030E2=1`, reads the SegaBoot apploader header at DI offset `0x2440`, loads the secondary loader body from `0x3CE0` to `0x81300000`, then invalidates/synchronizes caches and branches to it.
- This proves the custom DOL can invoke the Triforce GC-AM/SegaBoot path far enough to enter the SYSTEM MENU. It does not prove a complete title relaunch.
- **Separate remaining issue:** after exiting the System Menu, the Triforce boot animation played, then Dolphin logged invalid media-board commands `0x26000000` and `0x0e000000`, followed by an instruction fetch from address zero (`SRR0=0`, `LR=0x81300818`). The stack points into the secondary loader at `0x81300000`. The failure is in the subsequent selected-title launch path, not the already successful TEST → SYSTEM MENU transition. Root cause remains open; DI key/state synchronization and the skipped original shutdown callbacks are hypotheses only.
- Reusable implementation notes and boundaries are documented in [docs/TRIFORCE_TEST_BUTTON_HANDOFF.md](TRIFORCE_TEST_BUTTON_HANDOFF.md).
- Test scope: Dolphin 2609b only. Real Triforce hardware has not been tested; this is not hardware certification.


## 2026-11-29 — VS2002 shutdown and GC-AM DI completion path cross-check

- Analysis workflow run #161 (run ID `46269810396`) completed PASS; metadata/disassembly artifact `triforce-system-menu-firmware-analysis`, ID `15313003074`.
- Original VS2002 reset manager `0x801CBA40` calls DSP shutdown helper `0x801C95DC`, processes the callback list at `-0xA30(r13)` twice (first callback argument 0, then 1), waits for completion through `0x801CC748`, and performs cache/thread cleanup before calling the apploader loader.
- Original game-side loader `0x801CB724` performs additional setup before reading the SegaBoot apploader. It submits the 0x20-byte header read and aligned trailer read through the asynchronous DI request function `0x8022DDE0`; requests are queued by `0x8022EBF4` and processed by `0x8022D0A0`.
- Original GC-AM DI completion handler `0x801C6A20` acknowledges the DI cover/status register at `0xCC006004` by reading and writing it back when handling a completed request.
- v13 instead polls DI DMA control directly. It pre-clears `0xCC006004` before the read but did not perform the original completion-time acknowledgement. This is a confirmed implementation difference; whether it caused the post-menu title-launch crash is not yet proven.
- The earlier interpretation of `Unhandled Media Board Command` as a separate protocol layer was too broad. Dolphin 2609b's `AMMediaboard::ExecuteCommand` first XOR-decodes all three DI command words with its evolving GC-AM key triple, then extracts and dispatches the decoded opcode. Therefore, an unhandled opcode can mean either a valid GC-AM opcode missing from Dolphin's implementation or a key-state mismatch that transformed the command into an unexpected value. The log alone does not distinguish these cases.
- Reusable notes added to `docs/TRIFORCE_TEST_BUTTON_HANDOFF.md`.

## 2026-11-29 — v14 GC-AM DI completion acknowledgement candidate built

- Source change: after each successful polled GC-AM DI read, read `0xCC006004`, write the value back to acknowledge completion, then execute `sync`. This mirrors the acknowledgement performed by the original VS2002 DI completion handler at `0x801C6A20`.
- No other hand-off behavior was changed: seed-1 read-only command encoding, saved-region marker/bounds, SegaBoot header/trailer offsets, and branch target remain as in v13.
- CI run #426 (run ID `46270203452`): PASS — devkitPPC build, DOL structural validation, four packager unit tests, artifact creation and upload.
- Artifact: [triforce-hello-v14](https://github.com/cdmn1/triforce-ikrg/actions/runs/46270203452/artifacts/15314175278), artifact ID `15314175278`.
- DOL SHA-256: `76e6572f372e4b0a34aa9cb901bcbd5035c60d46673d0a0fb1e0e3cde817fcd4`.
- Functional test: user tested in Dolphin 2609b with Triforce Baseboard enabled; the result is the same post-menu exception as v13. The menu-entry milestone remains confirmed. Emulator only; do not test on real Triforce hardware.
- Resulting log: `app booted from bootrom`, followed by unhandled GC-AM DI command values `0xC6000000`, `0xBE000000`, and `0x3E000000`; after `OSReboot`, Dolphin reports `SRR0=0`, `LR=0x81300818`, with stack return addresses `0x81300380` and `0x81300028`.
- Interpretation: post-completion acknowledgement alone is not the cause/fix. The next investigation is the original encoder/key evolution and the bootrom/SegaBoot reboot command sequence, not another variation of the `0xCC006004` acknowledgement.

## 2026-11-29 — v14 post-menu failure: GC-AM opcode/key-state investigation

- v14 reproduces the v13 outcome: JVS TEST enters the Triforce SYSTEM MENU, but exiting the menu still reaches the bootrom path and then crashes with an instruction fetch from address zero. The same saved return address `LR=0x81300818` and secondary-loader stack region recur; v14's exact log values are `0xC6000000`, `0xBE000000`, and `0x3E000000`.
- Dolphin 2609b source (`Source/Core/Core/HW/DVD/AMMediaboard.cpp`, `AMMediaboard::ExecuteCommand`) XOR-decodes `dicmd_buf[0..2]` with `s_gcam_key_a/b/c` before extracting the DI opcode. The reported values are therefore decoded command bytes, not raw pre-decryption words.
- Dolphin's current DI dispatcher handles Inquiry `0x12`, Read `0xA8`, Write `0xAA`, and Execute `0xAB`; the three logged opcodes fall through its unhandled-command branch. This establishes that Dolphin does not handle those decoded values, but it does not establish whether they are valid Triforce commands or artifacts of a key-state mismatch.
- The original VS2002 command encoder at `0x801C744C` generates an odd PRNG seed through `0x801C7928`, multiplies each of the three key words by that seed, stores the evolved key triple, XORs the three command words, and writes them to DI registers. v13/v14 instead use seed `1` and cache the key triple once for both direct reads. Seed `1` is odd and leaves keys unchanged, but the original sequence is still a concrete behavioral difference worth tracing across the handoff and subsequent OSReboot.
- v14's `0xCC006004` completion acknowledgement did not change the post-menu outcome. Do not keep treating the earlier media-board log wording as proof of a separate protocol layer or as proof of key desynchronization.
- The next investigation moved from DI key-state speculation to the OSReboot routine itself. The crash addresses must be mapped against the SegaBoot trailer loaded at `0x81300000`, not against the IPL ROM (the same RAM address is reused at different boot stages).


## 2026-11-29 — v14 OSReboot state diagnosis and v15 SDA experiment

- Correct address mapping: the v13/v14 exception return addresses `0x81300818`, `0x81300380`, and `0x81300028` belong to the SegaBoot secondary apploader trailer loaded at `0x81300000`. Do not map them as IPL ROM offsets.
- SegaBoot trailer startup sets `r1=0x8131F568`, `r2=0x81317FA0`, and `r13=0x81317FE0`.
- The function at `0x81300604` is `OSReboot`. It reads its state from `-0x7F58(r13)`, accepts states `0..0x12`, and branches to an error path for larger values. The error path at `0x81300810..0x81300820` references the literal `OSReboot(): ERROR >>> UNKNOWN STATE` and calls the report routine.
- With the startup SDA, the state variable is at `0x81310088`, inside the loaded SegaBoot trailer's data region; the initial trailer word there is zero. The v14 exception context instead reports `r2=0x81320F20` and `r13=0x81320C40`. With that r13, the same state access resolves to `0x81318CE8`, outside the loaded trailer data region. This is strong evidence that the OSReboot routine is being entered with a different module/thread SDA pair than the one established by SegaBoot startup. The exact reason for that context change remains unproven.
- The only direct call to the `OSReboot` routine in the analyzed SegaBoot trailer is at `0x81300384` (`BL 0x81300604`, instruction word `0x48000281`).
- This gives a narrower hypothesis than the earlier DI-key theory: OSReboot reads an invalid state because r2/r13 are not the SegaBoot module's SDA pointers when the routine runs. The skipped original reset manager, callback processing, and thread cleanup remain possible contributors.
- v15 experiment: after loading the SegaBoot trailer, verify the expected callsite instruction and patch that one call through a small wrapper at `0x817FF000`. The wrapper saves the caller's r2/r13, sets them temporarily to `0x81317FA0` / `0x81317FE0`, calls `0x81300604`, then restores the caller's registers. It also checks for at least 24 MiB MEM1 before using the final MEM1 page. No DI command, key, read offset, or System Menu handoff behavior is otherwise changed.
- v15 source commit: `c6129b9b184a7affaf8d3a7c75f021c9074701a0`; build workflow commit: `5ff23f164a59d4c66cad2e4a65fe61d7145f5e8d`.
- CI run #436 (run ID `46290867669`): PASS — devkitPPC build, DOL structural validation, four packager unit tests, artifact creation and upload. No compiler warnings or errors were reported.
- Artifact: [triforce-hello-v15](https://github.com/cdmn1/triforce-ikrg/actions/runs/46290867669/artifacts/15322530192), artifact ID `15322530192`.
- DOL SHA-256: `b70caae88653a0022cf64638d9fe6b4fc685a3a740bf0ac2e73c5beee7c5bf8d`.
- Functional test: user-tested in Dolphin 2609b with Triforce Baseboard enabled. Pressing JVS TEST garbles the display and freezes before entering the System Menu. Dolphin repeatedly logs `ISI exception at 0x01000000`. v15 is a functional regression; do not use it as the working menu-entry candidate.
- Interpretation: v15 is a diagnostic experiment for the observed SDA mismatch, not yet a complete port of the original reset manager. The JVS TEST → SYSTEM MENU milestone remains independently confirmed.

## 2026-11-29 — v15 regression analysis and v16 BSS wrapper candidate

- v15 functional result: **FAIL / regression**. User reports that pressing JVS TEST garbles the display and freezes before the System Menu appears. Dolphin repeatedly reports instruction-storage exceptions at `0x01000000`.
- v15 placed its 64-byte wrapper at `0x817FF000`, the final 4 KiB page of a 24 MiB MEM1 address range. Although this is a valid RAM address, the code did not reserve that page. The application allocates its video framebuffer and other runtime objects from MEM1, so overwriting an allocation is a plausible explanation for the immediate display corruption. The exact collision is not confirmed by the supplied log.
- v16 keeps the same SDA values, OSReboot entry, callsite verification, wrapper instructions, and branch-patching logic, but moves wrapper storage to a 32-byte-aligned static array in the DOL's own BSS. This removes the assumption that the final MEM1 page is free and avoids commandeering the framebuffer/heap region.
- The wrapper's runtime address is used to calculate both PPC relative branches; the branch range/alignment checks remain active. Cache flush/invalidation is performed on the actual BSS array.
- No DI command, decoder key, saved-region marker, apploader offset, or TEST detection behavior is changed from v15.
- Build: v16 CI run pending. Functional test: pending user run in Dolphin 2609b with Triforce Baseboard enabled. Emulator only; do not test on real Triforce hardware.
- Interpretation: the v15 failure makes the fixed top-of-MEM1 placement unsafe. The framebuffer-overlap explanation is a strong working hypothesis, not a proven diagnosis. v16 tests the same SDA hypothesis with safer storage.


## 2026-11-29 — v16 BSS-backed wrapper regression confirmed

- User-tested in Dolphin 2609b with Triforce Baseboard enabled: v16 produces the same garbled screen and freeze as v15 before the System Menu appears.
- Dolphin reports: `ISI exception at 0x01000000`.
- Moving the wrapper from the final MEM1 page into the DOL's BSS did not resolve the regression. Therefore, the v15 framebuffer/top-of-MEM1 collision theory is not a sufficient explanation and is no longer the leading diagnosis.
- The v13 direct-call candidate remains the known-good TEST → SYSTEM MENU baseline. v15/v16 wrapper candidates are rejected for functional use.
- Static inspection of the v16 DOL confirms its BSS begins at `0x80024D60` (size `0x25E60`); the callsite-to-wrapper and wrapper-to-OSReboot relative branch displacements are within PPC relative-branch range and decode to the intended addresses. This makes a simple out-of-range branch encoding error unlikely, but does not prove that the wrapper's runtime context or execution is valid.
- Next experiment v17 simplifies the wrapper to a five-instruction tail-call stub. The patched callsite remains a BL to the stub, which sets SegaBoot's r2/r13 and then uses a non-linking branch to OSReboot. This preserves the original LR value (`0x81300388`) seen by OSReboot, unlike v15/v16 which introduced an additional BL and a wrapper return frame. The stub uses DOL BSS storage and changes no DI/key/read behavior.
- v17 remains an experimental Dolphin-only candidate. Do not test on real Triforce hardware.


## 2026-11-29 — v17 reaches GC-AM OSReboot and apploader initialization

- User-tested in Dolphin: v17 no longer produces the earlier `ISI exception at 0x01000000`. The display glitches differently and remains stuck before the System Menu appears.
- Dolphin OSREPORT confirms:
  - `OSReboot for GC-AM`
  - `Apploader Initialized. $Revision: 32 $`
  - Then `Unhandled Exception 2` (DSI).
- Exception context:
  - `SRR0=0x80024EC8`
  - `DAR=0x00001122`
  - `DSISR=0x40000000`
  - `r2=0x81317FA0`, `r13=0x81317FE0`, `LR=0x81300388`
  - `r0=0x81300388`, `r30=0x80024EC0`
  - OSREPORT states the instruction at `0x80024EC8` attempted to read invalid address `0x1122`.
- The captured SDA2/SDA and LR match the values intentionally established by the v17 tail-call stub. This is strong evidence that the v17 branch reaches GC-AM OSReboot with the intended register context; it does not prove all OSReboot/apploader assumptions are correct.
- The failure is now a DSI during apploader startup, not the earlier ISI. The fault PC lies inside the DOL BSS range (`0x80024DA0` onward), and `r30` is `0x80024EC0`; however, without the linked ELF symbol map/runtime instruction bytes, it is not yet proven that `0x80024EC0` is the trampoline array or that the faulting instruction is one of its emitted words.
- v18 is a diagnostic rebuild of the same v17 runtime logic. It publishes the linked ELF, linker map, sorted symbols and disassembly so the `0x80024EC8` address and BSS object layout can be resolved exactly. It is not a new functional candidate and does not require a new Dolphin test unless a later fix changes runtime code.


## 2026-12-02 — v24 fixed-address OSReboot diagnostic candidate

- Base: v19's user-confirmed JVS TEST → Triforce SYSTEM MENU implementation. The v23 unrestricted zero-run scanner is not carried forward.
- Static v23 review identifies its first 20-byte all-zero match at `0x81300320`, adjacent to the early SegaBoot apploader startup code/data. The v23 DSI PC `0x813001F4` is the loader's memory-fill helper; the invalid destination is `0x7C040378`. The placement is a strong corruption hypothesis, not a fully traced root cause.
- v24 retains the v19 five-instruction SDA tail-call trampoline at `0x8130EB20` and uses only the same runtime-verified 128-byte zero-filled trailer padding.
- To avoid the conditional-branch reach limitation, v24 leaves the state comparison/conditional branch at `0x8130063C` untouched and redirects the existing unknown-state error-path entry at `0x81300810` to a fixed handler at `0x8130EB40` using an unconditional branch.
- Handler reports the state value from `r0` using OSReport at `0x81300444`, restores the original error-message pointer, and resumes the firmware's original error path at `0x81300814`.
- Exact original instructions are checked before patching; no dynamic cave search is performed.
- Added `tests/test_osreboot_diag.py` to check PPC branch encodings, handler instruction words, and layout bounds.
- Source commit: `6f4465ace4c70cbedcb95f8d342bc117c0e3045b` plus follow-up handler corrections; workflow label: pending final build.
- CI: PASS — workflow run #475 (run ID `46985999249`); DOL validation, all seven Python tests, artifact creation and upload passed.
- Artifact: [triforce-hello-v24](https://github.com/cdmn1/triforce-ikrg/actions/runs/46985999249/artifacts/15662156346), artifact ID `15662156346`.
- DOL SHA-256: `5cef7790627fd803c926ba06c66feccd0ebbf1b1b0678eeb227a2d4be5400496`.
- Artifact ZIP SHA-256: `4232448498fd7d02d3882db3045e9b17c7803127b720a158d65784c216b61f41`.
- Emulator: Dolphin test pending. Do not test on real Triforce hardware.


## 2026-12-02 — v24 emulator result

- JVS TEST enters the Triforce SYSTEM MENU, confirming the v24 fixed-address diagnostic retains v19's working initial handoff.
- On menu exit, during the boot animation, Dolphin reports `Unhandled Media Board Command 52000000`.
- Opcode `0x52` is not among Dolphin's recognized GC-AM DI command types (Inquiry `0x12`, Read `0xA8`, Write `0xAA`, Execute `0xAB`). It could be an undocumented firmware operation or a command decoded with a desynchronized key state; the log line alone cannot decide.
- The user did not report whether `OSReboot unknown state=XXXXXXXX` appeared. That remains the next discriminating observation. No new test build until clarified.
