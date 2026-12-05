# Isolated native toolchain demonstration. No compiler/linker Python adapters.
.DEFAULT_GOAL := all
.DELETE_ON_ERROR:
HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
SDK := $(abspath $(HERE)/../../..)
OUT ?= $(abspath $(SDK)/../.research-work/os3k-native-toolchain/demo)
PREFIX ?= $(abspath $(SDK)/../.research-work/os3k-native-toolchain/install)
CC := $(PREFIX)/bin/m68k-linux-gnu-gcc
LD := $(PREFIX)/bin/m68k-linux-gnu-ld
AR := m68k-linux-gnu-ar
AS := m68k-linux-gnu-as
OBJCOPY := /usr/bin/m68k-linux-gnu-objcopy
CFLAGS := -m68000 -msoft-float -mno-strict-align -msep-data -fomit-frame-pointer -fshort-enums \
 -fno-store-merging -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -Os -ffunction-sections -fdata-sections \
 -I$(SDK)/os3k -mos3k-relax
LIB_NAMES := os3k_console_input os3k_console os3k os3k_abi_bridge os3k_applet os3k_font_picker \
 os3k_display os3k_keyboard os3k_stdlib syscall os3k_display_gfx
include $(SDK)/os3k/compiler-rt/builtins.mk
LIB_OBJS := $(addprefix $(OUT)/sdk/,$(addsuffix .o,$(LIB_NAMES))) \
 $(addprefix $(OUT)/crt/,$(addsuffix .o,$(CRT_NAMES) mulsi3)) $(OUT)/sdk/crt0.o $(OUT)/sdk/setjmp.o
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

$(OUT)/crt/%.o: $(SDK)/os3k/compiler-rt/upstream/%.c
	mkdir -p $(@D)
	$(CC) $(CFLAGS) -ffreestanding -c $< -o $@

$(OUT)/crt/mulsi3.o: $(SDK)/os3k/compiler-rt/mulsi3.c
	mkdir -p $(@D)
	$(CC) $(CFLAGS) -ffreestanding -c $< -o $@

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

$(APP_ELF): $(APP_OBJ) $(OUT)/libos3k.a $(HERE)/os3k-native.lds
	$(LD) --os3k $(RELAX) --gc-sections --emit-relocs -static -T $(HERE)/os3k-native.lds $(APP_OBJ) $(OUT)/libos3k.a -o $@

$(APP_IMAGE): $(APP_ELF)
	$(OBJCOPY) -O binary $< $@

check:
	python3 $(HERE)/tests/check.py --prefix $(PREFIX)/bin/m68k-linux-gnu-
