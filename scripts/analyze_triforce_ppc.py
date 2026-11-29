#!/usr/bin/env python3
"""Disassemble selected PowerPC metadata from a Triforce reference image.

The report contains section maps, immediate-constant hits, call destinations,
and selected strings only. It never writes or uploads the executable payload.
"""
import argparse
import re
import struct
from pathlib import Path

from capstone import Cs, CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN
from capstone.ppc import PPC_OP_IMM


INTERESTING = {
    0x811F, 0x8120, 0xCC00, 0xFF00, 0x2440, 0x0910, 0x4000, 0x6000, 0x7000,
    0x400000, 0x600000, 0x700000, 0x70, 0x20, 0x1000, 0x0800, 0x80, 0x40, 0xA8, 0xAA, 0xAB,
    0xCC006000, 0xCC006004, 0xCC006008, 0xCC00600C,
}
STRING_TERMS = (
    "reset", "firmware", "sega", "dimm", "media", "board",
    "service", "test", "jvs", "boot", "disc", "network",
    "debug", "metrotrk", "gdev", "bba", "exception", "monitor", "trace", "panic",
)


def inspect_image(path):
    size = path.stat().st_size
    with path.open("rb") as f:
        header = f.read(0x440)
        if len(header) != 0x440 or struct.unpack_from(">I", header, 0x1C)[0] != 0xC2339F3D:
            raise ValueError("not a standard GameCube/Triforce image")
        dol_offset = struct.unpack_from(">I", header, 0x420)[0]
        f.seek(dol_offset)
        dh = f.read(0x100)
        offsets = struct.unpack_from(">18I", dh, 0)
        addresses = struct.unpack_from(">18I", dh, 0x48)
        lengths = struct.unpack_from(">18I", dh, 0x90)
        entry = struct.unpack_from(">I", dh, 0xE0)[0]
        sections = [(o, a, n) for o, a, n in zip(offsets, addresses, lengths) if n]
        return size, dol_offset, entry, sections


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    size, dol_offset, entry, sections = inspect_image(args.image)

    md = Cs(CS_ARCH_PPC, CS_MODE_32 | CS_MODE_BIG_ENDIAN)
    md.detail = True
    lines = [
        "TRIFORCE REFERENCE POWERPC STATIC ANALYSIS",
        "Metadata-only output; executable bytes are not included.",
        "ANALYSIS REVISION: menu-state/JVS dispatch trace 2026-11-28.",
        f"IMAGE: {args.image.name}",
        f"IMAGE SIZE: {size:,} bytes",
        f"DOL OFFSET: 0x{dol_offset:X}",
        f"DOL ENTRY: 0x{entry:08X}",
        f"DOL SECTION COUNT: {len(sections)}",
        "",
    ]

    all_hits = []
    calls = []
    decoded_total = 0
    for index, (file_offset, address, length) in enumerate(sections):
        with args.image.open("rb") as f:
            f.seek(dol_offset + file_offset)
            code = f.read(length)
        decoded = []
        for word_offset in range(0, len(code) - 3, 4):
            one = next(md.disasm(code[word_offset:word_offset + 4], address + word_offset), None)
            if one is not None:
                decoded.append(one)
        decoded_total += len(decoded)
        lines.append(
            f"SECTION {index}: file+0x{file_offset:X}, address 0x{address:08X}, "
            f"{length:,} bytes, {len(decoded):,} word-aligned decode candidates"
        )
        for insn in decoded:
            immediates = [op.imm & 0xFFFFFFFF for op in insn.operands if op.type == PPC_OP_IMM]
            matched = [imm for imm in immediates
                       if imm in INTERESTING or (imm & 0xFFFF) in INTERESTING]
            if matched:
                all_hits.append((insn.address, insn.mnemonic, insn.op_str, matched))
            if insn.mnemonic in ("bl", "bla"):
                calls.append((insn.address, insn.op_str))

    # Look for the known reset-flag address assembled from PPC high/low immediates.
    reset_address_pairs = []
    di_register_pairs = []
    si_register_pairs = []
    all_instructions = []
    for index, (file_offset, address, length) in enumerate(sections):
        with args.image.open("rb") as f:
            f.seek(dol_offset + file_offset)
            code = f.read(length)
        decoded = []
        for word_offset in range(0, len(code) - 3, 4):
            one = next(md.disasm(code[word_offset:word_offset + 4], address + word_offset), None)
            if one is not None:
                decoded.append(one)
        all_instructions.extend(decoded)
        for pos, insn in enumerate(decoded):
            if insn.mnemonic not in ("lis", "addis"):
                continue
            ops = insn.operands
            if len(ops) < 2 or ops[-1].type != PPC_OP_IMM:
                continue
            high = ops[-1].imm & 0xFFFF
            dest = ops[0].reg
            for nxt in decoded[pos + 1:pos + 5]:
                nops = nxt.operands
                if len(nops) < 3 or nops[-1].type != PPC_OP_IMM:
                    continue
                same_reg = nops[0].reg == dest and nops[1].reg == dest
                low = nops[-1].imm & 0xFFFF
                if not same_reg:
                    continue
                if ((high == 0x811F and nxt.mnemonic in ("ori", "addi") and low == 0xFF00) or
                    (high == 0x8120 and nxt.mnemonic in ("addi", "subi") and low in (0xFF00, 0x0100))):
                    reset_address_pairs.append((insn.address, nxt.address))
                    break
                if high == 0xCC00 and nxt.mnemonic in ("ori", "addi") and low in (0x6000, 0x6004, 0x6008, 0x600C, 0x6010):
                    di_register_pairs.append((insn.address, nxt.address, 0xCC000000 | low))
                if high == 0xCC00 and nxt.mnemonic in ("ori", "addi") and low in (0x6400, 0x6404, 0x6408, 0x640C, 0x6410, 0x6414, 0x6418, 0x641C, 0x6420):
                    si_register_pairs.append((insn.address, nxt.address, 0xCC000000 | low))
    lines.append("")
    lines.append(f"TOTAL DECODED INSTRUCTIONS: {decoded_total:,}")
    lines.append(f"BRANCH-AND-LINK CALLS: {len(calls):,}")
    lines.append("CALL TARGET SAMPLE: " + (
        "; ".join(f"0x{addr:08X} {op}" for addr, op in calls[:80]) or "(none)"
    ))
    lines.append("")
    # Detect the common PPC form for 0x811FFF00: lis rN, 0x8120
    # followed by an address calculation or D-form load/store at -0x100(rN).
    reset_direct_accesses = []
    for pos, insn in enumerate(all_instructions):
        if insn.mnemonic not in ("lis", "addis") or len(insn.operands) < 2:
            continue
        if insn.operands[-1].type != PPC_OP_IMM or (insn.operands[-1].imm & 0xFFFF) != 0x8120:
            continue
        base_reg = insn.operands[0].reg
        for nxt in all_instructions[pos + 1:pos + 17]:
            ops = nxt.operands
            if nxt.mnemonic in ("addi", "addis") and len(ops) >= 3 and ops[1].reg == base_reg and ops[-1].type == PPC_OP_IMM and ops[-1].imm == -0x100:
                reset_direct_accesses.append((insn.address, nxt.address, "address calculation"))
            for op in ops:
                if op.type == 3 and op.mem.base == base_reg and op.mem.disp == -0x100:
                    reset_direct_accesses.append((insn.address, nxt.address, nxt.mnemonic))
    lines.append(f"RESET FLAG 0x811FFF00 HIGH/LOW PAIRS: {len(reset_address_pairs)}")
    lines.append(f"RESET FLAG 0x811FFF00 DIRECT 0x81200000/-0x100 ACCESS CANDIDATES: {len(reset_direct_accesses)}")
    for high_addr, access_addr, kind in reset_direct_accesses[:80]:
        lines.append(f"0x{high_addr:08X} -> 0x{access_addr:08X} [{kind}]")
    instruction_by_address = {insn.address: insn for insn in all_instructions}
    ordered_addresses = sorted(instruction_by_address)
    # Re-check the BI2 DebugMonitorSize branch at the VS2002 entrypoint.
    # 0x801C7F08 copies BI2+0x00 to low-memory 0x800030E8; the entrypoint tests 2/3.
    lines.append("")
    lines.append("VS2002 BI2 DEBUG-MONITOR-SIZE HANDLER TARGETS:")
    for target in (0x801EABD0, 0x801EAD10, 0x801EB440, 0x7FE0ACD0):
        lines.append(f"TARGET 0x{target:08X}: " +
                     ("present as decoded DOL instruction" if target in instruction_by_address
                      else "not an instruction address in decoded DOL sections"))
        if target in instruction_by_address:
            at = ordered_addresses.index(target)
            starts = [a for a in ordered_addresses[max(0, at - 256):at + 1]
                      if instruction_by_address[a].mnemonic == "stwu"
                      and instruction_by_address[a].op_str.startswith("r1, -")]
            start = starts[-1] if starts else ordered_addresses[max(0, at - 16)]
            ends = [a for a in ordered_addresses[at:min(len(ordered_addresses), at + 800)]
                    if instruction_by_address[a].mnemonic == "blr"]
            end = ends[0] if ends else ordered_addresses[min(len(ordered_addresses) - 1, at + 120)]
            lines.append(f"ROUTINE CONTEXT 0x{start:08X}..0x{end:08X}:")
            for address in ordered_addresses[ordered_addresses.index(start):ordered_addresses.index(end) + 1]:
                insn = instruction_by_address[address]
                lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    # Reconstruct lis/addis + addi/ori address pairs for both candidate targets.
    for target in (0x801EABD0, 0x7FE0ACD0):
        refs = []
        for pos, insn in enumerate(all_instructions):
            if insn.mnemonic not in ("lis", "addis") or len(insn.operands) < 2:
                continue
            if insn.operands[-1].type != PPC_OP_IMM:
                continue
            high = insn.operands[-1].imm & 0xFFFF
            dest = insn.operands[0].reg
            for nxt in all_instructions[pos + 1:pos + 5]:
                ops = nxt.operands
                if len(ops) < 3 or ops[0].reg != dest or ops[1].reg != dest or ops[-1].type != PPC_OP_IMM:
                    continue
                low = ops[-1].imm
                value = (((high << 16) + low) & 0xFFFFFFFF if nxt.mnemonic == "addi"
                         else ((high << 16) | (low & 0xFFFF)) if nxt.mnemonic == "ori"
                         else None)
                if value == target:
                    refs.append((insn.address, nxt.address))
                    break
        lines.append(f"ADDRESS CONSTRUCTION FOR 0x{target:08X}: " +
                     (", ".join(f"0x{a:08X}/0x{b:08X}" for a, b in refs[:40]) or "(none)"))
        for high_addr, low_addr in refs[:12]:
            at = ordered_addresses.index(high_addr)
            lines.append(f"CONSTRUCTION CONTEXT for 0x{target:08X}:")
            for address in ordered_addresses[max(0, at - 4):at + 10]:
                insn = instruction_by_address[address]
                lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    for high_addr, low_addr in reset_address_pairs[:40]:
        lines.append(f"0x{high_addr:08X} + 0x{low_addr:08X} -> 0x811FFF00 candidate")
    if reset_address_pairs:
        lines.append("")
        lines.append("RESET FLAG ADDRESS CODE CONTEXT (±8 instructions):")
        emitted = set()
        for high_addr, low_addr in reset_address_pairs[:20]:
            for center in (high_addr, low_addr):
                ordered = sorted(instruction_by_address)
                try:
                    at = ordered.index(center)
                except ValueError:
                    continue
                for address in ordered[max(0, at - 8):at + 9]:
                    if address in emitted:
                        continue
                    emitted.add(address)
                    insn = instruction_by_address[address]
                    lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    lines.append("")
    lines.append("")
    lines.append("SAVE-REGION / STARTUP HELPER ROUTINES:")
    for target in (0x801CBcb8, 0x801CB8E4, 0x801CB8F0, 0x801C7BE4,
                   0x801C7D4C, 0x801C7D74, 0x801C9400, 0x801C9408):
        lines.append(f"TARGET 0x{target:08X}: " +
                     ("present" if target in instruction_by_address else "not decoded"))
        if target not in instruction_by_address:
            continue
        at = ordered_addresses.index(target)
        starts = [a for a in ordered_addresses[max(0, at - 256):at + 1]
                  if instruction_by_address[a].mnemonic == "stwu"
                  and instruction_by_address[a].op_str.startswith("r1, -")]
        start = starts[-1] if starts else ordered_addresses[max(0, at - 12)]
        ends = [a for a in ordered_addresses[at:min(len(ordered_addresses), at + 500)]
                if instruction_by_address[a].mnemonic == "blr"]
        end = ends[0] if ends else ordered_addresses[min(len(ordered_addresses) - 1, at + 100)]
        lines.append(f"ROUTINE CONTEXT 0x{start:08X}..0x{end:08X}:")
        for address in ordered_addresses[ordered_addresses.index(start):ordered_addresses.index(end) + 1]:
            insn = instruction_by_address[address]
            lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    lines.append("")
    lines.append("GAME RESET / SAVE-REGION ROUTINES:")
    # Include the full shutdown-manager dependency chain. These helpers are
    # called by 0x801CBA40 around its two shutdown-callback passes and the
    # final GC-AM apploader transfer.
    reset_targets = (0x801C6598, 0x801CBA40, 0x801CB724, 0x801CB72C,
                     0x801CB6D8, 0x801CB904, 0x801CB988, 0x801C744C,
                     0x801C7928, 0x801C79D4, 0x801C96C8, 0x801C97F8,
                     0x801C97C0, 0x801CA8F8, 0x801CA920, 0x801CA084,
                     0x801C9EBC, 0x801CA90C, 0x801CACC0, 0x801CAD48,
                     0x801CB9F8, 0x801C95DC, 0x801CCBF8, 0x801CC748,
                     0x801C9920, 0x801CC700, 0x801CC340, 0x8022C0D4,
                     0x8022E544, 0x8022EAA0, 0x8022E9BC,
                     0x801C6FE8, 0x801C709C, 0x801C7138, 0x801C726C,
                     0x801C872C, 0x801C897C, 0x801C8720, 0x801C7760,
                     0x801C7504, 0x801C7530, 0x801C6AAC,
                     0x8022DDE0, 0x8022DEB0, 0x8022EBF4, 0x8022D0A0,
                     0x801C7DAC, 0x801C7F08)
    for target in reset_targets:
        lines.append(f"TARGET 0x{target:08X}: " +
                     ("present" if target in instruction_by_address else "not decoded"))
        if target in instruction_by_address:
            at = ordered_addresses.index(target)
            starts = [a for a in ordered_addresses[max(0, at - 256):at + 1]
                      if instruction_by_address[a].mnemonic == "stwu"
                      and instruction_by_address[a].op_str.startswith("r1, -")]
            start = starts[-1] if starts else ordered_addresses[max(0, at - 12)]
            ends = [a for a in ordered_addresses[at:min(len(ordered_addresses), at + 800)]
                    if instruction_by_address[a].mnemonic == "blr"]
            end = ends[0] if ends else ordered_addresses[min(len(ordered_addresses) - 1, at + 120)]
            lines.append(f"ROUTINE CONTEXT 0x{start:08X}..0x{end:08X}:")
            for address in ordered_addresses[ordered_addresses.index(start):ordered_addresses.index(end) + 1]:
                insn = instruction_by_address[address]
                lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
        refs = []
        for insn in all_instructions:
            if insn.mnemonic not in ("bl", "bla"):
                continue
            if any(op.type == PPC_OP_IMM and (op.imm & 0xFFFFFFFF) == target
                   for op in insn.operands):
                refs.append(insn.address)
        lines.append("DIRECT CALLS: " +
                     (", ".join(f"0x{x:08X}" for x in refs[:100]) or "(none)"))
    lines.append(f"DI MMIO REGISTER ADDRESS PAIRS: {len(di_register_pairs)}")
    for high_addr, low_addr, effective in di_register_pairs[:100]:
        lines.append(f"0x{high_addr:08X} + 0x{low_addr:08X} -> 0x{effective:08X}")
    si_direct_accesses = []
    for pos, insn in enumerate(all_instructions):
        if insn.mnemonic not in ("lis", "addis") or len(insn.operands) < 2:
            continue
        if insn.operands[-1].type != PPC_OP_IMM or (insn.operands[-1].imm & 0xFFFF) != 0xCC00:
            continue
        base_reg = insn.operands[0].reg
        for nxt in all_instructions[pos + 1:pos + 25]:
            for op in nxt.operands:
                if op.type == 3 and op.mem.base == base_reg and 0x6400 <= op.mem.disp <= 0x6420:
                    si_direct_accesses.append((insn.address, nxt.address, op.mem.disp, nxt.mnemonic, nxt.op_str))
    if si_direct_accesses:
        lines.append("")
        lines.append(f"SI MMIO DIRECT ACCESS CANDIDATES: {len(si_direct_accesses)}")
        for high_addr, access_addr, disp, mnemonic, operands in si_direct_accesses[:160]:
            lines.append(f"0x{high_addr:08X} -> 0x{access_addr:08X}: {mnemonic} {operands} [0xCC00{disp:04X}]")
        lines.append("SI MMIO DIRECT ACCESS CONTEXT (±10 instructions):")
        emitted = set()
        ordered = sorted(instruction_by_address)
        for high_addr, access_addr, disp, mnemonic, operands in si_direct_accesses[:50]:
            try:
                at = ordered.index(access_addr)
            except ValueError:
                continue
            for address in ordered[max(0, at - 10):at + 11]:
                if address not in emitted:
                    emitted.add(address)
                    insn = instruction_by_address[address]
                    lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    if si_register_pairs:
        lines.append("")
        lines.append(f"SI MMIO REGISTER ADDRESS PAIRS: {len(si_register_pairs)}")
        for high_addr, low_addr, effective in si_register_pairs[:100]:
            lines.append(f"0x{high_addr:08X} + 0x{low_addr:08X} -> 0x{effective:08X}")
        lines.append("SI MMIO ACCESS CODE CONTEXT (±12 instructions):")
        emitted = set()
        ordered = sorted(instruction_by_address)
        for high_addr, low_addr, effective in si_register_pairs[:40]:
            for center in (high_addr, low_addr):
                try:
                    at = ordered.index(center)
                except ValueError:
                    continue
                for address in ordered[max(0, at - 12):at + 13]:
                    if address not in emitted:
                        emitted.add(address)
                        insn = instruction_by_address[address]
                        lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    if si_register_pairs:
        lines.append("")
        lines.append("SI MMIO ENCLOSING ROUTINES AND CALLERS:")
        ordered = sorted(instruction_by_address)
        emitted_starts = set()
        for high_addr, access_addr, effective in si_register_pairs:
            try:
                at = ordered.index(access_addr)
            except ValueError:
                continue
            starts = [a for a in ordered[max(0, at - 180):at + 1]
                      if instruction_by_address[a].mnemonic == "stwu"
                      and instruction_by_address[a].op_str.startswith("r1, -")]
            if not starts:
                lines.append(f"-- access 0x{access_addr:08X}: no nearby stack-frame prologue found --")
                continue
            start = starts[-1]
            if start in emitted_starts:
                continue
            emitted_starts.add(start)
            end_candidates = [a for a in ordered[ordered.index(start) + 1:
                                                    min(len(ordered), ordered.index(start) + 500)]
                              if instruction_by_address[a].mnemonic == "blr"]
            end = end_candidates[0] if end_candidates else ordered[min(len(ordered) - 1,
                                                                          ordered.index(start) + 120)]
            lines.append(f"-- routine 0x{start:08X}..0x{end:08X} (SI access near 0x{access_addr:08X}) --")
            for address in ordered[ordered.index(start):ordered.index(end) + 1]:
                insn = instruction_by_address[address]
                lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
            xrefs = [(a, op) for a, op in calls
                     if op.strip().lower() in (hex(start), f"0x{start:08x}")]
            lines.append("DIRECT CALLERS: " + (", ".join(f"0x{a:08X}" for a, _ in xrefs) or "(none found)"))
            for caller, _ in xrefs[:12]:
                try:
                    caller_at = ordered.index(caller)
                except ValueError:
                    continue
                lines.append(f"CALLER CONTEXT around 0x{caller:08X}:")
                for address in ordered[max(0, caller_at - 10):caller_at + 8]:
                    insn = instruction_by_address[address]
                    lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    # SI functions are often installed as callbacks or stored in SDK
    # dispatch tables. Search both code address construction and aligned
    # DOL words for references, not only direct branch-and-link callers.
    si_function_targets = (0x8020F33C, 0x8020F62C, 0x8020FE80,
                           0x8020FEF4, 0x8020FF08, 0x8020FF18, 0x8020FF8C)
    lines.append("")
    lines.append("SI FUNCTION POINTER / ADDRESS REFERENCES:")
    for target in si_function_targets:
        direct = [a for a, op in calls if op.strip().lower() in
                  (hex(target), f"0x{target:08x}")]
        constructed = []
        for pos, insn in enumerate(all_instructions):
            if insn.mnemonic not in ("lis", "addis") or len(insn.operands) < 2:
                continue
            if insn.operands[-1].type != PPC_OP_IMM:
                continue
            high = insn.operands[-1].imm & 0xFFFF
            base_reg = insn.operands[0].reg
            for nxt in all_instructions[pos + 1:pos + 5]:
                ops = nxt.operands
                if len(ops) < 3 or ops[1].reg != base_reg or ops[-1].type != PPC_OP_IMM:
                    continue
                low = ops[-1].imm
                if nxt.mnemonic == "addi":
                    value = (((high << 16) + low) & 0xFFFFFFFF)
                elif nxt.mnemonic == "ori":
                    value = ((high << 16) | (low & 0xFFFF))
                else:
                    continue
                if value == target:
                    constructed.append((insn.address, nxt.address))
                    break
        data_refs = []
        with args.image.open("rb") as f:
            for file_offset, address, length in sections:
                f.seek(dol_offset + file_offset)
                section_data = f.read(length)
                for pos in range(0, len(section_data) - 3, 4):
                    if struct.unpack_from(">I", section_data, pos)[0] == target:
                        data_refs.append(address + pos)
        lines.append(f"TARGET 0x{target:08X}: direct BL callers=" +
                     (", ".join(f"0x{x:08X}" for x in direct) or "(none)") +
                     "; constructed addresses=" +
                     (", ".join(f"0x{a:08X}/0x{b:08X}" for a, b in constructed[:20]) or "(none)") +
                     "; aligned data pointers=" +
                     (", ".join(f"0x{x:08X}" for x in data_refs[:40]) or "(none)"))
        for ref_addr in [x for pair in constructed[:8] for x in pair]:
            try:
                at = ordered.index(ref_addr)
            except ValueError:
                continue
            lines.append(f"ADDRESS-REFERENCE CONTEXT at 0x{ref_addr:08X}:")
            for address in ordered[max(0, at - 5):at + 8]:
                insn = instruction_by_address[address]
                lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
        for caller in direct[:20]:
            try:
                at = ordered.index(caller)
            except ValueError:
                continue
            starts = [a for a in ordered[max(0, at - 180):at + 1]
                      if instruction_by_address[a].mnemonic == "stwu"
                      and instruction_by_address[a].op_str.startswith("r1, -")]
            start = starts[-1] if starts else ordered[max(0, at - 12)]
            ends = [a for a in ordered[at:min(len(ordered), at + 500)]
                    if instruction_by_address[a].mnemonic == "blr"]
            end = ends[0] if ends else ordered[min(len(ordered) - 1, at + 80)]
            lines.append(f"CALLER ROUTINE 0x{start:08X}..0x{end:08X} for target 0x{target:08X}:")
            for address in ordered[ordered.index(start):ordered.index(end) + 1]:
                insn = instruction_by_address[address]
                lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    # Dump complete Triforce MMIO/command handlers rather than only
    # short windows. These routines touch the 0xCC006000 board register.
    board_handler_targets = (0x801C6A20, 0x801C6B30, 0x801C6FE8,
                             0x801C7138, 0x801C709C, 0x801C726C,
                             0x801C7408, 0x801C86D4, 0x801C89E4)
    lines.append("")
    lines.append("TRIFORCE MMIO / COMMAND HANDLER ROUTINES:")
    ordered = sorted(instruction_by_address)
    for target in board_handler_targets:
        if target not in instruction_by_address:
            continue
        at = ordered.index(target)
        ends = [a for a in ordered[at:min(len(ordered), at + 1200)]
                if instruction_by_address[a].mnemonic == "blr"]
        end = ends[0] if ends else ordered[min(len(ordered) - 1, at + 180)]
        direct = [a for a, op in calls if op.strip().lower() in
                  (hex(target), f"0x{target:08x}")]
        lines.append(f"-- handler 0x{target:08X}..0x{end:08X}; direct callers: " +
                     (", ".join(f"0x{x:08X}" for x in direct) or "(none found)") + " --")
        for address in ordered[at:ordered.index(end) + 1]:
            insn = instruction_by_address[address]
            lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    # Inspect the SI subsystem's small-data globals. In particular,
    # -0x16F0(r13) supplies the command word ORed with 0x00400000 by
    # the channel setup routines.
    si_sda_offsets = (-0x16F0, -0x16F8, -0x9EC, -0x9E8, -0x9E4, -0x9E0, -0x1408, -0x12B8, -0x12B4, -0x1338, -0x1334, -0xB48, -0xB54, -0xB57, -0xB58, -0xB4C, -0xB4D)
    lines.append("")
    lines.append("GAME/MENU SDA GLOBAL REFERENCES:")
    for disp in si_sda_offsets:
        refs = []
        for insn in all_instructions:
            for op in insn.operands:
                if op.type == 3 and insn.reg_name(op.mem.base) == "r13" and op.mem.disp == disp:
                    refs.append(insn)
        lines.append(f"SDA r13{disp:+#x}: {len(refs)} references")
        for insn in refs[:80]:
            lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    # Follow the object pointer stored in -0x1408(r13). Track simple
    # pointer copies and constant offsets, then report writes through it.
    lines.append("")
    lines.append("SHARED INPUT-STATE STRUCTURE FIELD WRITES:")
    structure_writes = []
    for pos, insn in enumerate(all_instructions):
        if insn.mnemonic != "lwz" or len(insn.operands) < 2:
            continue
        mem = insn.operands[-1]
        if mem.type != 3 or insn.reg_name(mem.mem.base) != "r13" or mem.mem.disp != -0x1408:
            continue
        pointer_reg = insn.operands[0].reg
        tracked = {pointer_reg: 0}
        for nxt in all_instructions[pos + 1:pos + 81]:
            ops = nxt.operands
            if nxt.mnemonic == "blr":
                break
            if nxt.mnemonic in ("mr",) and len(ops) >= 2 and ops[1].reg in tracked:
                tracked[ops[0].reg] = tracked[ops[1].reg]
            elif nxt.mnemonic == "addi" and len(ops) >= 3 and ops[1].reg in tracked and ops[-1].type == PPC_OP_IMM:
                tracked[ops[0].reg] = tracked[ops[1].reg] + ops[-1].imm
            for op in ops:
                if op.type == 3 and op.mem.base in tracked and nxt.mnemonic in (
                    "stw", "stb", "sth", "stfs", "stfd", "stmw", "stwx", "stbx", "sthx"
                ):
                    structure_writes.append((insn.address, nxt.address,
                                             tracked[op.mem.base] + op.mem.disp,
                                             nxt.mnemonic, nxt.op_str))
    for load_addr, store_addr, field_offset, mnemonic, operands in structure_writes[:200]:
        lines.append(f"base load 0x{load_addr:08X} -> field +0x{field_offset:X} at 0x{store_addr:08X}: {mnemonic} {operands}")
    # Inspect the JVS diagnostic/data area near 0x8023D768 and the
    # 4-byte constant referenced by the shared input-state initializer.
    dump_address = 0x8023D700
    dump_size = 0x300
    for file_offset, section_addr, section_len in sections:
        if section_addr <= dump_address and dump_address + dump_size <= section_addr + section_len:
            rel = dump_address - section_addr
            with args.image.open("rb") as f:
                f.seek(dol_offset + file_offset + rel)
                dump = f.read(dump_size)
            lines.append("")
            lines.append(f"JVS / INPUT INITIALIZATION DATA @ 0x{dump_address:08X}:")
            for off in range(0, len(dump), 0x10):
                chunk = dump[off:off + 0x10]
                ascii_text = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
                lines.append(f"+0x{off:03X}: " + " ".join(f"{b:02X}" for b in chunk) + f"  {ascii_text}")
            break
    # Dump the three 0x30-byte command descriptor groups used by the
    # SI setup routine at 0x802109BC, if the virtual range maps to a DOL section.
    table_address = 0x803A8B30
    table_size = 0x90
    for file_offset, section_addr, section_len in sections:
        if section_addr <= table_address and table_address + table_size <= section_addr + section_len:
            rel = table_address - section_addr
            with args.image.open("rb") as f:
                f.seek(dol_offset + file_offset + rel)
                table = f.read(table_size)
            lines.append("")
            lines.append(f"SI COMMAND DESCRIPTOR TABLE @ 0x{table_address:08X} ({len(table)} bytes):")
            for off in range(0, len(table), 0x10):
                chunk = table[off:off + 0x10]
                lines.append(f"+0x{off:02X}: " + " ".join(f"{b:02X}" for b in chunk))
            break
    lines.append("")
    if di_register_pairs:
        lines.append("")
        lines.append("DI MMIO ACCESS CODE CONTEXT (±10 instructions):")
        emitted = set()
        ordered = sorted(instruction_by_address)
        for high_addr, low_addr, effective in di_register_pairs[:30]:
            for center in (high_addr, low_addr):
                try:
                    at = ordered.index(center)
                except ValueError:
                    continue
                for address in ordered[max(0, at - 10):at + 11]:
                    if address in emitted:
                        continue
                    emitted.add(address)
                    insn = instruction_by_address[address]
                    lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    lines.append("")
    lines.append("RESET-FLAG CANDIDATE FUNCTION TRACE:")
    ordered = sorted(instruction_by_address)
    for candidate in (0x801C661C, 0x801C662C):
        if candidate not in instruction_by_address:
            lines.append(f"0x{candidate:08X}: address not decoded")
            continue
        at = ordered.index(candidate)
        # Find a nearby conventional PPC function prologue, then its return.
        starts = [a for a in ordered[max(0, at - 160):at + 1]
                  if instruction_by_address[a].mnemonic == "stwu"
                  and instruction_by_address[a].op_str.startswith("r1, -")]
        start = starts[-1] if starts else ordered[max(0, at - 40)]
        end_candidates = [a for a in ordered[at:min(len(ordered), at + 240)]
                          if instruction_by_address[a].mnemonic == "blr"]
        end = end_candidates[0] if end_candidates else ordered[min(len(ordered)-1, at + 80)]
        lines.append(f"-- candidate 0x{candidate:08X}; probable function 0x{start:08X}..0x{end:08X} --")
        for address in ordered[max(0, ordered.index(start)):ordered.index(end) + 1]:
            insn = instruction_by_address[address]
            lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
        # Static direct-call xrefs to the probable function start and candidate.
        xrefs = [(a, op) for a, op in calls
                 if op.strip() in (hex(start), hex(candidate), f"0x{start:08x}", f"0x{candidate:08x}")]
        lines.append("CALL XREFS: " + (", ".join(f"0x{a:08X}" for a, _ in xrefs) or "(none found)"))
    # Recover the complete routine containing the command-byte scanner.
    scanner_address = 0x80039C00
    ordered = sorted(instruction_by_address)
    if scanner_address in instruction_by_address:
        scanner_at = ordered.index(scanner_address)
        prologues = [a for a in ordered[max(0, scanner_at - 700):scanner_at + 1]
                     if instruction_by_address[a].mnemonic == "stwu"
                     and instruction_by_address[a].op_str.startswith("r1, -")]
        scanner_start = prologues[-1] if prologues else ordered[max(0, scanner_at - 80)]
        returns = [a for a in ordered[scanner_at:min(len(ordered), scanner_at + 1800)]
                   if instruction_by_address[a].mnemonic == "blr"]
        scanner_end = returns[0] if returns else ordered[min(len(ordered) - 1, scanner_at + 300)]
        lines.append("")
        lines.append(f"COMPLETE COMMAND-SCANNER ROUTINE 0x{scanner_start:08X}..0x{scanner_end:08X}:")
        for address in ordered[ordered.index(scanner_start):ordered.index(scanner_end) + 1]:
            insn = instruction_by_address[address]
            lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
        scanner_callers = [(a, op) for a, op in calls
                           if op.strip().lower() in (hex(scanner_start), f"0x{scanner_start:08x}")]
        lines.append("SCANNER ROUTINE DIRECT CALLERS: " +
                     (", ".join(f"0x{a:08X}" for a, _ in scanner_callers) or "(none found)"))
        for caller, _ in scanner_callers[:20]:
            at = ordered.index(caller)
            lines.append(f"SCANNER CALLER CONTEXT at 0x{caller:08X}:")
            for address in ordered[max(0, at - 12):at + 8]:
                insn = instruction_by_address[address]
                lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    # Follow the functions feeding the command scanner's input/state path.
    scanner_dependencies = (0x80193E10, 0x8001028C, 0x80031524,
                            0x8005F6B4, 0x8006A4E8, 0x80148A38, 0x801B031C)
    lines.append("")
    lines.append("COMMAND-SCANNER INPUT / STATE DEPENDENCIES:")
    ordered = sorted(instruction_by_address)
    for target in scanner_dependencies:
        if target not in instruction_by_address:
            lines.append(f"-- dependency 0x{target:08X}: target not decoded --")
            continue
        at = ordered.index(target)
        prologues = [a for a in ordered[max(0, at - 180):at + 1]
                     if instruction_by_address[a].mnemonic == "stwu"
                     and instruction_by_address[a].op_str.startswith("r1, -")]
        start = prologues[-1] if prologues and prologues[-1] >= target - 0x300 else target
        returns = [a for a in ordered[at:min(len(ordered), at + 1000)]
                   if instruction_by_address[a].mnemonic == "blr"]
        end = returns[0] if returns else ordered[min(len(ordered) - 1, at + 160)]
        callers = [a for a, op in calls
                   if op.strip().lower() in (hex(target), f"0x{target:08x}")]
        lines.append(f"-- dependency 0x{target:08X}, routine 0x{start:08X}..0x{end:08X}; callers: " +
                     (", ".join(f"0x{x:08X}" for x in callers[:30]) or "(none found)") + " --")
        for address in ordered[ordered.index(start):ordered.index(end) + 1]:
            insn = instruction_by_address[address]
            lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    lines.append("")
    lines.append("TARGETED CODE WINDOWS:")
    for center in (0x800546EC, 0x8005C310, 0x8000FEB8, 0x801DC760, 0x80039C00, 0x80039D00, 0x801C6A20, 0x801C6B30, 0x801C7408, 0x801C744C, 0x801C897C, 0x8020FF18, 0x802109BC, 0x80210A70, 0x801CEA2C, 0x801CEAEC, 0x801CECBC, 0x801CF12C, 0x801CF130, 0x80210160, 0x802102B0, 0x802106B4, 0x80210878, 0x801CA944, 0x801CF8D0, 0x801BBB90, 0x801BBB84, 0x801BBD0C, 0x801BFA3C, 0x801BF8A4, 0x801BF01C, 0x801BF084, 0x801BFC20, 0x8003ECC0, 0x8003EC98, 0x8003ED10, 0x8005C074, 0x8005C000, 0x801C8E28, 0x801C5E7C, 0x801C5DF8, 0x801C5D00, 0x801C5F34, 0x801C5FAC, 0x801C6014, 0x801C6058, 0x801C6080, 0x80231BA8, 0x80231934, 0x801F0824, 0x801C8E00, 0x801C8F00, 0x8022D5C4, 0x8022D5E8, 0x801C6A60, 0x801C6AB4, 0x801C6AC0, 0x801C6B00, 0x800091E0, 0x80009238, 0x800092A8, 0x80009354, 0x8001AE04, 0x8001AE34, 0x80039B00, 0x80039B40, 0x80039C00, 0x80193E10, 0x8001028C, 0x80031524, 0x8005F6B4, 0x8006A4E8, 0x80148A38, 0x801B031C, 0x80039D40, 0x80039F00, 0x80039FBC, 0x8003A02C, 0x80039E94, 0x8005B86C, 0x801C6A24, 0x801C709C, 0x801C7138, 0x801C6FE8, 0x801C726C, 0x801C7450, 0x801C7928, 0x801CB7E4, 0x801CB864, 0x8022DDE0, 0x80226CD0):
        if center not in instruction_by_address:
            continue
        at = ordered.index(center)
        lines.append(f"-- around 0x{center:08X} --")
        for address in ordered[max(0, at - 12):at + 101]:
            insn = instruction_by_address[address]
            lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    target_hits = [hit for hit in all_hits if any(value in (0x910, 0x2440, 0xFF00, 0x811FFF00) for value in hit[3])]
    lines.append("")
    lines.append(f"TARGETED RESET/DI IMMEDIATE HITS: {len(target_hits)}")
    for addr, mnemonic, operands, matched in target_hits[:200]:
        values = ",".join(f"0x{x:X}" for x in matched)
        lines.append(f"0x{addr:08X}: {mnemonic} {operands} [imm {values}]")
    lines.append("")
    lines.append(f"INTERESTING IMMEDIATE HITS: {len(all_hits)}")
    if all_hits:
        for addr, mnemonic, operands, matched in all_hits[:160]:
            values = ",".join(f"0x{x:X}" for x in matched)
            lines.append(f"0x{addr:08X}: {mnemonic} {operands} [imm {values}]")
    else:
        lines.append("(none)")
    lines.append("")

    with args.image.open("rb") as f:
        f.seek(dol_offset)
        dol_size = max(o + n for o, _, n in sections)
        dol = f.read(dol_size)
    strings = []
    for match in re.finditer(rb"[\x20-\x7e]{6,}", dol):
        value = match.group().decode("ascii", "replace")
        lower = value.lower()
        if any(term in lower for term in STRING_TERMS):
            strings.append((match.start(), value[:100]))
    # Locate likely GC-AM/JVS transaction setup sequences. The known probe
    # sends command 0x70 with subcommand 0x40, then JVS SwitchInput 0x20.
    # This is a heuristic only: candidates require both constants and a call
    # in a short instruction window; they are not assigned semantic meaning.
    jvs_command_candidates = []
    for pos, insn in enumerate(all_instructions):
        if insn.mnemonic != "li" or len(insn.operands) < 2:
            continue
        if insn.operands[-1].type != PPC_OP_IMM or (insn.operands[-1].imm & 0xFFFF) != 0x70:
            continue
        window = all_instructions[pos:min(len(all_instructions), pos + 24)]
        has_40 = any(x.mnemonic == "li" and len(x.operands) >= 2
                     and x.operands[-1].type == PPC_OP_IMM
                     and (x.operands[-1].imm & 0xFFFF) == 0x40 for x in window)
        has_call = any(x.mnemonic in ("bl", "bla") for x in window)
        if has_40 and has_call:
            jvs_command_candidates.append(insn.address)
    lines.append("")
    lines.append(f"GC-AM/JVS 0x70 + 0x40 CALL-SEQUENCE CANDIDATES: {len(jvs_command_candidates)}")
    emitted = set()
    ordered = sorted(instruction_by_address)
    for center in jvs_command_candidates[:80]:
        at = ordered.index(center)
        lines.append(f"-- candidate around 0x{center:08X} --")
        for address in ordered[max(0, at - 8):at + 25]:
            if address not in emitted:
                emitted.add(address)
                insn = instruction_by_address[address]
                lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    lines.append("")
    lines.append("TEST-MENU / JVS INPUT INVESTIGATION")
    lines.append("Immediate-mask candidates (inspect surrounding function before assigning meaning):")
    mask_hits = []
    for insn in all_instructions:
        immediates = [op.imm & 0xFFFFFFFF for op in insn.operands if op.type == PPC_OP_IMM]
        if any(value in (0x1000, 0x0800, 0x80, 0x40) for value in immediates):
            mask_hits.append(insn)
    lines.append(f"BUTTON-MASK IMMEDIATE HITS: {len(mask_hits)}")
    for insn in mask_hits[:300]:
        lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")

    # The test-menu text is in the DOL's read-only data section. Resolve its
    # virtual addresses from the section map and report direct PPC references.
    menu_strings = (
        (0x23A768, "JVS I/O board is not connected to main board."),
        (0x23A7A4, "JVS I/O board does not fulfill the game spec."),
        (0x26A3F8, "VIRTUA STRIKER 2002 TEST MENU"),
        (0x26A418, "INPUT TEST"),
        (0x26A424, "OUTPUT TEST"),
        (0x26A464, "SELECT WITH SERVICE BUTTON"),
        (0x26A480, "AND PRESS TEST BUTTON"),
        (0x26AB68, "PRESS TEST BUTTON TO CONTINUE"),
        (0x26B014, "PRESS TEST BUTTON TO EXIT"),
        (0x26B744, "PRESS TEST AND SERVICE BUTTON TO EXIT"),
    )
    lines.append("")
    lines.append("TEST-MENU STRING REFERENCES:")
    string_refs = set()
    menu_pointer_refs = set()
    for dol_file_offset, label in menu_strings:
        for section_file, section_addr, section_len in sections:
            if section_file <= dol_file_offset < section_file + section_len:
                string_addr = section_addr + (dol_file_offset - section_file)
                break
        else:
            continue
        hits = []
        # PPC small-data relocations commonly use either:
        #   lis rN, high16(addr); ori/addi rN, rN, low16(addr)
        # or the adjusted-high/signed-low form:
        #   lis rN, (addr + 0x8000) >> 16; addi rM, rN, sign16(addr)
        # Account for both forms; the previous scan missed strings whose low
        # half had bit 15 set (e.g. 0x8026D3F8 -> lis 0x8027, addi -0x2C08).
        high_unsigned = (string_addr >> 16) & 0xFFFF
        low_unsigned = string_addr & 0xFFFF
        high_adjusted = ((string_addr + 0x8000) >> 16) & 0xFFFF
        low_signed = low_unsigned if low_unsigned < 0x8000 else low_unsigned - 0x10000
        for pos, insn in enumerate(all_instructions):
            if insn.mnemonic not in ("lis", "addis"):
                continue
            ops = insn.operands
            if len(ops) < 2 or ops[-1].type != PPC_OP_IMM:
                continue
            high = ops[-1].imm & 0xFFFF
            if high not in (high_unsigned, high_adjusted):
                continue
            dest = ops[0].reg
            for nxt in all_instructions[max(0, pos+1):pos+5]:
                nops = nxt.operands
                if len(nops) < 3 or nops[-1].type != PPC_OP_IMM or nops[1].reg != dest:
                    continue
                low = nops[-1].imm
                matches_unsigned = (nxt.mnemonic in ("ori", "addi") and (low & 0xFFFF) == low_unsigned)
                matches_adjusted = (nxt.mnemonic == "addi" and low == low_signed)
                if matches_unsigned or matches_adjusted:
                    hits.append((insn.address, nxt.address))
                    string_refs.add(insn.address)
                    string_refs.add(nxt.address)
                    break
        data_refs = []
        with args.image.open("rb") as f:
            for section_file, section_addr, section_len in sections:
                f.seek(dol_offset + section_file)
                section_data = f.read(section_len)
                for pos in range(0, len(section_data) - 3, 4):
                    if struct.unpack_from(">I", section_data, pos)[0] == string_addr:
                        data_refs.append(section_addr + pos)
        menu_pointer_refs.update(data_refs)
        lines.append(f"{label} @ 0x{string_addr:08X}: " +
                     (", ".join(f"0x{a:08X}/0x{b:08X}" for a,b in hits[:12]) or "(no direct lis+addi reference found)") +
                     "; pointer-table refs: " +
                     (", ".join(f"0x{x:08X}" for x in data_refs[:24]) or "(none)"))
    # Follow the menu string pointer table back into code. These table
    # entries are often referenced by a base pointer/index rather than by
    # loading each string address directly.
    lines.append("")
    lines.append("TEST MENU POINTER-TABLE CODE REFERENCES:")
    menu_pointer_refs = set(sorted(menu_pointer_refs)[:40])
    constructed_refs = {target: [] for target in menu_pointer_refs}
    for pos, insn in enumerate(all_instructions):
        if insn.mnemonic not in ("lis", "addis") or len(insn.operands) < 2:
            continue
        if insn.operands[-1].type != PPC_OP_IMM:
            continue
        high = insn.operands[-1].imm & 0xFFFF
        base_reg = insn.operands[0].reg
        for nxt in all_instructions[pos + 1:pos + 5]:
            ops = nxt.operands
            if len(ops) < 3 or ops[1].reg != base_reg or ops[-1].type != PPC_OP_IMM:
                continue
            low = ops[-1].imm
            if nxt.mnemonic == "addi":
                value = ((high << 16) + low) & 0xFFFFFFFF
            elif nxt.mnemonic == "ori":
                value = (high << 16) | (low & 0xFFFF)
            else:
                continue
            if value in constructed_refs:
                constructed_refs[value].append((insn.address, nxt.address))
                break
    for target in sorted(menu_pointer_refs):
        refs = constructed_refs.get(target, [])
        lines.append(f"TABLE ENTRY 0x{target:08X}: " +
                     (", ".join(f"0x{a:08X}/0x{b:08X}" for a, b in refs[:20]) or "(no direct code address construction found)"))
        for high_addr, low_addr in refs[:8]:
            at = ordered.index(high_addr)
            lines.append(f"TABLE XREF CONTEXT at 0x{high_addr:08X}:")
            for address in ordered[max(0, at - 5):at + 10]:
                insn = instruction_by_address[address]
                lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    # Search all PPC address constructions in the broader test-menu
    # data region, including object/table bases that are not individual
    # string-pointer entries.
    lines.append("")
    lines.append("TEST MENU DATA-REGION ADDRESS REFERENCES (0x8026D000-0x8026E800):")
    region_refs = []
    for pos, insn in enumerate(all_instructions):
        if insn.mnemonic not in ("lis", "addis") or len(insn.operands) < 2:
            continue
        if insn.operands[-1].type != PPC_OP_IMM:
            continue
        high = insn.operands[-1].imm & 0xFFFF
        base_reg = insn.operands[0].reg
        for nxt in all_instructions[pos + 1:pos + 5]:
            ops = nxt.operands
            if len(ops) < 3 or ops[1].reg != base_reg or ops[-1].type != PPC_OP_IMM:
                continue
            low = ops[-1].imm
            if nxt.mnemonic == "addi":
                value = ((high << 16) + low) & 0xFFFFFFFF
            elif nxt.mnemonic == "ori":
                value = (high << 16) | (low & 0xFFFF)
            else:
                continue
            if 0x8026D000 <= value < 0x8026E800:
                region_refs.append((value, insn.address, nxt.address))
                break
    for value, high_addr, low_addr in region_refs[:160]:
        lines.append(f"0x{value:08X} constructed at 0x{high_addr:08X}/0x{low_addr:08X}")
        at = ordered.index(high_addr)
        for address in ordered[max(0, at - 4):at + 8]:
            insn = instruction_by_address[address]
            lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    # Search data sections for pointers to the test-menu descriptor entries.
    menu_roots = set(menu_pointer_refs) | {0x8026D4A0}
    menu_root_refs = {root: [] for root in menu_roots}
    for file_offset, section_addr, section_len in sections:
        with args.image.open("rb") as f:
            f.seek(dol_offset + file_offset)
            section_data = f.read(section_len)
        for pos in range(0, len(section_data) - 3, 4):
            value = struct.unpack_from(">I", section_data, pos)[0]
            if value in menu_root_refs:
                menu_root_refs[value].append(section_addr + pos)
    lines.append("")
    lines.append("TEST MENU TABLE POINTERS REFERENCED FROM OTHER DATA:")
    for root, refs in sorted(menu_root_refs.items()):
        if refs:
            lines.append(f"0x{root:08X} stored at: " + ", ".join(f"0x{x:08X}" for x in refs[:40]))
    # Dump the likely menu state dispatch table and the menu-data
    # header immediately preceding the string records.
    for table_address, table_size, label in (
        (0x8026D38C, 0x70, "TEST MENU STATE DISPATCH TABLE"),
        (0x8026D49C, 0x80, "TEST MENU DATA HEADER / RECORDS"),
        (0x8026DB88, 0x80, "TEST MENU CONTINUE/EXIT DATA"),
    ):
        for file_offset, section_addr, section_len in sections:
            if section_addr <= table_address and table_address + table_size <= section_addr + section_len:
                rel = table_address - section_addr
                with args.image.open("rb") as f:
                    f.seek(dol_offset + file_offset + rel)
                    table = f.read(table_size)
                lines.append("")
                lines.append(f"{label} @ 0x{table_address:08X}:")
                for off in range(0, len(table), 0x10):
                    chunk = table[off:off + 0x10]
                    lines.append(f"+0x{off:02X}: " + " ".join(f"{b:02X}" for b in chunk))
                break
    # Decode the state-handler pointer table and dump each handler.
    # The table begins immediately before the TEST MENU title string.
    state_table_address = 0x8026D38C
    state_table_size = 0x70
    state_table = b""
    for file_offset, section_addr, section_len in sections:
        if section_addr <= state_table_address and state_table_address + state_table_size <= section_addr + section_len:
            rel = state_table_address - section_addr
            with args.image.open("rb") as f:
                f.seek(dol_offset + file_offset + rel)
                state_table = f.read(state_table_size)
            break
    if state_table:
        lines.append("")
        lines.append("TEST MENU STATE HANDLER FUNCTIONS:")
        ordered = sorted(instruction_by_address)
        for index in range(0, min(0x64, len(state_table)), 4):
            target = struct.unpack_from(">I", state_table, index)[0]
            if target not in instruction_by_address:
                continue
            at = ordered.index(target)
            ends = [a for a in ordered[at:min(len(ordered), at + 400)]
                    if instruction_by_address[a].mnemonic == "blr"]
            end = ends[0] if ends else ordered[min(len(ordered) - 1, at + 120)]
            lines.append(f"-- state {index // 4}: handler 0x{target:08X}, end 0x{end:08X} --")
            for address in ordered[at:ordered.index(end) + 1]:
                insn = instruction_by_address[address]
                lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
                immediates = [op.imm & 0xFFFFFFFF for op in insn.operands if op.type == PPC_OP_IMM]
                if insn.mnemonic in ("andi.", "andis.", "ori", "oris", "rlwinm", "rlwinm.", "rlwimi") and any(v in (0x80, 0x40, 0x8000, 0x4000, 0x800, 0x1000) for v in immediates):
                    lines.append("    ** BUTTON-MASK CANDIDATE **")
    # Resolve references to candidate menu-state handler functions.
    menu_handler_targets = (0x801BFA3C, 0x801BBB90, 0x801BF8A4,
                            0x801BF01C, 0x801BFC20)
    lines.append("")
    lines.append("MENU STATE HANDLER XREFS:")
    for target in menu_handler_targets:
        direct = [a for a, op in calls if op.strip().lower() in
                  (hex(target), f"0x{target:08x}")]
        data_refs = []
        with args.image.open("rb") as f:
            for file_offset, section_addr, section_len in sections:
                f.seek(dol_offset + file_offset)
                section_data = f.read(section_len)
                for pos in range(0, len(section_data) - 3, 4):
                    if struct.unpack_from(">I", section_data, pos)[0] == target:
                        data_refs.append(section_addr + pos)
        lines.append(f"0x{target:08X}: direct callers=" +
                     (", ".join(f"0x{x:08X}" for x in direct) or "(none)") +
                     "; function-pointer/data refs=" +
                     (", ".join(f"0x{x:08X}" for x in data_refs[:40]) or "(none)"))
    # Search all PPC address constructions in the JVS diagnostic/game-ID
    # resource block. This catches code that references the block base and
    # then selects a message by offset rather than loading a string pointer.
    lines.append("")
    lines.append("JVS DIAGNOSTIC / GAME-ID DATA-REGION ADDRESS REFERENCES (0x8023D700-0x8023DA00):")
    jvs_region_refs = []
    for pos, insn in enumerate(all_instructions):
        if insn.mnemonic not in ("lis", "addis") or len(insn.operands) < 2:
            continue
        if insn.operands[-1].type != PPC_OP_IMM:
            continue
        high = insn.operands[-1].imm & 0xFFFF
        base_reg = insn.operands[0].reg
        for nxt in all_instructions[pos + 1:pos + 5]:
            ops = nxt.operands
            if len(ops) < 3 or ops[1].reg != base_reg or ops[-1].type != PPC_OP_IMM:
                continue
            low = ops[-1].imm
            if nxt.mnemonic == "addi":
                value = ((high << 16) + low) & 0xFFFFFFFF
            elif nxt.mnemonic == "ori":
                value = (high << 16) | (low & 0xFFFF)
            else:
                continue
            if 0x8023D700 <= value < 0x8023DA00:
                jvs_region_refs.append((value, insn.address, nxt.address))
                break
    for value, high_addr, low_addr in jvs_region_refs[:160]:
        lines.append(f"0x{value:08X} constructed at 0x{high_addr:08X}/0x{low_addr:08X}")
        at = ordered.index(high_addr)
        for address in ordered[max(0, at - 4):at + 8]:
            insn = instruction_by_address[address]
            lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    # Search loaded DOL sections for known GC-AM/JVS packet byte patterns.
    jvs_patterns = (
        (b"\x70\x40", "GC-AM command/subcommand 70 40"),
        (b"\xE0\x01\x04\x20\x01\x02\x28", "JVS SwitchInput request"),
        (b"\xE0\xFF\x03\xF1\x01\xF4", "JVS SetAddress broadcast"),
        (b"\x20\x01\x02", "JVS SwitchInput command body"),
        (bytes.fromhex("20 01 02 21 02 04 39 22 05 03 15 23 03 05 12 24 02 02 30 25 05 01 11"), "JVS input command descriptor sequence"),
    )
    lines.append("")
    lines.append("RAW GC-AM / JVS PACKET BYTE-PATTERN SCAN:")
    for pattern, label in jvs_patterns:
        hits = []
        for file_offset, section_addr, section_len in sections:
            with args.image.open("rb") as f:
                f.seek(dol_offset + file_offset)
                section_data = f.read(section_len)
            start = 0
            while True:
                pos = section_data.find(pattern, start)
                if pos < 0:
                    break
                hits.append(section_addr + pos)
                start = pos + 1
        lines.append(f"{label} ({pattern.hex(' ').upper()}): " +
                     (", ".join(f"0x{x:08X}" for x in hits[:80]) or "(no occurrences in loaded sections)") +
                     (f" [total {len(hits)}]" if len(hits) > 80 else ""))
        for hit in hits[:12]:
            for file_offset, section_addr, section_len in sections:
                if section_addr <= hit < section_addr + section_len:
                    rel = hit - section_addr
                    with args.image.open("rb") as f:
                        f.seek(dol_offset + file_offset + max(0, rel - 8))
                        sample = f.read(min(32, section_len - max(0, rel - 8)))
                    lines.append(f"  context @ 0x{hit:08X}: {sample.hex(' ').upper()}")
                    break
    # Trace the JVS input command descriptor block discovered in the
    # loaded DOL and locate code/data references to its address range.
    lines.append("")
    lines.append("JVS INPUT COMMAND TABLE ADDRESS REFERENCES (0x802C6000-0x802C6300):")
    jvs_table_refs = []
    for pos, insn in enumerate(all_instructions):
        if insn.mnemonic not in ("lis", "addis") or len(insn.operands) < 2:
            continue
        if insn.operands[-1].type != PPC_OP_IMM:
            continue
        high = insn.operands[-1].imm & 0xFFFF
        base_reg = insn.operands[0].reg
        for nxt in all_instructions[pos + 1:pos + 5]:
            ops = nxt.operands
            if len(ops) < 3 or ops[1].reg != base_reg or ops[-1].type != PPC_OP_IMM:
                continue
            low = ops[-1].imm
            if nxt.mnemonic == "addi":
                value = ((high << 16) + low) & 0xFFFFFFFF
            elif nxt.mnemonic == "ori":
                value = (high << 16) | (low & 0xFFFF)
            else:
                continue
            if 0x802C6000 <= value < 0x802C6300:
                jvs_table_refs.append((value, insn.address, nxt.address))
                break
    for value, high_addr, low_addr in jvs_table_refs[:160]:
        lines.append(f"0x{value:08X} constructed at 0x{high_addr:08X}/0x{low_addr:08X}")
        at = ordered.index(high_addr)
        for address in ordered[max(0, at - 4):at + 8]:
            insn = instruction_by_address[address]
            lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    jvs_table_roots = (0x802C6100, 0x802C6160, 0x802C616C, 0x802C616D)
    for root in jvs_table_roots:
        refs = []
        for file_offset, section_addr, section_len in sections:
            with args.image.open("rb") as f:
                f.seek(dol_offset + file_offset)
                section_data = f.read(section_len)
            for pos in range(0, len(section_data) - 3, 4):
                if struct.unpack_from(">I", section_data, pos)[0] == root:
                    refs.append(section_addr + pos)
        lines.append(f"DATA POINTERS TO 0x{root:08X}: " +
                     (", ".join(f"0x{x:08X}" for x in refs[:40]) or "(none)"))
    jvs_dump_address = 0x802C6100
    jvs_dump_size = 0x200
    for file_offset, section_addr, section_len in sections:
        if section_addr <= jvs_dump_address and jvs_dump_address + jvs_dump_size <= section_addr + section_len:
            rel = jvs_dump_address - section_addr
            with args.image.open("rb") as f:
                f.seek(dol_offset + file_offset + rel)
                dump = f.read(jvs_dump_size)
            lines.append("")
            lines.append(f"JVS INPUT COMMAND TABLE DATA @ 0x{jvs_dump_address:08X}:")
            for off in range(0, len(dump), 0x10):
                chunk = dump[off:off + 0x10]
                ascii_text = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
                lines.append(f"+0x{off:03X}: " + " ".join(f"{b:02X}" for b in chunk) + f"  {ascii_text}")
            break
    # Dump the contiguous test-menu descriptor/string pointer area.
    table_address = 0x8026D4A0
    table_size = 0x200
    for file_offset, section_addr, section_len in sections:
        if section_addr <= table_address and table_address + table_size <= section_addr + section_len:
            rel = table_address - section_addr
            with args.image.open("rb") as f:
                f.seek(dol_offset + file_offset + rel)
                table = f.read(table_size)
            lines.append("")
            lines.append(f"TEST MENU POINTER AREA @ 0x{table_address:08X}:")
            for off in range(0, len(table), 0x10):
                chunk = table[off:off + 0x10]
                lines.append(f"+0x{off:03X}: " + " ".join(f"{b:02X}" for b in chunk))
            break
    # Report context around logical mask-building instructions. In PPC, ORIS
    # shifts the 16-bit immediate into the upper half, so 0x0800/0x1000
    # may appear as ORIS immediates rather than low-half AND masks.
    logical_mask_candidates = [
        insn for insn in all_instructions
        if insn.mnemonic in ("ori", "oris", "andi.", "andis.")
        and any((op.imm & 0xFFFF) in (0x0800, 0x1000) for op in insn.operands
                if op.type == PPC_OP_IMM)
    ]
    lines.append("")
    lines.append(f"LOGICAL TEST/SERVICE MASK CANDIDATES: {len(logical_mask_candidates)}")
    if logical_mask_candidates:
        emitted = set()
        for center_insn in logical_mask_candidates[:80]:
            at = ordered_addresses.index(center_insn.address)
            for address in ordered_addresses[max(0, at-20):at+21]:
                if address not in emitted:
                    emitted.add(address)
                    insn = instruction_by_address[address]
                    lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")

    if string_refs:
        lines.append("")
        lines.append("CODE AROUND TEST-MENU STRING REFERENCES (±12 instructions):")
        emitted = set()
        for center in sorted(string_refs):
            at = ordered_addresses.index(center)
            for address in ordered_addresses[max(0, at-12):at+13]:
                if address not in emitted:
                    emitted.add(address)
                    insn = instruction_by_address[address]
                    lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")

    # Trace the actual JVS command-table consumers discovered in the DOL.
    # These are data-backed references to the descriptor block containing
    # the JVS 0x20 SwitchInput request, not guesses based on immediate masks.
    lines.append("")
    lines.append("JVS COMMAND-TABLE CONSUMER ROUTINES:")
    jvs_consumer_targets = (0x80054620, 0x8005BAB8, 0x8022E498, 0x800E8B3C, 0x800EA1E8, 0x800F8E10,
                            0x801AA124, 0x801AAF6C, 0x801AC530,
                            0x8005471C, 0x80233A5C, 0x80233BE4,
                            0x801BFB44, 0x80054C70, 0x800556E4,
                            0x8022A760, 0x8022A770, 0x800577CC,
                            0x8005C270, 0x8005C310, 0x8005BF08, 0x8005ED8C, 0x800541E8, 0x801BFB30, 0x80003270,
                            0x80003140, 0x800C0610, 0x801C6598,
                            0x801C55C4, 0x801C6100, 0x801CE034, 0x801C7F08, 0x801CDFA0, 0x80003100, 0x80003294, 0x8005BED8, 0x801CB8E4, 0x801CBA40, 0x801CB6D8, 0x801C97C0, 0x801CB72C)
    for target in jvs_consumer_targets:
        if target not in instruction_by_address:
            lines.append(f"-- target 0x{target:08X}: not decoded --")
            continue
        at = ordered.index(target)
        starts = [a for a in ordered[max(0, at - 500):at + 1]
                  if instruction_by_address[a].mnemonic == "stwu"
                  and instruction_by_address[a].op_str.startswith("r1, -")]
        start = starts[-1] if starts else ordered[max(0, at - 24)]
        ends = [a for a in ordered[at:min(len(ordered), at + 1400)]
                if instruction_by_address[a].mnemonic == "blr"]
        end = ends[0] if ends else ordered[min(len(ordered) - 1, at + 220)]
        callers = [a for a, op in calls
                   if op.strip().lower() in (hex(start), f"0x{start:08x}",
                                              hex(target), f"0x{target:08x}")]
        lines.append(f"-- target 0x{target:08X}; routine 0x{start:08X}..0x{end:08X}; callers: " +
                     (", ".join(f"0x{x:08X}" for x in callers[:30]) or "(no direct BL callers)") + " --")
        for address in ordered[ordered.index(start):ordered.index(end) + 1]:
            insn = instruction_by_address[address]
            lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")

    # Trace code references to the two global structures read by the
    # Virtua Striker INPUT TEST page. The first is used as a table base;
    # the second is indexed in 0x48-byte records.
    lines.append("")
    lines.append("INPUT-TEST GLOBAL STRUCTURE REFERENCES (0x804237D0-0x80423900):")
    input_global_refs = []
    for pos, insn in enumerate(all_instructions):
        if insn.mnemonic not in ("lis", "addis") or len(insn.operands) < 2:
            continue
        if insn.operands[-1].type != PPC_OP_IMM:
            continue
        high = insn.operands[-1].imm & 0xFFFF
        if high not in (0x8042, 0x8043):
            continue
        base_reg = insn.operands[0].reg
        for nxt in all_instructions[pos + 1:pos + 12]:
            ops = nxt.operands
            if (nxt.mnemonic not in ("addi", "ori") or len(ops) < 3
                    or ops[1].reg != base_reg or ops[-1].type != PPC_OP_IMM):
                continue
            low = ops[-1].imm
            value = (((high << 16) + low) & 0xFFFFFFFF if nxt.mnemonic == "addi"
                     else ((high << 16) | (low & 0xFFFF)))
            if 0x80423700 <= value < 0x80423900:
                input_global_refs.append((value, insn.address, nxt.address))
                break
    global_ref_groups = {}
    for value, high_addr, low_addr in input_global_refs:
        at = ordered.index(high_addr)
        starts = [addr for addr in ordered[max(0, at - 500):at + 1]
                  if instruction_by_address[addr].mnemonic == "stwu"
                  and instruction_by_address[addr].op_str.startswith("r1, -")]
        start = starts[-1] if starts else ordered[max(0, at - 20)]
        ends = [addr for addr in ordered[at:min(len(ordered), at + 1400)]
                if instruction_by_address[addr].mnemonic == "blr"]
        end = ends[0] if ends else ordered[min(len(ordered) - 1, at + 220)]
        key = (value, start, end)
        global_ref_groups.setdefault(key, []).append((high_addr, low_addr))
    for (value, start, end), refs in global_ref_groups.items():
        callers = [addr for addr, op in calls
                   if op.strip().lower() in (hex(start), f"0x{start:08x}")]
        sites = ", ".join(f"0x{hi:08X}/0x{lo:08X}" for hi, lo in refs[:12])
        lines.append(f"-- global 0x{value:08X}; routine 0x{start:08X}..0x{end:08X}; refs: {sites}; callers: " +
                     (", ".join(f"0x{x:08X}" for x in callers[:20]) or "(none found)") + " --")
        for address in ordered[ordered.index(start):ordered.index(end) + 1]:
            insn = instruction_by_address[address]
            lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")

    lines.append("")
    lines.append("JVS / CABINET INPUT HANDLER CALL-SITE CONTEXTS:")
    handler_targets = (0x801BADA8, 0x801BFB44, 0x8005471C, 0x80233A5C, 0x80233BE4)
    handler_callers = (0x8003E5A4, 0x80057064, 0x8005A9B0, 0x800F8BC8,
                       0x80054CA0, 0x8005571C, 0x8005C270,
                       0x80054C70, 0x800556E4, 0x800577CC,
                       0x8005C110, 0x8005C268, 0x8005C270, 0x8005C310,
                       0x80003270, 0x800C0610, 0x801C6598)
    for target in handler_targets:
        lines.append(f"-- direct callers of 0x{target:08X} --")
        sites = [addr for addr, op in calls
                 if op.strip().lower() in (hex(target), f"0x{target:08x}")]
        for site in sites:
            at = ordered.index(site)
            lo = max(0, at - 28)
            hi = min(len(ordered), at + 29)
            lines.append(f"CALL SITE 0x{site:08X}:")
            for address in ordered[lo:hi]:
                insn = instruction_by_address[address]
                lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")
    for site in handler_callers:
        if site not in instruction_by_address:
            continue
        at = ordered.index(site)
        lines.append(f"-- caller context at 0x{site:08X} --")
        for address in ordered[max(0, at - 28):min(len(ordered), at + 29)]:
            insn = instruction_by_address[address]
            lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")

    lines.append("")
    lines.append("INDIRECT FUNCTION-POINTER REFERENCES:")
    pointer_targets = (0x801BFB44, 0x801BADA8, 0x8005471C, 0x80233A5C, 0x80233BE4, 0x801CB72C, 0x801CB8E4, 0x801CBA40)
    for target in pointer_targets:
        refs = []
        for file_offset, address, length in sections:
            with args.image.open("rb") as f:
                f.seek(dol_offset + file_offset)
                blob = f.read(length)
            for off in range(0, len(blob) - 3, 4):
                if struct.unpack_from(">I", blob, off)[0] == target:
                    refs.append((file_offset + off, address + off))
        lines.append(f"-- pointer 0x{target:08X}: " +
                     (", ".join(f"file+0x{fo:X}/0x{va:08X}" for fo, va in refs[:40]) or "(no aligned data references)") + " --")

    lines.append(f"SELECTED DOL STRINGS: {len(strings)}")
    for offset, value in strings[:100]:
        lines.append(f"file+0x{offset:X}: {value}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
