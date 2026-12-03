"""Static checks for the fixed SegaBoot OSReboot diagnostic patch."""

import unittest


def ppc_branch(from_address, to_address, link=False):
    displacement = to_address - from_address
    if displacement & 3:
        return 0
    if displacement < -0x02000000 or displacement > 0x01FFFFFC:
        return 0
    return (0x48000001 if link else 0x48000000) | (displacement & 0x03FFFFFC)


def ppc_addi(rd, ra, immediate):
    return (14 << 26) | (rd << 21) | (ra << 16) | (immediate & 0xFFFF)


def ppc_or(rs, ra, rb):
    return (31 << 26) | (rs << 21) | (ra << 16) | (rb << 11) | (444 << 1)


def ppc_crxor(bt, ba, bb):
    return (19 << 26) | (bt << 21) | (ba << 16) | (bb << 11) | (193 << 1)


class OsRebootDiagnosticPatchTests(unittest.TestCase):
    def test_exact_branch_encodings(self):
        # The v19 callsite/trampoline remains unchanged.
        self.assertEqual(ppc_branch(0x81300384, 0x8130EB20, True), 0x4800E79D)
        self.assertEqual(ppc_branch(0x8130EB30, 0x81300604), 0x4BFF1AD4)

        # Only the existing UNKNOWN STATE error-path entry is redirected.
        self.assertEqual(ppc_branch(0x81300810, 0x8130EB40), 0x4800E330)
        self.assertEqual(ppc_branch(0x8130EB50, 0x81300444, True), 0x4BFF18F5)
        self.assertEqual(ppc_branch(0x8130EB58, 0x81300814), 0x4BFF1CBC)

    def test_handler_and_format_fit_verified_padding(self):
        cave_start = 0x8130EB20
        cave_end = cave_start + 0x80
        trampoline = (0x8130EB20, 0x8130EB34)
        handler = (0x8130EB40, 0x8130EB5C)
        format_start = 0x8130EB60
        format_end = format_start + len(b"OSReboot unknown state=%08X") + 2

        self.assertLessEqual(cave_start, trampoline[0])
        self.assertLessEqual(trampoline[1], handler[0])
        self.assertLessEqual(handler[1], format_start)
        self.assertLessEqual(format_end, cave_end)

    def test_handler_instruction_words(self):
        # mr r4,r0; lis/ori absolute format address; crclr cr1eq;
        # restore original message pointer with addi r3,r29,0xdc.
        self.assertEqual(ppc_or(0, 4, 0), 0x7C040378)
        self.assertEqual((15 << 26) | (3 << 21) | 0x8130, 0x3C608130)
        self.assertEqual((24 << 26) | (3 << 21) | (3 << 16) | 0xEB60, 0x6063EB60)
        self.assertEqual(ppc_crxor(6, 6, 6), 0x4CC63182)
        self.assertEqual(ppc_addi(3, 29, 0xDC), 0x387D00DC)


if __name__ == "__main__":
    unittest.main()
