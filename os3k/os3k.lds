/* The ELF is linked at flash-relative addresses and tagged RAM addresses.
 * objcopy uses the LMAs to lay out the flat OS3K image in this order:
 * header, bounded RAM fixup offsets, initialized data, code/rodata,
 * and footer. The NOBITS section contributes only to the RAM allocation.
 */
OUTPUT_FORMAT(elf32-m68k)
ENTRY(Os3kEntry)
PROVIDE(__os3k_direct_entry = 0);
PROVIDE(__os3k_minimal_startup = 0);

MEMORY
{
    rom (rx) : ORIGIN = 0, LENGTH = 16M
    ram (rw) : ORIGIN = 0x80000000, LENGTH = 16M
}

SECTIONS
{
    os3k_header : {
        KEEP(*(os3k_header))
    } > rom

    .data.reloc : {
        KEEP(*(.os3k.fixups))
        __os3k_fixups_end = ABSOLUTE(.);
    } > rom

    .rom.ram : {
        *(.data .data.*)
        . = ALIGN(2);
    } > ram AT > rom

    .rom : {
        /* Large font packages need tables on both sides of their handler. */
        *FontApplet.o(.rodata.GLYPHS .rodata.GLYPH_DATA .rodata.GLYPH_OFFSETS .rodata.GLYPH_WIDTHS)
        KEEP(*(.text.Os3kEntry))
        /* OS3K_PLACEMENT_BEGIN */
        *(.text .text.*)
        *(.rodata .rodata.*)
        /* OS3K_PLACEMENT_END */
        . = ALIGN(2);
        KEEP(*(os3k_footer))
    } > rom

    .ram (NOLOAD) : {
        __os3k_direct_ram_start = .;
        KEEP(*(.font.ram))
        __os3k_direct_ram_end = .;
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(4);
    } > ram

    __os3k_entry_offset = ABSOLUTE(Os3kEntry);
    __os3k_fixups_offset = ABSOLUTE(ADDR(.data.reloc));
    __os3k_fixups_size = __os3k_fixups_end - __os3k_fixups_offset;
    __os3k_image_offset = LOADADDR(.rom.ram);
    __os3k_image_size = SIZEOF(.rom.ram);
    __os3k_bss_offset = ADDR(.ram) - ORIGIN(ram);
    __os3k_bss_size = SIZEOF(.ram);
    __os3k_rom_size = ADDR(.rom) + SIZEOF(.rom);
    __os3k_ram_size = __os3k_bss_offset + __os3k_bss_size;

    __os3k_clear_size = __os3k_ram_size - __os3k_image_size;

    .forbidden.got : { *(.got .got.* .igot .igot.*) } > ram

    /DISCARD/ : {
        *(.comment .note* .eh_frame* .os3k.relax .os3k.groups .os3k.regions .os3k.edges .os3k.opaque .os3k.runtime .os3k.fixed .os3k.insns .os3k.gasedges)
    }
}

ASSERT(SIZEOF(os3k_header) == 0x94, "OS3K applet header must be 148 bytes")
ASSERT(ADDR(.rom.ram) == ORIGIN(ram), "initialized data must begin at A5")
ASSERT(SIZEOF(.forbidden.got) == 0, "GOT objects are unsupported; rebuild with the OS3K ELF toolchain")

/* A direct entry may be called before MSG_INIT and cannot rely on startup. */
ASSERT(!__os3k_direct_entry || __os3k_image_size == 0,
       "direct entry must not require initialized writable data")
ASSERT(!__os3k_direct_entry || SIZEOF(.ram) == (__os3k_direct_ram_end - __os3k_direct_ram_start),
       "direct entry must not require implicit BSS")

/* CRT word loops rely on the SDK's even ROM/RAM layout and the ABI's
 * word-aligned A5. These assertions also cover zero-sized regions. */
ASSERT((__os3k_image_offset & 1) == 0
       && (__os3k_image_size & 1) == 0 && (__os3k_clear_size & 1) == 0,
       "CRT copy and clear sizes must be even")
ASSERT(__os3k_ram_size >= __os3k_image_size,
       "initialized data must fit applet RAM")
ASSERT(!__os3k_minimal_startup || __os3k_ram_size == 0,
       "minimal CRT requires zero applet RAM; use OS3K_CRT=full")

/* The fixed header precedes the fixup table; CRT uses a d16(A2) LEA. */
ASSERT(__os3k_fixups_offset <= 0x7FFF,
       "CRT fixup table offset must fit a signed 16-bit displacement")
