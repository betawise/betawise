# Power-key diagnostic: AS3000 and Neo

No flash commands, flash writes, power-output writes, watchdog writes or ROM
calls occur inside the RAM worker. The same 34-byte routine works on both CPUs.
It preserves SR and SP, changes only D0, and refuses to run if watchdog EN=1.
Normal return is D0=0; refusal is D0=FFFFFFFF (-1). Interrupt levels 1..6 are
masked throughout the delay. NMI, reset and the actual power circuit are not
disabled. Use a backed-up/disposable session for this intentional power test.

## DebugTool: no new applet installation needed

1. Open DebugTool. Ctrl+G to `0+` selects its own 256-byte scratch area. Do not
   use an arbitrary fixed RAM address. Confirm you are in hex/nibble mode (Tab
   switches to/from the ASCII side) and enter these bytes consecutively:

   ```text
   40 E7 00 7C 07 00 30 38 FB 0A 08 00 00 00 66 0E
   20 3C 01 00 00 00 53 80 66 FC 46 DF 4E 75 70 FF
   60 F8
   ```

2. Check the entered bytes. Ctrl+I, function address `0+`, no arguments; select
   Call and press Enter. Use ordinary Enter, not Shift+Enter, so return is
   displayed immediately.
3. First run without touching On/Off. The screen will stop responding for
   roughly 10-20 seconds, depending on CPU clock, then show return value 0.
   The interval is an instruction count, not a timer API or calibrated clock.
4. Repeat, pressing On/Off **after** selecting Call. Try a brief press, repeated
   presses and a held press separately. Record whether the display blanks,
   boot restarts, the routine returns 0, or shutdown happens after return.
5. Test on batteries with USB disconnected first. Then repeat with powered USB
   attached if DebugTool remains accessible. Report power source and model.

The raw routine does not alter the automatic-off setting. Choose a fresh idle
interval before starting; RTC delivery is masked during the loop but a pending
alarm can be serviced afterward. The wrapper below additionally suppresses
automatic-off around the call, useful for distinguishing these effects.

`PowerWorker.asm` is the assembly source; `build/PowerWorker.bin` is exactly the
byte sequence above, with no header or relocations. Short branches are entirely
internal, so it can execute at any even RAM address. DebugTool's scratch area
is even-aligned in the inspected builds. Do not clear scratch while it runs.

## Optional installable wrapper

```sh
make -C research/flash-b3/power-key
```

Install `build/PowerKey.OS3KApp` through the ordinary applet installer. It uses
private diagnostic ID FF04; it is outside the default production applet build.
Installation itself uses the normal flash installation process. **Running the
diagnostic** performs no flash writes. One image supports AS3000 and Neo.

Enter starts the same RAM worker, copied to an aligned local RAM buffer. The
wrapper displays BUSY first and disables automatic-off and idle suspension,
then restores their previous settings after return. RETURNED means execution
completed; NOT RUN means the watchdog was already enabled. It leaves watchdog
configuration unchanged. Applets exits normally after the routine returns.
After power cycling, the initial ready screen does not count as RETURNED.

The worker's length is checked against the buffer before copying. It saves
the complete incoming SR on the stack and restores it before RTS. It only
reads the watchdog's control register; no read has a watchdog-feed side effect.
Its delay is finite even with timers/RTC interrupts stopped. No special linker
script, permanent RAM worker, firmware patch or SDK change is used.

## Reproducible CPU checks

```sh
python3 research/flash-b3/power-key/check.py
```

Requires the workspace AS3000 `mame/mame`, Neo `mame/neodiag` and original local
ROM packages. Uses disposable temporary RAM/NVRAM and deletes generated output.
Checks the exact blob, execution at a RAM address, IPL=7 inside the loop,
normal and watchdog-refusal results, SR/SP restoration and unchanged watchdog
register. The fixture substitutes a shorter loop-count immediate in test RAM;
it does not qualify the default delay duration, applet screen or On/Off circuit.
No screen/model oracle is used.

Result: both emulator CPU checks passed (shorter-count normal return and
watchdog refusal), with SR/SP restored and watchdog configuration unchanged.
The 34-byte binary has no relocations. The optional applet builds to 1,068
bytes with the toolchain used for that build.

User-reported AS3000 hardware result: the first DebugTool run returned 0 with
no keys pressed. During a second run On/Off turned it off, and it returned in
AlphaWord. Thus masking interrupts did not prevent interruption on that unit.
The cursor still blinked, consistent with LCD-controller hardware blinking.
No power-rail/reset measurement was made; Neo and USB-powered tests remain
outstanding. See [the wiring findings and archive decision](../shutdown-and-interrupts.md#user-supplied-switch-wiring-and-decision).
