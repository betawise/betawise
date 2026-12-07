/* Start the interpreter on an applet-owned stack. Suspended frames must survive
 * return to firmware and other applets' use of the firmware dispatch stack. */
.text
.globl neo_stack_enter
.type neo_stack_enter,@function
neo_stack_enter:
    move.l 4(%sp),%a0
    move.l 8(%sp),%a1
    move.l %a0,%sp
    jsr (%a1)
    illegal
.size neo_stack_enter,.-neo_stack_enter
.section .note.GNU-stack,"",@progbits
