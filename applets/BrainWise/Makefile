PLATFORM ?= neo
ifeq ($(PLATFORM),as3000)
override SPRITES := expression
BUILD_DIR ?= build/as3000
else ifneq ($(PLATFORM),neo)
$(error PLATFORM must be neo or as3000)
endif
SPRITES ?= dialog
ifneq ($(filter $(SPRITES),cached expression screen dialog),$(SPRITES))
$(error SPRITES must be cached, expression, screen or dialog)
endif
BUILD_DIR ?= $(if $(filter dialog,$(SPRITES)),build,build/$(SPRITES))
OBJ = $(addprefix $(BUILD_DIR)/,BrainWise.o MathExpression.o MathDefense.o Pixels.o MathDefenseDisplay.o PracticeMenu.o NumberHunt.o)
OBJ += $(addprefix $(BUILD_DIR)/,WordGames.o WordSource.o)
ifeq ($(PLATFORM),as3000)
OBJ += $(BUILD_DIR)/AS3000Display.o
endif
ifeq ($(BENCHMARK),1)
OBJ += $(BUILD_DIR)/Benchmark.o
endif
TARGET = $(BUILD_DIR)/BrainWise.OS3KApp
include ../../Makefile.common
CFLAGS += -DBW_AS3000=$(if $(filter as3000,$(PLATFORM)),1,0) -DBW_DIALOG_CACHE=$(if $(filter dialog,$(SPRITES)),1,0) -Wall -Wextra -Werror -Wno-override-init -DBW_CACHE_BITMAPS=$(if $(filter cached,$(SPRITES)),1,0) -DBW_SCREEN_SPRITES=$(if $(filter screen,$(SPRITES)),1,0)
$(OBJ): MathExpression.h MathDefense.h Pixels.h MathDefenseDisplay.h PracticeMenu.h NumberHunt.h
$(OBJ): WordGames.h
$(filter-out $(BUILD_DIR)/Benchmark.o,$(OBJ)): $(BUILD_DIR)/%.o: %.c $(OS3K_GENERATED_HEADERS) $(OS3K_COMPILER_STAMP)
	@mkdir -p $(@D)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(OS3K_DEPFLAGS) -c $< -o $@

ifeq ($(BENCHMARK),1)
LDFLAGS += --undefined=bw_benchmark
endif

$(BUILD_DIR)/Benchmark.o: tests/Benchmark.c
	@mkdir -p $(@D)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(OS3K_DEPFLAGS) -I. -c $< -o $@

.PHONY: check
check:
	python3 tests/words.py
	python3 tests/hunt.py
	python3 tests/check.py --dialog
	python3 tests/check.py
	python3 tests/check.py --expression
	python3 tests/check.py --screen


$(BUILD_DIR)/AS3000Display.o: AS3000Display.h

.PHONY: check-as3000
check-as3000:
	python3 tests/hunt.py --as3000
	python3 tests/as3000.py
	python3 tests/as3000.py --words
