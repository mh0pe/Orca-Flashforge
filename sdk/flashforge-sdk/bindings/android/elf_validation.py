"""Validate the ABI and 16 KiB memory protection layout of an Android JNI ELF.

Android rounds both ends of GNU_RELRO protection to whole runtime pages. See
https://android.googlesource.com/platform/bionic/+/refs/heads/main/linker/linker_phdr.cpp
This validates binary layout, not Android execution or final APK ZIP alignment.
"""
PAGE_SIZE = 16384
PT_LOAD = 1
PT_GNU_RELRO = 0x6474E552
PF_WRITE = 2


def validate_android_elf(raw):
    if len(raw) < 64 or raw[:4] != b"\x7fELF" or raw[4:6] != bytes([2, 1]):
        raise ValueError("expected a little-endian 64-bit ELF shared library")
    if int.from_bytes(raw[16:18], "little") != 3 or int.from_bytes(raw[18:20], "little") != 183:
        raise ValueError("expected ET_DYN AArch64 Android shared library")
    program_offset = int.from_bytes(raw[32:40], "little")
    entry_size = int.from_bytes(raw[54:56], "little")
    program_count = int.from_bytes(raw[56:58], "little")
    if not program_count or entry_size < 56 or program_offset + program_count * entry_size > len(raw):
        raise ValueError("invalid or missing ELF program header table")
    alignments = []
    loads = []
    relro = []
    for index in range(program_count):
        offset = program_offset + index * entry_size
        header = raw[offset:offset + entry_size]
        program_type = int.from_bytes(header[:4], "little")
        flags = int.from_bytes(header[4:8], "little")
        file_offset = int.from_bytes(header[8:16], "little")
        virtual_address = int.from_bytes(header[16:24], "little")
        file_size = int.from_bytes(header[32:40], "little")
        memory_size = int.from_bytes(header[40:48], "little")
        alignment = int.from_bytes(header[48:56], "little")
        end = virtual_address + memory_size
        if end > 2**64:
            raise ValueError("ELF virtual address range overflows")
        if program_type == PT_GNU_RELRO:
            relro.append((virtual_address, end))
        if program_type != PT_LOAD:
            continue
        if alignment < PAGE_SIZE or alignment & (alignment - 1):
            raise ValueError("ELF PT_LOAD alignment must be a power of two of at least 16384 bytes")
        if file_offset % alignment != virtual_address % alignment:
            raise ValueError("ELF PT_LOAD offset and virtual address are not congruent")
        if file_size > memory_size or (file_size and file_offset + file_size > len(raw)):
            raise ValueError("ELF PT_LOAD range is invalid")
        alignments.append(alignment)
        loads.append((virtual_address, end, flags))
    if not alignments:
        raise ValueError("ELF has no PT_LOAD segments")

    # Merge declared ranges so adjacent RELRO records can legitimately share a page.
    declared = []
    for start, end in sorted(relro):
        if not any(lower <= start and end <= upper for lower, upper, _ in loads):
            raise ValueError("ELF GNU_RELRO range is not contained in a PT_LOAD segment")
        if declared and start <= declared[-1][1]:
            declared[-1] = (declared[-1][0], max(declared[-1][1], end))
        else:
            declared.append((start, end))

    for start, end in relro:
        protected_start = start // PAGE_SIZE * PAGE_SIZE
        protected_end = (end + PAGE_SIZE - 1) // PAGE_SIZE * PAGE_SIZE
        for lower, upper, flags in loads:
            if not flags & PF_WRITE:
                continue
            overlap_start = max(lower, protected_start)
            overlap_end = min(upper, protected_end)
            if overlap_start < overlap_end and not any(
                first <= overlap_start and overlap_end <= last for first, last in declared
            ):
                raise ValueError("ELF GNU_RELRO protects a 16KiB page containing writable data outside RELRO")
    return {
        "minimum_elf_load_alignment": min(alignments),
        "gnu_relro_segments": len(relro),
        "gnu_relro_16k_compatible": True,
    }
