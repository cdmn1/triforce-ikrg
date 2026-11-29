# Triforce hardware research notes

## Platform overview

Triforce is a GameCube-derived arcade platform with two arcade-specific boards:

- GameCube main board: PowerPC Gekko CPU, Flipper graphics/audio hardware and GameCube system interfaces.
- AM-Baseboard: cabinet I/O and related interfaces, including JVS.
- AM-Mediaboard: DIMM/media-board functionality and communication with the GameCube through the disc interface.

Record the board revision and DIMM configuration for every hardware test.

## CPU, graphics and memory

**CONFIRMED:** devkitPPC is the established open-source development toolchain for GameCube software.

**CONFIRMED:** Do not assume every Triforce title or board uses 48 MiB. Public Triforce research and Dolphin's implementation show that memory size is associated with the disc BI2 configuration; documented titles request different amounts.

**UNKNOWN:** Which memory configurations are accepted by each real Triforce revision and SegaBoot/NetDIMM configuration for custom software.

## Input and JVS

The cabinet input path is not the retail GameCube controller-pad path.

Dolphin's Triforce hardware notes identify JVS I/O with the AM-Baseboard and GameCube Serial Interface (SI). Therefore, the claim that JVS is simply accessed over EXI should not be treated as established.

Hello World deliberately does not poll input. Future work should inspect the baseboard protocol and relevant implementation before writing a driver.

## Boot chain and media

The Triforce boot process involves a modified GameCube boot ROM, Triforce-specific hardware initialization and SegaBoot. The AM-Mediaboard provides a disc-interface/media-board path; it is not safe to assume that a retail GameCube optical-disc workflow and a Triforce NetDIMM workflow are identical.

A DOL is an executable. A normal GameCube disc image includes boot/system metadata and an apploader in addition to the DOL and filesystem. This project must determine whether a conventional GCM/ISO, a Triforce-specific image, or a particular NetDIMM conversion is required for real hardware.

## Toolchain

Use the official devkitPro devkitPPC container in CI. The toolchain provides GameCube build rules and elf2dol conversion. libogc provides GameCube hardware support, including video and console initialization.

Pin the container tag in CI rather than using floating latest. Record toolchain changes in the test log.

## References

- https://github.com/devkitPro/docker/tree/master/devkitppc
- https://github.com/devkitPro/libogc
- https://github.com/OpenGP-dev/OpenGP/blob/main/docs/triforce.md
- https://dolphin-emu.org/blog/2026/02/16/rise-of-the-triforce/
- https://blog.jchw.dev/triforce-bs1/

## Open questions

1. What exact file format and header does the real Triforce NetDIMM upload utility expect?
2. Is the image a raw disc image, GD-ROM-derived image, Triforce media-board image or tool-specific container?
3. What image size, byte order, padding and alignment are required?
4. Does SegaBoot accept a standard GameCube homebrew GCM/ISO, and under which boot mode?
5. What is the minimal valid BI2/apploader combination for a custom DOL?
6. Can a legally obtained clean GameCube image be used as a packaging base, or are Triforce-specific structures needed?
7. Which JVS commands and SI transfer framing are required for coin, service and player inputs?
8. Which memory configurations are safe for homebrew on each board type?


## Triforce media-board reset and DI command research (2026-11-27)

**Confirmed in Dolphin source:**
- Triforce DI command words 0–2 are XOR-decoded with three evolving keys before the command byte and offset are interpreted.
- The decoded command byte is the low byte of command word 0. The decoded media-board offset is command word 1 multiplied by four.
- When a decoded DI command uses offset `0x2440`, Dolphin checks RAM address `0x811FFF00`. If it contains 1 and the SegaBoot signature at `0x8006BF70` is absent, Dolphin enables its firmware-read path.
- While enabled, subsequent media-board Read commands are served from the 2 MiB `segaboot.gcm` firmware buffer instead of the game DIMM image. An Inquiry command clears the firmware-read flag.
- This is a read-source switch in Dolphin's AM-Mediaboard handler; the flag check itself does not directly branch the PPC CPU into SegaBoot.

**Confirmed in the known-good Virtua Striker 2002 DOL (static analysis):**
- A command encoder at approximately `0x801C744C` generates an odd 16-bit seed, combines it with the command ID, XORs the three command words with the current keys, multiplies the keys by the seed, and writes the encoded words to DI registers `0xCC006008`, `0xCC00600C` and `0xCC006010`.
- Adjacent media-board routines write the DMA address, DMA length and DI control registers. A write command path uses decoded command `0xAA` and control value 7.
- A boot/apploader-loading routine calls a helper with offset `0x2440`, first for a 0x20-byte header and then for the apploader body. This is the standard GameCube apploader offset and is a plausible point where a reset/reboot path encounters the firmware-read switch.
- No direct PPC instruction pair constructing `0x811FFF00` was found in the scanned game DOL. The flag write may belong to a system OS routine or be constructed indirectly; this is not yet resolved.

**Implementation warning:** libogc's ordinary `DVD_LowRead` writes un-obfuscated DVD command words directly to DI registers. That is not equivalent to the Triforce command encoder found in the reference DOL. Do not use the ordinary libogc DVD read API as a presumed Triforce media-board command until its compatibility is proven.

**Next safe experiment:** reproduce one read-only Triforce DI Read using the reference command encoding, set the reset flag in emulated RAM, trigger offset `0x2440`, then read the emulated firmware header at offset zero. This can test whether Dolphin switches the read source without actually resetting or writing firmware. It is an emulator-only diagnostic, not a real-hardware procedure.


## Firmware-map experiment result (2026-11-27)

**USER-TESTED PASS in Dolphin 2609b / Triforce Baseboard mode:**
- DI decoder keys read by PPC through the MEM1 cached alias: A=`0x4756534A`, B=`0x38500000`, C=`0x01000000`. Physical RAM offsets 0/4/8 must be accessed by PPC at `0x80000000`, `0x80000004`, and `0x80000008`; direct dereferences of addresses 0/4/8 caused a DSI.
- The probe observed pre-map SegaBoot signature address value `0x10801080`, so the Dolphin guard against remapping while already in SegaBoot did not block the experiment.
- With reset flag `0x811FFF00=1`, a Triforce DI Read at byte offset `0x2440` completed (status `0x10`).
- A following DI Read at byte offset `0x0000` completed (status `0x10`) and returned ID `RELSAB`, title `SegaBoot`, and valid GameCube magic `0xC2339F3D`.

**Conclusion:** the Dolphin firmware-read source switch is proven end-to-end at the DI data level. The DI read at `0x2440` activates the map, and the next read at zero returns the SegaBoot GCM header. This does not yet prove that the PPC CPU resets, executes the SegaBoot apploader, or launches the SegaBoot menu. The firmware map is a source-selection state in Dolphin's AM-Mediaboard; it is not itself a CPU branch.

**Next stage:** investigate the full reset/apploader hand-off using Dolphin-only experiments. Preserve the current safety boundary: no test on real Triforce hardware until the reset behavior and hardware-safe command sequence are independently understood.


## Full reset / SegaBoot hand-off experiment (v09)

The v08 DI-level mapping test passed: a read at `0x2440` followed by a read at zero returned a valid SegaBoot GCM header. This confirms firmware data selection but does not itself reset the PPC or run the firmware apploader.

The next Dolphin-only experiment is v09:
- Set the reset hand-off flag `0x811FFF00=1` and flush it.
- Wait for a GameCube controller START press.
- Call libogc `SYS_ResetSystem(SYS_RESTART, 0, TRUE)` to request a cold PPC reset.
- Let Dolphin's normal Triforce boot path perform any subsequent DI read at `0x2440`.

This is deliberately not a real-hardware test. It does not issue media-board Write/Execute commands or write firmware. The outcome will determine whether Dolphin preserves the reset flag and performs the SegaBoot hand-off across a PPC reset.


## Virtua Striker 2002 gameplay TEST reset path (2026-11-28)

**Confirmed by static analysis of the private Virtua Striker 2002 reference DOL** (game ID `GVSJ8P`, BOOT.ID `SBEY`; metadata reports only, no game payload uploaded):

- The shared JVS input routine at `0x8005471C` maps the JVS system TEST input (raw system byte bit `0x80`) to internal input bit `0x4000`. When that bit is present and the game Test Menu is not active (`-0x12b4(r13) == 0`), it sets pending-test byte `-0x1338(r13)`.
- The ordinary gameplay loop calls `0x80054620` at `0x8005C0E8`. That routine consumes the pending-test byte. If the hardware/status gate at `0x8006A554` permits the transition and `-0x12b4(r13) == 0`, it creates a 256-byte zeroed save region, writes `1` to its first word, waits for the pre-reset sequence, and calls `0x801C6598`.
- `0x801C6598` copies the supplied 256-byte region to `0x811FFF00` and performs the reset hand-off. This resolves the earlier missing direct-address store: the DOL passes a buffer to a copy/reset helper instead of constructing a literal `0x811FFF00` store at the TEST call site.
- The game's separate in-memory Test Menu loop is at `0x8005C260`; it is selected through `-0x12b8(r13)`. The gameplay TEST path above does not set that variable. The Test Menu's own EXIT path at `0x8005C310` independently calls the same reset helper with a save-region first word of 1.
- Therefore, the confirmed game-side action is **TEST during gameplay → saved-region test-mode reset hand-off**, not a direct jump into the in-memory game Test Menu. The next visible menu is controlled by the SegaBoot/Triforce firmware boot path and still needs an emulator observation.

**Manual cross-check:** the Virtua Striker 2002 service manual documents the Triforce SYSTEM MENU as a separate menu with an ENTER GAME TEST item; selecting it enters the game's individual Test Menu, and the Game Test Menu's EXIT returns to the SYSTEM MENU. The Input Test page uses TEST+SERVICE together to return to the Game Test Menu. Manual: https://arcarc.xmission.com/PDF_Arcade_Manuals_and_Schematics/Virtua%20Striker%202002.pdf (section 6-1, page 25; section 6-2, pages 42-43).

**Open validation:** test the original VS2002 reference in Dolphin 2609b with Triforce Baseboard enabled, press the JVS TEST input while gameplay is active, and observe whether SegaBoot presents the Triforce SYSTEM MENU before the game Test Menu. This is the one remaining confirmation of the user-visible menu destination. Do not treat this static result as a real-hardware test.


**User-confirmed emulator result (2026-11-28):** The user has already tested the original Virtua Striker 2002 reference in Dolphin 2609b / Triforce Baseboard mode and confirmed that pressing JVS TEST during gameplay leads to the **Triforce SYSTEM MENU**. This is not pending validation. The combined evidence is therefore: `gameplay → JVS TEST → pending-test flag → 256-byte saved-region marker at 0x811FFF00 → reset hand-off → Triforce SYSTEM MENU`. The game's separate Test Menu is entered from the System Menu's ENTER GAME TEST item; do not conflate the two menus. The next investigation is the SegaBoot/System Menu selection path and how it launches the game's Test Menu.


## Dolphin Triforce firmware hand-off implementation cross-check (2026-11-28)

Inspection of Dolphin source at commit `44a1e006d172b426c489581ee1c362b82438438d` (`Source/Core/Core/HW/DVD/AMMediaboard.cpp`, `Source/Core/Core/HW/Triforce/IOPorts.cpp`) clarifies the emulator-side mechanism:

- During AM-Mediaboard initialization, Dolphin loads `segaboot.gcm` into a 2 MiB firmware buffer and sets `s_test_menu=true`; `GetTestMenu()` exposes that availability state.
- Dolphin's Triforce input adapter only maps the emulated controller TEST button into JVS system input bit `0x80` when `GetTestMenu()` is true. Without SegaBoot, it warns that test-menu access is disabled because attempting it would crash.
- In `AMMediaboard::ExecuteCommand`, a DI read-like command at byte offset `0x2440` checks whether `0x811FFF00 == 1` and whether the SegaBoot signature is absent at `0x8006BF70`; if so it enables `s_firmware_map`.
- Subsequent DI Read commands copy data from the loaded `s_firmware` buffer rather than the game DIMM image while that map is active. An Inquiry command clears the firmware-map flag. `FirmwareMap(bool)` itself only changes this source-selection flag.

This explains why the v08 probe could read the SegaBoot GCM header after triggering the offset-`0x2440` path, and why that probe alone did not prove the CPU booted the firmware. The user's already-confirmed Dolphin observation (TEST during gameplay reaches the Triforce SYSTEM MENU) supplies the end-to-end visible boot result. The remaining reverse-engineering target is the **System Menu's ENTER GAME TEST selection and the game's startup state that selects its Test Menu loop**, not the TEST-to-System-Menu path.


## SegaBoot/System Menu firmware image: first static pass (2026-11-28)

The private release now includes `segaboot.gcm`. CI downloaded it through the existing `TRIFORCE_ASSETS_TOKEN`, checked its exact 2 MiB size and SHA-256, and analyzed it without including firmware bytes in the artifact.

- SegaBoot image SHA-256: `9a2eee93f5ed961aea4b12a318e2b4a54fa69a31239c1378b8bef6ea02e90391`.
- Standard GameCube/Triforce image magic: valid.
- DOL offset: `0x18000`; entry: `0x80005418`; 10 file-backed sections, all within image bounds.
- FST: 12 entries.
- Extracted 88 menu/firmware keyword strings. Relevant confirmed labels include `SYSTEM MENU` (VA `0x8006C7C0`), `ENTER GAME TEST` (VA `0x8006C8D0`), `MEDIA BOARD TEST`, `JVS TEST`, and `NETWORK SETTING`. Firmware also contains startup/error text for media-board initialization, network checks, DIMM capacity and serial-number failures.
- Initial PPC pass decoded 1,021 instructions but found no direct `lis/addi` or `lis/ori` references to the extracted menu strings. Therefore this pass identifies the menu resources and executable layout, but does **not** yet identify the ENTER GAME TEST handler or launch routine. The zero direct references are not evidence that the strings are unused; pointer tables, TOC-relative accesses, indirect calls, or non-DOL data structures may be involved.
- Next analysis should improve code/data separation and trace the menu's input/state dispatch and media-board game-launch commands, then correlate the selected game identity/BOOT.ID with the VS2002 startup path that selects its GAME TEST loop.


## Virtua Striker 2002 save-region registration (2026-11-28)

A closer read of the already-generated PPC report resolves an important part of the reset path that was previously described only as a 256-byte copy:

- The gameplay TEST path calls 0x801C6598 with a pointer to the 256-byte region whose first word is 1.
- 0x801C6598 copies that region to 0x811FFF00..0x81200000 (256 bytes).
- It then calls 0x801CB8E4 with start 0x811FFF00 and end 0x81200000. The callee stores those two arguments in global state at -0xA40(r13) and -0xA3C(r13). This is the game's save-region registration step (OSSetSaveRegion semantics), not merely a marker written to RAM.
- The helper subsequently calls 0x801CBA40 with (0, 0, 0), the game's reset/shutdown manager. The manager's exact final transfer is handled through the apploader/reset callback path; do not assume it is a direct OSResetSystem wrapper.
- The same helper is called from both the gameplay TEST handler (0x800546EC) and the in-game test menu EXIT path (0x8005C310).

OpenGP's documented Triforce SDK handling independently describes the same contract: OSSetSaveRegion registers the memory interval, OSResetSystem keeps it on restart, and the next boot's OSGetExecParams restores it before normal OS initialization clears memory. Its Triforce notes say that the cabinet reset returns through SegaBoot's System Menu, which then starts the game.

**What this resolves:** Virtua Striker 2002 explicitly registers the test-mode wake region before resetting. The game-side save/restore mechanism is therefore not the missing piece.

**Already confirmed by the user in Dolphin 2609b:** selecting ENTER GAME TEST from the Triforce SYSTEM MENU launches the VS2002 GAME TEST MENU, including game-specific settings such as difficulty and input tests. This is not a pending empirical test. The BOOT.ID in the supplied VS2002 image has empty GAME EXECUTABLE and TEST EXECUTABLE fields, consistent with the test menu being implemented inside the same DOL rather than a separate test executable. The remaining work is static reconstruction of how SegaBoot dispatches that selection and preserves/reuses the game's registered wake region.

A new scripts/trace_segaboot.py CI pass continues PPC disassembly across invalid/data gaps. The latest completed trace decoded 106,453 instructions and identified the ENTER GAME TEST string and its two aligned pointer slots at 0x8006C8E8 and 0x8006C900, but did not yet resolve the consuming handler. A follow-up constant-propagation pass now checks absolute and TOC-derived loads, plus indexed memory accesses through menu-table bases, into the menu data area. The updated CI run must complete before interpreting those new references. Firmware/game payloads remain excluded from artifacts.



## SegaBoot System Menu class and item-table identification (2026-11-28)

The corrected PPC pass now disassembles only executable DOL sections (the contiguous code range ends at VA 0x8006BC80) and scans loaded data sections separately. It decodes 104,329 valid PPC instructions. This supersedes the earlier 106,453 count, which included some data sections mistakenly treated as code.

The firmware's class metadata provides a much more specific route into the System Menu implementation:

- The class-name record at 0x800D1AA8 points to the string `CTestMain` at 0x8006C970.
- The adjacent vtable pointer at 0x800D1AAC is 0x8006EE80.
- The base-class record immediately before it identifies `CTestBase` (name at 0x8006C97C, vtable at 0x8006EE74).
- The CTestMain vtable contains method pointers at 0x8006EE9C, 0x8006EEA0, 0x8006EEA4, 0x8006EEA8, 0x8006EEB8, 0x8006EEC4, 0x8006EED0, and 0x8006EEDC. These resolve respectively to 0x8000F3FC, 0x8000F2B4, 0x8000F0C8, 0x8000F050, 0x80011080, 0x80010BDC, 0x80010234, and 0x8000FE9C.
- The System Menu resource area contains two separate `ENTER GAME TEST` label pointers (0x8006C8E8 and 0x8006C900), with corresponding descriptor records beginning at 0x8006C8E0 and 0x8006C8F8.
- A nearby descriptor-pointer/ID array begins at 0x8006C910. IDs 0–8 map the diagnostic page entries (RAM TEST, MEDIA BOARD TEST, SYSTEM INFORMATION, JVS TEST, SOUND TEST, CRT TEST, COIN ASSIGNMENTS, CLOCK SETTING, NETWORK SETTING). ID 9 points to descriptor 0x8006C904, whose label/data pointer at 0x800D2510 is not a simple ASCII string; ID 10 points to descriptor 0x8006C8EC with an EXIT label. The duplicate ENTER GAME TEST label records at 0x8006C8E0 and 0x8006C8F8 are separate. The subsequent CTestMain/CTest code analysis resolves index 9 as ENTER GAME TEST and index 10 as EXIT, so the descriptor's indirect data at 0x800D2510 remains a data-format detail rather than an unresolved action mapping.

The CTestMain vtable methods are now being dumped as complete function bodies, alongside the indirect CTR dispatch sites. The next static target is to identify which method handles the special ENTER GAME TEST selection and follow its calls into the media-board/game restart path. The gameplay TEST-to-System-Menu behavior remains closed; the final ENTER GAME TEST visible transition still needs one Dolphin observation.



## SegaBoot ENTER GAME TEST selection dispatch: CTestMain -> CTest -> outer manager (2026-11-28)

The menu selection path is now traced through three class layers. This is static PPC evidence from the checksum-verified SegaBoot DOL, not an inferred UI test.

1. **CTestMain input/selection (methods 0x8000F2B4 and 0x8000F050).**
   - Up/down navigation cycles the selected item through indices 0..10.
   - Index 9 is skipped when the parent/game-state field at offset 0x2D8 is zero. This is consistent with ENTER GAME TEST being unavailable when no game is loaded.
   - TEST confirms the selection. Indices 9 and 10 are marked as special actions.
   - The result method stores the selected index in the global selection-history array at 0x8008FD60 + (menu_index * 4).
   - For index 9 it writes action code 0x0000C00A; for index 10 it writes 0x0000800A.

2. **CTest parent translates the child result (method 0x8000E934; status method 0x8000E890).**
   - It calls the CTestMain child methods through its vtable to update input and retrieve the result.
   - It tests the 0xC000 action bits. The additional 0x4000 bit (present in 0xC00A, absent from 0x800A) sets the parent action flag at offset 0x24.
   - It moves the parent to terminal state 2 and sets its completion flag.
   - The status method then returns completion and writes action 3 for 0xC00A (ENTER GAME TEST), or action 0 for 0x800A (EXIT).

3. **CApp outer menu-state manager (method 0x8000C050).**
   - It calls the CTest parent update and status methods.
   - When the returned action is 3, it destroys the active menu child, sets the outer state flag at offset 0x2C4 to 1, and returns -1 to its caller. The EXIT action 0 follows a different path and creates the normal/previous menu object.
   - Thus the special ENTER GAME TEST choice is no longer an opaque menu event: its code path is proven through CTestMain -> CTest -> CLogo, ending in the outer state flag 0x2C4.

**Remaining launch-path question:** follow the CLogo terminal-state handling from flag 0x2C4 through the outer main loop and identify the exact media-board/restart operation that relaunches the loaded game. The outer manager method at 0x8000C2B0 calls helper 0x8006BB08; that helper is now included in the next focused trace. Do not request another Dolphin menu demonstration—the user already confirmed the resulting VS2002 GAME TEST MENU.



### Class attribution correction

The outer method at 0x8000C050 and its related methods at 0x8000C2B0/0x8000C354 belong to **CApp**: its class record at 0x800D1A58 identifies CApp (name at 0x800D23F8), base class CBoot (name at 0x800D23F0), and vtable 0x8006EC38. CLogo is a separate class with record at 0x800D1A78 and vtable 0x8006ED88. The CTestMain -> CTest -> CApp action translation remains valid; only the outer class attribution was corrected.


## SegaBoot entrypoint and top-level callback loop (2026-11-28)

The corrected entrypoint trace now reaches the firmware's startup path rather than stopping at the menu classes:

- SegaBoot DOL entrypoint is `0x80005418`. It performs low-level setup, resolves boot-mode/exec-parameter state, initializes runtime services, and calls `0x8000B484`.
- `0x8000B484` constructs the CApp object at callsite `0x8000B674` by calling `0x8000C4C4` with object storage at `r1+0x2F0` and a configuration structure at `r1+0x30`. It then registers/initializes that object through `0x8001C408` and proceeds through additional startup routines.
- After `0x8000B484` returns, the entrypoint tail-branches to `0x8003927C`. That routine walks callback/finalization tables, invokes pending callbacks held in globals around `0x800C2070`, and finally calls `0x80055A54`. The latter calls `0x8001C664`, whose body is a permanent spin loop. This is the post-application termination/finalization tail, not the live per-frame CApp loop.
- The actual CApp run loop is `0x8001C2E8`, called from `0x8000B484` after CApp construction/registration. It repeatedly invokes the object's vtable methods at offsets `+0x10` and `+0x14`, calling `0x80007998` and `0x800078FC` between iterations. It exits when either virtual method returns a negative value. This is the loop that runs the System Menu state manager.

This gives us the structural bridge between SegaBoot startup and the CApp object whose vtable contains the System Menu state manager (`0x8000C050`, `0x8000C2B0`, `0x8000C354`). The actual CApp loop is `0x8001C2E8`; `0x80055A54` is only the post-app spin/halt path. The selection's game-launch hand-off is now traced through the saved-region reset and DI apploader path described below.

CI evidence: analysis run #112, [run 46193846414](https://github.com/cdmn1/triforce-ikrg/actions/runs/46193846414), metadata-only artifact `15282796843`. Subsequent runs added the CApp constructor, run-loop, reset, and DI apploader traces. Firmware and game payloads remain excluded.


## CApp construction and per-frame callback hand-off (2026-11-28)

The next trace clarifies what the two startup helpers actually do and avoids misclassifying them as the game launch itself:

- Correction: 0x80055A54 calls 0x8001C664, an unconditional spin loop, and belongs to post-app termination. The live CApp run loop is 0x8001C2E8.
- CApp constructor 0x8000C4C4 receives its configuration structure as its second argument. Near the end of construction it copies the first word of that structure into the CApp mode flag at this+0x2C4 (1 if the config word is 1, otherwise 0). The already-traced ENTER GAME TEST result path also sets this+0x2C4=1 before replacing the active child object.
- During construction, CApp calls 0x8006BB28 with arguments (1, 3, stack_buffer). That helper first checks the global subsystem pointer at -0x7C88(r13); if absent it returns an error. Otherwise it initializes a 12-byte global record at 0x800C1A30, calls 0x8006AED8 for subsystem setup, waits for 0x800647B0 to report status 5, and reads the device status through 0x80063E14. This is part of CApp/baseboard initialization, not yet evidence of the selection-triggered game launch.

The working model is now established by code: ENTER GAME TEST is translated into CApp mode 1; the CApp run loop exits; the post-loop handler prepares the preserved marker; and the firmware reset path reloads the apploader from DI offset 0x2440. Remaining analysis is limited to the exact apploader entry/close callback and reset helper internals.

CI evidence for the CApp constructor and frame wrapper: analysis run #114, https://github.com/cdmn1/triforce-ikrg/actions/runs/46194049436, metadata-only artifact 15283095606. No game or firmware payload was uploaded.


## CApp mode input traced back to SegaBoot boot configuration (2026-11-28)

The 0x8000B484 startup routine shows where CApp's mode flag originates:

- It prepares a 0x100-byte configuration block at 0x80003100, copies that block to its stack configuration buffer at r1+0x30, then passes the buffer to CApp constructor 0x8000C4C4.
- Before the copy, the routine calls 0x80013754 and 0x8001BA08 to obtain/interpret the configuration. The branch at 0x8000B5EC chooses between the two setup paths; one path calls 0x80056A08, 0x80052DEC and 0x8001B60C, while the other calls 0x8001B7E8.
- CApp constructor then reads the first word of that 0x100-byte buffer and writes it to this+0x2C4 as a boolean mode flag. Separately, the already-traced ENTER GAME TEST selection writes this+0x2C4=1 during the live menu state transition.

This ties CApp mode to a SegaBoot boot-configuration block at 0x80003100. It is not yet proven that this block is the restored game-side wake marker, nor that its first word is the same value as the VS2002 0x811FFF00 marker. The next pass must inspect 0x80013754, 0x8001BA08, 0x8001B60C, 0x8001B7E8 and the 0x80003100 structure before asserting that relationship. This is now a more direct route to the game-test launch condition than continuing to guess at menu labels.

Evidence: checksum-verified SegaBoot disassembly in analysis artifact 15283095606 (run #114). No firmware/game payload included.


## Correction: identify the actual CApp run loop (2026-11-28)

The first entrypoint trace correctly found 0x8003927C and its callback tables, but the initial interpretation as the live frame loop was wrong. The body of 0x80055A54 calls 0x8001C664, which is an unconditional PPC spin loop. That makes the 0x8003927C path a post-application termination/finalization tail, not the interactive menu loop.

The actual application loop is 0x8001C2E8. SegaBoot calls it from 0x8000B484 at 0x8000B6D8, passing the CApp object at stack+0x2F0. It repeatedly calls vtable offsets +0x10 and +0x14 on that object, with 0x80007998 and 0x800078FC between iterations, and exits when either virtual call returns a negative value. This is the execution loop that runs the CApp System Menu manager and processes the ENTER GAME TEST transition.

Immediately after the loop returns, 0x8000B484 calls 0x8001C358 to dispose of the app object, then calls 0x8000BB50 with the object/configuration/result buffers. That post-loop handler is now the primary target for the game-test launch hand-off. The next trace adds 0x8000BB50, 0x8001C358, 0x80007998 and 0x800078FC so we can follow the exact path from CApp mode 1 to the media-board/game boot action.



## CApp startup and menu run-loop call chain (2026-11-28)

The DOL entrypoint and CApp object lifecycle are now connected:

- SegaBoot entrypoint is 0x80005418. It performs startup initialization through 0x8000B484, then enters the DOL's static initialization sequence at 0x8003927C.
- 0x8000B484 prepares the firmware environment and constructs the CApp object at stack address r1+0x2F0 by calling constructor 0x8000C4C4.
- CApp constructor 0x8000C4C4 initializes the media-board subsystem through 0x8006BB28, initializes its base state, parses configuration values, and sets its initial mode flag at object offset 0x2C4.
- 0x8000B484 then calls 0x8001C408 to prepare the CApp object and 0x8001C2E8 to run it.
- 0x8001C2E8 is a loop: it repeatedly invokes the object's virtual methods at vtable offsets 0x10 and 0x14, then repeats while the update method returns non-negative. For CApp these resolve to 0x8000C050 and 0x8000BFF4.
- The previously traced ENTER GAME TEST action makes CApp::0x8000C050 return -1 after setting object flag 0x2C4=1. This is the condition that exits the CApp run loop.
- After the run loop returns, 0x8000B484 calls post-loop handlers 0x8000BB50 and 0x8001C358, then performs further cleanup/transition work. Their exact handling of flag 0x2C4 and the media-board/game relaunch are the current target.

This confirms the menu selection is not itself the media-board launch call: it exits the CApp run loop with a mode flag, and the startup routine handles the resulting state after the loop. The next CI trace dumps the post-loop handlers and related cleanup functions.


## ENTER GAME TEST → saved-region reset hand-off identified (2026-11-28)

The post-loop trace now reaches the concrete hand-off routine. This is the strongest result so far and links the SegaBoot menu action to the same preserved-memory mechanism used by the game:

1. CTestMain index 9 (ENTER GAME TEST) produces action code 0xC00A. CTest translates that to action 3; CApp method 0x8000C050 responds by setting CApp mode flag this+0x2C4 to 1 and changing the active child/state.
2. The CApp run loop 0x8001C2E8 exits when the relevant virtual method returns negative. The startup routine then calls 0x8000BB50 with the CApp object, a 0x100-byte buffer at stack+0x30, and a separate output buffer at stack+0x130.
3. 0x8000BB50 clears the 0x100-byte buffer and writes its first word from CApp field +0x2C4. For ENTER GAME TEST that word is 1; for the normal/exit path it is 0. This is the wake marker being prepared by SegaBoot.
4. The caller then invokes 0x8001365C with arguments (1, buffer). That routine copies the 0x100-byte buffer to 0x811FFF00 when it is not already in the preserved region, computes the end address 0x81200000, and calls 0x80052C90 with the start/end pair. It then calls 0x80052DEC with (0,0,0).

0x80052C90 is confirmed as the saved-region setter. However, 0x80052DEC is not a direct OSResetSystem wrapper: its mode-0 path performs firmware/baseboard shutdown callbacks and calls 0x80052950, which loads the media-board apploader and transfers control to it. This is a different reset/relaunch implementation from the game's OSSetSaveRegion / OSResetSystem call pair, while preserving the same 256-byte wake-region contract.

This explains the complete design at a code-flow level: gameplay TEST asks the game to preserve a 256-byte region whose first word is 1 and hand control back to SegaBoot; SegaBoot presents the SYSTEM MENU; choosing ENTER GAME TEST makes SegaBoot prepare the marker again, publish the same 0x811FFF00..0x81200000 region, and hand control to the media-board apploader so the selected game starts in its own GAME TEST mode. The static path predicts this behavior, but the final visible transition still needs one Dolphin observation. The firmware setter, shutdown manager, apploader read and branch have now been traced; remaining work is the low-level DI queue execution detail.

CI evidence: run #117, https://github.com/cdmn1/triforce-ikrg/actions/runs/46194614151, metadata-only artifact 15282997627. No firmware or game payload was uploaded.



## CApp post-menu saved-region and reset hand-off (2026-11-28)

The post-loop path now connects the CApp selection flag to the same 256-byte wake region used by the game:

- After the CApp run loop exits, startup calls 0x8000BB50 with the CApp object, a destination buffer, and the source saved-region pointer.
- 0x8000BB50 validates the source/destination pointers and the CApp saved-region fields at offsets 0x2E8 and 0x2EC. It clears the destination 0x100-byte buffer, writes its first word as 1 when CApp flag 0x2C4 is nonzero (otherwise 0), then copies the remaining saved-region bytes from the registered/source buffer. This is the firmware-side propagation of the GAME TEST wake marker.
- Startup then calls 0x8001C358 for object/finalization cleanup.
- It calls 0x8001365C with mode 1 and the prepared saved-region buffer. This routine performs baseboard/system cleanup, ensures a 0x100-byte region is placed at 0x811FFF00..0x81200000 (copying it there if the supplied pointer is outside the preserved range), then calls 0x80052C90 with start 0x811FFF00 and end 0x81200000, followed by 0x80052DEC with arguments (0,0,0).
- The saved-region registration follows the same preservation contract described by OSSetSaveRegion, but SegaBoot's exit path is a custom shutdown/apploader hand-off, not a direct OSResetSystem call. The firmware routines have now been disassembled.

This is the missing firmware-side connection: selecting ENTER GAME TEST sets CApp flag 0x2C4; the post-loop code turns that flag into the 0x811FFF00 wake word, registers the 256-byte region, and requests a system reset. The user has already confirmed that the subsequent Dolphin boot reaches the VS2002 GAME TEST MENU. Remaining static work is to verify the two OS routine implementations and trace the reset's return through SegaBoot's normal DIMM game-load path.


## SegaBoot save-region API pair confirmed (2026-11-28)

The focused trace now distinguishes the two SegaBoot region helpers:

- `0x80052C90` stores its first argument at `-0x78C8(r13)` and its second at `-0x78C4(r13)`, then returns. This is the firmware's hand-off region start/end setter; `0x80052950` later consumes these globals when preparing the apploader hand-off.
- `0x80052C9C` is a distinct getter: it writes the globals at `-0x7914(r13)` and `-0x7918(r13)` to its two output pointers. Startup helper `0x80013754` calls this getter, validates the returned range and copies 0x100 bytes from that range into the CApp configuration buffer.
- These are separate state pairs, not a matching setter/getter pair. The startup getter retrieves the OS-preserved region; the exit-side setter publishes the region bounds needed by SegaBoot's apploader hand-off. Both participate in preserving the same 256-byte marker through the boot cycle.

The low-level path is now resolved: `0x80052DEC(0,0,0)` performs shutdown/callback processing and invokes `0x80052950(0,0)`. The helper `0x8001E2DC` only updates reset/shutdown state bits in `0x800030E3`; it is not itself a CPU reset. The actual hand-off is the DI apploader load and indirect transfer described below. Do not describe the SegaBoot path as a direct OSResetSystem call.

Evidence: analysis run #119, https://github.com/cdmn1/triforce-ikrg/actions/runs/46194825226, metadata-only artifact 15282948262. No firmware/game payload included.


## Final reset path reaches the SegaBoot apploader on the media board (2026-11-28)

The controlled hand-off's mode-0 path identifies the next stage after saving the wake marker:

- `0x80052DEC(0,0,0)` performs the firmware's shutdown/callback sequence. In its mode-0 branch it calls `0x80052950` with the remaining two arguments, here `(0,0)`.
- `0x80052950` reads the saved-region start/end globals (`-0x78C8(r13)` / `-0x78C4(r13)`) and publishes them to the low-memory hand-off area before beginning media-board I/O.
- It calls the media-board read helper `0x80059214` with byte offset `0x2440` and length `0x20` to fetch the apploader header into `0x800B2A00`, then waits through `0x80059664`.
- It reads the apploader body directly to `0x81300000`. The source offset is `0x2440 + 0x20 + header[0x14]`; the byte count is the 32-byte-aligned `header[0x18]` length.
- It invalidates the instruction cache for the loaded body with `0x8004FF08`, performs cache synchronization, then calls `0x80052934`. That four-instruction trampoline executes `sync; isync; mtlr r3; blr`, so the call with `r3=0x81300000` transfers control directly to the loaded apploader.
- This confirms the post-menu path is a controlled media-board apploader hand-off, not a direct CPU reset call.

This connects directly to the Dolphin source finding and the user's v08 probe: Dolphin's AM-Mediaboard switches subsequent reads to the SegaBoot firmware buffer when the DI read at byte offset `0x2440` occurs with the preserved marker set. The actual SegaBoot reset path does issue a read at `0x2440`, so the v08 probe exercised the same firmware-map trigger that the real menu hand-off uses.

The end-to-end static chain is now: ENTER GAME TEST action → CApp mode flag 1 → 256-byte marker at `0x811FFF00` → saved-region start/end registration → firmware shutdown manager → DI apploader header/body read → cache sync → branch to apploader at `0x81300000` → SegaBoot reload → saved-region restoration into CApp boot config → CApp mode flag restored and CTestMain child selected. The final visible transition into the VS2002 GAME TEST MENU still needs one Dolphin observation. Real Triforce hardware remains untested.

CI evidence for the save-region getter/setter and reset internals: run #121, https://github.com/cdmn1/triforce-ikrg/actions/runs/46195088695, artifact 15282928692. The focused apploader helper trace is being added in the next CI pass.



### Exact startup callsite and DI reset sequence

The caller in 0x8000B484 confirms the argument flow, not just the individual helper behavior:

- 0x8000B6D4 calls 0x8001C2E8 with the CApp object at r1+0x2F0.
- 0x8000B6DC..0x8000B6E8 then calls 0x8000BB50 with CApp, destination buffer r1+0x30, and source pointer r1+0x130.
- On success, 0x8000B740 calls 0x8001C358 to finalize/destroy the CApp object.
- 0x8000B754..0x8000B75C calls 0x8001365C with mode 1 and the prepared buffer at r1+0x30.
- Firmware shutdown manager 0x80052DEC calls apploader loader 0x80052950. That helper reads the firmware's hand-off region globals, performs DI operations including a 0x20-byte transfer at media-board offset 0x2440, then branches to the loaded apploader through 0x80052934.

This confirms the firmware's launch hand-off order: CApp menu exit -> 256-byte wake block with marker -> CApp teardown -> saved-region bounds publication -> firmware shutdown manager -> Triforce media-board DI/apploader sequence. The DI offset 0x2440 is the same firmware-map trigger already confirmed by the user's v08 probe and Dolphin's AM-Mediaboard implementation.


## Correction: SegaBoot uses an apploader hand-off, not a direct OSResetSystem call (2026-11-28)

The full low-level trace resolves an important distinction. VS2002's gameplay TEST path registers the saved region and enters its own reset/shutdown manager; its apploader loader is at 0x801CB72C. SegaBoot's ENTER GAME TEST return path preserves the same region but then performs a controlled media-board/apploader hand-off instead of directly calling OSResetSystem. OpenGP documents the general OSSetSaveRegion/OSResetSystem contract, but the VS2002 and SegaBoot binaries implement their own surrounding hand-off code.

- 0x80052C90 stores the apploader hand-off region bounds in globals -0x78C8/-0x78C4. 0x80052C9C is a distinct startup getter for globals -0x7914/-0x7918, used by 0x80013754 to retrieve the OS-preserved region.
- 0x80052DEC(0,0,0) is a firmware/baseboard shutdown and hand-off manager. Its mode-0 path calls 0x80052950(0,0).
- 0x8001E2DC only updates state bits in 0x800030E3; it is not the CPU reset routine.
- 0x80052950 reads the 0x20-byte apploader header from media-board byte offset 0x2440 into 0x800B2A00, then reads the body directly to 0x81300000 from offset 0x2440+0x20+header[0x14], with length aligned from header[0x18].
- It invalidates the instruction cache for 0x81300000, synchronizes, then calls 0x80052934. That trampoline is exactly sync; isync; mtlr r3; blr, so it branches to the loaded apploader at 0x81300000.

This explains firmware re-entry rather than a direct game-side test-menu flag: SegaBoot registers the 256-byte wake region, performs shutdown, and issues the media-board DI read at 0x2440. With 0x811FFF00==1 and the SegaBoot signature guard absent, AMMediaboard maps the segaboot.gcm firmware buffer and serves firmware instead of DIMM data. Control returns to the System Menu; selecting ENTER GAME TEST then launches the selected game in its test mode. After firmware re-entry, SegaBoot startup 0x8000B5F8 calls 0x80013754; that function uses 0x80052C9C to retrieve the preserved-region bounds and copies 0x100 bytes into a boot-config buffer. Startup passes that buffer to CApp constructor 0x8000C4C4, which checks its first word and sets this+0x2C4=1 when it is 1. This is the same flag set by ENTER GAME TEST. CApp initialization checks this flag and selects the CTestMain child constructor at 0x8000EE7C instead of the normal child constructor at 0x8000DF68. This closes the persisted CApp test-mode state hand-off. The final visible transition still needs one Dolphin observation: whether this restored state launches the game's GAME TEST menu directly or returns to a System Test menu state.



## Correction: saved-region setter and startup getter are separate state pairs

The low-level bodies show that 0x80052C90 and 0x80052C9C are adjacent but do not access the same globals:

- 0x80052C90 stores its arguments at -0x78C8(r13) and -0x78C4(r13). These are later read by 0x80052950 and used to publish the region bounds to the apploader hand-off area.
- 0x80052C9C writes the separate globals -0x7914(r13) and -0x7918(r13) to its output pointers. 0x80013754 uses this getter to locate and copy the OS-preserved region into the CApp startup configuration.

Therefore, do not call 0x52C9C the getter for 0x52C90. One is the startup read of the OS-preserved region; the other is SegaBoot's exit-side registration of the range for its apploader hand-off. This distinction preserves the overall marker round-trip conclusion without conflating the two internal state pairs.


## Game-side consumer of the same low-memory save-region hand-off (2026-11-28)

The VS2002 startup trace closes the other side of the preserved-region contract:

- SegaBoot's apploader loader `0x80052950` publishes its registered saved-region start/end values at `0x812FDFF0` and `0x812FDFEC` (base `0x81300000` minus `0x2010` and `0x2014`) before reading the apploader.
- The game has a parallel apploader loader at `0x801CB72C`. It reads its registered bounds from `-0xA40(r13)` / `-0xA3C(r13)`, writes them to the same low-memory addresses, sets `0x800030E2=1`, then reads the 0x20-byte apploader header from DI offset `0x2440` and loads the body at `0x81300000`.
- The actual game-side saved-region consumer is memory-clear routine `0x801C7DAC`, not OS-init routine `0x801C7F08`. It calls `0x801CBCB8`; when `0x800030E2` is set, that helper returns `0x80000000`, selecting the preserve-region path. The routine reads `0x812FDFF0/0x812FDFEC`, stores them in `-0xA88(r13)` / `-0xA8C(r13)`, and zeroes memory before/after the interval rather than clearing the saved interval itself. If the helper selects the alternate memory mode, it clears the full available region.
- `0x801C7F08` is a separate OS/BI2 initialization routine. It copies BI2 DebugMonitorSize (`BI2+0x00`) to low-memory `0x800030E8`; the entrypoint's 2/3 branch to `0x801EABD0` is the unrelated MetroTRK debug-monitor setup.
- This is a direct producer/consumer match: both the SegaBoot and game-side loaders publish the same bounds, and the game-side startup clear routine honors them. The 256-byte data region at `0x811FFF00..0x81200000` is therefore protected across the apploader/game initialization boundary.
- The game-side loader's `0x2440` read is also the media-board trigger point. Dolphin's Triforce AMMediaboard code checks for DI offset `0x2440`; if `0x811FFF00==1` and the SegaBoot signature at `0x8006BF70` is absent, it enables firmware mapping. The subsequent DI Read is served from the firmware buffer rather than the DIMM image; Inquiry clears the mapping flag. AMMediaboard::Init populates that 2 MiB firmware buffer from segaboot.gcm and explicitly reports that segaboot.gcm is required for test menus. Dolphin's IPL boot path enables FirmwareMap(true), and the game apploader path later disables it with FirmwareMap(false); the saved-region marker can then re-enable it on the next 0x2440 DI read. This is the concrete firmware re-entry path used by the saved-region marker.

This confirms the symmetric architecture at both ends: game and SegaBoot preserve the same 256-byte region, publish its bounds at `0x812FDFF0/0x812FDFEC`, and load the media-board apploader from DI offset `0x2440`. The saved-region marker at `0x811FFF00` selects the firmware-map path; the memory bounds preserve that marker through startup clearing.

The VS2002 entrypoint also has a separate debug-monitor path: startup 0x801C7F08 copies BI2 DebugMonitorSize (BI2+0x00) to low-memory 0x800030E8; entrypoint 0x80003140 calls the DOL-local handler 0x801EABD0 only when that value is 2 or 3. This is unrelated to the saved-region/game-test hand-off.

CI evidence: game startup/apploader trace run #129, https://github.com/cdmn1/triforce-ikrg/actions/runs/46196283880, metadata-only artifact 15283807554. Firmware and game payloads remain excluded.


## DI read request queue and DMA dispatch reconstructed (2026-11-28)

The apploader reads are not raw one-off register writes; SegaBoot submits them through its asynchronous media-board DI request queue:

- 0x80059214 builds a request descriptor: media offset at +0x10, byte length at +0x14, destination buffer at +0x18, callback/flags at +0x28, initial status at +0x0C, and request type 1 at +0x08.
- 0x80059D94 inserts the descriptor into one of four linked request queues. 0x80059D5C initializes the queue sentinels; 0x80059E9C checks whether any queue is pending; 0x80059DFC removes the next request.
- 0x800585B0 is the queue dispatcher. It selects a request and drives the command state machine in 0x800587D8.
- The read path programs the transfer through 0x8005601C: it writes the transfer length to DI MMIO 0xCC006018, stores buffer/transfer metadata in the shared request block at 0x800B3470+0xC4..0xCC, and calls the low-level start helper at 0x80055F4C.
- 0x80059664 polls the request status at descriptor +0x0C and reports completion when the state reaches 3. 0x80059620 prepares the DI controller by writing 0x2A to 0xCC006000 and clearing pending status globals.

This confirms the full firmware read path: request descriptor -> queue insertion -> dispatcher/state machine -> DI DMA start -> completion poll. The apploader header read is 0x20 bytes at offset 0x2440; the body read uses the header-derived source offset and destination 0x81300000. The next trace captures the low-level 0x80055F4C start helper and the exact 0x2440 header fields from the private SegaBoot image.

CI evidence: DI queue/DMA helper bodies in run #132, https://github.com/cdmn1/triforce-ikrg/actions/runs/46196655956, artifact 15283363472. The follow-up header/helper pass is running separately.


## DI DMA register programming confirmed (2026-11-28)

The follow-up disassembly of `0x80055F4C`, called by the request dispatcher through `0x8005601C`, confirms the actual hardware start sequence:

- It writes the destination buffer address to DI register `0xCC006014`.
- It writes the transfer byte count to DI register `0xCC006018`.
- It writes control/start value `3` to DI register `0xCC00601C`.
- It records transfer state and schedules a timeout through the timer queue before returning to the asynchronous completion path.

This completes the path from the apploader read request to the DI DMA register programming. The queue dispatcher and completion poll are already traced; the remaining metadata check is the actual 0x20-byte header at GCM offset 0x2440, which will confirm the exact source offset and body length values used by this particular SegaBoot image.

CI evidence: run #133, https://github.com/cdmn1/triforce-ikrg/actions/runs/46196946729, artifact 15284147218. The header metadata pass is running separately.


## SegaBoot secondary apploader header decoded (2026-11-28)

The 0x20-byte header at GCM offset 0x2440 has now been extracted as metadata from the checksum-verified private image:

- Date: `2003/09/04`
- Header word +0x10: `0x812002A4` (not consumed by the 0x52950 loader routine; meaning still unresolved)
- Relative body offset +0x14: `0x00001880`
- Body length +0x18: `0x00011568`
- Reserved +0x1C: `0`
- The loader therefore reads from GCM offset `0x2440 + 0x20 + 0x1880 = 0x3CE0`, length `0x11568` (32-byte aligned DMA length `0x11580`), into `0x81300000`, then branches there.

This confirms that the DI read at `0x2440` is a custom dated SegaBoot loader header, not just an opaque standard apploader pointer. The code at `0x81300000` is a 0x11568-byte secondary loader body embedded at file offset 0x3CE0. The next CI pass now disassembles that body as PPC code at its runtime address and uploads only the disassembly/metadata, never the firmware bytes.


## Secondary loader clears Dolphin firmware mapping before game DIMM reads (2026-11-28)

The secondary loader disassembly resolves the two-stage DI source switch:

- Its entry stub runs `0x81300340`, which performs initialization through `0x8130084C` before entering the game-apploader state machine at `0x81300604`.
- `0x8130084C` posts event `0x65` first. The event dispatcher at `0x8130089C` routes event `0x65` to `0x81300F18`.
- `0x81300F18` calls `0x813012C8` with command type `0x12`. That helper constructs the GC-AM DI Inquiry command and writes the encoded command words to the DI command buffer registers.
- Dolphin's `AMMediaboard::ExecuteCommand` handles `AMMBDICommand::Inquiry` (`0x12`) by clearing `s_firmware_map`. Therefore this Inquiry is the deliberate boundary between SegaBoot-firmware reads and subsequent game-DIMM reads.
- Only after this initialization does state machine `0x81300604` read the selected game's apploader header at DI offset `0x2440`, then its body at `0x2460` into `0x81200000`.

Important distinction: `0x8130904C` also writes raw DI command value `0x2A`, but that is a separate low-level drive/baseboard operation. The GC-AM Inquiry that clears Dolphin's firmware-map flag is the `0x12` request built by `0x81300F18`/`0x813012C8`, not the `0x2A` write.

This explains the v08 observation precisely: reading SegaBoot at `0x2440` activates firmware mapping; the secondary loader then sends Inquiry `0x12`, which clears that mapping; the following read at `0x2440` comes from the selected game DIMM image.

Evidence: secondary loader disassembly artifact from run #136, https://github.com/cdmn1/triforce-ikrg/actions/runs/46197545812; Dolphin source `Source/Core/Core/HW/DVD/AMMediaboard.cpp` at commit `44a1e006d172b426c489581ee1c362b82438438d`.


## Secondary loader uses GC-AM Inquiry and Read command IDs explicitly

The full loader disassembly also identifies the two GC-AM DI command types used during the hand-off:

- Inquiry: `0x81300F18` calls the command encoder `0x813012C8` with type `0x12`. This is the Inquiry path that clears Dolphin's firmware-map flag.
- Read: request wrapper `0x81300DF4` stores destination/length/source-offset metadata and calls `0x81300D24`. The latter calls `0x813012C8` with type `0xA8`, then programs DI DMA destination `0xCC006014`, byte length `0xCC006018`, and start/control `0xCC00601C=3`.
- The game-apploader state machine submits reads through `0x8130AC08` and its request queue; those requests ultimately reach the `0x81300DF4`/`0x81300D24` Read path.

This matches Dolphin's `AMMBDICommand::Inquiry` and `AMMBDICommand::Read` handlers: Inquiry clears the firmware map, while Read accesses the currently selected DIMM/firmware source. The raw hardware DI command `0x2A` seen in `0x8130904C` is a separate command and is not the GC-AM Inquiry or Read opcode.


## VS2002 BI2 debug-monitor branch and Triforce IPL corrected (2026-11-29)

The previous note that 0x800000F4 was an OSExecParams pointer and that the game called an external callback at 0x7FE0ACD0 was incorrect. The instruction-level findings are:

- 0x800000F4 points to the GCM BI2 block. Startup routine 0x801C7F08 copies BI2 DebugMonitorSize (BI2+0x00) into low-memory 0x800030E8. The entrypoint at 0x80003140 checks that low-memory value, not BI2 DebugFlag at +0x0C.
- Values 2/3 branch to 0x801EABD0, which is inside the supplied VS2002 DOL. The lis/addi pair at 0x800031C0/0x800031C4 computes 0x801EABD0, not 0x7FE0ACD0.
- 0x801EABD0 saves processor context to 0x805652F8, calls 0x801EAD10 to capture segment registers, BATs and special-purpose registers, then calls 0x801EB440 to install a MetroTRK exception-handler configuration. Its strings identify GDEV and AMC DDH hardware. This is a debug-monitor setup path, not the System Menu GAME TEST callback.
- The supplied GCM's BI2 at disc offset 0x440 has DebugMonitorSize=0 and DebugFlag=0; the 2/3 debug-monitor branch is therefore inactive for this image.
- 0x7FE0ACD0 is a separate address in the Triforce IPL ROM. The historical MAME Triforce map places the 2 MiB ROM at 0x7FE00000, making this file offset 0xACD0. After applying Dolphin's CEXIIPL::Descrambler algorithm, the bytes there decode as a string/path-matching helper, not the VS2002 entrypoint target.
- IPL_TRI.bin is present in the same private reference-assets release as segaboot.gcm. It is 2 MiB and matches the known Triforce IPL checksums: SHA-256 01bbee75b0dbbd615263850f9a0534e4aa73c00346fa93a5ea6aef578f906132, SHA-1 c3cb7227e4dbc2af861e76d00cb59726105a2e4c, CRC32 D1883221. Dolphin's descrambler processes file offset 0x100 for 0x1AFE00 bytes; the decoded strings include GCAM BOOTROM v0.2 and media-board boot diagnostics.

The external-callback blocker is closed as a false lead, and the System Menu ENTER GAME TEST round trip is now statically reconstructed end-to-end: menu action sets CApp+0x2C4=1; SegaBoot writes that state into the 256-byte saved region at 0x811FFF00 and resets; the DI read at 0x2440 sees marker 1 and remaps the media board to segaboot.gcm; SegaBoot reloads, 0x80013754 restores the saved 256-byte boot-config buffer, and CApp constructor 0x8000C4C4 reads its first word to restore CApp+0x2C4=1. The System Menu then resumes the ENTER GAME TEST launch. The game-side memory-clear routine 0x801C7DAC preserves the saved interval using the published bounds and 0x800030E2 flag. The only remaining validation is a real Triforce hardware run; the user's Dolphin 2609b result already confirms the visible menu transition.

CI evidence: IPL descramble/callback inspection runs #144-#145, https://github.com/cdmn1/triforce-ikrg/actions/runs/46214600420 and https://github.com/cdmn1/triforce-ikrg/actions/runs/46214755063; VS2002 target and routine runs #146-#149, https://github.com/cdmn1/triforce-ikrg/actions/runs/46214962025 and https://github.com/cdmn1/triforce-ikrg/actions/runs/46215097381; BI2 field report #147, https://github.com/cdmn1/triforce-ikrg/actions/runs/46215021616; IPL checksum cross-check #150, https://github.com/cdmn1/triforce-ikrg/actions/runs/46215213129. Reports contain metadata/disassembly only; the private game and firmware payloads remain excluded.


## v12 reset failure and exact VS2002 reboot mechanism (2026-11-29)

The v12 Dolphin test has now failed functionally despite correct JVS TEST detection. Its log shows `PI_RESET_CODE=0x00000003` followed by `0`, with no GC-AM OSReboot/apploader/SegaBoot sequence. The known-good VS2002 log instead shows `OSReboot for GC-AM`, apploader initialization, `PI_RESET_CODE=0x00000007`, and then SegaBoot startup. The generic libogc `SYS_ResetSystem(SYS_RESTART, 0, TRUE)` call is therefore not a substitute for the Triforce game reset path.

The reference DOL's call chain is more specific:

1. `0x801C6598` receives the 256-byte wake buffer. It calls `0x801C7BE4` to prepare a request, performs shutdown preparation, copies the buffer to the fixed saved region if necessary, and calls `0x801CB8E4(start,end)` to register the interval.
2. It calls `0x801CBA40(0,0,0)`. This is a reset/shutdown manager, not a direct `SYS_ResetSystem` wrapper.
3. For mode 0, the manager drains registered shutdown callbacks, tears down device objects, and calls `0x801CB724`.
4. `0x801CB724` marks low-memory `0x800030E2=1`, publishes the registered interval to the OS globals, waits for media-board state, and submits asynchronous GC-AM DI reads beginning at byte offset `0x2440`: first the 0x20-byte apploader header, then the aligned apploader body.
5. It flushes/invalidates the loaded range and transfers execution to the loaded apploader at `0x81300000` through `0x801CB6D8`. The apploader then performs the GC-AM reboot, which is the stage visible in the user's known-good VS2002 log.

The game-side DI command encoder at `0x801C744C` obtains an odd 16-bit seed, combines it with the command ID, XORs the three command words against evolving keys, advances those keys by multiplication with the seed, and writes the encoded words to `0xCC006008`, `0xCC00600C`, and `0xCC006010`. The async read API at `0x8022DDE0` queues the request; it is not equivalent to libogc `DVD_LowRead`.

Implementation decision: do not try alternate `SYS_ResetSystem` reset types or hard-code a different `PI_RESET_CODE`. Reproduce the GC-AM DI request/async completion/apploader transfer. Continue using Dolphin only until that path is verified.


## SegaBoot primary apploader metadata and v13 hand-off (2026-11-29)

The private, checksum-verified `segaboot.gcm` primary apploader header at byte offset `0x2440` has now been parsed in CI:

- Date: `2003/09/04`
- Header entry field: `0x812002A4`
- Code size: `0x1880` (6,272 bytes)
- Trailer size: `0x11568` (71,016 bytes)
- Trailer aligned read size: `0x11580`
- Trailer source offset: `0x2440 + 0x20 + 0x1880 = 0x3CE0`
- Load address: `0x81300000`

This exactly matches the already-disassembled secondary SegaBoot loader: file offset `0x3CE0`, body length `0x11568`, aligned read length `0x11580`, load address `0x81300000`. The game's reset helper reads the 0x20-byte primary header at `0x2440`, then reads this aligned trailer from `0x3CE0` to `0x81300000` and branches to the loaded secondary loader. That secondary loader issues GC-AM Inquiry `0x12` to clear Dolphin's firmware map, then reads the selected game's apploader from DI offset `0x2440` and continues the normal boot sequence.

The v13 DOL now reproduces this specific hand-off using the same read-only Triforce DI read command as the user-tested v08 map probe (command `0xA8`, odd seed 1, decoder keys from cached MEM1 addresses `0x80000000/04/08`, DMA control `0x7`). Before reading, it writes the 256-byte wake marker at `0x811FFF00`, publishes the saved-region bounds at `0x812FDFF0`/`0x812FDFEC`, and sets `0x800030E2=1`. It then reads the header, derives the trailer offset/length from the header, reads the trailer to `0x81300000`, invalidates caches, and transfers execution to the secondary loader. This deliberately replaces the failed generic libogc `SYS_ResetSystem` approach. v13 is compiled and structurally validated in CI; the functional Dolphin 2609b result is still pending. Dolphin only; do not test this experimental path on real hardware.
