"""Regressions for Android load/RELRO validation, using synthetic ELF headers.

These inputs exercise the validator only. They are not executable libraries or
evidence of Android linking, packaging, or runtime support.
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from elf_validation import PT_GNU_RELRO, PT_LOAD, validate_android_elf


def fixture(loads, relro=(), alignment=16384):
    headers = []
    for start, end, flags in loads:
        headers.append(struct.pack("<IIQQQQQQ", PT_LOAD, flags, start % alignment,
                                   start, start, 0, end - start, alignment))
    for start, end in relro:
        headers.append(struct.pack("<IIQQQQQQ", PT_GNU_RELRO, 4, 0,
                                   start, start, 0, end - start, 1))
    raw = bytearray(64)
    raw[:6] = b"\x7fELF\x02\x01"
    struct.pack_into("<HH", raw, 16, 3, 183)
    struct.pack_into("<Q", raw, 32, 64)
    struct.pack_into("<HH", raw, 54, 56, len(headers))
    return bytes(raw) + b"".join(headers)


class ElfValidation(unittest.TestCase):
    def test_aligned_relro_and_following_writable_page(self):
        metadata = validate_android_elf(fixture([(0x4000, 0x9000, 6)], [(0x4000, 0x8000)]))
        self.assertEqual(metadata["minimum_elf_load_alignment"], 16384)
        self.assertTrue(metadata["gnu_relro_16k_compatible"])

    def test_relro_at_load_end_with_no_other_writable_page_bytes(self):
        validate_android_elf(fixture([(0x4000, 0x5800, 6), (0x8000, 0x9000, 6)], [(0x4000, 0x5800)]))

    def test_adjacent_writable_load_sharing_relro_tail_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "outside RELRO"):
            validate_android_elf(fixture([(0x4000, 0x5800, 6), (0x5800, 0x6000, 6)], [(0x4000, 0x5800)]))

    def test_writable_prefix_on_rounded_relro_start_page_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "outside RELRO"):
            validate_android_elf(fixture([(0x4000, 0x8000, 6)], [(0x5000, 0x8000)]))

    def test_writable_suffix_in_containing_load_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "outside RELRO"):
            validate_android_elf(fixture([(0x4000, 0x8000, 6)], [(0x4000, 0x5800)]))

    def test_adjacent_declared_relro_ranges_can_share_a_page(self):
        validate_android_elf(fixture([(0x4000, 0x8000, 6)], [(0x4000, 0x5800), (0x5800, 0x8000)]))

    def test_4k_aligned_load_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "at least 16384"):
            validate_android_elf(fixture([(0x4000, 0x8000, 6)], alignment=4096))

    def test_header_bounds_and_host_architecture_are_rejected(self):
        valid = fixture([(0x4000, 0x8000, 6)])
        with self.assertRaisesRegex(ValueError, "header table"):
            validate_android_elf(valid[:-1])
        invalid = bytearray(valid)
        struct.pack_into("<H", invalid, 18, 62)
        with self.assertRaisesRegex(ValueError, "AArch64"):
            validate_android_elf(invalid)


if __name__ == "__main__":
    unittest.main(verbosity=2)
