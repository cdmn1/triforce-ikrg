#!/usr/bin/env python3
"""Read-only inventory and descrambled PowerPC analysis of a Triforce IPL ROM.

Only metadata, printable strings, hashes, and candidate disassembly are emitted.
The IPL payload itself is never copied into the workflow artifact.
"""
import argparse
import hashlib
import math
import re
import struct
import zlib
from collections import Counter
from pathlib import Path
from capstone import Cs, CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN

INTERESTING = (0x7FE0ACD0, 0x7FE00000, 0x80000000, 0x80003100,
               0x80005418, 0x811FFF00, 0x81200000, 0x81300000,
               0xCC006000, 0xCC006008, 0xCC00600C, 0xCC006010)

def descramble(data, start, size):
    """Port of Dolphin CEXIIPL::Descrambler (Segher bootrom descrambler)."""
    acc = 0
    nacc = 0
    t = 0x2953
    u = 0xD9C2
    v = 0x3FF1
    x = 1
    out = 0
    for _ in range(size * 8):
        t0 = t & 1
        t1 = (t >> 1) & 1
        u0 = u & 1
        u1 = (u >> 1) & 1
        v0 = v & 1
        x ^= t1 ^ v0
        x ^= (u0 | u1)
        x ^= (t0 ^ u1 ^ v0) & (t0 ^ u0)
        if t0 == u0:
            v >>= 1
            if v0:
                v ^= 0xB3D0
        if t0 == 0:
            u >>= 1
            if u0:
                u ^= 0xFB10
        t >>= 1
        if t0:
            t ^= 0xA740
        nacc += 1
        acc = ((2 * acc) + x) & 0xFF
        if nacc == 8:
            data[start + out] ^= acc
            out += 1
            nacc = 0

def entropy(chunk):
    counts = Counter(chunk)
    return -sum((n / len(chunk)) * math.log2(n / len(chunk)) for n in counts.values())

def main():
    p = argparse.ArgumentParser()
    p.add_argument("image", type=Path)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    raw = a.image.read_bytes()
    rom = bytearray(raw)
    md = Cs(CS_ARCH_PPC, CS_MODE_32 | CS_MODE_BIG_ENDIAN)
    md.detail = True
    lines = [
        "TRIFORCE IPL ROM STATIC INVENTORY",
        "Descrambling follows Dolphin CEXIIPL::Descrambler (Segher algorithm).",
        "Only metadata and disassembly are emitted; no IPL payload is included.",
        f"FILE: {a.image.name}",
        f"SIZE: {len(raw):,} bytes (0x{len(raw):X})",
        f"SHA256: {hashlib.sha256(raw).hexdigest()}",
        f"SHA1: {hashlib.sha1(raw).hexdigest()}",
        f"CRC32: {zlib.crc32(raw) & 0xFFFFFFFF:08X}",
        f"FIRST 64 BYTES: {raw[:64].hex(' ')}",
    ]
    lines += ["", "RAW BYTE ENTROPY BY REGION (bits/byte):"]
    for start in (0, 0x100, 0x1000, 0x8000, 0xA000, 0xAC00, 0x10000, 0x80000, 0x100000, 0x1F0000):
        chunk = raw[start:min(len(raw), start + 0x10000)]
        if chunk:
            lines.append(f"file+0x{start:06X}: {entropy(chunk):.4f} bits/byte; unique={len(set(chunk))}")
    # Exact Dolphin algorithm: descramble [0x100, 0x1AFE00] of the IPL image.
    start = 0x100
    size = min(max(0, len(rom) - start), 0x1AFE00)
    if size:
        descramble(rom, start, size)
    lines += ["", f"DESCRAMBLER: start=file+0x{start:X}, bytes=0x{size:X}",
              "DOLPHIN BOOT COPY MAP:",
              "file+0x100 -> physical 0x01200000 / cached VA 0x81200000 (0x700 bytes)",
              "file+0x250 -> initial PC 0x81200150",
              "file+0x820 -> physical 0x01300000 / cached VA 0x81300000"]
    lines += ["", "DESCRAMBLED BYTE ENTROPY BY REGION (bits/byte):"]
    for off in (0x100, 0x250, 0x820, 0x1000, 0x8000, 0x10000, 0x80000, 0x100000, 0x1F0000):
        chunk = rom[off:min(len(rom), off + 0x10000)]
        if chunk:
            lines.append(f"file+0x{off:06X}: {entropy(chunk):.4f} bits/byte; unique={len(set(chunk))}")
    strings = []
    for m in re.finditer(rb"[ -~]{4,}\x00", rom):
        strings.append((m.start(), m.group()[:-1].decode("ascii", "replace")))
    lines += ["", f"DESCRAMBLED NULL-TERMINATED ASCII STRINGS: {len(strings)}"]
    for off, s in strings[:2500]:
        lines.append(f"file+0x{off:X}: {s[:200]}")
    # Show the true execution entry and the beginning of the main IPL body.
    for off, va, length, label in (
        (0x250, 0x81200150, 0x200, "IPL ENTRY"),
        (0x820, 0x81300000, 0x400, "IPL MAIN BODY"),
    ):
        if off + length <= len(rom):
            lines += ["", f"{label} DISASSEMBLY (file+0x{off:X}, VA 0x{va:08X}):"]
            for x in md.disasm(bytes(rom[off:off+length]), va):
                lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str}")
    # Crash PCs/LRs from the user's v13/v14 Dolphin reports map directly
    # into the IPL body copied to 0x81300000. Disassemble these locations
    # independently: the main linear sweep can stop early at embedded data.
    crash_targets = (
        (0xE4C, 0x8130062C, 0x180, "V14 R0 / SUSPECT TARGET"),
        (0x1038, 0x81300818, 0x180, "V13/V14 SAVED LR"),
        (0xBA0, 0x81300380, 0x180, "SECONDARY STACK RETURN"),
        (0x848, 0x81300028, 0x100, "SECONDARY STACK RETURN"),
    )
    lines += ["", "CRASH-ADDRESS IPL DISASSEMBLY (independent targeted sweeps):"]
    for off, va, length, label in crash_targets:
        lines += ["", f"{label}: file+0x{off:X}, VA=0x{va:08X}, length=0x{length:X}"]
        if off + length <= len(rom):
            for x in md.disasm(bytes(rom[off:off+length]), va):
                lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str}")

    # The Triforce IPL ROM is mapped at 0x7FE00000 (MAME Triforce map).
    # Thus callback VA 0x7FE0ACD0 is exactly file offset 0xACD0.
    callback_off = 0xACD0
    callback_ram_va = 0x81300000 + (callback_off - 0x820)
    for va, label in (
        (0x7FE00000 + callback_off, "IPL ROM-MAPPED CALLBACK"),
        (callback_ram_va, "SAME IPL BYTES IN BS2 RAM COPY"),
    ):
        lines += ["", f"{label} DISASSEMBLY (file+0x{callback_off:X}, VA 0x{va:08X}):"]
        lines.append(f"RAW DESCRAMBLED BYTES: {bytes(rom[callback_off:callback_off+0x100]).hex(' ')}")
        for x in md.disasm(bytes(rom[callback_off:callback_off+0x100]), va):
            lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str}")
    # Search for references to the unresolved external callback after descrambling.
    lines += ["", "ALIGNED BIG-ENDIAN CONSTANT HITS IN DESCRAMBLED IPL:"]
    for value in INTERESTING:
        hits = [off for off in range(start, min(len(rom)-3, start+size), 4)
                if struct.unpack_from(">I", rom, off)[0] == value]
        lines.append(f"0x{value:08X}: " +
                     (", ".join(f"file+0x{x:X}" for x in hits[:100]) or "none"))
    # Decode the mapped executable body in 4-KiB blocks, using its real VA.
    body_start = 0x820
    body_end = min(len(rom), 0x820 + 0x1AFE00)
    block = 0x1000
    candidates = []
    for off in range(body_start, body_end - 4, block):
        chunk = bytes(rom[off:min(off + block, body_end)])
        va = 0x81300000 + (off - body_start)
        decoded = list(md.disasm(chunk, va))
        if len(decoded) < 80:
            continue
        branches = sum(1 for x in decoded if x.mnemonic in
                       ("b", "ba", "bl", "bla", "bc", "bcl", "blr", "bctr", "bctrl"))
        candidates.append((off, len(decoded), branches, decoded))
    lines += ["", f"DESCRAMBLED PPC 32-BIT BIG-ENDIAN 4-KiB BLOCK CANDIDATES: {len(candidates)}"]
    for off, valid, branches, decoded in candidates[:512]:
        lines.append(f"BLOCK file+0x{off:06X} VA=0x{0x81300000 + off - body_start:08X}: {valid} instructions; {branches} branch-family")

    # Emit the complete decoded blocks as a separate searchable section in
    # this metadata-only report. This allows tracing DI command construction
    # without including any raw IPL payload bytes.
    lines += ["", "FULL DESCRAMBLED PPC BLOCK DISASSEMBLY:"]
    all_decoded = []
    for off, valid, branches, decoded in candidates:
        block_va = 0x81300000 + off - body_start
        lines.append(f"-- BLOCK file+0x{off:06X} VA=0x{block_va:08X} --")
        for insn in decoded:
            all_decoded.append(insn)
            lines.append(f"0x{insn.address:08X}: {insn.mnemonic} {insn.op_str}")

    # Trace direct accesses to the GC-AM DI register block. The command
    # registers are 0xCC006008..0xCC006010; status/control are adjacent.
    di_accesses = []
    for pos, insn in enumerate(all_decoded):
        if insn.mnemonic not in ("lis", "addis") or len(insn.operands) < 2:
            continue
        if insn.operands[-1].type != 2 or (insn.operands[-1].imm & 0xFFFF) != 0xCC00:
            continue
        base_reg = insn.operands[0].reg
        for nxt in all_decoded[pos + 1:min(len(all_decoded), pos + 25)]:
            for op in nxt.operands:
                if op.type == 3 and op.mem.base == base_reg and 0x6000 <= op.mem.disp <= 0x601C:
                    di_accesses.append((insn.address, nxt.address, op.mem.disp, nxt))
    lines += ["", f"GC-AM DI MMIO ACCESS CANDIDATES: {len(di_accesses)}"]
    for high_addr, access_addr, disp, insn in di_accesses:
        lines.append(f"0x{high_addr:08X} -> 0x{access_addr:08X}: {insn.mnemonic} {insn.op_str} [0xCC00{disp:04X}]")
    lines.append("GC-AM DI MMIO ACCESS CONTEXT (±16 instructions):")
    emitted = set()
    for high_addr, access_addr, disp, insn in di_accesses:
        try:
            at = next(i for i, x in enumerate(all_decoded) if x.address == access_addr)
        except StopIteration:
            continue
        for x in all_decoded[max(0, at - 16):min(len(all_decoded), at + 17)]:
            if x.address not in emitted:
                emitted.add(x.address)
                lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str}")

    target = 0x7FE0ACD0
    contexts = []
    for off, valid, branches, decoded in candidates:
        for i, x in enumerate(decoded):
            vals = [op.imm & 0xFFFFFFFF for op in x.operands if op.type == 2]
            if target in vals or 0x7FE0 in vals or 0xACD0 in vals:
                contexts.append((off, i, decoded))
    lines += ["", f"DESCRAMBLED IMMEDIATE REFERENCES TO 0x{target:08X} / HALVES: {len(contexts)}"]
    emitted = set()
    for off, i, decoded in contexts[:100]:
        for x in decoded[max(0, i-8):min(len(decoded), i+9)]:
            if x.address not in emitted:
                emitted.add(x.address)
                lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str}")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {a.output}: {len(strings)} strings, {len(candidates)} descrambled PPC candidate blocks")

if __name__ == "__main__":
    main()
