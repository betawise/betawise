OBJ = build/FileManager.o build/Flash.o build/FlashWorker.o \
      build/Usb.o build/UsbNeo.o build/Mtp.o build/UsbFiles.o build/UsbText.o
TARGET = build/FileManager.OS3KApp

include ../../Makefile.common

$(OBJ): Flash.h Makefile
build/FileManager.o: Usb.h
build/Usb.o build/UsbNeo.o build/Mtp.o build/UsbFiles.o build/UsbText.o: Usb.h UsbNeo.h Mtp.h UsbFiles.h UsbText.h

build/FlashWorker.o: FlashWorker.S
	$(CC) -m68000 -c $< -o $@
