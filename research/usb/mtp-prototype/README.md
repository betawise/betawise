# AS3000 MTP/PTP prototype: historical results

The device implementation has moved into
[`applets/FileManager`](../../../applets/FileManager/USB.md). Build it with the
normal applet Makefile; its packet and installed-app tests now live alongside
it. The old fixed-address RAM bootstrap is not the implementation to deploy.
The migrated responder uses CamelCase function names, normal applet RAM,
explicit PTP/MTP and read-only/write session choices, and an AS3000 3.01 ROM
guard. Text views now convert AlphaWord/BetaWriter documents to UTF-8 with
content-based .txt/.md naming; optional .raw aliases remain read-only. It does
not yet provide a Neo controller backend.

The retained snapshot documents the earlier experimental results and contains
historical host/analysis utilities and the MSC dependencies. Its old MTP build
script, private syscall stubs, runtime and device C sources have been retired.
Historical RAM-loader prepare/run commands are not current reproduction
instructions; use the FileManager tests documented above. `capture-fixture.lua`
remains an optional disposable-input helper, not a protocol acceptance test.

## Earlier results and their limits

Independent VHCI clients passed native-file download/hash checks and read-write
round trips. Stock libmtp 1.1.20 failed to handle eight-byte endpoints. Gphoto2
showed partial compatibility, not a complete desktop browsing pass. Interactive
Thunar inspection was not an automated acceptance result. These observations
belong to the historical RAM-loaded prototype; they do not certify the migrated
installed applet or physical USB hardware.

Final historical independent-host transfers took approximately 14.72 seconds
for an 8,705-byte download and 8.93 seconds for a 4,609-byte upload. About 81%
of bulk packet requests were NAKs. These measure emulator polling, not physical
USB throughput. The snapshot's `comparison.json` and `verified-builds.json`
retain compact historical measurements; packet traces, input RAM and logs are
disposable generated outputs, not fixtures to preserve by default.
