#!/usr/bin/env python3
"""Trace SegaBoot PPC code/data references without exporting firmware bytes."""
import argparse, hashlib, re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN, CS_OP_REG
from capstone.ppc import PPC_OP_IMM, PPC_OP_MEM, PPC_REG_R1, PPC_REG_R2, PPC_REG_R13

TERMS = re.compile(rb"(system menu|game test|enter game|test menu|virtua striker|sega.?boot|select game|exit|service|jvs|dimm|media board|firmware|network|ctest|testmain|testbase|clogo)", re.I)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("image", type=Path)
    ap.add_argument("--output", type=Path, required=True)
    a=ap.parse_args()
    b=a.image.read_bytes()
    if len(b)<0x440 or struct.unpack_from(">I",b,0x1c)[0]!=0xC2339F3D:
        raise SystemExit("Not a valid GC/Triforce image")
    dol=struct.unpack_from(">I",b,0x420)[0]
    dh=b[dol:dol+0x100]
    offs=struct.unpack_from(">18I",dh,0); addrs=struct.unpack_from(">18I",dh,0x48); sizes=struct.unpack_from(">18I",dh,0x90)
    entry=struct.unpack_from(">I",dh,0xe0)[0]
    sections=[(i,o,v,n) for i,(o,v,n) in enumerate(zip(offs,addrs,sizes)) if n and dol+o+n<=len(b)]
    lines=["SEGABOOT PPC CODE/DATA XREF TRACE","Firmware bytes are never included.",
           f"SHA256: {hashlib.sha256(b).hexdigest()}",f"DOL OFFSET: 0x{dol:X}",f"ENTRY: 0x{entry:08X}"]
    for i,o,v,n in sections: lines.append(f"SECTION {i}: file+0x{o:X} VA=0x{v:08X} size=0x{n:X}")
    app_entry=app_src_rel=app_size=app_src_off=app_aligned=None
    date=""
    if len(b)>=0x2460:
        app_entry,app_src_rel,app_size=struct.unpack_from(">III",b,0x2450)
        app_src_off=0x2440+0x20+app_src_rel
        app_aligned=(app_size+0x1f)&~0x1f
        date=b[0x2440:0x2450].split(bytes([0]),1)[0].decode("ascii","replace")
        lines.append(chr(10)+"MEDIA-BOARD APPLOADER HEADER AT 0x2440")
        lines.append("DATE: "+date)
        lines.append(f"HEADER +0x10: 0x{app_entry:08X} (unresolved field)")
        lines.append(f"BODY SOURCE RELATIVE OFFSET: 0x{app_src_rel:X}")
        lines.append(f"BODY FILE OFFSET: 0x{app_src_off:X}")
        lines.append(f"BODY LENGTH: 0x{app_size:X}")
        lines.append(f"ALIGNED READ LENGTH: 0x{app_aligned:X}")
        lines.append("BODY DESTINATION: 0x81300000")
        for off in range(0,0x20,4):
            lines.append(f"0x{0x2440+off:08X}: {struct.unpack_from('>I',b,0x2440+off)[0]:08X}")
    strings=[]
    for i,o,v,n in sections:
        part=b[dol+o:dol+o+n]
        for m in re.finditer(rb"[ -~]{4,}\x00",part):
            s=m.group()[:-1]
            if TERMS.search(s):
                strings.append((v+m.start(),s.decode("ascii","replace")))
    lines.append(f"\nKEY STRINGS IN LOADED SECTIONS: {len(strings)}")
    for va,s in strings: lines.append(f"0x{va:08X}: {s}")
    string_map={va:s for va,s in strings}
    slots=[]
    for i,o,v,n in sections:
        part=b[dol+o:dol+o+n]
        for pos in range(0,len(part)-3,4):
            value=struct.unpack_from(">I",part,pos)[0]
            if value in string_map:
                slots.append((v+pos,value,i))
    lines.append(f"\nALIGNED DATA POINTERS TO KEY STRINGS: {len(slots)}")
    for slot,target,sec in slots:
        lines.append(f"SLOT 0x{slot:08X} (section {sec}) -> 0x{target:08X}: {string_map[target]}")
    # Identify code-pointer tables embedded beside menu resources.
    code_sections=[(i,o,v,n) for i,o,v,n in sections if v < 0x8006BC80]
    data_sections=[(i,o,v,n) for i,o,v,n in sections if v >= 0x8006BC80]
    code_ranges=[(v,v+n) for i,o,v,n in code_sections]
    data_ranges=[(v,v+n) for i,o,v,n in data_sections]
    code_ptrs=[]
    for i,o,v,n in data_sections:
        part=b[dol+o:dol+o+n]
        for pos in range(0,len(part)-3,4):
            value=struct.unpack_from(">I",part,pos)[0]
            if any(lo <= value < hi for lo,hi in code_ranges):
                code_ptrs.append((v+pos,value,i))
    data_ptrs=[]
    for i,o,v,n in data_sections:
        part=b[dol+o:dol+o+n]
        for pos in range(0,len(part)-3,4):
            value=struct.unpack_from(">I",part,pos)[0]
            if any(lo <= value < hi for lo,hi in data_ranges):
                data_ptrs.append((v+pos,value,i))
    lines.append(f"\\nDATA POINTERS BETWEEN LOADED DATA SECTIONS: {len(data_ptrs)}")
    for slot,target,sec in data_ptrs:
        if (0x8006C000 <= slot < 0x8006D000 or 0x8006C000 <= target < 0x8006D000 or
            0x8006EB00 <= slot < 0x8006EC20 or 0x800D1A40 <= slot < 0x800D1C00 or
            0x800D1A40 <= target < 0x800D1C00):
            lines.append(f"DATAPTR SLOT 0x{slot:08X} (section {sec}) -> 0x{target:08X}")
    lines.append(f"\\nDATA WORDS POINTING INTO EXECUTABLE SECTIONS: {len(code_ptrs)}")
    for slot,target,sec in code_ptrs[:3000]:
        lines.append(f"CODEPTR SLOT 0x{slot:08X} (section {sec}) -> 0x{target:08X}")
    # Compact word map around the System Menu item descriptors and their adjacent tables.
    for lo,hi in ((0x8006C600,0x8006C780),(0x8006C780,0x8006CA80),(0x8006CA80,0x8006CBA0),(0x8006EB00,0x8006EC20),(0x8006EC20,0x8006ED00),(0x8006EDC0,0x8006EF10),(0x800D1A40,0x800D1C00),(0x800D23E0,0x800D2460),(0x800D24F0,0x800D2570)):
        for i,o,v,n in sections:
            if v <= lo and hi <= v+n:
                lines.append(f"\\nMENU DATA WORD MAP 0x{lo:08X}-0x{hi:08X}")
                for addr in range(lo,hi,4):
                    fi=dol+o+(addr-v)
                    word=struct.unpack_from(">I",b,fi)[0]
                    if word not in (0,0xFFFFFFFF):
                        lines.append(f"0x{addr:08X}: {word:08X}")
                break
    md=Cs(CS_ARCH_PPC,CS_MODE_32|CS_MODE_BIG_ENDIAN); md.detail=True; md.skipdata=True
    ins=[]
    for i,o,v,n in code_sections:
        code=b[dol+o:dol+o+n]
        for x in md.disasm(code,v):
            if x.mnemonic!=".byte": ins.append(x)
    ins.sort(key=lambda x:x.address)
    byaddr={x.address:x for x in ins}
    addr_index={x.address:i for i,x in enumerate(ins)}
    lines.append(f"\nDECODED VALID PPC INSTRUCTIONS (skip-data enabled): {len(ins):,}")
    # Report all register-relative TOC/SDA accesses and all r2/r13 writes.
    baseops=[]
    for x in ins:
        for op in x.operands:
            if op.type==PPC_OP_MEM and op.mem.base in (PPC_REG_R2,PPC_REG_R13):
                baseops.append(x); break
            if op.type==CS_OP_REG and op.reg in (PPC_REG_R2,PPC_REG_R13) and x.mnemonic in ("lis","addis","addi","ori","or","mr"):
                baseops.append(x); break
    lines.append(f"R2/R13 GLOBAL-BASE INSTRUCTIONS: {len(baseops)}")
    for x in baseops[:5000]:
        lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str}")
    # Find direct address constructions to any loaded string pointer slot or string.
    targets=set(string_map)|{x[0] for x in slots}
    refs=[]
    for idx,x in enumerate(ins):
        if x.mnemonic not in ("lis","addis") or len(x.operands)<2 or x.operands[-1].type!=PPC_OP_IMM: continue
        reg=x.operands[0].reg; hi=x.operands[-1].imm&0xffff
        for y in ins[idx+1:idx+13]:
            op=y.operands
            if len(op)<3 or op[0].reg!=reg or op[1].reg!=reg or op[-1].type!=PPC_OP_IMM: continue
            if y.mnemonic=="addi": value=((hi<<16)+op[-1].imm)&0xffffffff
            elif y.mnemonic=="ori": value=(hi<<16)|(op[-1].imm&0xffff)
            else: continue
            if value in targets: refs.append((value,x,y))
            break
    range_refs=[]
    for idx,x in enumerate(ins):
        if x.mnemonic not in ("lis","addis") or len(x.operands)<2 or x.operands[-1].type!=PPC_OP_IMM: continue
        reg=x.operands[0].reg; hi=x.operands[-1].imm&0xffff
        for y in ins[idx+1:idx+13]:
            op=y.operands
            if len(op)<3 or op[0].reg!=reg or op[1].reg!=reg or op[-1].type!=PPC_OP_IMM: continue
            if y.mnemonic=="addi": value=((hi<<16)+op[-1].imm)&0xffffffff
            elif y.mnemonic=="ori": value=(hi<<16)|(op[-1].imm&0xffff)
            else: continue
            if any(lo <= value < hi for lo,hi in data_ranges) or 0x8008F000 <= value < 0x80090000:
                range_refs.append((value,x,y))
            break
    lines.append(f"\\nDIRECT ADDRESS CONSTRUCTIONS INTO DATA SECTIONS: {len(range_refs)}")
    for value,x,y in range_refs[:3000]:
        lines.append(f"0x{x.address:08X}/0x{y.address:08X} -> 0x{value:08X}")
    lines.append(f"\nDIRECT ADDRESS CONSTRUCTIONS TO STRINGS/POINTER SLOTS: {len(refs)}")
    for value,x,y in refs:
        label=string_map.get(value,"pointer slot")
        lines.append(f"0x{x.address:08X}/0x{y.address:08X} -> 0x{value:08X} {label}")
    # Resolve pointer-table accesses through both PowerPC global bases.
    def collect_bases(reg):
        values=set()
        for idx,x in enumerate(ins):
            if x.mnemonic in ("lis","addis") and len(x.operands)>=2 and x.operands[0].reg==reg and x.operands[-1].type==PPC_OP_IMM:
                hi=x.operands[-1].imm&0xffff
                for y in ins[idx+1:idx+10]:
                    if len(y.operands)>=3 and y.operands[0].reg==reg and y.operands[1].reg==reg and y.operands[-1].type==PPC_OP_IMM:
                        if y.mnemonic=="addi": values.add(((hi<<16)+y.operands[-1].imm)&0xffffffff)
                        elif y.mnemonic=="ori": values.add((hi<<16)|(y.operands[-1].imm&0xffff))
                        break
        return values
    r2vals=collect_bases(PPC_REG_R2)
    r13vals=collect_bases(PPC_REG_R13)
    lines.append("\\nR2 ADDRESS CANDIDATES: "+(", ".join(f"0x{x:08X}" for x in sorted(r2vals)) or "(none constructed)"))
    lines.append("R13 ADDRESS CANDIDATES: "+(", ".join(f"0x{x:08X}" for x in sorted(r13vals)) or "(none constructed)"))
    slot_by_va={slot:target for slot,target,_ in slots}
    toc_hits=[]
    addi_hits=[]
    for x in ins:
        for op in x.operands:
            if op.type==PPC_OP_MEM and op.mem.base in (PPC_REG_R2,PPC_REG_R13):
                bases=r2vals if op.mem.base==PPC_REG_R2 else r13vals
                for slot,target in slot_by_va.items():
                    candidate_base=(slot-op.mem.disp)&0xffffffff
                    if candidate_base in bases:
                        toc_hits.append((x,slot,target,op.mem.base))
        if x.mnemonic=="addi" and len(x.operands)>=3 and x.operands[1].reg in (PPC_REG_R2,PPC_REG_R13) and x.operands[2].type==PPC_OP_IMM:
            reg=x.operands[1].reg
            bases=r2vals if reg==PPC_REG_R2 else r13vals
            for slot,target in slot_by_va.items():
                candidate_base=(slot-x.operands[2].imm)&0xffffffff
                if candidate_base in bases:
                    addi_hits.append((x,slot,target,reg))
    toc_data=[]
    for x in ins:
        for op in x.operands:
            if op.type==PPC_OP_MEM and op.mem.base in (PPC_REG_R2,PPC_REG_R13):
                bases=r2vals if op.mem.base==PPC_REG_R2 else r13vals
                for base in bases:
                    ea=(base+op.mem.disp)&0xffffffff
                    if any(lo <= ea < hi for lo,hi in data_ranges) or 0x8008F000 <= ea < 0x80090000:
                        toc_data.append((x,ea,op.mem.base))
    lines.append(f"\\nGLOBAL-BASE REFERENCES INTO LOADED DATA SECTIONS: {len(toc_data)}")
    for x,ea,reg in toc_data[:3000]:
        lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str} [r{reg}+disp -> 0x{ea:08X}]")
    lines.append(f"\\nGLOBAL-BASE LOADS THAT RESOLVE TO STRING POINTERS: {len(toc_hits)}")
    for x,slot,target,reg in toc_hits:
        lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str} [base r{reg}] -> slot 0x{slot:08X} -> 0x{target:08X} {string_map[target]}")
    lines.append(f"\\nGLOBAL-BASE ADDI REFERENCES TO STRING POINTERS: {len(addi_hits)}")
    for x,slot,target,reg in addi_hits:
        lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str} [base r{reg}] -> slot 0x{slot:08X} -> 0x{target:08X} {string_map[target]}")
    # Compact function windows around direct refs, global-base loads and calls.
    centers={x.address for _,x,y in refs}|{x.address for x,_,_,_ in toc_hits}|{x.address for x,_,_,_ in addi_hits}|{x.address for x,_,_ in toc_data}|{x.address for _,x,y in range_refs}
    if not centers:
        centers={x.address for x in baseops if x.mnemonic in ("lwz","lwzu","lis","addis") and any(o.type==PPC_OP_MEM and o.mem.base in (PPC_REG_R2,PPC_REG_R13) for o in x.operands)}
    ordered=[x.address for x in ins]
    priority_centers={x.address for value,x,y in range_refs if 0x8006C000 <= value < 0x8006D000}
    priority_centers|={x.address for x,ea,reg in toc_data if 0x8006C000 <= ea < 0x8006D000 or 0x800D1A40 <= ea < 0x800D1C00 or 0x8008F000 <= ea < 0x80090000}
    priority_centers|={target for slot,target,sec in code_ptrs if 0x8006EB28 <= slot <= 0x8006EB64 or 0x8006EC4C <= slot <= 0x8006EC70 or 0x8006EDF8 <= slot <= 0x8006EE60 or 0x8006EE80 <= slot <= 0x8006EEF0}
    window_order=sorted(priority_centers)+sorted(centers-priority_centers)
    lines.append(f"\nINSTRUCTION WINDOWS AROUND REFERENCE/GLOBAL ACCESS SITES: {len(centers)} (priority menu refs: {len(priority_centers)})")
    emitted=set()
    for center in window_order[:500]:
        ix=ordered.index(center)
        lines.append(f"-- WINDOW @ 0x{center:08X} --")
        for x in ins[max(0,ix-12):min(len(ins),ix+20)]:
            if x.address not in emitted:
                emitted.add(x.address); lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str}")
    # Build the address index before any targeted function dumps.
    addr_index={x.address:i for i,x in enumerate(ins)}
    # Trace the firmware entrypoint and its immediate startup call chain.
    if entry in addr_index:
        ix=addr_index[entry]; end=ix
        while end < len(ins)-1 and end-ix < 1200:
            if ins[end].mnemonic=="blr" and end>ix: break
            end+=1
        lines.append(f"\\nSEGABOOT ENTRYPOINT BODY 0x{entry:08X}")
        entry_calls=[]
        for y in ins[ix:end+1]:
            lines.append(f"0x{y.address:08X}: {y.mnemonic} {y.op_str}")
            if y.mnemonic in ("bl","bla") and y.operands and y.operands[0].type==PPC_OP_IMM:
                entry_calls.append(y.operands[0].imm&0xffffffff)
        lines.append("ENTRYPOINT DIRECT CALL TARGETS: "+", ".join(f"0x{x:08X}" for x in entry_calls))
        for target in entry_calls[:12]:
            if target not in addr_index: continue
            jx=addr_index[target]; je=jx
            while je < len(ins)-1 and je-jx < 700:
                if ins[je].mnemonic=="blr" and je>jx: break
                je+=1
            lines.append(f"-- ENTRY STARTUP CALLEE 0x{target:08X} --")
            for y in ins[jx:je+1]:
                lines.append(f"0x{y.address:08X}: {y.mnemonic} {y.op_str}")
    # The entrypoint tail-branches into the long-lived firmware main loop.
    # Trace that target separately: it owns the top-level app/update dispatch.
    main_target=0x8003927C
    if main_target in addr_index:
        jx=addr_index[main_target]; je=jx
        while je < len(ins)-1 and je-jx < 5000:
            if ins[je].mnemonic=="blr" and je>jx: break
            je+=1
        main_body=ins[jx:je+1]
        lines.append(f"\\nSEGABOOT POST-STARTUP MAIN LOOP 0x{main_target:08X} ({len(main_body)} instructions)")
        main_calls=[]
        for y in main_body:
            lines.append(f"0x{y.address:08X}: {y.mnemonic} {y.op_str}")
            if y.mnemonic in ("bl","bla") and y.operands and y.operands[0].type==PPC_OP_IMM:
                main_calls.append(y.operands[0].imm&0xffffffff)
        lines.append("MAIN LOOP DIRECT CALL TARGETS: "+", ".join(f"0x{x:08X}" for x in main_calls))
        # Capture indirect calls with their preceding object/vtable loads.
        for k,y in enumerate(main_body):
            if y.mnemonic=="mtctr" and any(z.mnemonic in ("bctrl","bctr") for z in main_body[k+1:k+4]):
                lines.append(f"-- MAIN LOOP INDIRECT DISPATCH @0x{y.address:08X} --")
                for z in main_body[max(0,k-8):min(len(main_body),k+5)]:
                    lines.append(f"0x{z.address:08X}: {z.mnemonic} {z.op_str}")
    # Dump the CTest/CTestMain construction chain and related factory routines.
    extra_targets=(0x8000EE7C,0x8000F490,0x8000E934,0x8000EDE8,0x8006A43C,0x8006BB08,0x8006AE94,0x8006AED8,0x8006BB28,0x8006BB70,0x8006BB8C,0x8006BBC0,0x8006BBCC,0x8006BBF8,0x8000C4C4,0x8000C5A0,0x8003724C,0x8003927C,0x80055A54,0x80055A74,0x8001C408,0x8001C2E8,0x8000BB50,0x8001C358,0x8001365C,0x80052C90,0x80052DEC,0x80052950,0x80052934,0x80059214,0x8004FF08,0x8004FF3C,0x8001E2DC,0x800541E8,0x8004FD64,0x80051190,0x80053AE4,0x80057610,0x8005975C,0x8005976C,0x80059C08,0x80051558,0x800515E0,0x800511A4,0x80055240,0x80059B10,0x80059B08,0x8001E71C,0x8001E748,0x80059494,0x80059664,0x80056D08,0x80056A08,0x8002BC78,0x8005BCA4,0x8005BB08,0x8005AE18,0x8000B338,0x80009590,0x8001C664,0x80007998,0x800078FC,0x80013754,0x8001BA08,0x8001B60C,0x8001B7E8,0x80056A08,0x80052C90,0x80052C9C,0x80052DEC,0x8001E2DC,0x80052950,0x80052934,0x80059214,0x80059D94,0x800585B0,0x80059E9C,0x80059DFC,0x80059D5C,0x800587D8,0x80059620,0x8004F174,0x8004F184,0x80055F4C,0x8005601C,0x8005605C,0x80056064,0x8005606C,0x80056074,0x800563AC,0x800563B4,0x800563C4,0x8004F3D4,0x80059664,0x8004FF08,0x80052D34,0x800541E8,0x8004FD64,0x80053AE4,0x80051190,0x8004FF60,0x8004FF3C,0x800536A8,0x80053A9C,0x80054228,0x800549F0,0x8006A25C,0x8006A2F0,0x8006A544,0x8006A0F8,0x8000BD94,0x8004FA20,0x8004F924)
    lines.append(f"\\nCTest MENU CONSTRUCTION/FAÇTORY BODIES")
    for target in extra_targets:
        if target not in addr_index: continue
        ix=addr_index[target]; end=ix
        while end < len(ins)-1 and end-ix < 700:
            if ins[end].mnemonic=="blr" and end>ix: break
            end+=1
        lines.append(f"-- CONSTRUCTION/FAÇTORY 0x{target:08X} --")
        for y in ins[ix:end+1]:
            lines.append(f"0x{y.address:08X}: {y.mnemonic} {y.op_str}")
    # Dump full bodies of methods referenced by the CLogo state-manager vtable.
    logo_targets=sorted({target for slot,target,sec in code_ptrs if 0x8006EC4C <= slot <= 0x8006EC70})
    lines.append(f"\\nCLASS VTABLE @0x8006EC38 METHOD BODIES ({len(logo_targets)} targets)")
    for target in logo_targets:
        if target not in addr_index: continue
        ix=addr_index[target]; end=ix
        while end < len(ins)-1 and end-ix < 700:
            if ins[end].mnemonic=="blr" and end>ix: break
            end+=1
        lines.append(f"-- CLASS EC38 METHOD 0x{target:08X} --")
        for y in ins[ix:end+1]:
            lines.append(f"0x{y.address:08X}: {y.mnemonic} {y.op_str}")
    # Dump the actual CLogo vtable methods (class record at 0x800D1A78 -> 0x8006ED88).
    actual_logo_targets=sorted({target for slot,target,sec in code_ptrs if 0x8006ED9C <= slot <= 0x8006EDC8})
    lines.append(f"\\nCLogo VTABLE @0x8006ED88 METHOD BODIES ({len(actual_logo_targets)} targets)")
    for target in actual_logo_targets:
        if target not in addr_index: continue
        ix=addr_index[target]; end=ix
        while end < len(ins)-1 and end-ix < 700:
            if ins[end].mnemonic=="blr" and end>ix: break
            end+=1
        lines.append(f"-- CLogo METHOD 0x{target:08X} --")
        for y in ins[ix:end+1]:
            lines.append(f"0x{y.address:08X}: {y.mnemonic} {y.op_str}")
    # Dump full bodies of methods referenced by the outer CTest class vtable.
    ctest_targets=sorted({target for slot,target,sec in code_ptrs if 0x8006EDF8 <= slot <= 0x8006EE60})
    lines.append(f"\\nCTest VTABLE METHOD BODIES ({len(ctest_targets)} targets)")
    for target in ctest_targets:
        if target not in addr_index: continue
        ix=addr_index[target]; end=ix
        while end < len(ins)-1 and end-ix < 500:
            if ins[end].mnemonic=="blr" and end>ix: break
            end+=1
        lines.append(f"-- CTest METHOD 0x{target:08X} --")
        for y in ins[ix:end+1]:
            lines.append(f"0x{y.address:08X}: {y.mnemonic} {y.op_str}")
    # Dump full bodies of methods referenced by the CTestMain vtable.
    testmain_targets=sorted({target for slot,target,sec in code_ptrs if 0x8006EE80 <= slot <= 0x8006EEF0})
    lines.append(f"\\nCTestMain VTABLE METHOD BODIES ({len(testmain_targets)} targets)")
    for target in testmain_targets:
        if target not in addr_index: continue
        ix=addr_index[target]; end=ix
        while end < len(ins)-1 and end-ix < 500:
            if ins[end].mnemonic=="blr" and end>ix: break
            end+=1
        lines.append(f"-- CTestMain METHOD 0x{target:08X} --")
        for y in ins[ix:end+1]:
            lines.append(f"0x{y.address:08X}: {y.mnemonic} {y.op_str}")
    # Dump the full caller containing the CTestMain virtual dispatch sequence.
    addr_index={x.address:i for i,x in enumerate(ins)}
    caller_sites=(0x8000C030,0x8000C1A0,0x8000C1B8)
    starts=set()
    for target in caller_sites:
        if target not in addr_index: continue
        ix=addr_index[target]; start=ix
        while start>0 and ix-start<300:
            x=ins[start]
            if x.mnemonic=="stwu" and x.operands and x.operands[0].type==CS_OP_REG and x.operands[0].reg==PPC_REG_R1:
                break
            if ins[start-1].mnemonic=="blr": break
            start-=1
        starts.add(start)
    lines.append(f"\\nCTestMain CALLER FUNCTION BODIES ({len(starts)} functions)")
    for start in sorted(starts):
        end=start
        while end<len(ins)-1 and end-start<1500:
            if ins[end].mnemonic=="blr" and end>start: break
            end+=1
        lines.append(f"-- CALLER FUNCTION 0x{ins[start].address:08X} --")
        for y in ins[start:end+1]:
            lines.append(f"0x{y.address:08X}: {y.mnemonic} {y.op_str}")
    # All direct calls and their destination addresses, useful for reconstructing menu dispatch.
    calls=[x for x in ins if x.mnemonic in ("bl","bla") and x.operands and x.operands[0].type==PPC_OP_IMM]
    lines.append(f"\nDIRECT BL CALLS: {len(calls)}")
    for x in calls[:10000]: lines.append(f"0x{x.address:08X} -> 0x{x.operands[0].imm&0xffffffff:08X}")
    # Capture PPC indirect-call dispatch sequences (virtual methods/function tables).
    indirect_sites=[]
    for idx,x in enumerate(ins):
        if x.mnemonic=="mtctr":
            tail=ins[idx+1:idx+4]
            if any(y.mnemonic in ("bctrl","bctr") for y in tail):
                indirect_sites.append((idx,x))
    lines.append(f"\\nINDIRECT CTR DISPATCH SITES: {len(indirect_sites)}")
    for idx,x in indirect_sites[:500]:
        lines.append(f"-- INDIRECT CALL @ 0x{x.address:08X} --")
        for y in ins[max(0,idx-5):min(len(ins),idx+4)]:
            lines.append(f"0x{y.address:08X}: {y.mnemonic} {y.op_str}")
    # Forward constant propagation for absolute and TOC-derived references into menu data.
    def va_to_file(va):
        for si,so,sv,sn in sections:
            if sv <= va < sv+sn: return dol+so+(va-sv)
        return None
    data_refs=[]; regs={}
    mem_mnems={"lwz","lwzu","lbz","lbzu","lhz","lha","lfs","lfd","stw","stwu","stb","sth"}
    indexed_mnems={"lwzx","lwzux","lbzx","lhzx","lhax","stwx","stwux","stbx","sthx"}
    for x in ins:
        ops=x.operands
        if x.mnemonic in mem_mnems and len(ops)>=2 and ops[-1].type==PPC_OP_MEM:
            m=ops[-1].mem; base=regs.get(m.base)
            if base is not None:
                ea=(base+m.disp)&0xffffffff
                if ea in slot_by_va or ea in string_map or 0x8006C000 <= ea < 0x8006F000:
                    fi=va_to_file(ea)
                    raw=struct.unpack_from(">I",b,fi)[0] if fi is not None and fi+4<=len(b) else None
                    data_refs.append((x,ea,raw,string_map.get(raw,"")))
        if x.mnemonic in indexed_mnems and len(ops)>=3 and ops[1].type==CS_OP_REG and ops[2].type==CS_OP_REG:
            base=regs.get(ops[1].reg); index=regs.get(ops[2].reg)
            if base is not None and 0x8006C000 <= base < 0x8006F000:
                data_refs.append((x,(base+(index or 0))&0xffffffff,None,"INDEXED base="+hex(base)+" index="+(hex(index) if index is not None else "dynamic")))
        if not ops: continue
        is_store=x.mnemonic in ("stw","stwu","stb","sth","stwx","stwux","stbx","sthx")
        dest=ops[0].reg if ops[0].type==CS_OP_REG and not is_store else None
        if dest is None: continue
        val=None
        if x.mnemonic=="lis" and len(ops)>=2 and ops[1].type==PPC_OP_IMM:
            val=(ops[1].imm<<16)&0xffffffff
        elif x.mnemonic=="li" and len(ops)>=2 and ops[1].type==PPC_OP_IMM:
            val=ops[1].imm&0xffffffff
        elif x.mnemonic in ("addi","addis") and len(ops)>=3 and ops[1].type==CS_OP_REG and ops[2].type==PPC_OP_IMM:
            base=regs.get(ops[1].reg)
            if base is not None: val=(base+(ops[2].imm if x.mnemonic=="addi" else ops[2].imm<<16))&0xffffffff
        elif x.mnemonic=="ori" and len(ops)>=3 and ops[1].type==CS_OP_REG and ops[2].type==PPC_OP_IMM:
            base=regs.get(ops[1].reg)
            if base is not None: val=(base|(ops[2].imm&0xffff))&0xffffffff
        elif x.mnemonic=="mr" and len(ops)>=2 and ops[1].type==CS_OP_REG:
            val=regs.get(ops[1].reg)
        elif x.mnemonic in ("or","add") and len(ops)>=3 and ops[1].type==CS_OP_REG and ops[2].type==CS_OP_REG:
            va=regs.get(ops[1].reg); vb=regs.get(ops[2].reg)
            if va is not None and vb is not None: val=(va|vb) if x.mnemonic=="or" else (va+vb)&0xffffffff
        elif x.mnemonic=="lwz" and len(ops)>=2 and ops[-1].type==PPC_OP_MEM:
            m=ops[-1].mem; base=regs.get(m.base)
            if base is not None:
                fi=va_to_file((base+m.disp)&0xffffffff)
                if fi is not None and fi+4<=len(b): val=struct.unpack_from(">I",b,fi)[0]
        if val is None: regs.pop(dest,None)
        else: regs[dest]=val
        if x.mnemonic in ("bl","bla","b","bc","bclr","bcctr"):
            for r in range(3,13): regs.pop(r,None)
    lines.append(f"\\nCONSTANT-PROPAGATED MENU/DATA REFERENCES: {len(data_refs)}")
    for x,ea,raw,resolved in data_refs[:1000]:
        extra=f" -> 0x{raw:08X} {resolved}" if raw is not None else (f" {resolved}" if resolved else "")
        lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str} [EA 0x{ea:08X}]{extra}")
    if app_src_off is not None and app_size and app_src_off+app_size<=len(b):
        app_bytes=b[app_src_off:app_src_off+app_size]
        app_ins=list(md.disasm(app_bytes,0x81300000))
        app_lines=["SEGABOOT SECONDARY APPLOADER DISASSEMBLY",
                   "Firmware bytes are never included.",
                   f"IMAGE SHA256: {hashlib.sha256(b).hexdigest()}",
                   f"DATE: {date}",
                   f"HEADER WORD +0x10: 0x{app_entry:08X}",
                   f"SOURCE FILE OFFSET: 0x{app_src_off:X}",
                   f"BODY LENGTH: 0x{app_size:X}",
                   f"ALIGNED READ LENGTH: 0x{app_aligned:X}",
                   "LOAD ADDRESS: 0x81300000",
                   f"DECODED PPC INSTRUCTIONS: {len(app_ins):,}"]
        from collections import Counter
        call_targets=Counter()
        for x in app_ins:
            if x.mnemonic in ("bl","bla") and x.operands and x.operands[0].type==PPC_OP_IMM:
                call_targets[x.operands[0].imm&0xffffffff]+=1
        app_lines.append(chr(10)+"DIRECT CALL TARGETS:")
        for target,count in call_targets.most_common():
            app_lines.append(f"0x{target:08X}: {count}")
        app_byaddr={x.address:x for x in app_ins}
        for center, before, after, label in (
            (0x81300384, 20, 20, "ORIGINAL OSReboot CALLSITE"),
            (0x81300604, 0, 180, "OSReboot ENTRY BODY"),
        ):
            app_lines.append(chr(10)+label+f" @ 0x{center:08X}")
            for address in range(center-before*4, center+(after+1)*4, 4):
                x=app_byaddr.get(address)
                if x is not None:
                    app_lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str}")
        branch_targets=set()
        for x in app_ins:
            if x.mnemonic in ("b","ba","bl","bla","bc","bcl") and x.operands and x.operands[0].type==PPC_OP_IMM:
                branch_targets.add(x.operands[0].imm & 0xFFFFFFFF)
        padding_words={0x00000000,0xFFFFFFFF}
        caves=[]
        run_start=None
        run_words=[]
        for pos in range(0,len(app_bytes)-3,4):
            word=struct.unpack_from(">I",app_bytes,pos)[0]
            if word in padding_words:
                if run_start is None:
                    run_start=pos
                    run_words=[]
                run_words.append(word)
            else:
                if len(run_words)>=8:
                    lo=0x81300000+run_start
                    hi=0x81300000+pos
                    refs=sorted(t for t in branch_targets if lo<=t<hi)
                    caves.append((lo,hi,len(run_words),refs))
                run_start=None
                run_words=[]
        if len(run_words)>=8:
            lo=0x81300000+run_start
            hi=0x81300000+len(app_bytes)
            refs=sorted(t for t in branch_targets if lo<=t<hi)
            caves.append((lo,hi,len(run_words),refs))
        app_lines.append(chr(10)+f"ZERO/0xFFFFFFFF PADDING CANDIDATES (>=32 bytes): {len(caves)}")
        for lo,hi,count,refs in caves:
            app_lines.append(f"0x{lo:08X}-0x{hi:08X} ({count*4} bytes); direct branch refs: "+
                             (", ".join(f"0x{x:08X}" for x in refs) if refs else "none found"))
        app_lines.append(chr(10)+"HEADER/BOOT/DI CONSTANT REFERENCES:")
        for value in (0x812002A4,0x812FDFF0,0x812FDFEC,0x811FFF00,0x81300000,0xCC006000,0xCC006014,0xCC006018,0xCC00601C,0x800000F4,0x80003100,0x00002440,0x00002460):
            needle=struct.pack(">I",value)
            hits=[m.start() for m in re.finditer(re.escape(needle),app_bytes)]
            app_lines.append(f"0x{value:08X}: "+(", ".join(f"file+0x{h:X}/VA 0x{0x81300000+h:08X}" for h in hits[:32]) if hits else "no aligned raw hit"))
        app_lines.append(chr(10)+"PRINTABLE ASCII STRINGS:")
        for m in re.finditer(rb"[ -~]{4,}",app_bytes):
            raw=m.group(0)
            if len(raw)<=160:
                app_lines.append(f"file+0x{m.start():X}/VA 0x{0x81300000+m.start():08X}: {raw.decode('ascii','replace')}")
        app_lines.append(chr(10)+"FULL DISASSEMBLY:")
        for x in app_ins:
            app_lines.append(f"0x{x.address:08X}: {x.mnemonic} {x.op_str}")
        app_output=a.output.with_name("segaboot-apploader-disasm.txt")
        app_output.write_text(chr(10).join(app_lines)+chr(10),encoding="utf-8")
        print(f"Wrote {app_output}: {len(app_ins):,} PPC instructions")
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(f"Wrote {a.output}: {len(lines):,} lines; {len(ins):,} PPC instructions; {len(slots)} string pointers; {len(toc_hits)} TOC hits")

if __name__=="__main__": main()
