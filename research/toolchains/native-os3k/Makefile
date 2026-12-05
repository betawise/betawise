# Isolated native toolchain demonstration. No compiler/linker Python adapters.
.DEFAULT_GOAL := all
.DELETE_ON_ERROR:
HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
SDK := $(abspath $(HERE)/../../..)
OUT ?= $(abspath $(SDK)/../.research-work/os3k-elf-toolchain/demo)
PREFIX ?= $(abspath $(SDK)/../.research-work/os3k-elf-toolchain/install)
CC := $(PREFIX)/bin/m68k-elf-gcc
LD := $(PREFIX)/bin/m68k-elf-ld
AR := $(PREFIX)/bin/m68k-elf-ar
AS := $(PREFIX)/bin/m68k-elf-as
OBJCOPY := $(PREFIX)/bin/m68k-elf-objcopy
# ABI/addressing defaults live in the compiler. These are build policy only.
CFLAGS := -Os -ffunction-sections -fdata-sections -I$(SDK)/os3k
RUNTIME_LIBS := $(shell $(CC) -print-libgcc-file-name)
LIB_NAMES := os3k_console_input os3k_console os3k os3k_abi_bridge os3k_applet os3k_font_picker \
 os3k_display os3k_keyboard os3k_stdlib syscall os3k_display_gfx
LIB_OBJS := $(addprefix $(OUT)/sdk/,$(addsuffix .o,$(LIB_NAMES))) $(OUT)/sdk/crt0.o $(OUT)/sdk/setjmp.o
APPLET ?= HelloWorld
APP_SOURCE ?= $(SDK)/applets/$(APPLET)/$(APPLET).c
APP_OBJ := $(OUT)/applets/$(APPLET).o
APP_ELF := $(OUT)/applets/$(APPLET).elf
APP_IMAGE := $(OUT)/applets/$(APPLET).OS3KApp
RELAX ?=

.PHONY: all check
all: $(APP_IMAGE)

# Version metadata is an explicit build input, independent of ELF processing.
VERSION_HEADER := $(SDK)/os3k/build/version.h

$(OUT)/sdk/%.o: $(SDK)/os3k/%.c $(VERSION_HEADER)
	mkdir -p $(@D)
	$(CC) $(CFLAGS) -c $< -o $@

$(OUT)/sdk/crt0.o: $(HERE)/crt0-native.S
	mkdir -p $(@D)
	$(CC) -m68000 -c $< -o $@

$(OUT)/sdk/setjmp.o: $(SDK)/os3k/setjmp.asm
	mkdir -p $(@D)
	$(AS) --pcrel -m68000 $< -o $@

$(OUT)/libos3k.a: $(LIB_OBJS)
	$(AR) rcs $@ $(LIB_OBJS)

$(APP_OBJ): $(APP_SOURCE) $(VERSION_HEADER)
	mkdir -p $(@D)
	$(CC) $(CFLAGS) -c $< -o $@

$(APP_ELF): $(APP_OBJ) $(OUT)/libos3k.a $(HERE)/os3k-native.lds $(RUNTIME_LIBS)
	$(LD) --os3k $(RELAX) --gc-sections --emit-relocs -static -T $(HERE)/os3k-native.lds $(APP_OBJ) --start-group $(OUT)/libos3k.a $(RUNTIME_LIBS) --end-group -o $@

$(APP_IMAGE): $(APP_ELF)
	$(OBJCOPY) -O binary $< $@

check:
	python3 $(HERE)/tests/check.py --prefix $(PREFIX)/bin/m68k-elf-
