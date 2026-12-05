.macro os3k_br op,target
.Lcrt_br\@: \op \target
.Lcrt_end\@:
.pushsection .os3k.edges
.long .Lcrt_br\@,.Lcrt_end\@,\target,.Lcrt_br\@+2
.long 0
.popsection
.endm
/* OS3K supplies A5 and the normal C argument frame on each dispatch. */
.section .text.Os3kEntry,"ax"
.balign 2
.globl Os3kEntry
.type Os3kEntry,@function
Os3kEntry:
    cmpi.l  #0x18, 4(%sp)           /* MSG_INIT */
    os3k_br bne.s,.Ldispatch

    move.l  %a2,-(%sp)
    lea     Os3kEntry(%pc), %a2
    suba.l  #__os3k_entry_offset, %a2

    move.l  %a2, %a0
    adda.l  #__os3k_image_offset, %a0
    move.l  %a5, %a1
    move.l  #__os3k_image_size, %d1
    os3k_br beq.s,.Lclear_setup
.Lcopy:
    move.w  (%a0)+, (%a1)+
    subq.l  #2, %d1
    os3k_br bne.s,.Lcopy

.Lclear_setup:
    /* A1 already follows the data image. Clear any alignment gap as well
       as BSS storage, through the end of the applet RAM allocation. D1 is
       zero after the copy (including an empty image). Register stores avoid
       the original 68000 CLR instruction's read-before-write bus cycle. */
    move.l  #__os3k_clear_size, %d0
    os3k_br beq.s,.Ltable_setup
.Lclear:
    move.w  %d1, (%a1)+
    subq.l  #2, %d0
    os3k_br bne.s,.Lclear

.Ltable_setup:
    lea     __os3k_fixups_offset(%a2), %a0
    move.l  #__os3k_fixups_size, %d1
    os3k_br beq.s,.Linitialized
.Lfixup:
    move.l  (%a0)+, %d0
    move.l  %a5, %a1
    adda.l  %d0, %a1
    move.l  (%a1), %d0
    os3k_br bmi.s,.Lram
    add.l   %a2, %d0
    os3k_br bra.s,.Lstore
.Lram:
    bclr    #31, %d0
    add.l   %a5, %d0
.Lstore:
    move.l  %d0, (%a1)
    subq.l  #4, %d1
    os3k_br bne.s,.Lfixup

.Linitialized:
    move.l  (%sp)+,%a2
.Ldispatch:
    /* Same full-width fallback, with a declared tail group for native ld. */
.Ldispatch_group:
    lea     0(%pc), %a0
    adda.l  #0, %a0
    .reloc .-4,R_68K_PC32,BwProcessMessage+4
    jmp     (%a0)
.Ldispatch_end:
    .pushsection .os3k.groups
    .long .Ldispatch_group,.Ldispatch_end
    .long 4
    .popsection

.size Os3kEntry, .-Os3kEntry

.section .note.GNU-stack,"",@progbits
