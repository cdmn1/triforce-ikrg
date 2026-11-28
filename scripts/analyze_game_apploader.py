#!/usr/bin/env python3
"""Metadata-only disassembly of the game image's standard apploader."""
import argparse
import hashlib
import re
import struct
from collections import Counter
from pathlib import Path

from capstone import Cs, CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN
from capstone.ppc import PPC_OP_IMM

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--image",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    image=a.image.read_bytes()
    if len(image)<0x2460:
        raise SystemExit("image is too small to contain the apploader header")
    header=image[0x2440:0x2460]
    date=header[:16].split(bytes([0]),1)[0].decode("ascii","replace")
    entry,size,trailer,reserved=struct.unpack_from(">IIII",header,0x10)
    body_off=0x2460
    body_len=size+trailer
    if body_off+body_len>len(image):
        raise SystemExit(f"apploader body exceeds image: off=0x{body_off:X} size=0x{body_len:X}")
    body=image[body_off:body_off+body_len]
    md=Cs(CS_ARCH_PPC,CS_MODE_32|CS_MODE_BIG_ENDIAN)
    md.detail=True
    md.skipdata=True
    ins=list(md.disasm(body,0x81200000))
    lines=[
        "VIRTUA STRIKER 2002 GAME APPLoader DISASSEMBLY",
        "Game image bytes are never included.",
        f"IMAGE SHA256: {hashlib.sha256(image).hexdigest()}",
        f"IMAGE SIZE: 0x{len(image):X}",
        f"HEADER DATE: {date}",
        f"ENTRYPOINT: 0x{entry:08X}",
        f"CODE SIZE: 0x{size:X}",
        f"TRAILER SIZE: 0x{trailer:X}",
        f"TOTAL BODY SIZE: 0x{body_len:X}",
        f"BODY FILE OFFSET: 0x{body_off:X}",
        "BODY LOAD ADDRESS: 0x81200000",
        f"DECODED PPC INSTRUCTIONS: {len(ins):,}",
    ]
    calls=Counter()
    for x in ins:
        if x.mnemonic in ("bl","bla") and x.operands and x.operands[0].type==PPC_OP_IMM:
            calls[x.operands[0].imm&0xffffffff]+=1
    lines.append("\nDIRECT CALL TARGETS:")
    for target,count in calls.most_common():
        lines.append(f"0x{target:08X}: {count}")
    constants=(0x812FDFF0,0x812FDFEC,0x811FFF00,0x81300000,0x800000F4,0x80003100,0xCC006000,0xCC006014,0xCC006018,0xCC00601C)
    lines.append("\nBOOT/DI CONSTANT REFERENCES:")
    for value in constants:
        needle=struct.pack(">I",value)
        hits=[m.start() for m in re.finditer(re.escape(needle),body)]
        lines.append(f"0x{value:08X}: "+(", ".join(f"file+0x{h:X}/VA 0x{0x81200000+h:08X}" for h in hits[:32]) if hits else "no raw hit"))
    lines.append("\nPRINTABLE ASCII STRINGS:")
    for m in re.finditer(rb"[ -~]{4,}",body):
        raw=m.group(0)
        if len(raw)<=160:
            lines.append(f"file+0x{m.start():X}/VA 0x{0x81200000+m.start():08X}: {raw.decode('ascii','replace')}")
    lines.append("\nFULL DISASSEMBLY:")
    for x in ins:
        lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str}")
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(f"Wrote {a.output}: {len(ins):,} PPC instructions")

if __name__=="__main__":
    main()
