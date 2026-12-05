# AlphaWord Plus feature parity and replacement assessment

Reviewed 2026-11-30. Target: the US AlphaWord Plus **3.4** image distributed
with NEO Manager 3.9.3, on the retained Neo 3.21 ROM. A replacement should retain
the ROM `TextEditor`; a custom editing/layout engine is outside this proposal.

**Conclusion:** full AlphaWord parity is a considerably larger application
project than an owned-editor demonstration. The ROM supplies the editor, USB
HID, printer transports and many useful services. AlphaWord supplies substantial
workspace, search, dictionary, import/export and compatibility policy. Prefer
extending AlphaWord for a release that must retain all existing behavior from
the outset. An owned applet remains the cleaner way to develop our own command
and transaction semantics, provided a staged release and the application work
below are acceptable. ID A000 improves integration but does not implement it.

## Target and evidence

The retained `Ghidra/Alphasmart Neo/SmartApplets/alphawordplus.os3kapp` and
`Ghidra/NEOManager3_9_3USPC-extracted/payload/Program Files/AlphaSmart/AlphaSmart Manager 2/SmartApplets/AlphaWordPlus.OS3KApp`
are byte-identical: 106,684 bytes, SHA-256
`a8ae516734a0e0b2e19d51ffb7dff3893074ca733fa40207cbff7ead1433f29e`.
The header version bytes are `03 04 20`; public documentation names the release
3.4. Earlier research sometimes writes 3.04. This establishes the latest
packaged US target available here, not a census of every localization or private
release. The manufacturer's [UK update instructions](https://uk.renaissance.com/wp-content/uploads/2012/10/updating_neo2_to_version_3-14.pdf)
also identify AlphaWord Plus UK 3.4, separately from System UK 3.14.

Manual page references below are **printed pages in the local February 2013 US
NEO 2 manual**, `Ghidra/Alphasmart Neo/User_Guide/neo2usermanual.pdf` (PDF page =
printed page + 14). The older `Ghidra/Alphasmart 3000/User_Guide/Neo User's Guide.pdf`
was cross-checked for the earlier Neo feature set. The [manufacturer-hosted May
2013 UK manual](https://uk.renaissance.com/wp-content/uploads/2013/08/NEO2-User-Manual.pdf)
has different pagination; do not transfer the US page numbers to it.

Ownership labels:

- **ROM:** original firmware contains the mechanism; a replacement still must
  call it, route messages and preserve the required context.
- **AW:** AlphaWord owns application policy/controller code; native primitives
  underneath do not supply the complete behavior.
- **Provider:** another installed applet or host program participates.
- **Open:** exact compatibility or a complete workflow remains unqualified.

The inventory combines the manual, fresh original-image checks and selected
Ghidra disassembly/decompilation, and maintained prior native API/observer
research. It is **not a new end-to-end acceptance run** of every feature.
Static ownership is distinct from functional qualification. No user session,
hardware or production applet was changed; no screen/model inference was used.
Selected checked instruction/data anchors and input identities are in
[ALPHAWORD-PARITY-EVIDENCE.json](ALPHAWORD-PARITY-EVIDENCE.json).

## Writing and presentation

| ID | Required behavior | Ownership and replacement work | Evidence |
|---|---|---|---|
| E01 | Ordinary insertion, backspace, forward Delete, Enter, tabs, wrapping and scrolling | ROM editor. Initialize an editable file correctly and forward ordinary messages. Keep native token/gap invariants. | Manual 22–24; [text API](../syscalls/text/README.md), A2BC/A2C0. |
| E02 | Character, visual-line, screen, line-boundary, word, sentence, paragraph and document-boundary navigation | ROM editor handles navigation. Forward its native keys without inadvertently claiming them as shortcuts. | Manual 23, 232; existing companion navigation tests. |
| E03 | Shift selection by character/line/word/line boundary/document boundary, select-all, inverse highlighting, deselection | ROM editor. Preserve anchor, selection state and cursor geometry across our transformations and commands. | Manual 23–24, 232; text API and companion regression. |
| E04 | Ctrl/Cmd cut, copy and paste; deletion of selections; clipboard sharing between files/applets | ROM editor and clipboard APIs. Application routing and journal capture remain ours. Typing-over-selection is our intentional enhancement, not assumed stock behavior. | Manual 24; text/file APIs. |
| E05 | Clipboard viewer, scrolling and return to document | AW viewer/controller using native drawing/editor/file facilities. Must implement the command and restore document state. | Manual 24, 234; original AW key/controller graph. |
| E06 | Clipboard character/page usage and remaining capacity | AW UI over ROM size/statistics/accounting APIs. Include all documented shortcut variants. | Manual 24, 233–234; AW statistics calls. |
| E07 | Tabs and returns shown as marks or ordinary whitespace | ROM rendering with applet setting integration. Support setting reads/writes, Control Panel changes and redraw. | Manual 27, 173–174, 185; native settings/refresh research. |
| E08 | Global screen font choice, six stock sizes, installed font providers and System fallback | ROM chooser/resolver/editor reload, plus header capability and settings integration. Respect user's choice and handle removed fonts. Not per-file formatting. | Manual 27–29; [refresh messages](../syscalls/applet/messages.md), 1B/FC. |
| E09 | Accented and special characters, Caps Lock, Shift/Option combinations and dead-key composition | ROM keyboard conversion; preserve queue and pending-accent behavior. Document byte encoding must match display and export. | Manual 236 onward; [localization](../syscalls/localization/README.md). |
| E10 | QWERTY, Dvorak and left-/right-handed Dvorak; logical letter shortcuts follow layout | ROM matrix translation and layout UI. Custom layouts and configurable shortcuts are additional work, including modal fields and connected mode. | Manual 176, 235; localization API. |
| E11 | Auto-repeat, Sticky Keys, Slow Keys and keyboard settings dialogs | ROM keyboard/system UI. Keep normal system-event handling and shared settings. Do not duplicate input processing. | Manual 176–179, 182; keyboard and Control Panel research. |
| E12 | Help topics, international-character help, scrolling, and copying help | AW content/controller using ROM UI primitives. Replacement needs accurate help matching its actual commands. | Manual 175, 235; AW Ctrl/Cmd-H branch at full-image 1986. |

## Files and workspaces

| ID | Required behavior | Ownership and replacement work | Evidence |
|---|---|---|---|
| F01 | Start in File 1 initially; resume last file and cursor thereafter; character-by-character saving and off/on continuity | ROM retained storage and applet lifecycle plus AW cached editor/workspace state. Reproduce startup, focus, power and persistence behavior. File-backed editing alone does not prove exact resume. | Manual 22, 25; AW init/focus branches. |
| F02 | Eight physical File keys with independent positions and workspace assignments | AW controller over ROM file tags/tables. Discover/create slots, restore selection, save old editor state and reopen correctly. | Manual 22, 26; AW initialization 7B0–8FC and slot dispatch 1740–17AE. |
| F03 | More than eight documents through named files | AW namespace and workspace policy over ROM files. Preserve names, tags, ownership, reservations and active/open state. | Manual 25–26; AW file-list/name controllers. |
| F04 | Ctrl-N asks to retain/name or discard current text before making a new document | AW dialog/controller. Deal with cancellation, occupied slots and allocation failure without loss. | Manual 25; AW key dispatch. |
| F05 | Ctrl-S names/saves; later edits continue in the same named document | AW naming/controller using ROM name and tag operations. Preserve duplicate-name/error behavior or specify an intentional improvement. | Manual 25; AW S branch 1A1A onward. |
| F06 | Ctrl-O list by name; Ctrl-F list by first line; numbered and unopened named files | AW list/enumeration UI. Implement filtering, scrolling, previews and selection. | Manual 26; AW controllers A8D6/A68E and related graph. |
| F07 | Opening over unnamed text prompts to keep/name it; choosing an already open file moves to its existing slot | AW workspace reconciliation. Avoid duplicate bindings, stale IDs and unintended clearing. | Manual 26; original workspace/tag code. |
| F08 | Clear unnamed document after confirmation, retaining recoverable text | AW policy over ROM clear/saved-length mechanisms. Keep conditional recovery and distinguish it from ordinary undo. | Manual 47–50; TextEditorClear and saved-length research. |
| F09 | Clear named open document closes it; clearing unopened named document from list keeps its name | AW policy. These two operations are deliberately different and need separate implementations/tests. | Manual 47–48. |
| F10 | Clear all eight open files while retaining unopened named files | AW enumeration, prompts and state changes. Preserve per-file recovery and linked-file choices. | Manual 48–49. |
| F11 | Permanently delete current/list-selected file, including linked content; delete all named and unnamed files | AW scope/confirmation over ROM deletion. File deletion can renumber IDs; refresh all cached bindings. | Manual 49; native FileDelete. |
| F12 | Recover cleared text; recover another 40 characters; emergency full-file recovery | ROM saved-length/high-water mechanisms plus AW command policy, reinitialization and UI. Three distinct shortcuts; retained bytes must survive our storage maintenance. | Manual 50, 233; AW 2C2E, FileSetCurrentLength -6/-2; [saved lengths](../memory-allocation/saved-lengths-and-public-compaction.md). |
| F13 | Default 512-character reservation, 51,200-character maximum, configurable up to 102,400; shared RAM accounting | AW applies size policy; ROM allocator/editor enforce mechanisms. Implement settings, reserved space and low-memory behavior. History consumes additional real file RAM. | Manual 46, 185; AW settings 1010/1011 and reservation loop. |
| F14 | File/system available space; one-file and all-eight character/page summaries; current-file indicator | ROM accounting/statistics with AW enumeration and UI. Preserve distinctions between source length, encoded storage and capacity. | Manual 45–47, 233–234; A2EC and file APIs. |
| F15 | Character, word, paragraph, page and detailed counts, including the More view | ROM TextGetStatistics computes native counters; AW presents/aggregates them. Exact parity includes firmware counting quirks, not modern word-count assumptions. | Manual 45; text statistics tests. |
| F16 | Password prompts on slot/named-file opens; master override; change/reset/toggle passwords | ROM file/password dialogs and state plus AW invocation and policy. Preserve six-character case-insensitive passwords and cancellation. | Manual 71–72, 173; AW 14EE, 15E6/1616, settings branches. |
| F17 | Existing A000 files, file tags, current flags, linked regions and attributes remain compatible | ROM applet directory identity plus AW interpretation. A000 avoids a new namespace but is not a complete migration/open implementation. Verify installation/update preserves data. | Original AW init; native USB attributes and file API. |
| F18 | Other applets can put reports/documents into AlphaWord files | Provider applets and ROM file ownership APIs, followed by our normalization/reopen behavior. Include Beamer, KeyWords, Inspiration or other retained producers in compatibility tests. | Manual 60 and SmartApplet report chapters; vendor caller research. |

## Search and writing tools

| ID | Required behavior | Ownership and replacement work | Evidence |
|---|---|---|---|
| T01 | Find/Command-F: up to 16 characters, case-insensitive, remembered needle, Clear File edits query, Escape cancels | AW dialog/state over ROM scanner search. Restore caret to start of match. | Manual 29–30; AW Find branch and A2CC. |
| T02 | Find again; search current file or all files; cross-file search unavailable with password protection | AW continuation/enumeration/password policy. Native scanner alone searches a supplied editor, not the whole workspace UI. | Manual 30; AW search controllers. |
| T03 | Find/Replace: up to 100-character needle, pasted fields, whole-word/match-case/replace-all options | AW modal controller and matching policy; ROM scanning/mutation primitives. Implement unequal lengths, document/selection boundaries and history transactions. | Manual 30–31; [replacement investigation](FIND-REPLACE.md), AW CADE and helpers. |
| T04 | Interactive replacement: replace, skip, contextual scrolling, cancel and replace-all | AW controller. Preserve earlier accepted changes on cancellation and define coherent undo grouping/capacity failure. | Manual 31; native scanner calls in original AW workflows. |
| T05 | Section list with first-line previews and configurable separator of 1–9 blank lines | AW index/UI over native scanning. Command-S is distinct from Ctrl-S naming. | Manual 31–32; AW 1A40–1A46 calls AAC8. |
| T06 | Spell whole file, selected range, or word at cursor | AW scans/selects words and controls session; SpellCheck provider supplies dictionary processing; ROM edits/layout. Provider presence is not a complete UI controller. | Manual 33, 233; [dictionary APIs](../dictionaries/README.md), AW spell controller 665E and helpers. |
| T07 | Spell suggestions, replace one/all, ignore one/all, edit spelling, context view, cancel/completion | AW/provider division. Reproduce controller actions around service replies and journal mutations. Suggestion ownership/state is not fully qualified in the standalone dictionary API tests. | Manual 33; dictionary limitations; original physical-key observer replay. |
| T08 | User dictionary add, policy permitting/disallowing additions, delete dictionary, replacement from Manager | SpellCheck provider/settings and host, integrated by AW. Retain provider files/settings and full interactive contract. | Manual 33–35, 172, 186; provider research. |
| T09 | Spell enable/disable and missing/disabled-provider handling | Provider flag plus AW command/errors and Control Panel/settings cooperation. | Manual 34; dictionary selectors 5/6/7. |
| T10 | Thesaurus category selection, synonyms, antonyms, follow-up lookup and category return | AW UI/controller over callable Thesaurus provider. Existing verified provider API substantially reduces dictionary-engine work. | Manual 36–37; dictionary service selectors 0–6; AW controller family around 6B86. |
| T11 | Replace with chosen word, copy word to clipboard, new search, cancel | AW mutation/UI policy over provider results and ROM scanner/clipboard. Own transaction boundaries. | Manual 37; original thesaurus replacement observer replay. |
| T12 | Spanish-English lookup replacing English Thesaurus | Same provider slot/protocol, different data. Recognize installed provider identity and avoid English-only assumptions. | Manual 37–39; verified Spanish provider service. |
| T13 | Typing Timer: start/stop/restart, elapsed time/WPM, suppress deletion while timing | AW controller using native editor, clock and keyboard services. It is not automatically supplied by TextEditor. | Manual 50–51; Command-Find dispatch at 1806 to 12914 and original controller. |

## Linked files and forms

| ID | Required behavior | Ownership and replacement work | Evidence |
|---|---|---|---|
| L01 | Import main text plus FORM content, preserve linkage in one native document | AW import/normalization plus ROM encoded form/parser support. Preserve supported tags, PRE, line breaks and bracket checkbox conversion. | Manual 40–42; AW 4020; [linked-file research](LINKED-FILES-AND-SHORTCUTS.md). |
| L02 | Ctrl-L toggles main editor/form view; File keys and Applets leave it correctly | AW mode/controller with ROM TextFormInit/HandleMessage. Do not model it as ordinary hidden/protected text. | Manual 43; AW 104E, 18A4/18CC; A2F0/A2F4. |
| L03 | Read-only form body, interactive checkboxes, Tab/Shift-Tab focus and scrolling | ROM form engine, with AW routing and persisted FORMDATA. Checkbox changes are mutations despite the read-only body. | Manual 43; native form API probes. |
| L04 | Copy whole linked file or current screen, then paste into main/another file | AW command/scope plus ROM conversion/clipboard. Both documented shortcut variants matter. | Manual 43, 234. |
| L05 | Send main text followed by linked source with FORM tags; print only the currently viewed main/form content | AW chooses transfer source; ROM text/form transfer engines implement conversion. Clipboard/Send/print have different output contracts. | Manual 9–11, 43; AW transfer dispatch 1E2/1FC/232/258. |
| L06 | Clear resets checkbox values; named-file close may offer to retain a linked file in the new workspace; delete removes both | AW file policy with ROM form reset/clear. Include imported rubrics/Write On! lesson compatibility. | Manual 47–49, 65–70, 242; AW DAEC family. |

## Sending and printing

| ID | Required behavior | Ownership and replacement work | Evidence |
|---|---|---|---|
| X01 | USB enumeration as keyboard, HID reports, ordinary attached-keyboard operation | ROM USB descriptors/control engine, physical-key queue and HID conversion. No new USB driver required. Applet callbacks control whether native keys pass through. | Native USB research (`betasync/research/usb/native-usb.md`, sibling workspace), ROM 41CA36/44083A/424294. |
| X02 | Send current document as keyboard text, progress, polling, Escape, completion/detach and suspend/resume | ROM TextEditorTransfer state machine plus AW setup/message routing and UI. Handle 300xx busy/suspended variants and output capacities. | Manual 9; A2E4/A2E8, AW 1FC/258, native USB message/reply tables. |
| X03 | Switch source files while connected: Cmd-File on PC, Cmd-Option-File on Mac | AW connected-key controller. Ordinary offline File handling does not supply it. Respect host identity and preserve key passthrough/release state. | Manual 9; AW 5CCE and transport state. |
| X04 | Sending speed, correct tabs/returns/special bytes, PC/Mac distinctions | ROM speed/conversion plus application export policy. Test exact host output, not merely decoded LCD text. | Manual 9, 179–180; native Send API research. |
| X05 | Manager standard Get/Print/Save and send/restore numbered files | Host plus ROM System/updater protocol directly accesses file tables. Preserve A000 ownership, tags, flags and valid native encoding; no need to reproduce the desktop program or ROM updater. | Manual 51–59, 63–70; USB protocol research (`betasync/research/usb/protocol-history.md`, sibling workspace). |
| X06 | Legacy Get Utility compatibility over USB | AW parser/exporter in 400xx, distinct from ROM System/updater file I/O. Bounded text upload/download and remote workspace control; optional for the replacement's initial scope. The ROM can select A000 automatically. | AW 8844/904C; Get Utility follow-up (`betasync/research/usb/alphaword-direct.md`, sibling workspace). |
| X07 | Legacy PS/2 application transport and IrDA application transport | ROM transport pumps plus AW family-specific handlers. Preserve when claiming the same supported hardware/host scope; independently qualify protocol operations actually used. | AW entry dispatch to 8210/8A66; native message audit. |
| X08 | Ctrl-Send launches Beamer send; Ctrl-B launches receive | AW finds provider A006 and sends selector 1/3 with scalar zero; ROM/provider do the transport. Save and reconcile editor state on return. | Manual 60; AW 578E/5A26; linked shortcut research. |
| X09 | Beamer clipboard overwrite warning, append/overwrite choice, cancellation and received linked-file normalization | Beamer UI/transport plus AW reopening/import. Receiving can mutate documents outside ordinary editor typing. | Manual 60; Beamer guide; AW receive success path through 4020 and editor reinit. |
| X10 | Cmd-Send and Cmd-O wireless send/open; missing/disabled provider and network/service errors | AW controller, Wireless File Transfer A026/name lookup, ROM radio services and host software. Native-editor reuse does not recreate the application handshake. Historical online-service availability is separate from device behavior. | Manual 61–63; AW 578E/6430 and open controller; wireless research. |
| X11 | Print / Cmd-P, correct active main/form source | AW prepares transfer and returns print reply 0A. ROM foreground dispatch starts printing. Supply 600xx editor/form callbacks. | Manual 10–11, 43, 234; AW 14F8–153C and transfer dispatch. |
| X12 | Direct USB printer-host enumeration, printer-class endpoints, supported printer setup/language conversion | ROM. Reuse SystemHandleEvents/normal print entry and text-transfer callbacks; do not write a USB printer host driver. | Fresh ROM 416156/416302/416A44/416DBE; printer table 44A20E. |
| X13 | IrDA printing and cancellation | ROM discovery/IrCOMM/IrLPT and print pump. Same applet text-source contract. Physical peer success remains unqualified here. | Manual 10–11; ROM 43CD1C/43D218/43D51E; IrDA API research. |
| X14 | NEO 2 RF printing through Renaissance Receiver/default host printer | ROM fallback/association/transfer plus receiver/host. Route print callbacks; qualify radio and host end to end. | Manual 11; ROM SystemHandleEvents fallback to 43D828 and 600xx callbacks at 43DB1C/43DBE8. |
| X15 | Printer precedence, errors, waiting, Escape/cancel, close and redraw | ROM first tries wired printing, then IR, then RF. AW supplies progress/source state; handle setup failure 0E and refresh correctly. | Fresh ROM 418794, 416156, 416302, 416DBE; manual 11. |
| X16 | Print via computer after keyboard Send or Manager retrieval | Host application/Manager prints. Device parity is correct export/retrieval, not a second on-device print renderer. | Manual 10, 51–59. |
| X17 | Serial-printer support if extending scope to AS3000 | AS3000 ROM/UART printer path. **Not a documented additional Neo printing path:** Neo manuals specify USB, IR, RF; the inspected Neo wired opener is USB host. Serial adapter compatibility is open. | Historical AS3000 serial-printer note; serial API audit; fresh Neo 416A44 USB descriptor checks. |

## System integration and external contracts

| ID | Required behavior | Ownership and replacement work | Evidence |
|---|---|---|---|
| S01 | Applets navigation, startup selection, applet disabling/info and ordinary system shortcuts | ROM foreground/menu and system-key services; replacement must preserve normal dispatch, header flags and replies. | Manual 75–77, 234–235; native dispatch audit. |
| S02 | Battery/status, contrast, idle timeout, low-battery return and automatic power policy | ROM services/system UI. Redraw correctly and avoid leaving altered sleep/timeout state after modal tools/transfers. | Manual 174–180, 235; power API and 25 notification. |
| S03 | Control Panel/Manager settings and live refresh | ROM resources and external UI, but AW implements 1C/1D settings callbacks and applies file-size/password/show-marks policy. Implement compatible records and side effects. | Manual 173–185; AW 2082–25C6, native settings layout. |
| S04 | Hardware/software details, keyboard reference, help copying | ROM diagnostics plus AW help/command integration. Distinguish existing system dialogs from our help content. | Manual 234–235; Control Panel/native key research. |
| S05 | Text2Speech settings, selected-text readback, typed-text readback | ROM speech queue, native editor speech calls and system hotkeys; AW invokes settings and coordinates sessions. Keep byte/lifetime semantics and qualify physical accessory behavior. | Manual 73, 183, 233; AW A46C calls; fresh editor calls to 434B14/434FB8/434F70; speech research. |
| S06 | Original CoWriter companion protocol, if strict all-provider compatibility is required | AW-specific prefix discovery/lifecycle/key/character protocol. Optional scope decision for our replacement; implementing it would not establish that genuine CoWriter can coexist with Markdown/history transformations. | [Companion research](README.md). No current-user demand is assumed. |
| S07 | Preserve recoverable bytes, free-space behavior and documents under allocation failures | ROM allocator plus application discipline. History, metadata, imports and file creation must not destroy saved extents or clipboard unexpectedly. | Saved-length/public-compaction research and companion pressure limits. |
| S08 | Applet ID, header capabilities, data reservations, settings resources, installer and rollback | OS manages applet identity/storage; application metadata and installation strategy remain ours. A000 replacement cannot coexist at the same identity with stock AlphaWord. A private-ID build can develop against disposable/imported data. | Applet/file API, package identity and installation research. |

## Findings that change the architecture comparison

### Most device mechanisms are reusable

USB HID is in the ROM. So are native editor navigation/rendering, clipboard
primitives, scanning, statistics, password dialogs, forms, printer selection and
the USB/IR/RF printing workflows. The owned applet needs adapters/controllers,
not independent HID, IrDA, radio or printer-language implementations. Calling
TextEditorTransferInit and forwarding the matching message families can reuse
the ROM's conversion/progress state machine.

Print fallback is particularly concrete: Neo 3.21 SystemHandleEvents at 418794,
mask 1, calls wired print 416156, then IR 43CD1C if no wired printer is used,
then RF 43D828. Print callbacks request source data through 60001/6000D and
report wait/continue/key/close conditions. The USB opener at 416A44 searches
interface class 7/subclass 1 with bulk endpoints. All five inspected printer
table entries use this same opener/writer/closer. This supports reusing the
stock Neo USB printing stack, not inventing a serial Neo printer contract.

### The application is more than a native widget shell

Eight workspace bindings, named-file semantics, three recovery commands,
cross-file search, section indexing, tool dialogs, linked-file normalization,
the typing timer and connected-mode source switching are application work.
The spelling/thesaurus engines are separate callable providers, but their
presence does not supply AlphaWord's entire document/session controller.

There are also two different host paths: System/updater operations already
use ROM file services, while the AlphaWord 400xx interface has its own parser
and exporter. The subsequent Get Utility investigation (`betasync/research/usb/alphaword-direct.md`, sibling workspace)
identifies the latter as a bounded legacy text-transfer/workspace protocol.
A000 gives the replacement the relevant namespace and automatic legacy command
routing; its ProcessMessage still needs that handler if Get Utility compatibility
is desired. The audited normal PC Manager file workflows select System/updater,
so legacy Get Utility support can be deferred separately.

### Full parity also expands the hook validation burden

Keeping AlphaWord preserves its controllers, but the new history must survive
every mutation they make. Existing widget/scanner interception covers the
tested editing and replacement cases. It does not yet qualify arbitrary bound
pointer writes, imports, Beamer receive, linked-form changes, Manager writes,
clear/recovery, settings-driven file changes or all replacement/error paths.
Some are document replacement/lifecycle events and may properly establish a new
history baseline rather than become undoable. They still require explicit
handling and cache invalidation. Blocking them indefinitely would fail parity.

Raw native backups also retain our journal and deleted text, while normal
exports should expose live source. That compatibility/privacy/storage contract
must be deliberate under **either** architecture. An owned applet lets us
choose history storage more freely, but reuse of the same-file journal does
not eliminate those issues.

### The revised choice

The earlier preference for an owned applet was too unconditional for a
requirement of complete AlphaWord compatibility. The relevant trade is owning
application controllers versus maintaining interception around retained
controllers. It is not a text-engine or USB-driver rewrite.

| Requirement | Preferred approach |
|---|---|
| All current AlphaWord behavior must remain available at the first enhanced release | Continue the companion plus a narrowly enrolled A-line layer, subject to actual journal/lifecycle integration. This retains the most implemented product behavior. |
| A staged writer can ship while peripheral/classroom/protocol features are added | Own a native TextEditor applet; reuse the ROM/provider mechanisms above and implement explicit command/transaction controllers. |
| Long-term changes to shortcuts, layouts, typing rules and undo should be on our terms | Owned applet remains the cleaner application architecture; its initial parity cost is real. |
| A-line only should remove all private dependencies | Not established. It can avoid CoWriter/A5 lookup, but still needs enrollment, lifecycle, key policy and complete mutation handling. Public opcodes alone are not a complete application integration contract. |

For a parity-first product I would now keep the extension as the near-term
delivery path and treat the A000 replacement as a candidate to prove, rather
than assuming it is already the cheaper route. If the owned route is chosen,
do not call the first typing demo a replacement. First prove existing files,
slot/named-file behavior and recovery; USB keyboard Send/file switching;
Manager read/write and linked forms; then dictionary controllers and printing.
Those tests expose application/transport boundaries that an editor-only slice
would miss. Public-API large-document responsiveness also remains a gate:
the companion's fast restoration currently uses a qualified private helper.

Do not introduce a custom text engine to achieve parity. Both architectures
should preserve the native editor and the device's established interaction.

## Review and qualification requirements

The inventory was checked against the manual's AlphaWord chapter, transfer and
printing instructions, settings tables, shortcut appendix and special-character
section. The recovery-40 shortcut, linked-screen copy, single-word spell check,
connected PC/Mac File-key distinction and Text2Speech readback were added from
the appendix rather than inferred from chapter headings.

Remaining verification must separate: static owner identified; native API
behavior executed; complete original workflow replayed; enhanced workflow
replayed; and physical interoperability. This review does not turn existing
API probes into physical printer, USB or radio qualification. The partial
AS3000 serial capture likewise is not a complete print-job pass.

For either implementation, use disposable native files/flash/RAM; explicit
expected source and independent cursor/file state; bounded ordered predicates;
and locally verified fonts or authored bitmap assertions for screen behavior.
Retain raw records and failures. No screenshot inference is an acceptance oracle.

Dormant firmware multi-user profiles are not a documented AlphaWord parity
requirement and have known qualification failures; do not add them to this scope.
Manager/online host availability must be assessed separately from retaining the
device protocol. Unsupported original services may be optional product scope,
but omitting them should be described as a scope choice rather than full parity.

## Supporting research

- [Native editor, scanner, transfer, statistics and forms](../syscalls/text/README.md)
- USB HID, direct callbacks and original applet handlers (`betasync/research/usb/native-usb.md`, sibling workspace)
- Manager/System file protocol and attribute layout (`betasync/research/usb/protocol-history.md`, sibling workspace)
- [Native message, settings and transport dispatch audit](../syscalls/applet/dispatch-audit.md)
- [Dictionary and thesaurus provider contracts](../dictionaries/README.md)
- [Linked-file and service shortcut ownership](LINKED-FILES-AND-SHORTCUTS.md)
- [Persistent widget/scanner observer and coverage limits](scanner-hook/PERSISTENT.md)
- [Saved lengths and recovery-sensitive storage maintenance](../memory-allocation/saved-lengths-and-public-compaction.md)
- [Speech queue and control services](../syscalls/speech/README.md)
- [Control Panel and external settings integration](../control-panel/README.md)

Fresh static transcripts are in `/tmp/alphaword-parity/`: AlphaWord entry/direct
handler/Beamer receive dumps; ROM print/keyboard/editor dumps; and selected-call
indexes derived from the retained full manufacturer graph. These are diagnostic
outputs, not new runtime acceptance evidence. The checked JSON retains hashes,
anchors and command metadata without redistributing manufacturer binaries.

Regenerate the selected static identity/call/table checks from the workspace
root with `python3 betawise/research/markdown/audit-alphaword-parity.py`.
The command prints JSON without changing files. The Ghidra import bases,
language, dump roots and script are recorded in the checked JSON. The retained
full applet graph is indexed in the native dispatch audit above; unresolved
indirect calls remain outside exhaustive ownership claims.
