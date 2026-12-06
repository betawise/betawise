/* Copy this entire blob to even-addressed RAM before calling it.
 * No arguments; D0=0 after the delay, D0=-1 if watchdog EN was set.
 * Writes only its two-byte stack save. No ROM calls or peripheral writes.
 */
.section .text.PowerWorker,"ax",@progbits
.balign 2
.globl PowerWorker, PowerWorkerEnd
.type PowerWorker,@function
PowerWorker:
    move.w %sr,-(%sp)
    ori.w #0x0700,%sr
    move.w 0xfffffb0a,%d0
    btst #0,%d0
    bne.s .Lwatchdog
    move.l #0x01000000,%d0
.Lwait:
    subq.l #1,%d0
    bne.s .Lwait
.Lreturn:
    move.w (%sp)+,%sr
    rts
.Lwatchdog:
    moveq #-1,%d0
    bra.s .Lreturn
PowerWorkerEnd:
.size PowerWorker,PowerWorkerEnd-PowerWorker
