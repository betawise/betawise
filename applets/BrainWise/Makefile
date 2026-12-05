SPRITES ?= dialog
ifneq ($(filter $(SPRITES),cached expression screen dialog),$(SPRITES))
$(error SPRITES must be cached, expression, screen or dialog)
endif
BUILD_DIR ?= $(if $(filter dialog,$(SPRITES)),build,build/$(SPRITES))
OBJ = $(addprefix $(BUILD_DIR)/,BrainWise.o MathExpression.o MathDefense.o Pixels.o MathDefenseDisplay.o PracticeMenu.o NumberHunt.o)
ifeq ($(BENCHMARK),1)
OBJ += $(BUILD_DIR)/Benchmark.o
endif
TARGET = $(BUILD_DIR)/BrainWise.OS3KApp
include ../../Makefile.common
CFLAGS += -DBW_DIALOG_CACHE=$(if $(filter dialog,$(SPRITES)),1,0) -Wall -Wextra -Werror -Wno-override-init -DBW_CACHE_BITMAPS=$(if $(filter cached,$(SPRITES)),1,0) -DBW_SCREEN_SPRITES=$(if $(filter screen,$(SPRITES)),1,0)
$(OBJ): MathExpression.h MathDefense.h Pixels.h MathDefenseDisplay.h PracticeMenu.h NumberHunt.h
$(filter-out $(BUILD_DIR)/Benchmark.o,$(OBJ)): $(BUILD_DIR)/%.o: %.c $(OS3K_HEADERS) $(OS3K_COMPILER_STAMP)
	@mkdir -p $(@D)
	$(CC) $(CPPFLAGS) $(CFLAGS) -c $< -o $@

ifeq ($(BENCHMARK),1)
LDFLAGS += --undefined=bw_benchmark
endif

$(BUILD_DIR)/Benchmark.o: tests/Benchmark.c
	@mkdir -p $(@D)
	$(CC) $(CPPFLAGS) $(CFLAGS) -I. -c $< -o $@

.PHONY: check
check:
	python3 tests/hunt.py
	python3 tests/check.py --dialog
	python3 tests/check.py
	python3 tests/check.py --expression
	python3 tests/check.py --screen

