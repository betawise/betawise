FUZZ_TEST ?= 0
CPPFLAGS += -DBW_FUZZ=$(FUZZ_TEST)
PLAIN ?= 0
CPPFLAGS += -DBW_PLAIN=$(PLAIN)
PROFILE ?= 0
CPPFLAGS += -DBW_PROFILE=$(PROFILE)
# Selected implementation. Other backends remain research comparisons.
HISTORY ?= journal
ifeq ($(filter $(HISTORY),journal none),)
$(error Retired history backend; use research/markdown/history-prototypes for inline/hybrid)
endif
HISTORY_ID_journal = 1
HISTORY_ID_none = 0
HISTORY_BUDGET ?= 16384
CPPFLAGS += -DBW_HISTORY_BUDGET=$(HISTORY_BUDGET)
CPPFLAGS += -DBW_HISTORY=$(HISTORY_ID_$(HISTORY))
BUILD_DIR ?= build/$(HISTORY)
OBJ = $(BUILD_DIR)/CoWriterBetaWise.o
TARGET = $(BUILD_DIR)/CoWriterBetaWise.OS3KApp
include ../../Makefile.common
ifeq ($(HISTORY_TEST),1)
LDFLAGS += -u HistoryTestPressure -u HistoryTestRelease -u HistoryTestStop
endif

$(OBJ): FORCE_HISTORY_OPTIONS FuzzTest.inc Markdown.inc Editing.inc History.inc
	@mkdir -p $(@D)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(OS3K_DEPFLAGS) -c CoWriterBetaWise.c -o $@

.PHONY: FORCE_HISTORY_OPTIONS

ifeq ($(FUZZ_TEST),1)
LDFLAGS += -u FuzzTestBatch
endif
