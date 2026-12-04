# Elapsed time, delays, and timers

## Scope

A0D4–A0EC and investigation of neighboring keyboard slots.

Caller contracts remain in [`os3k_time.h`](../../../os3k/os3k_time.h). This page records
**evidence and confidence**, not a duplicate normative API reference. No new
reverse-engineering claims are inferred from the documentation reorganization.

## Findings and open questions

| Finding | Status and evidence |
|---|---|
| Clock separation and timer mechanics | ROM traces plus earlier counter/slot/flag probes; five one-shot slots, minimum/range behavior and stale handles. |
| BusyLoop timing | Historical AS MAME run: 10,000 iterations about 66 ms at the configured 16 MHz. Instruction timing estimate about 106 cycles/iteration. This is not a portable delay unit. |
| Timer callback A5 | Timer handler lacks an applet-base switch; do not infer safety from an absolute-address callback fixture. |
| Cancellation/service stop | Different notification behavior; lifecycle and callback storage must be considered separately. |
| Focus-loss gating | Native Neo 3.21 A/B transfer leaves the tested timer armed: expiry still notifies. Explicit cancellation is separate. Older-ROM native foreground transitions remain unqualified; controlled event/A5 tests pass on all three ROMs. |

The maintained fixture uses BusyLoop and tests original timer-service
notification expiry and cancellation. The follow-up below qualifies callback
A5 after native Neo 3.21 foreground transfer. Physical timing and native focus
behavior on every firmware version remain outside that result.

## Tests and reproduction

The [legacy time group](../coverage/README.md) checks busy-loop returns,
RTC/timer counters, delayed progress, range rejection, expiry flags, and
cancellation/stale handles, callback event/A5 capture, and absence of cancelled
callbacks beyond their deadline on AS3000 3.01 and Neo 3.21. The serial integration
suite additionally exercises timer-backed waits. Neither certifies focus cancellation.

The maintained combined runner, executed from the workspace root, is:

```sh
python3 betawise/research/abi-audit/run.py /tmp/os3k-syscall-validation
```

Only the cases explicitly described here are covered; running that command is
not blanket certification of this entire subsystem. The shared
[ROM inventory](../../abi-audit/rom-inventory.json),
[slot table](../../abi-audit/slots.tsv), and
[ABI audit](../../abi-audit/README.md) define firmware/ABI scope.

## Additional investigation details

These observations retain their original firmware and test scope; tentative
interpretations are not additional API guarantees.

System 3 syscall `0xA0D8`. Runs a fixed instruction loop iterations times.
This does not use a clock, sleep the CPU, or pump applet messages. Timing
depends on CPU speed and interrupts. In AS3000 3.01 MAME at its configured
16 MHz, 10,000 iterations took approximately 66 ms.

The [current-flags boundary matrix](../../abi-audit/README.md#current-flags-executable-boundary-matrix-2026-12-02)
adds compiled timer callbacks on AS3000 3.01, Neo 3.01, and Neo 3.21 with
explicitly foreign interrupted A5. Plain C observes the inherited base; an
owner-A5 trampoline permits an actual volatile GOT-based global read and restores
the foreign base. Both cases check all interrupted general registers and SP.
This extends the former absolute-address callback fixture, without qualifying
focus-loss or callback lifetime behavior.


## Native focus and controlled callback follow-up (2026-12-02)

```sh
# Real native foreground switching, Neo 3.21
python3 betawise/research/syscalls/time/timer-focus.py
# Independent controlled events/A5 baseline, all three inventoried ROMs
python3 betawise/research/syscalls/time/timer-events.py
```

The native fixture cold-boots original Neo 3.21 with AlphaWord and two current
SDK test applets. It transfers foreground through real Applets/Down/Up/Enter
keys and verifies both SETFOCUS and KILLFOCUS counts. Timer callbacks log into
long-lived guarded storage owned by the starting applet. The small RAM callback
records incoming A5, event, SR and invocation count via absolute addresses,
preserving D0 and never dereferencing a possibly foreign A5. This logging code
is test instrumentation, not a claim that ordinary global-access C callbacks
are safe without an owner-base arrangement.

| Case | Result after native A -> B transfer |
|---|---|
| A starts a 3000 ms timer; B executes a bounded C wait | A's notification becomes 01 and its callback runs exactly once. It inherits **B's interrupted A5**, not A's owner base; B's A5 is restored afterward. |
| B cancels A's timer by its handle | A's notification remains A5 hex and callback count stays zero after B waits another 4000 ms, beyond the original deadline. Cancellation is not expiry or service-stop notification. |
| A and B have pending 10000 ms timers; B invokes native timer-service stop | Both flags become FF and both callbacks run exactly once, synchronously with **B's caller A5**. |
| TimerStart after service stop | Returns -301; the supplied output handle remains 1234 hex. TimerCancel while stopped produces no further flag/callback changes. |

For the recorded fixture, A's base was 7C9BC and B's was 7C908. The expiry
trace recorded A5=7C908, event/flag=01, SR=2600, count=1. Service-stop traces
for both owners recorded A5=7C908, event/flag=FF, SR=2000, count=1. These
addresses are observations for these exact images/layout, not public constants.
The assertions use actual native assigned bases. A5 state and INIT counts are
unchanged across focus transfers; notification/handle/trace guards remain intact.

Expiry was deliberately observed while B executed a handler so the interrupted
context was known. It does **not** establish that a callback always receives
the foreground applet's A5: it inherits whatever context was interrupted.
Callbacks interrupting firmware or another context need the same explicit
owner-base/lifetime discipline. Losing focus did not itself cancel the tested
timer, and the fixture handlers contain no explicit kill-focus cancellation.
This is distinct from an applet deliberately cancelling on KILLFOCUS.

### Service-stop boundary and older ROM scope

There is no public TimerStopService API in the inspected headers. Service stop
is exercised through the original private routine, separately from public
TimerStart/TimerCancel and actual foreground transfer. The hash-verified entry
points are AS3000 3.01 `4CFC24`, Neo 3.01 `5D3D22`, and Neo 3.21 `424D38`.
Runners check instruction anchors as well as the complete firmware hashes.
They do not manufacture FF events by changing flags or substituting handlers.
No full power-off, wake or hardware-reset workflow is claimed by this test.

The controlled three-ROM baseline starts through public A0E8, changes A5 to a
known foreign value, and checks interrupt expiry, cancellation beyond deadline,
then the native service-stop path. All three agree: expiry 01 in interrupted
context, silent cancellation, and service-stop FF in the stopping caller's
context. Return PC/SP, callee-saved registers, A5 and notification/handle/log
bounds are checked. This baseline is not a native foreground-switch test for
the two older ROMs.

Result: the Neo 3.21 native focus sequence and all three controlled ROM event
matrices passed. State predicates and bounded deadlines govern progress;
fixed-duration physical key pulses are specified inputs. B's waits use the
native millisecond clock and explicit limits. No sleeps, screen interpretation,
or model inference are used as an oracle. Generated applets, flash/RAM and logs
are temporary and automatically removed; the procedures, source and brief
result above are retained.
