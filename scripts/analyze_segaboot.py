#!/usr/bin/env python3
"""Read-only SegaBoot firmware image and PowerPC menu-path inspection.

The report contains metadata, strings, addresses, and disassembly only.
The firmware image itself is never copied into the artifact.
"""
import argparse
import hashlib
import re
import struct
from pathlib import Path
from capstone import Cs, CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN
from capstone.ppc import PPC_OP_IMM

MAGIC = 0xC2339F3D
TERMS = re.compile(rb"(system menu|game test|enter game|test menu|virtua striker|sega.?boot|select game|exit|service|jvs|dimm|media board|firmware|network)", re.I)


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image", type=Path)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    blob = args.image.read_bytes()
    lines = ["TRIFORCE SEGABOOT FIRMWARE ANALYSIS",
             "Read-only metadata, strings and PPC disassembly; firmware payload is not included.",
             f"FILE: {args.image.name}", f"SIZE: {len(blob):,} bytes",
             f"SHA256: {hashlib.sha256(blob).hexdigest()}"]
    if len(blob) < 0x440 or struct.unpack_from(">I", blob, 0x1C)[0] != MAGIC:
        raise SystemExit("Input is not a standard GameCube/Triforce image")
    dol = struct.unpack_from(">I", blob, 0x420)[0]
    fst, fst_size, fst_max = struct.unpack_from(">III", blob, 0x424)
    lines += [f"HEADER TITLE: {blob[0x20:0x40].split(bytes([0]),1)[0].decode('ascii','replace')}",
              f"DOL OFFSET: 0x{dol:X}", f"FST OFFSET/SIZE/MAX: 0x{fst:X}/0x{fst_size:X}/0x{fst_max:X}"]
    if len(blob) >= 0x2460:
        app = blob[0x2440:0x2460]
        app_date = app[:16].split(bytes([0]), 1)[0].decode("ascii", "replace")
        app_entry, app_code, app_trailer = struct.unpack_from(">III", app, 0x10)
        lines += [f"APPLOADER DATE: {app_date}",
                  f"APPLOADER ENTRY: 0x{app_entry:08X}",
                  f"APPLOADER CODE SIZE: {app_code:,} bytes",
                  f"APPLOADER TRAILER SIZE: {app_trailer:,} bytes",
                  f"APPLOADER TOTAL BODY: {app_code + app_trailer:,} bytes",
                  f"APPLOADER END OFFSET: 0x{0x2460 + app_code + app_trailer:X}"]
    if dol + 0x100 > len(blob):
        raise SystemExit("DOL header outside image")
    dh = blob[dol:dol+0x100]
    offs = struct.unpack_from(">18I", dh, 0)
    addrs = struct.unpack_from(">18I", dh, 0x48)
    sizes = struct.unpack_from(">18I", dh, 0x90)
    entry = struct.unpack_from(">I", dh, 0xE0)[0]
    sections = [(o,a,n) for o,a,n in zip(offs,addrs,sizes) if n]
    lines += [f"DOL ENTRY: 0x{entry:08X}", f"DOL SECTIONS: {len(sections)}"]
    for i,(o,a,n) in enumerate(sections):
        lines.append(f"SECTION {i}: file+0x{o:X} -> 0x{a:08X}, {n:,} bytes, range {'OK' if dol+o+n <= len(blob) else 'BAD'}")
    if fst and fst_size and fst+fst_size <= len(blob):
        table = blob[fst:fst+fst_size]
        count = struct.unpack_from(">I",table,8)[0] if len(table)>=12 else 0
        lines.append(f"FST ENTRY COUNT: {count}")
        if 0 < count < 100000 and count*12 <= len(table):
            names_base=count*12
            for i in range(count):
                typ_name, first, second=struct.unpack_from(">III",table,i*12)
                no=names_base+(typ_name&0xFFFFFF)
                end=table.find(b"\0",no)
                if end<0: continue
                name=table[no:end].decode("ascii","replace")
                if typ_name>>24 or re.search(r"(boot|test|menu|dol|exe|sys)",name,re.I):
                    lines.append(f"FST {'DIR' if typ_name>>24 else 'FILE'}: {name} " + (f"off=0x{first:X} size=0x{second:X}" if not typ_name>>24 else ""))
    else:
        lines.append("FST: absent or out of range")

    strings=[]
    for m in re.finditer(rb"[ -~]{4,}\x00",blob):
        raw=m.group()[:-1]
        if TERMS.search(raw):
            strings.append((m.start(),raw.decode("ascii","replace")))
    lines.append("")
    lines.append(f"MENU/FIRMWARE KEYWORD STRINGS: {len(strings)}")
    string_va={}
    for off,s in strings:
        mapped=[a+(off-(dol+fo)) for fo,a,n in sections if dol+fo <= off < dol+fo+n]
        va=mapped[0] if mapped else None
        if va is not None: string_va[off]=va
        lines.append(f"file+0x{off:X}" + (f" VA=0x{va:08X}" if va is not None else " (not in DOL section)") + f": {s}")

    md=Cs(CS_ARCH_PPC,CS_MODE_32|CS_MODE_BIG_ENDIAN)
    md.detail=True
    insns=[]
    for fo,va,n in sections:
        if dol+fo+n>len(blob): continue
        code=blob[dol+fo:dol+fo+n]
        # Decode each aligned word independently so embedded data/invalid words
        # do not terminate decoding of later executable ranges in the DOL section.
        for offset in range(0, len(code)-3, 4):
            decoded = next(md.disasm(code[offset:offset+4], va+offset), None)
            if decoded is not None:
                insns.append(decoded)
    insns.sort(key=lambda x:x.address)
    byaddr={x.address:x for x in insns}
    lines += ["",f"DECODED PPC INSTRUCTIONS: {len(insns):,}"]
    refs=[]
    targets=set()
    # Find common lis/addi or lis/ori constructions that point at keyword strings.
    for i,x in enumerate(insns):
        if x.mnemonic not in ("lis","addis") or len(x.operands)<2 or x.operands[-1].type!=PPC_OP_IMM:
            continue
        reg=x.operands[0].reg
        hi=x.operands[-1].imm&0xFFFF
        for y in insns[i+1:i+9]:
            op=y.operands
            if len(op)<3 or op[0].reg!=reg or op[1].reg!=reg or op[-1].type!=PPC_OP_IMM:
                continue
            if y.mnemonic=="addi": value=((hi<<16)+op[-1].imm)&0xFFFFFFFF
            elif y.mnemonic=="ori": value=(hi<<16)|(op[-1].imm&0xFFFF)
            else: continue
            for off,va in string_va.items():
                if value==va:
                    refs.append((off,va,x.address,y.address))
                    targets.add(x.address)
            break
    lines += ["",f"REFERENCES TO KEYWORD STRINGS VIA PPC ADDRESS CONSTRUCTION: {len(refs)}"]
    for off,va,hi,lo in refs[:400]:
        s=next((s for o,s in strings if o==off),"")
        lines.append(f"0x{hi:08X}/0x{lo:08X} -> 0x{va:08X} file+0x{off:X}: {s}")
    # Show each referencing code site with a compact surrounding window.
    ordered=[x.address for x in insns]
    emitted=set()
    lines += ["","CODE CONTEXTS FOR STRING POINTER REFERENCES (±16 instructions):"]
    for off,va,hi,lo in refs[:120]:
        if hi not in byaddr: continue
        ix=ordered.index(hi)
        lines.append(f"-- STRING @ 0x{va:08X}, code site 0x{hi:08X}: " + next((s for o,s in strings if o==off),""))
        for x in insns[max(0,ix-16):min(len(insns),ix+18)]:
            if x.address not in emitted:
                emitted.add(x.address)
                lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str}")
    # Calls into the nearby routines that reference menu strings.
    calls=[]
    for x in insns:
        if x.mnemonic in ("bl","bla") and x.operands and x.operands[0].type==PPC_OP_IMM:
            calls.append((x.address,x.operands[0].imm&0xFFFFFFFF))
    lines += ["","DIRECT CALLERS OF STRING-REFERENCE ROUTINES:"]
    starts=sorted(targets)
    for target in starts[:200]:
        callers=[site for site,dest in calls if dest==target]
        lines.append(f"0x{target:08X}: " + (", ".join(f"0x{x:08X}" for x in callers[:40]) or "(no direct BL callers)"))
    # Explicit menu boot-config and saved-region handoff routine windows.
    lines += ["", "EXPLICIT BOOT-CONFIG / SAVE-REGION ROUTINES:"]
    explicit_targets = (0x8000C4C4, 0x8000C458, 0x8000C050, 0x8000BFF4,
                        0x8000BB50, 0x8001365C, 0x80052950, 0x80052DEC,
                        0x8000B484, 0x8000EE7C, 0x8000F2B4, 0x8000F050,
                        0x8000E934, 0x8001C2E8, 0x8001C408)
    for target in explicit_targets:
        lines.append(f"TARGET 0x{target:08X}: " +
                     ("present" if target in byaddr else "not decoded"))
        if target not in byaddr:
            continue
        ix = ordered.index(target)
        end_ix = min(len(insns), ix + 320)
        for j in range(ix, end_ix):
            x = insns[j]
            lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str}")
            if j > ix and x.mnemonic == "blr":
                break
        callers = [site for site,dest in calls if dest == target]
        lines.append("DIRECT CALLERS: " +
                     (", ".join(f"0x{x:08X}" for x in callers[:80]) or "(none)"))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text("\n".join(lines)+"\n",encoding="utf-8")
    print("\n".join(lines))


if __name__=="__main__":
    main()
