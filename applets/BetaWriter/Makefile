PRODUCTION ?= 1
AS3000 ?= 0
HISTORY_TEST ?= 0
HISTORY_BUDGET ?= 16384
WORD_RESULT_BYTES ?= 1024
CPPFLAGS += -DWRITER_WORD_RESULT_BYTES=$(WORD_RESULT_BYTES)
CPPFLAGS += -DWRITER_HISTORY_BUDGET=$(HISTORY_BUDGET)
CPPFLAGS += -DWRITER_HISTORY_TEST=$(HISTORY_TEST)
BUILD_DIR ?= build/$(if $(filter 1,$(AS3000)),as3000-,)$(if $(filter 1,$(PRODUCTION)),a000,private)
CPPFLAGS += -DWRITER_A000=$(PRODUCTION) -DWRITER_AS3000=$(AS3000)
SOURCES = BetaWriter.c Documents.c Transfers.c Settings.c EditorFeatures.c \
          TextSource.c Editing.c Clipboard.c NativeEditor.c ListAssist.c Dialogs.c Search.c History.c HistoryStorage.c WordServices.c WordTools.c PackedWords.c WordMenu.c FontMenu.c
ifeq ($(HISTORY_TEST),1)
SOURCES += HistoryTest.c
endif
ifeq ($(AS3000),0)
SOURCES += Markdown.c
endif
OBJ = $(addprefix $(BUILD_DIR)/,$(SOURCES:.c=.o))
HEADERS = $(wildcard *.h)
ifeq ($(AS3000),1)
# The optimizer's direct ROM references describe Neo, not AS3000.
override ROM_REFERENCES := 0
endif
TARGET = $(BUILD_DIR)/BetaWriter.OS3KApp
include ../../Makefile.common
ifeq ($(HISTORY_TEST),1)
LDFLAGS += -u HistoryTestBatch -u HistoryTestStop
endif
LDFLAGS += --defsym '__betawriter_settings_offset=ABSOLUTE(g_writer_resources)'

$(BUILD_DIR)/%.o: %.c $(HEADERS) FORCE_WRITER_OPTIONS
	@mkdir -p $(@D)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(OS3K_DEPFLAGS) -Wall -Wextra -Wno-override-init -Werror=implicit-function-declaration -Wmissing-prototypes -c $< -o $@

.PHONY: FORCE_WRITER_OPTIONS
