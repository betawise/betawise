#include "Clipboard.h"
#include "TextSource.h"
#include <string.h>

static uint16_t clipboard_backup;
static uint32_t clipboard_original_length, clipboard_original_position;
static uint8_t clipboard_original_format;

bool ClipboardPreviewActive(void) {
    return clipboard_backup != 0;
}

/* Only call on native Copy/Cut output, which is encoded. Compact in place
 * before shrinking; plain clipboard bytes can themselves equal token bytes. */
int ClipboardCopyPlain(void) {
    uint8_t* data = ClipboardGetData();
    uint32_t length = ClipboardGetLength(CLIPBOARD_TEXT_RAW), input_offset = 0, output_offset = 0;
    while(input_offset < length) {
        uint8_t character = data[input_offset++];
        if(character == EDITOR_TOKEN_QUOTE || character == EDITOR_TOKEN_SET_FLAGS ||
           character == EDITOR_TOKEN_CLEAR_FLAGS) {
            if(input_offset + 1 >= length || data[input_offset + 1] != character)
                return TEXT_ERROR_INVALID_TEXT;
            if(character == EDITOR_TOKEN_QUOTE) data[output_offset++] = data[input_offset];
            input_offset += 2;
        } else if(character != EDITOR_TOKEN_WRAP && character != EDITOR_TOKEN_GAP)
            data[output_offset++] = character == 0x81 ? ' ' : character;
    }
    if(ClipboardResize(output_offset) != output_offset) return TEXT_ERROR_FILE;
    FileSeek(FILE_ID_CLIPBOARD, 0, FILE_SEEK_START);
    TextSourceInvalidate();
    return 0;
}

int ClipboardRestore(void) {
    uint8_t block[64] __attribute__((aligned(2)));
    uint32_t offset = 0, chunk_length;
    int error;
    if(!clipboard_backup) return 0;
    /* Resize preserves the format byte, including native format zero. Set would
     * reject format zero and is unnecessary: staging never changes the format. */
    if(ClipboardResize(clipboard_original_length) != clipboard_original_length)
        return TEXT_ERROR_NO_SPACE;
    if(FileSeek(clipboard_backup, 0, FILE_SEEK_START) < 0) return TEXT_ERROR_FILE;
    while(offset < clipboard_original_length) {
        chunk_length = clipboard_original_length - offset;
        if(chunk_length > sizeof(block)) chunk_length = sizeof(block);
        if(FileReadBuffer(clipboard_backup, block, chunk_length) != (int32_t)chunk_length)
            return TEXT_ERROR_FILE;
        TextCopyBytes((uint8_t*)ClipboardGetData() + offset, block, chunk_length);
        offset += chunk_length;
    }
    if(ClipboardGetFormat() != clipboard_original_format) return TEXT_ERROR_FILE;
    FileSeek(FILE_ID_CLIPBOARD, clipboard_original_position, FILE_SEEK_START);
    error = FileDelete(clipboard_backup);
    if(!error) clipboard_backup = 0;
    TextSourceInvalidate();
    return error;
}

int ClipboardStagePreview(void) {
    uint8_t block[64] __attribute__((aligned(2))),
        header[6] __attribute__((aligned(2))) = {EDITOR_TOKEN_CLEAR_FLAGS,
                                                 EDITOR_STYLE_MASK,
                                                 EDITOR_TOKEN_CLEAR_FLAGS,
                                                 EDITOR_TOKEN_SET_FLAGS,
                                                 0,
                                                 EDITOR_TOKEN_SET_FLAGS};
    uint32_t output_offset = 0, chunk_length, input_offset, encoded_length = 0, header_length = 0,
             payload_end, suffix;
    int32_t backup_id, current;
    int error;
    char name[16] __attribute__((aligned(2))) = "BW clip 000",
                  candidate[16] __attribute__((aligned(2)));
    const uint8_t* original;
    if(clipboard_backup && (error = ClipboardRestore())) return error;
    original = ClipboardGetData();
    clipboard_original_length = ClipboardGetLength(CLIPBOARD_TEXT_RAW);
    clipboard_original_format = ClipboardGetFormat();
    {
        int32_t position = FileTell(FILE_ID_CLIPBOARD);
        clipboard_original_position = position < 0 ? 0 : position;
    }
    if(!clipboard_original_length) return 0;
    payload_end = clipboard_original_length;
    if(payload_end >= 12 && original[0] == EDITOR_TOKEN_CLEAR_FLAGS &&
       original[2] == EDITOR_TOKEN_CLEAR_FLAGS && original[3] == EDITOR_TOKEN_SET_FLAGS &&
       original[5] == EDITOR_TOKEN_SET_FLAGS &&
       original[payload_end - 6] == EDITOR_TOKEN_CLEAR_FLAGS &&
       original[payload_end - 4] == EDITOR_TOKEN_CLEAR_FLAGS &&
       original[payload_end - 3] == EDITOR_TOKEN_SET_FLAGS &&
       original[payload_end - 1] == EDITOR_TOKEN_SET_FLAGS) {
        if((original[4] | original[payload_end - 2]) & ~EDITOR_STYLE_MASK)
            return TEXT_ERROR_INVALID_TEXT;
        header_length = 6;
        payload_end -= 6;
    }
    for(input_offset = header_length; input_offset < payload_end; ++input_offset) {
        uint8_t character = original[input_offset];
        encoded_length += !header_length && ((character >= 0xa1 && character <= 0xbf) ||
                                             character == EDITOR_TOKEN_WRAP)
                              ? 3
                              : 1;
    }
    if(FileGetFreeSpace() <
       clipboard_original_length + 2 * (encoded_length + 12) + WRITER_CREATE_HEADROOM)
        return TEXT_ERROR_NO_SPACE;
    for(suffix = 0; suffix < 128; ++suffix) {
        uint32_t file_id;
        int found = 0;
        name[8] = '0' + suffix / 100;
        name[9] = '0' + suffix / 10 % 10;
        name[10] = '0' + suffix % 10;
        for(file_id = 1; file_id < 128; ++file_id)
            if(FileAccessName(file_id, candidate, 0)) {
                uint32_t name_index = 0;
                while(candidate[name_index] && name[name_index] &&
                      tolower((uint8_t)candidate[name_index]) == tolower((uint8_t)name[name_index]))
                    ++name_index;
                if(!candidate[name_index] && !name[name_index]) {
                    found = 1;
                    break;
                }
            }
        if(!found) break;
    }
    if(suffix == 128) return TEXT_ERROR_NO_SPACE;
    current = FileGetCurrentId();
    if(current != g_editor.native->file_id) return TEXT_ERROR_CURRENT_FILE;
    FileClose();
    backup_id =
        FileCreate(0, name, clipboard_original_length > 512 ? clipboard_original_length : 512,
                   clipboard_original_length > 512 ? clipboard_original_length : 512);
    if(current > 0 && FileOpen(current, FILE_OPEN_KEEP_POSITION) < 0) {
        if(backup_id > 0) FileDelete(backup_id);
        return TEXT_ERROR_CURRENT_FILE;
    }
    if(backup_id <= 0 || backup_id > UINT16_MAX) return backup_id < 0 ? backup_id : TEXT_ERROR_FILE;
    clipboard_backup = backup_id;
    while(output_offset < clipboard_original_length) {
        chunk_length = clipboard_original_length - output_offset;
        if(chunk_length > sizeof(block)) chunk_length = sizeof(block);
        TextCopyBytes(block, (uint8_t*)ClipboardGetData() + output_offset, chunk_length);
        if(FileWriteBuffer(clipboard_backup, block, chunk_length, FILE_WRITE_APPEND) !=
           (int32_t)chunk_length) {
            FileDelete(clipboard_backup);
            clipboard_backup = 0;
            return TEXT_ERROR_NO_SPACE;
        }
        output_offset += chunk_length;
    }
    if(ClipboardResize(encoded_length + 12) != encoded_length + 12) {
        error = TEXT_ERROR_NO_SPACE;
        goto fail;
    }
    TextCopyBytes(ClipboardGetData(), header, 6);
    TextCopyBytes((uint8_t*)ClipboardGetData() + encoded_length + 6, header, 6);
    if(FileSeek(clipboard_backup, header_length, FILE_SEEK_START) < 0) {
        error = TEXT_ERROR_FILE;
        goto fail;
    }
    output_offset = 0;
    input_offset = header_length;
    while(input_offset < payload_end) {
        chunk_length = payload_end - input_offset;
        if(chunk_length > sizeof(block)) chunk_length = sizeof(block);
        if(FileReadBuffer(clipboard_backup, block, chunk_length) != (int32_t)chunk_length) {
            error = TEXT_ERROR_FILE;
            goto fail;
        }
        {
            uint8_t* output = (uint8_t*)ClipboardGetData() + 6 + output_offset;
            uint32_t index;
            for(index = 0; index < chunk_length; ++index) {
                uint8_t character = block[index];
                if(!header_length &&
                   ((character >= 0xa1 && character <= 0xbf) || character == EDITOR_TOKEN_WRAP)) {
                    *output++ = EDITOR_TOKEN_QUOTE;
                    *output++ = character;
                    *output++ = EDITOR_TOKEN_QUOTE;
                    output_offset += 3;
                } else {
                    *output++ = character;
                    ++output_offset;
                }
            }
        }
        input_offset += chunk_length;
    }
    {
        const uint8_t* data = (uint8_t*)ClipboardGetData() + 6;
        uint32_t index = 0;
        while(index < encoded_length) {
            uint8_t character = data[index];
            if(character == EDITOR_TOKEN_QUOTE || character == EDITOR_TOKEN_SET_FLAGS ||
               character == EDITOR_TOKEN_CLEAR_FLAGS) {
                if(index + 2 >= encoded_length || data[index + 2] != character ||
                   (character != EDITOR_TOKEN_QUOTE && (data[index + 1] & ~EDITOR_STYLE_MASK))) {
                    error = TEXT_ERROR_INVALID_TEXT;
                    goto fail;
                }
                index += 3;
            } else {
                if(character == EDITOR_TOKEN_GAP || character == 0xa8 || character == 0x9d ||
                   character == 0xbf ||
                   ((character < 32 && character != 9 && character != 10 && character != 13) ||
                    character == 127)) {
                    error = TEXT_ERROR_INVALID_TEXT;
                    goto fail;
                }
                ++index;
            }
        }
    }
    g_editor.preview.length = encoded_length;
    g_editor.preview.clipboard = 1;
    g_editor.preview.data = (uint8_t*)ClipboardGetData() + 6;
    TextSourceInvalidate();
    return 0;
fail:
    (void)ClipboardRestore();
    return error;
}

int ClipboardReplaceControls(uint32_t position, uint32_t removed, const uint8_t* bytes,
                             uint32_t length) {
    uint32_t old_length = g_editor.preview.length, new_length = old_length - removed + length + 12;
    uint8_t* data;
    if(position > old_length || removed > old_length - position) return TEXT_ERROR_INVALID_TEXT;
    if(length > removed) {
        if(ClipboardGetCapacity() < new_length &&
           FileGetFreeSpace() < new_length + WRITER_CREATE_HEADROOM)
            return TEXT_ERROR_NO_SPACE;
        if(ClipboardResize(new_length) != new_length) return TEXT_ERROR_NO_SPACE;
    }
    data = ClipboardGetData();
    TextMoveBytes(data + 6 + position + length, data + 6 + position + removed,
                  old_length - position - removed + 6);
    if(length) TextCopyBytes(data + 6 + position, bytes, length);
    if(length < removed && ClipboardResize(new_length) != new_length) return TEXT_ERROR_FILE;
    g_editor.preview.length = old_length - removed + length;
    g_editor.preview.data = (uint8_t*)ClipboardGetData() + 6;
    TextSourceInvalidate();
    return 0;
}
