# Manager's Neo-only installation flag

Investigated 2026-12-05 using original vendor files and disposable emulator
state. **Header flag `0x10` excludes an applet from AS3000 installation in
AlphaSmart Manager 2.3 and 2.4.** This is a host installation policy, not proof that
the firmware or an alternate installer enforces it, and not a minimum-ROM
version field. Earlier notes saying no Neo-only header mechanism had been
verified are superseded by this trace.

## Original Manager evidence

Input: `Ghidra/NEOManager3_9_3USPC-extracted/payload/Program Files/AlphaSmart/AlphaSmart Manager 2/AlphaSmartManager2.exe`.
SHA-256: `80eb8f777f9c57c942eee02fc0c026b5f5598de736201184e3830c612210d4b7`.
Its fixed version resource reports 2.4. All addresses below are x86 virtual
addresses in that exact executable.

- The applet-file reader `452B20` reads header fields. At `452CF8–452D30`, it
  byte-swaps the flags at header offset `10`, masks with `10`, converts the
  result to Boolean, and stores it through `4546C0` at applet-object offset
  `54`. The alternate header reader repeats this at `453030–45306B`.
- Getter `4546D0` returns that Boolean. The send-list scanner `428B40` calls
  it at `428B87`, distinguishing it from the separate applet-object `58`
  state returned by `4546F0`. The latter can be set independently when an
  item is removed from the installation list; it is not a second header bit.
- The send validation path calls the scanner at `426876`, examines connected
  device counts/types, and reaches string IDs `F212`/`F213` at `4268D9` and
  `4268F4`. The strings respectively reject AS3000-incompatible applets or
  offer to send only to selected Neos in a mixed connection.

The reviewed classification is a header-bit check, not a code fingerprint,
checksum or applet-ID allowlist. This is not a claim that every installation
check in every Manager version has been mapped.

The original **2.3** executable extracted from
`Ghidra/ASM 3000 Manager 2.3 Full.zip` has the same behavior. Its SHA-256 is
`0d800ca2d50a0cce5db4a143ac492a82bdd75433316365bddad66a3ff321c5e7`.
The send-list scanner and rejection sites above are unchanged; its parser mask
is at `452CDF` and its setter/getter are `454680`/`454690`. Both executable
profiles pass the static audit. To reproduce, extract `data1.cab`, `data1.hdr`
and `data2.cab` from that installer ZIP, use `unshield` to extract
`Program - MainApp\AlphaSmartManager2.exe`, and pass the resulting executable
with `audit-manager-platform.py --manager PATH`.

The later `NEOManager.exe` in the same package is version 3.9.3. Its bundled
`ReadMe.htm` explicitly says this NEO Manager supports NEO 1/NEO 2 only, and
points AS3000 users to AlphaSmart Manager 2.3. Thus an old mixed-device Manager's
applet filter and a later Manager's whole-device exclusion are distinct.

## Vendor headers

The hash-checked shared vendor inventory contains these examples:

| Image | Flags | `10`: Neo required | `100`: wireless required |
|---|---|---|---|
| Neo font providers | `FF000031` | Yes | No |
| AlphaQuiz 3.1 | `FF000090` | Yes | No |
| Responder 1.2 | `FF000112` | Yes | Yes |
| Wireless File Transfer 1.1 | `FF000113` | Yes | Yes |
| MathFacts RP 1.3 | `FF00010E` | No | Yes |
| MathFacts Offline 1.2 | `FF00010E` | No | Yes |
| Accelerated Reader | `FF00010E` | No | Yes |
| Wireless Updater 2.0 | `FF000101` | No | Yes |
| KeyWords Wireless 4.2 | `FF000100` | No | Yes |
| Neo AlphaWord Plus 3.4 | `FF0000CE` | No | No |
| Older AlphaWord Plus 3.0D | `FF0000CE` | No | No |
| Calculator, Beamer, KeyWords | `FF000000` | No | No |
| Control Panel | `FF000080` | No | No |

Small-font use is not itself the installation criterion. An applet can choose
its rendering according to hardware, or have another requirement such as
wireless. Absence of `10` does not certify AS3000 behavior.

## Neo AlphaWord on AS3000: narrow execution check

The unmodified inventoried Neo `alphawordplus.os3kapp` (version bytes `03 04 20`)
was loaded with MAME's applet loader onto disposable AS3000 3.01 flash/RAM. The
probe observes the native AlphaWord 3.4/System 3.01 startup screen, waits for a
blank editor and the native input-wait predicate, types `abc`, and requires
three identical exact four-row LCD DDRAM samples with `abc` and otherwise
blank cells. Result: **pass**. This establishes startup/basic typing only;
Manager installation, saving, clipboard, printing, menus, and long editing
sessions were not qualified. No user's saved session was used.

## BetaWise declarations and reproduction

`APPLET_FLAG_NEO_REQUIRED` names bit `10`; the existing combined font flag keeps
its original value. BibleWise, BrainWise, UCBLogo, and the Neo BetaWriter build
now declare this bit. The explicit BetaWriter `AS3000=1` build leaves it clear.
Portable console applications are not marked Neo-only merely because their
SDK has an optional Neo renderer.

From the workspace root:

```sh
python3 betawise/research/syscalls/applet/audit-manager-platform.py
python3 betawise/research/syscalls/applet/audit-manager-platform.py --disassembly
python3 betawise/research/syscalls/applet/probe-neo-alphaword-as3000.py
```

The first script verifies the Manager and vendor-image hashes and reviewed
instruction anchors, and prints the complete vendor flag inventory. After
building the four named applets and both BetaWriter targets, add `--check-built`
to verify the serialized header flags. The AlphaWord runner uses `mame/mame`
and local original AS3000 system/small ROM and KS0066 inputs under `mame/roms`;
it deletes generated state automatically. Raw traces and captures need not be
retained.

Validation summary: both original Manager profiles pass the static audit; all
five rebuilt applet headers have their expected platform bit. The default
`python3 betawise/tests/mame/asneo/check.py` passes all nine suites (91 local
LCD/text/geometry assertions), including Logo launch and graphics with the new
flag. The unmodified Neo AlphaWord-on-AS3000 startup/typing probe also passes.
Generated execution state and raw captures were removed after summarizing.

## Wireless-only warning versus minimum ROM (2026-12-05)

The original `NEOManager.exe` 3.9.3 (same extracted package as above) has SHA-256
`2b06bdd3ab5c04bef45ad128fde24c0e7db24796d21c8083a90eeefa5973cc12`.
Fresh static tracing identifies this specific warning path:

- Header parsing at `476828–47687B` byte-swaps the flags, tests `flags & 100`,
  and passes the Boolean to `4066B0`, which stores applet-object field `60`.
- Getter `471E60` reads that field. Send-list scan `42C190` calls it at
  `42C1C3` while considering active/nonremoved installation entries.
- Send validation at `429EDE–429EFF` requires a positive scan and a selected
  device predicate (`46B490`), then loads string resource `F275`: applets in
  the install list are wireless-only and will not be installed on selected
  NEOs; the user can continue the send-list operation.
- The selected-device predicate walks selected device objects and calls
  `4015A0`. For a nonnull device, that helper returns whether byte `C9` is
  nonzero. Its population from the device response has **not** been traced
  here; do not infer its complete contract solely from the warning text.

There is no firmware-version comparison, A04C lookup, or RasterOp code scan in
this reviewed warning chain. A newer firmware could correlate with the device
classification, but this finding does not establish `100` as a minimum-ROM or
extended-syscall requirement. No new live Manager/device warning test was run.

The font-provider bit has independent firmware-consumer evidence in
[the font audit](font-access.md#confirmed-provider-bit-versus-header-correlation-2026-12-05).
