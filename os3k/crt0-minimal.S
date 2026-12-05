/* Explicit Makefile opt-in for applets without initialized data or BSS.
 * The ordinary linker-script assertion checks the final applet RAM size. */
.section .text.Os3kEntry,"ax"
.balign 2
.globl Os3kEntry
.type Os3kEntry,@function
Os3kEntry:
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

.globl __os3k_minimal_startup
.set __os3k_minimal_startup,1
.section .note.GNU-stack,"",@progbits
