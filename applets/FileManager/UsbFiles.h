#ifndef FILE_MANAGER_USB_FILES_H
#define FILE_MANAGER_USB_FILES_H
#include <stdint.h>
#include <stdbool.h>
void UsbFilesSetNeo(bool neo);
#define ASFS_APPS 32u
struct UsbFilesName {
    uint32_t address;
    uint8_t length, literal;
};
struct UsbFilesFolder {
    struct UsbFilesName name;
    uint32_t table;
    uint16_t count, app_id;
    uint8_t present;
};
struct UsbFilesFile {
    struct UsbFilesName name;
    uint32_t address, length, capacity, flags;
    uint16_t id, tag;
};
/* Returns 0 on success, negative on malformed native metadata. No OS calls,
 * writes, allocation, opening files, or changes to folder/current position. */
int UsbFilesFolder(uint16_t app, struct UsbFilesFolder* out);
int UsbFilesFile(uint16_t app, uint16_t index, struct UsbFilesFile* out);
uint8_t UsbFilesNameByte(const struct UsbFilesName* name, uint16_t index);
int UsbFilesBytes(uint32_t address, uint8_t* destination, uint16_t count);
uint32_t UsbFilesMetadataHash(void);
/* The memory reader has a separate host-fixture implementation. */
uint8_t UsbFilesMemoryByte(uint32_t address);
uint32_t UsbFilesTotalSpace(void);
uint32_t UsbFilesFreeSlots(void);
#endif
