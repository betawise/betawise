CORE = blockbuf blorb cmd_hst config fizmo history iff mathemat misc mt19937ar object output property routine savegame sound stack streams table text undo variable wordwrap zpu
TOOLS = filesys i18n list stringmap tracelog types z_ucs
OBJ = build/stack.o build/applet.o build/backend.o build/storage.o build/runtime.o build/vm_memory.o \
 $(addprefix build/libfizmo/interpreter/,$(addsuffix .o,$(CORE))) \
 $(addprefix build/libfizmo/tools/,$(addsuffix .o,$(TOOLS))) \
 build/libfizmo/locales/libfizmo_locales.o build/libfizmo/locales/locale_data.o \
 build/libmonospaceif/monospace_interface/monospace_interface.o \
 build/libmonospaceif/locales/libmonospaceif_locales.o build/libmonospaceif/locales/locale_data.o
TARGET = build/Fizmo.OS3KApp
OS3K_TERMINAL = 1
include ../../Makefile.common
CFLAGS += -Ibuild/libfizmo -Ibuild/libmonospaceif -fno-builtin -I. -Werror=int-conversion -Werror=pointer-to-int-cast -Werror=int-to-pointer-cast
CPPFLAGS += -DDISABLE_BABEL -DDISABLE_FILELIST -DDISABLE_CONFIGFILES -DDISABLE_HYPHENATION -DDISABLE_PREFIX_COMMANDS
# Upstream uses normal C enum layout across its interface structures.
CFLAGS += -fno-short-enums
.PHONY: FORCE_FIZMO_PREPARE
# Check a content receipt on every invocation, preserving its mtime if valid.
# A wildcard prerequisite cannot detect deleted upstream files or old mtimes.
build/prepared: FORCE_FIZMO_PREPARE
	@mkdir -p build
	HOSTCC="$(HOSTCC)" python3 prepare.py
$(OBJ): build/prepared port.h story.h vm_memory.h
build/libfizmo/%.o: build/libfizmo/%.c
	$(CC) $(CPPFLAGS) $(CFLAGS) $(OS3K_DEPFLAGS) -c $< -o $@
build/libmonospaceif/%.o: build/libmonospaceif/%.c
	$(CC) $(CPPFLAGS) $(CFLAGS) $(OS3K_DEPFLAGS) -c $< -o $@
# Prepared sources are shared by applet compilation and later host checks.
# Preserve them when make infers an intermediate C -> object chain.
.PRECIOUS: build/libfizmo/%.c build/libmonospaceif/%.c
# Prepared sources do not exist until the preparation step.
build/libfizmo/%.c build/libmonospaceif/%.c: build/prepared
	@test -f $@

build/applet.o: CFLAGS +=
build/backend.o build/storage.o build/runtime.o: CFLAGS += -include port.h
build/libfizmo/%.o build/libmonospaceif/%.o: CFLAGS += -include port.h

ifneq ($(TEST_ROM),)
build/applet.o: CPPFLAGS += -DFIZMO_TEST_ROM
endif

ifneq ($(TEST_STORY),)
build/applet.o: CPPFLAGS += -DFIZMO_TEST_STORY='"$(abspath $(TEST_STORY))"'
build/applet.o: $(TEST_STORY)
endif

# Recompile this tiny entry point so test-only embedded fixtures cannot leak
# into a later normal image via stale target-specific flags.
.PHONY: FORCE_ENTRY
build/applet.o: FORCE_ENTRY

HOSTCC ?= cc
.PHONY: check-source
check-source: build/prepared
	$(HOSTCC) -ffunction-sections -fdata-sections -I. -Ibuild/libfizmo -I../../os3k -include port.h storage.c tests/source.c -Wl,--gc-sections -o build/source-test
	build/source-test

build/stack.o: stack.S
	$(CC) -c $< -o $@
HEAP_KIB ?= 64
CPPFLAGS += -DFIZMO_HEAP_KIB=$(HEAP_KIB)

HOST_LOCALE_SOURCES = $(addprefix build/libfizmo/tools/,$(addsuffix .c,i18n z_ucs stringmap list filesys)) \
 build/libfizmo/locales/locale_data.c build/libfizmo/locales/libfizmo_locales.c
HOST_HISTORY_SOURCES = build/libfizmo/interpreter/history.c $(HOST_LOCALE_SOURCES)

.PHONY: check-locale
check-locale: tests/locale.c $(HOST_LOCALE_SOURCES)
	$(HOSTCC) -ffunction-sections -fdata-sections -I. -Ibuild/libfizmo $^ -Wl,--gc-sections -o build/locale-test
	build/locale-test

.PHONY: check-history
check-history: tests/history.c $(HOST_HISTORY_SOURCES)
	$(HOSTCC) -ffunction-sections -fdata-sections -I. -Ibuild/libfizmo $^ -Wl,--gc-sections -o build/history-test
	build/history-test

.PHONY: check-memory
check-memory: build/prepared
	$(HOSTCC) -I. -Ibuild/libfizmo tests/memory.c vm_memory.c -Wl,--wrap=exit -o build/memory-test
	build/memory-test

.PHONY: check
check: check-source check-locale check-history check-memory check-prepare

.PHONY: check-prepare
check-prepare:
	python3 -m unittest discover -s tests -p 'test_prepare.py'
