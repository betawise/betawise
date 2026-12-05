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

    movem.l %d2/%a2-%a3,-(%sp)
    lea     Os3kEntry(%pc), %a2
    suba.l  #__os3k_entry_offset, %a2

    move.l  %a2, %a0
    adda.l  #__os3k_image_offset, %a0
    move.l  %a5, %a1
    move.l  #__os3k_image_size, %d0
.Lcopy:
    tst.l   %d0
    os3k_br beq.s,.Lclear_setup
    move.b  (%a0)+, (%a1)+
    subq.l  #1, %d0
    os3k_br bra.s,.Lcopy

.Lclear_setup:
    move.l  %a5, %a1
    adda.l  #__os3k_bss_offset, %a1
    move.l  #__os3k_bss_size, %d0
.Lclear:
    tst.l   %d0
    os3k_br beq.s,.Lgot_setup
    clr.b   (%a1)+
    subq.l  #1, %d0
    os3k_br bra.s,.Lclear

.Lgot_setup:
    move.l  %a5, %a3
    move.l  #__os3k_got_size, %d2
.Lgot:
    /* A zero GOT word can refer to the header at flash offset zero. */
    tst.l   %d2
    os3k_br beq.s,.Ltable_setup
    move.l  (%a3), %d0
    os3k_br bsr.s,.Lrebase
    move.l  %d0, (%a3)+
    subq.l  #4, %d2
    os3k_br bra.s,.Lgot

.Ltable_setup:
    move.l  %a2, %a0
    adda.l  #__os3k_fixups_offset, %a0
    move.l  %a2, %a3
    adda.l  #__os3k_fixups_end, %a3
.Lfixup:
    cmpa.l  %a3, %a0
    os3k_br beq.s,.Linitialized
    move.l  (%a0)+, %d0
    move.l  %a5, %a1
    adda.l  %d0, %a1
    move.l  (%a1), %d0
    os3k_br bsr.s,.Lrebase
    move.l  %d0, (%a1)
    os3k_br bra.s,.Lfixup

.Linitialized:
    movem.l (%sp)+,%d2/%a2-%a3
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

.Lrebase:
    tst.l   %d0
    os3k_br bmi.s,.Lram
    add.l   %a2, %d0
    rts
.Lram:
    bclr    #31, %d0
    add.l   %a5, %d0
    rts
.size Os3kEntry, .-Os3kEntry

.section .note.GNU-stack,"",@progbits
