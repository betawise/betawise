OBJ = build/PowerKey.o build/PowerWorker.o
TARGET = build/PowerKey.OS3KApp

include ../../../Makefile.common

all: build/PowerWorker.bin

build/PowerWorker.bin: build/PowerWorker.o
	$(OBJCOPY) -O binary -j .text.PowerWorker $< $@
