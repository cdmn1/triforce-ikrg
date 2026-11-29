#!/usr/bin/env python3
"""Read-only inventory and PowerPC candidate scan of a Triforce IPL ROM.

Only metadata, printable strings, hashes, and candidate disassembly are emitted.
The IPL payload itself is never copied into the workflow artifact.
"""
import argparse
import hashlib
import math
from collections import Counter
import re
import struct
from pathlib import Path
from capstone import Cs, CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN

INTERESTING = (0x7FE0ACD0, 0x7FE00000, 0x80000000, 0x80003100,
               0x80005418, 0x811FFF00, 0x81200000, 0x81300000,
               0xCC006000, 0xCC006008, 0xCC00600C, 0xCC006010)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("image", type=Path)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    b = a.image.read_bytes()
    md = Cs(CS_ARCH_PPC, CS_MODE_32 | CS_MODE_BIG_ENDIAN)
    md.detail = True
    lines = [
        "TRIFORCE IPL ROM STATIC INVENTORY",
        "Exploratory read-only scan; no firmware payload is included.",
        f"FILE: {a.image.name}",
        f"SIZE: {len(b):,} bytes (0x{len(b):X})",
        f"SHA256: {hashlib.sha256(b).hexdigest()}",
        f"FIRST 64 BYTES: {b[:64].hex(' ')}",
    # Diagnostic entropy estimate; high entropy is consistent with packed/encrypted data.
    lines += ["", "BYTE ENTROPY BY REGION (bits/byte):"]
    for start in (0, 0x100, 0x1000, 0x8000, 0xA000, 0xAC00, 0x10000, 0x80000, 0x100000, 0x1F0000):
        chunk = b[start:min(len(b), start + 0x10000)]
        if chunk:
            counts = Counter(chunk)
            entropy = -sum((n / len(chunk)) * math.log2(n / len(chunk)) for n in counts.values())
            lines.append(f"file+0x{start:06X}: {entropy:.4f} bits/byte; unique byte values={len(counts)}")
    ]
    strings = []
    for m in re.finditer(rb"[ -~]{4,}\x00", b):
        raw = m.group()[:-1]
        strings.append((m.start(), raw.decode("ascii", "replace")))
    lines += ["", f"NULL-TERMINATED ASCII STRINGS: {len(strings)}"]
    for off, s in strings[:2500]:
        lines.append(f"file+0x{off:X}: {s[:200]}")
    # Hypothesis only: IPL virtual base 0x7FE00000 makes callback VA 0x7FE0ACD0
    # correspond to file offset 0xACD0. Inspect the exact bytes independently.
    target_offset = 0xACD0
    lines += ["", "CALLBACK ADDRESS WINDOW (mapping hypothesis: 0x7FE00000 -> file+0):"]
    for start in (0, 0x100, 0x1000, target_offset - 0x40, target_offset, target_offset + 0x40):
        if 0 <= start < len(b):
            lines.append(f"file+0x{start:06X}: {b[start:start+0x80].hex(' ')}")
    for delta in (0, 0x100, -0x100, 0x200):
        off = target_offset + delta
        if 0 <= off and off + 0x100 <= len(b):
            va = 0x7FE00000 + off
            lines += ["", f"PPC DISASSEMBLY WINDOW file+0x{off:X} (hypothetical VA 0x{va:08X}):"]
            for x in md.disasm(b[off:off+0x100], va):
                lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str}")
    lines += ["", "ALIGNED BIG-ENDIAN CONSTANT HITS:"]
    for value in INTERESTING:
        hits = [off for off in range(0, len(b)-3, 4)
                if struct.unpack_from(">I", b, off)[0] == value]
        lines.append(f"0x{value:08X}: " +
                     (", ".join(f"file+0x{x:X}" for x in hits[:100]) or "none"))
    # Candidate scan only: valid decoding can also occur in data.
    block = 0x1000
    candidates = []
    for base in range(0, len(b) - block + 1, block):
        decoded = list(md.disasm(b[base:base+block], base))
        if len(decoded) < 80:
            continue
        branches = sum(1 for x in decoded if x.mnemonic in
                       ("b", "ba", "bl", "bla", "bc", "bcl", "blr", "bctr"))
        candidates.append((base, len(decoded), branches, decoded))
    lines += ["", f"PPC 32-BIT BIG-ENDIAN 4-KiB BLOCK CANDIDATES: {len(candidates)}"]
    for base, valid, branches, decoded in candidates[:512]:
        lines.append(f"BLOCK file+0x{base:06X}: {valid} decoded instructions; {branches} branch-family")
    target = 0x7FE0ACD0
    contexts = []
    for base, valid, branches, decoded in candidates:
        for i, x in enumerate(decoded):
            vals = [op.imm & 0xFFFFFFFF for op in x.operands if op.type == 2]
            if target in vals or any((v & 0xFFFFF000) == 0x7FE0A000 for v in vals):
                contexts.append((base, i, decoded))
    lines += ["", f"DECODED IMMEDIATE REFERENCES NEAR 0x{target:08X}: {len(contexts)}"]
    emitted = set()
    for base, i, decoded in contexts[:100]:
        for x in decoded[max(0, i-8):min(len(decoded), i+9)]:
            if x.address not in emitted:
                emitted.add(x.address)
                lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str}")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {a.output}: {len(strings)} strings, {len(candidates)} PPC candidate blocks")

if __name__ == "__main__":
    main()
