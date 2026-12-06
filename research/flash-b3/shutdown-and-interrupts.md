# On/Off, watchdogs and synchronous flash operations

ROM investigation and user-reported hardware follow-up, 2026-12-05. The ROM
inspection was read-only; the diagnostic performs no flash operations. The
previous chat claim that masking keyboard interrupts would defer the physical
On/Off button is contradicted by the user's AS3000 test below.

## Conclusion and qualification boundary

Physical follow-up reported by the user: on AS3000, the DebugTool RAM routine
returned 0 without key presses; on a second run an On/Off press turned it off
and it came back in AlphaWord. The cursor continued blinking during the first
run, consistent with independent LCD-controller blinking. This establishes
interruption despite CPU interrupt masking on that tested unit. Power-rail and
reset-line measurements were not taken; do not label it a measured power cut
rather than reset. Neo and USB-powered behavior remain untested.

Automatic power-off can be disabled, and ordinary interrupts can be blocked
while a RAM worker programs flash. **The AS3000 hardware test shows that CPU
interrupt masking does not inhibit On/Off. Neo inhibition and any GPIO override
remain unverified. Do not promise physical-button inhibition in the archive.**

The ROM evidence points to a separate hardware power-switch path, rather than
On/Off being an ordinary keyboard event. Firmware has an output that requests
power-off; finding this output does not establish a veto over the physical
switch. A traced mainboard circuit or a non-writing physical test is needed
to distinguish a direct hardware toggle from any software-inhibitable path.

## ROM findings

Main-ROM identities are pinned by `research/abi-audit/rom-inventory.json`.
The older `neo_3_21.dis` scratch filename corresponds to that inventory's
Neo 2013 `neo_3_15` image; use the image hash rather than that filename as
the version authority. SmallROM inputs and their hashes are printed by:

```sh
python3 research/flash-b3/check-power-paths.py
```

Run from the Betawise root. This checks original image hashes, watchdog-disable
instructions and the power-output pulse prefixes. It does not execute them.
Broader control-flow observations below come from disassembly, not those byte
assertions alone.

| Item | AS3000 System 3.01 | Neo 2005 | Neo 2013 |
|---|---|---|---|
| SmallROM disables WATCHDOG | 400440 | 40043A | 40043A |
| Automatic-off callback pulse prefix | 4D16B8 | 5D56E8 | 426B48 |
| Other off-request pulse prefix | 4D16F6 | 5D5726 | 426B86 |
| Output | PF3 | PF2 | PF2 |

Each startup instruction is `MOVE.W #0,$FFFFFB0A`: watchdog EN is cleared.
Search of the inspected main-ROM disassemblies found no direct watchdog
re-enable. The AS3000 word FB0A at 4D7D16 is a BSR displacement, not a register
access. Absence of direct references does not exclude computed accesses by
other applets; check the actual watchdog register on entry to a future worker.

AS3000 4D12EE registers callback 4D16B6 for interrupt source 10h (RTC).
The callback clears PF3 at FFFFF431, waits 100 centiseconds through the native
sleep service, then sets PF3 again. Neo 2013 426782 similarly registers 426B46,
which pulses PF2. The second pulse routines occur in the two-button-on admission
logic, used to reject unwanted startup. They are not evidence of a shutdown
notification delivered to applets before a physical press removes power.

Both ordinary keyboard maps contain logical codes 00h..50h plus FFh holes;
On/Off has no ordinary mapped event. Matrix position 69h is Enter (logical
40h), used by two-button-on admission, not On/Off. The AS3000 matrix uses
Port A plus the external selector latch and Port D inputs; Neo uses Port B
selection and Port D inputs. Do not confuse matrix wake IRQ4 with the separate
physical power switch.

The AS3000 board inventory shows HC74A and HC132A near the power switch,
consistent with external latch/debounce logic, but it supplies no netlist.
The keyboard-mod author's [assembly instructions](https://tilde.club/~jy4m/alphasmart/instructions.pdf)
and [design discussion](https://geekhack.org/index.php?topic=101010.0)
describe a physical DIP switch to disconnect On/Off. These corroborate a
separate switch but do not establish how its mainboard circuit can be gated.
No corresponding Neo mainboard netlist was located.

`SetAutoPowerOffEnabled(false)` suppresses RTC alarm scheduling. Preserve and
restore its old value. `SetIdleSleepEnabled(false)` suppresses the ROM idle
STOP path. Neither is documented as inhibiting the physical On/Off switch.

## Watchdogs, nonmaskable events and flash execution

Primary processor references:

- [MC68EZ328 user manual](https://www.nxp.com/docs/en/reference-manual/MC68EZ328UM.pdf):
  system control, interrupt controller, RTC and in-circuit emulation sections.
- [MC68VZ328 user manual](https://www.nxp.com/docs/en/user-guide/MC68VZ328UM.pdf):
  system control, interrupt controller, RTC and in-circuit emulation chapters.

The RTC watchdog at FFFFFB0A defaults enabled after CPU reset. EN=bit0;
ISEL=bit1 chooses reset (0) or interrupt (1). Its roughly two-second timeout
continues independently of firmware scheduling. Reset mode bypasses SR masking.
Firmware startup disables it on all three inspected images. A flash worker
should verify EN=0 or explicitly handle a nonstandard enabled configuration;
it must not depend on a masked firmware ISR to feed an enabled watchdog.

The separate hardware watchdog is a bus timeout monitor, controlled by SCR
BETEN at FFFFF000. It produces a bus-error exception for an unterminated bus
cycle, not a periodic reset for spending seconds polling flash. The startup
SCR values leave it enabled. Keep valid bus cycles and existing protection;
disabling this monitor is not needed merely because an erase is slow.

SR IPL=7 blocks ordinary levels 1..6: keyboard, RTC, timers, UART, USB external
interrupts and the watchdog's interrupt mode. Level-7 EMUIRQ/hardware-debug
events remain nonmaskable. No normal power-button connection to EMUIRQ was
identified; do not assert absence of such wiring without a board trace.
External reset and synchronous exceptions (including bus/address errors)
also bypass the ordinary interrupt mask. Exception vectors in RAM do not help
if their handlers still execute from the busy flash chip.

The current FileManager worker already raises IPL to 7, executes its busy
loop from RAM, returns flash to array-read mode and restores SR afterward.
It does not inspect watchdog state or implement an NMI/exception-safe RAM
handler. Vendor AS3000 flash wrappers use the same mask/RAM-worker pattern.
This is support for synchronous execution, not a proof of physical-button
inhibition or full hardware safety.

## Why the current emulator cannot settle On/Off

AS3000 `alphasma3k.cpp` exposes ordinary matrix keys and synthesizes IRQ4 on
their transitions. It has no On/Off input or external power-latch circuit.
Neo `alphasneo.cpp` models matrix interrupts and an on-chip watchdog, but also
has no On/Off input or qualified mainboard power circuit. Its IRQ delivery
loop only drives levels 1..6. A passing test there cannot establish physical
On/Off or level-7 immunity. No screen inference was used in this investigation.

## Required non-writing hardware qualification

The [34-byte DebugTool routine and optional applet](power-key/README.md) now
provide this diagnostic. They perform no flash commands. The worker checks
watchdog EN rather than modifying it; the wrapper additionally saves/disables/
restores automatic-off and idle-sleep policy.

Use a backed-up/disposable session and a diagnostic that performs no flash
commands. Display a busy indication, check watchdog state, disable auto-off,
and execute a bounded RAM-only loop with IPL=7. Verify normal return without
pressing anything first. Then repeat with a brief On/Off press, a held press
longer than the critical section, and repeated presses, separately on AS3000
and Neo. Observe whether execution continues, restarts or actually loses
power; a rail/reset measurement would distinguish these directly.

If execution survives while masked, also check delivery immediately afterward:
a pending edge, held level or queued event must not trigger shutdown between
successive flash commands. A release/debounce policy can then be implemented
against the measured path. If the switch directly toggles the power latch,
software cannot defer it merely by masking interrupts. USB-powered behavior
must be qualified separately rather than inferred from battery behavior.

Current result: three static ROM checks pass; watchdog startup and automatic-off
paths identified; the user's AS3000 test was interrupted by On/Off with CPU
interrupts masked. **Neo behavior, GPIO inhibition and board-level NMI/reset
wiring remain unqualified.** No firmware or SmallROM modification is justified
by this evidence.

## SmallROM and main-ROM updater interrupt policy

SmallROM warm updater entry 400420 is `ORI.W #2700,SR` followed by a jump:
AS3000 to 402032, Neo 2005 to 4014C2, Neo 2013 to 401642. This instruction
sets supervisor mode and IPL=7; it does not disable physical power switching.
Cold reset entry 40042A also establishes SR=2700, disables WATCHDOG and masks
the interrupt controller (IMR=00FFFFFF). Warm updater entry does not rerun
the cold watchdog initialization; it inherits that register's current state.

SmallROM transport loops poll rather than relying on normal firmware ISRs:
AS3000 402120, Neo 2005 4015B0, Neo 2013 401730. For example, the AS3000 loop
polls USB handling at 400C3A and UART status at FFFFF904; it dispatches a serial
receive through 4030FA. There is no normal applet event loop or automatic-off
callback executing in this environment. No interrupt-unmask instruction was
identified in the old SmallROM updater; the Neo 2013 mask/restore helper at
402EB4 restores its incoming SR, which is already masked on this entry path.

The main-ROM System/Manager service is different. Focus entry disables idle
sleep (AS3000 4C0166, Neo 2013 41016E); it does not globally hold IPL=7 for
the entire session. Its serial receive callback is AS3000 4C0B18 / Neo 2013
410B60. Main-ROM programming/erase wrappers surround their RAM-worker calls
with save-SR/mask and restore-SR helpers:

| Main ROM | Program wrapper | Save SR / IPL=7 | Restore SR |
|---|---|---|---|
| AS3000 | 4C2B06 | 4D12C4 | 4D12CC |
| Neo 2013 | 412D1A | 426758 | 426760 |

These paths allow normal transport handling between flash operations, while
excluding ordinary ISRs during the busy interval. They do not establish a
physical On/Off veto. Main-ROM request 18 hands off to SmallROM's separate
updater entry; do not describe the two environments as the same mode.

USB power is also a separate variable. The manufacturer's AS3000 guide says
the unit remains on while connected to a powered computer/AlphaHub and returns
to its prior state when disconnected. See the guide linked in
[power-and-layout.md](power-and-layout.md), printed p.17 (PDF page 27).
That is a reason to test USB and battery operation separately, not evidence
that interrupt masking blocks the physical switch. Main-ROM serial installation
also exists and includes battery-voltage admission gates; updating is not
universally USB-powered.

## AS3000 flash preflight and online board investigation

Follow-up to the physical test, 2026-12-05. The inspected System 3.01 and
SmallROM flash paths contain **no identified power-hold GPIO sequence**.
They do substantial preparation, but flash write protection is distinct from
the power-switch latch.

| Operation | Main System 3.01 | AS3000 SmallROM |
|---|---|---|
| Program wrapper | 4C2B06..4C2B5A | 402C16..402C54 |
| RAM program blob | 4C2BB2..4C2D61 (432 bytes) | 402C96..402E3F (426 bytes) |
| Erase wrapper | 4C2B5C..4C2BB0 | 402C56..402C94 |
| RAM erase blob | 4C2D64..4C2FEB (648 bytes) | 402E42..4030AF (622 bytes) |

The main wrappers copy their entire worker into the supplied RAM buffer, call
4D12C4 to save SR/raise IPL=7, invoke RAM, then restore SR through 4D12CC.
SmallROM wrappers copy and invoke RAM workers directly: the updater already
entered with interrupts masked. Neither wrapper writes a GPIO.

The workers check RAM authorization magic DEADF00D (main 086E, SmallROM 1C9A).
The main workers consume it. They clear the high-byte write-protect bit at
FFFFF110, the DragonBall CSA register, then reset/query the flash chip's ID,
select its command family, and program or determine/erase the sector. They
poll completion/status and restore array mode; exits set CSA protection again.
The reviewed blobs contain no subroutine calls and no GPIO-register operands
or GPIO base constants. Their only peripheral base constant is FFFFF110.
This is a bounded static control/data-flow finding, not an electrical test or
proof about every firmware revision and every possible caller argument.

Higher-level main-ROM callers also prepare state:

- 4C10AE, 4C14F8 and 4C20FC arm DEADF00D before worker calls at 4C10D6,
  4C151A and 4C2114. The calls respectively cover header/program staging and
  applet erase-all. The staged write path prepares source/count/destination
  and progress UI; the erase-all loop iterates returned sector boundaries.
- Serial-mode admission refreshes battery measurement with 4D1EC4 and obtains
  millivolts through 4D2008. The previously tested threshold is 3500 mV for
  applet operations, with a separate 3700 mV firmware-write initialization
  gate. This is not a blanket battery check on every low-level program call.
- The battery measurement itself uses GPIO: charging/measurement code toggles
  PE4/PC7 and samples PF4. Those are not PF3 power-hold operations. Therefore
  "no GPIO anywhere before flash" would be too broad; "no identified latch
  inhibit in the reviewed flash preparation" is the supported statement.

Online sources checked:

- [LazyDog's original design](https://geekhack.org/index.php?topic=91504.0)
  links [Irmin/AS3K](https://github.com/Irmin/AS3K), KiCad/Gerber files for the
  **keyboard**, not the mainboard. The later
  [schematic attachment](https://geekhack.org/index.php?topic=101010.0)
  is likewise a keyboard schematic; it does not expose HC74/power-supply nets.
- [Munk's disassembly photos](https://typecast.munk.org/2021/08/14/lets-make-an-alphasmart-3000-better-and-review-it/)
  show board revision 2.8.1 in
  [006.jpg](https://typecast.munk.org/wp-content/uploads/2021/08/2021-07-24-006.jpg)
  and a distant underside view in
  [003.jpg](https://typecast.munk.org/wp-content/uploads/2021/08/2021-07-24-003.jpg).
  The original images were inspected. They lack complementary, sharp views
  of the switch/latch area, so no pin-level latch connectivity was inferred.
- [Turbid Plaque's keyboard build](https://turbidplaque.com/wp/2024/10/21/building-a-custom-keyboard-for-my-alphasmart/)
  has partial mainboard views obscured by the replacement keyboard. It is not
  a two-sided mainboard trace source.
- The [MAME board inventory](https://github.com/mamedev/mame/blob/master/src/mame/skeleton/alphasma3k.cpp)
  identifies HC74A and HC132A near the switch on revision 2.8, but has no
  corresponding power netlist. Its original pull request 7648 did not supply
  a schematic in its description.
- A search result titled "Alphasmart Service Manual" is dated 1996 and concerns
  original/Pro models, not AS3000. Other "Alpha 3000" schematics returned by
  search concern unrelated products. These are not evidence for this latch.

No AS3000 mainboard schematic or sufficiently detailed pair of board photos
was located. Do not infer that no override can exist. The missing connections
are PF3 to the HC132/HC74 logic, switch to the same logic, both flip-flops'
clock/data/asynchronous inputs, and the supply-enable output. A different GPIO
could control an asynchronous latch input or supply override, but no such net
has been identified. Clear photographs of both board faces around these chips
and/or unpowered continuity measurements are still needed to settle that.

## User-supplied switch wiring and decision

Source: the user's subsequent connector/schematic findings in this chat, not
an independently traced mainboard netlist or a new measurement by the agent:

- On/Off connects row-connector pin 1 (the supply rail) to column-connector
  pin 1, labelled column 8.
- Column-connector pin 1 connects directly to a net labelled "To Power Circuit."
- That signal has a 100-kilohm resistor and a 0.1-microfarad capacitor to ground.

This supports a dedicated hardware power-control input with an RC network,
separate from ordinary keyboard scanning. The stated supply rail's voltage
and the downstream latch connectivity are not established by these findings.
The values alone do not establish a precise debounce time or prove whether
another GPIO can override the latch.

The user chose to stop investigating a GPIO override. Archive programming and
compaction must tolerate interruption by On/Off rather than depend on software
shutdown deferral. No GPIO configuration or firmware patch was introduced.
