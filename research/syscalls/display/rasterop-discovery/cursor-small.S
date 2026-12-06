/* Research alternatives. Require recognized Neo firmware before use.
 * Unlike cursor-resolver.c, these do not validate pointer bounds/layout.
 */
.macro lookup name, live=0, checked=0
.section .text.\name,"ax"
.global \name
\name:
.if \live
 movea.l 0x28.w,%a0
.else
 movea.l 4(%sp),%a0
.endif
 movea.l 14(%a0),%a0
 movea.l 4(%a0),%a0
.if \checked
 cmpi.l #0x48e72318,(%a0)
 bne.s 1f
 cmpi.w #0x267c,4(%a0)
 bne.s 1f
.endif
 move.l 6(%a0),%d0
 rts
.if \checked
1: moveq #0,%d0
 rts
.endif
.endm
lookup cursor_small_handler
lookup cursor_small_live,1
lookup cursor_small_checked_handler,0,1
lookup cursor_small_checked_live,1,1
.section .note.GNU-stack,"",@progbits
