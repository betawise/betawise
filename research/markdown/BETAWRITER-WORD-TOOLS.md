# BetaWriter spelling and thesaurus integration

Implementation and native-provider qualification, 2026-12-04. A000 is now the
default development and acceptance identity for Neo and AS3000. FF60 is an
explicit `PRODUCTION=0` comparison build, rather than a parallel release target.

BetaWriter calls the original installed SpellCheck (A005) and Thesaurus (A017)
SmartApplets. It supplies the document controller and system-font dialogs, not
a dictionary engine, vendor word corpus, AlphaWord callback or A-line shim.
The Spanish-English replacement for A017 uses the same API and is identified
from its installed name; its UI labels the results as English words.

## AlphaWord behavior and ownership

The retained NEO 2 manual, AlphaWord Plus binary and public provider dispatch
are the references. Manual pages 33–39 describe the writing workflows; pages
172/186 describe dictionary administration and policy. Source identities are in
`research/abi-audit/vendor-image-inventory.json`; the provider request layouts
and corrected selector meanings are in [dictionary research](../dictionaries/README.md).

| AlphaWord behavior | BetaWriter implementation |
| --- | --- |
| Spell whole file | Spell Check scans live source from beginning to end |
| Spell selected range | Ctrl-Spell Check limits scanning and replacement to the selected source ordinals |
| Spell cursor word | Command-Spell Check identifies and checks the word around the caret |
| Suggestions | Native SpellCheck results, copied from its borrowed newline-separated list |
| Replace one/all | Enter replaces one; Ctrl-Enter confirms bulk changes before editing |
| Ignore one/all | I advances once; Ctrl-I keeps a session-local ignore list |
| Manual spelling | E opens an editable field; its accepted text is one journal replacement |
| Context | C shows the native document with the questioned word selected; any key returns without editing |
| User dictionary | A invokes native add; permission and result acknowledgments are retained |
| Disabled/missing service | Check installed identity and OS disable/context mask before calling |
| Protected spelling policy | Native Option-Command-Spell Check remains available with master-password verification |
| Completion | Brief completion notice returns automatically, or can be dismissed early |
| Thesaurus query | Ctrl-T prefills the cursor word and permits a different query |
| Categories | Enumerate every matching provider group, with headword and word class |
| Synonyms/antonyms | Use native related-word and linked-antonym requests; absent links get a notice |
| Follow-up/category return | L looks up the selected term; C returns to the current category |
| Use chosen term | Replace original word, copy plain text, or start a new lookup |
| Cancel | Leave the document unchanged except for replacements already accepted |
| Spanish-English | Same provider protocol and document policies, without an English corpus assumption |

The original-image comparison `word-parity --stock` verifies two less obvious
policies with native keys and exact screen/source assertions. A capitalized
`Happy` lookup offers lowercase `pleasant` and replaces it in lowercase.
The client normalizes the query for the case-sensitive provider. A Ctrl-Enter
replacement asks for confirmation; when checking selected text, confirming it
changes only that selection, including when the same mistake exists outside it.
The stock wording counts the current match as a “more time” occurrence;
BetaWriter instead labels the count directly as matches in the file/selection.

The native physical protected shortcut is handled by firmware before normal
applet editing. The controller also uses the public master-password prompt if
that modified command is delivered directly. It never treats permission to add
user words as permission to use spell checking, and never clears another
context's lock to enable the provider.

Dictionary administration remains in the existing Control Panel and Manager:
BetaWriter neither creates a competing user dictionary nor intercepts those
services. Native add/prohibit/allow/clear operations and a System/updater raw
replacement of the native user dictionary are exercised in the provider tests.
After the replacement, the incoming word is recognized without modifying the
BetaWriter document or its journal. This is firmware-protocol acceptance, not
physical desktop Manager/cable qualification.

## Source, history and memory

Words, ranges and resume positions use source ordinals. Derived faces, gap
bytes and opaque journal packets are excluded from provider input. A pure
forward scan retains a logical bookmark between checks, avoiding a fresh prefix
scan for each correct word. Every selection/layout or mutation invalidates that
bookmark; it is never reused across prospective formatting changes.

Accepted replacements use `EditorFeaturesReplaceSelection`, including the
existing journal capture, capacity checks and derived-style rebuild. Every
completed bulk match is an undo transaction; canceling preserves completed
changes. Copy, ignore and dictionary operations do not become document edits.
The original replacement target remains separate from later thesaurus queries.

The ignore list uses the same 500-byte budget identified in AlphaWord's
controller. A full list reports its limit rather than silently ignoring words.
Provider requests have explicit native two-byte packing and compile-time ABI
assertions. Borrowed suggestion data is copied before another provider call.
Thesaurus groups/words are copied into bounded application storage.

All six locally inventoried thesaurus editions fit these bounds. Independent
resource inspection found at most 39 groups for one byte string, 109 terms per
group, 965 bytes in a related list and a 34-byte term. Capacities are 64 groups,
128 choices, 4096 list bytes and 50 bytes per term; truncation is an error rather
than silently dropping categories or words. No decoded vendor corpus is stored.

SpellCheck can switch native file folders and grow its user dictionary. Calls
are rejected below the existing 27,136-byte file headroom guard, avoiding the
ROM's destructive global recovery/clipboard fallback. Clipboard copies also
check required growth. Real pressure tests verify unchanged documents/recovery
extents and successful retry after freeing pressure.

Foreground scans and confirmed bulk work temporarily disable idle sleep and
restore its previous policy when waiting, canceling, failing or losing focus.
Completion notices preserve normal idle sleep and expire using the independent
RTC seconds counter: the millisecond service may be stopped during foreground
idle and must not be polled there.
There are no timer callbacks or borrowed A5 callback assumptions.

## Reproduction and acceptance

Use disposable RAM/flash only. From the workspace root:

```sh
make -C betawise/applets/BetaWriter OS3K_OPTIMIZE=objects OS3K_INTERNAL_ORDERS=0
make -C betawise/applets/BetaWriter AS3000=1 OS3K_OPTIMIZE=objects OS3K_INTERNAL_ORDERS=0
python3 betawise/tests/mame/asneo/check-writer.py --case spelling --font sans --no-build --output /tmp/bw-spell
python3 betawise/tests/mame/asneo/check-writer.py --case thesaurus --font sans --no-build --output /tmp/bw-thes
python3 betawise/tests/mame/asneo/check-writer.py --case word-services --no-build --output /tmp/bw-services
python3 betawise/tests/mame/asneo/check-writer.py --case word-services --dictionary large --no-build --output /tmp/bw-large-services
python3 betawise/tests/mame/asneo/check-writer.py --case thesaurus-spanish --dictionary spanish --no-build --output /tmp/bw-spanish
python3 betawise/tests/mame/asneo/check-writer.py --case word-missing --no-build --output /tmp/bw-no-dictionary
python3 betawise/tests/mame/asneo/check-writer.py --case word-parity --stock --no-build --output /tmp/bw-stock-words
python3 betawise/tests/mame/asma3k/check-writer.py --case spelling --no-build --output /tmp/bw-as-spell
python3 betawise/tests/mame/asma3k/check-writer.py --case thesaurus --no-build --output /tmp/bw-as-thes
python3 betawise/tests/mame/asma3k/check-writer.py --no-build --output /tmp/bw-as-foundation
```

Also run the Neo `thesaurus --dictionary large` case and repeat `spelling` with
the terminal font. Rerun `history --font sans`, `history-manager`, `usb --styled
--font sans`, `search --font sans` and `files` for the existing editor/transport
regressions. Build once before parallel tests; never copy an ELF/image pair
while that build is linking or packaging.

The original Small/Large USA and Spanish-English applets, original AS3000/Neo
ROMs, workspace MAME binaries and verified Terminal/Sans font builds are required
local inputs. The tests install the dictionary providers normally and let
firmware initialize their file tables. Early hand-loaded suggestion probes were
not valid substitutes for that stateful lifecycle.

Provider fixtures preserve guest registers/scratch and use normal dispatch/file
APIs. The protected-shortcut fixture initializes a known password only in its
disposable Neo 3.15 RAM, as the existing native master-password harness does;
production code uses only the public password prompt. A Manager fixture restores
the foreground file folder before its simulated focus callback, matching the
real focus-dispatch contract after touching a different applet's files.

Neo screens use exact verified glyph/bitmap assertions, source/caret/gap/journal
checks, normal firmware cursor hiding, three identical LCD RAM samples and
restoration. Captures and key injection wait for the normal firmware input
wait point, including completion notices. AS3000 checks
exact 4x40 DDRAM, source, journal and cursor state. No screenshots or vision
models are test oracles. Generated logs, RAM/LCD captures and bitmaps are
disposable; retain these procedures, fixtures and brief result summaries.


## Verified result

The final A000 builds passed 389 deterministic checkpoints:

| Acceptance | Checkpoints |
| --- | ---: |
| Neo spelling, Terminal and mixed-face Sans | 64 + 64 |
| Neo thesaurus, Small and Large USA providers | 31 + 31 |
| Neo Spanish-English translation | 8 |
| Small/Large SpellCheck contracts and Manager user-dictionary replacement | 18 + 18 |
| Missing providers and original AlphaWord policy comparison | 5 + 5 |
| Neo history, Manager history barriers, styled USB Send, search and files | 30 + 11 + 18 + 19 + 18 |
| AS3000 spelling, thesaurus and shared editor/dialog foundation | 12 + 12 + 25 |

Spelling includes bulk-confirmation yes/no/cancel, selected-range isolation,
manual correction, ignore scope, user additions, protected policy changes,
completion expiry with restored idle policy, styled replacements and undo/redo,
200-word forward scanning, and low-memory refusal/retry with preserved files.
Thesaurus includes follow-up queries, category return, related-choice retention
after canceling its action menu, synonyms/antonyms, clipboard copies, original
range replacement, mixed-face history and case-normalized queries.

The optimized Neo image is 58,366 bytes with 15,532 bytes of zero-initialized
application storage; AS3000 is 42,950 bytes with 15,516 bytes of that storage.
Both package headers match their image lengths and identify A000, and neither
production ELF contains the journal test driver. Compilation, C formatting,
Python compilation and whitespace checks passed.

These results qualify the listed ROM/provider/emulator fixtures. Physical
Neo/AS3000 operation and desktop Manager over a real cable remain release
qualification; the tests do not claim that external hardware acceptance.
