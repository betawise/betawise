#include "Documents.h"
#include "Settings.h"
#include "Transfers.h"
#include "EditorFeatures.h"
#include "Dialogs.h"
#include "Search.h"
#include "History.h"
#include "WordTools.h"
#include "FontMenu.h"
#if WRITER_HISTORY_TEST
#include "HistoryTest.h"
#endif
#include <string.h>

extern char __betawriter_settings_offset;
APPLET_HEADER_BEGIN
#if WRITER_A000
APPLET_ID(0xA000)
#else
APPLET_ID(0xFF60)
#endif
APPLET_NAME("BetaWriter")
#if WRITER_HISTORY_TEST
APPLET_INFO("TEST ONLY: journal regression driver")
#elif WRITER_AS3000
APPLET_INFO("Native editor foundation; development only")
#else
APPLET_INFO("Requires Neo System 3.7+; tested on US 3.15")
#endif
APPLET_VERSION(0, 1, "a")
/* Let the standard font chord reach the owned picker. */
// clang-format off
#if WRITER_AS3000
APPLET_FLAGS(0x40)
#else
APPLET_FLAGS(0x40 | APPLET_FLAG_NEO_REQUIRED)
#endif
    .settingsOffset = (uint32_t)&__betawriter_settings_offset,
    .fileUsage = 8192,
APPLET_LANGUAGE_EN_US
APPLET_HEADER_END
    // clang-format on

    enum {
        EDIT,
        NAME,
        LIST,
        CLEAR,
        DELETE,
        NOTICE,
        HELP,
        FIND,
        REPLACE_FIELDS,
        SEARCH_ACTIONS,
        SEARCH_NOTICE,
        SEARCH_BUSY,
        WORD_TOOLS,
        FONT_MENU
    };
/* Named app-owned state is read by deterministic tests, never used as an
 * injected command mailbox. No borrowed AlphaWord state or exception hooks. */
uint32_t g_writer_magic, g_events, g_focus_count;
volatile uint16_t g_event_phase;
volatile uint32_t g_event_message;
int32_t g_error;
uint16_t g_mode, g_list_count, g_list_choice;
static uint16_t pending_open;
static char input[16];
static WriterField name_field, find_field, replacement_field;
static uint16_t search_field, search_choice;
static char search_notice[40];
static char search_case_label[32], search_word_label[32];
static const char* search_choices[7] = {
    "Find next",       "Replace and find next", "Replace all", search_case_label,
    search_word_label, "Edit search text",      "Close"};
static uint8_t ignore_char;

static void Row(uint8_t row, const char* text) {
    WriterDialogRow(row, text);
}

static void Redraw(void) {
    int32_t status;
    ClearScreen();
    if(g_mode == FONT_MENU) {
        FontMenuDraw();
        return;
    }
    if(g_mode == WORD_TOOLS) {
        WordToolsDraw();
        return;
    }
    if(g_mode == EDIT && g_ready) {
        TextEditorHandleMessage(DocumentsEditor(), MSG_REFRESH, MSG_REFRESH_REDRAW, 0, &status);
        return;
    }
    if(g_mode == NAME) {
        Row(1, "Name document (15 characters)");
        Row(4, "Enter:save  Escape:cancel");
        WriterFieldDraw(&name_field, 2, "Name:", true);
    } else if(g_mode == LIST) {
        WriterDialogList("Open document", &g_list_count, &g_list_choice);
    } else if(g_mode == CLEAR || g_mode == DELETE) {
        Row(1, g_mode == DELETE ? "Permanently delete document?" : "Clear unnamed text?");
        Row(4, "Enter:confirm  Escape:cancel");
    } else if(g_mode == FIND || g_mode == REPLACE_FIELDS) {
        char title[40];
        sprintf(title, "Find  Case:%s Word:%s", g_search.case_sensitive ? "on" : "off",
                g_search.whole_words ? "on" : "off");
        Row(1, title);
        Row(4, "Enter:find Tab:field Esc:cancel");
        if(g_mode == FIND) Row(3, "Ctrl-T:case  Ctrl-W:whole word");
        WriterFieldDraw(&find_field, 2, "Find:", false);
        if(g_mode == REPLACE_FIELDS) WriterFieldDraw(&replacement_field, 3, "With:", false);
        WriterFieldDraw(search_field ? &replacement_field : &find_field, search_field ? 3 : 2,
                        search_field ? "With:" : "Find:", true);
    } else if(g_mode == SEARCH_ACTIONS) {
        sprintf(search_case_label, "Case sensitive: %s", g_search.case_sensitive ? "on" : "off");
        sprintf(search_word_label, "Whole word: %s", g_search.whole_words ? "on" : "off");
        WriterDialogChoices("Find / Replace", search_choices, 7, search_choice);
    } else if(g_mode == SEARCH_NOTICE || g_mode == SEARCH_BUSY) {
        Row(1, g_mode == SEARCH_BUSY ? "Replacing..." : "Find / Replace");
        Row(2, search_notice);
        Row(4, g_mode == SEARCH_BUSY ? "Escape:stop" : "Escape:back  Enter:back");
    } else if(g_mode == HELP) {
        Row(1, "Ctrl-S:name  Ctrl-O:open  Ctrl-N:new");
        Row(2, "Clear:named close / unnamed clear");
        Row(3, "Ctrl-Z:undo  Ctrl-Y:redo");
        Row(4, "Ctrl-Alt-Cmd-F:font Ctrl-Alt-D:delete");
    } else {
        Row(1, "BetaWriter");
        Row(2, g_error == WRITER_ERROR_UNSUPPORTED      ? "Unsupported document or user mode"
               : g_error == WRITER_ERROR_KEEP_TEXT      ? "Name or clear this workspace first"
               : g_error == WRITER_ERROR_NAME           ? "Name unavailable or reserved"
               : g_error == WRITER_ERROR_WORD_LIST_SIZE ? "Word list exceeds supported size"
               : g_error == TEXT_ERROR_NO_SPACE         ? "Not enough file memory"
                                                        : "Unable to open or update document");
        Row(4, "Escape:back  File keys:switch");
    }
}

static void Complete(int32_t result) {
    if(g_mode == FONT_MENU) FontMenuClose();
    if(g_mode == SEARCH_BUSY) SearchCancel();
    if(g_mode == WORD_TOOLS) WordToolsCancel();
    g_error = result;
    g_mode = result && result != -1 ? NOTICE : EDIT;
    if(result && g_ready && FileGetCurrentId() != DocumentsEditor()->file_id) {
        if(FileGetFreeSpace() >= WRITER_CREATE_HEADROOM)
            FileOpen(DocumentsEditor()->file_id, FILE_OPEN_KEEP_POSITION);
        else
            g_ready = 0;
    }
    Redraw();
}

static void BeginName(void) {
    HistoryBreakGroup();
    input[0] = 0;
    if(DocumentsNamed(DocumentsEditor()->file_id))
        FileAccessName(DocumentsEditor()->file_id, input, 0);
    input[15] = 0;
    WriterFieldSet(&name_field, input, 15);
    g_mode = NAME;
    Redraw();
}

static void Confirm(void) {
    int32_t result = 0;
    uint16_t mode = g_mode;
    if(mode == NAME) {
        result = DocumentsRename(name_field.text);
        if(!result && pending_open) result = DocumentsOpen(pending_open);
        pending_open = 0;
    } else if(mode == LIST && g_list_count) {
        pending_open = 0;
        DocumentsScanCatalog(g_list_choice, &pending_open, NULL);
        result = pending_open ? DocumentsOpen(pending_open) : TEXT_ERROR_FILE;
        if(result == WRITER_ERROR_KEEP_TEXT) {
            BeginName();
            return;
        }
        pending_open = 0;
    } else if(mode == CLEAR)
        result = DocumentsClear();
    else if(mode == DELETE)
        result = DocumentsDelete();
    Complete(result);
}

static void OpenFind(bool replace) {
    HistoryBreakGroup();
    g_search.bulk_active = 0;
    WriterFieldSet(&find_field, g_search.query, WRITER_FIELD_LIMIT);
    WriterFieldSet(&replacement_field, g_search.replacement, WRITER_FIELD_LIMIT);
    search_field = 0;
    g_mode = replace ? REPLACE_FIELDS : FIND;
    Redraw();
}

static void SearchOutcome(int32_t result) {
    if(result == 1) {
        strcpy(search_notice, "No match found");
        g_mode = SEARCH_NOTICE;
        Redraw();
    } else
        Complete(result);
}

static void AcceptSearch(void) {
    if(!find_field.length) {
        Row(1, "Enter text to find");
        return;
    }
    if(strcmp(g_search.query, find_field.text)) g_search.have_match = 0;
    strcpy(g_search.query, find_field.text);
    strcpy(g_search.replacement, replacement_field.text);
    g_search.have_query = 1;
    if(g_mode == FIND)
        SearchOutcome(SearchFindNext(true, false));
    else {
        search_choice = 0;
        g_mode = SEARCH_ACTIONS;
        Redraw();
    }
}

static void SearchAction(void) {
    int32_t result = 0;
    if(search_choice == 0)
        SearchOutcome(SearchFindNext(true, false));
    else if(search_choice == 1) {
        if(!g_search.have_match) result = SearchFindNext(true, false);
        if(!result) result = SearchReplaceMatch();
        if(!result) result = SearchFindNext(true, false);
        SearchOutcome(result);
    } else if(search_choice == 2) {
        SearchBeginAll();
        strcpy(search_notice, "0 replacements");
        g_mode = SEARCH_BUSY;
        Redraw();
        SearchKeepAwake();
    } else if(search_choice == 3) {
        g_search.case_sensitive = !g_search.case_sensitive;
        g_search.have_match = 0;
        Redraw();
    } else if(search_choice == 4) {
        g_search.whole_words = !g_search.whole_words;
        g_search.have_match = 0;
        Redraw();
    } else if(search_choice == 5)
        OpenFind(true);
    else
        Complete(0);
}

static void Dispatch(Message_e message, uint32_t param, uint32_t* status) {
    if(message == MSG_REFRESH) WordToolsInvalidateCache();
    int32_t operation = 0;
    unsigned i;
    *status = 0;
    ++g_events;
    if(message == MSG_SETTINGS_READ || message == MSG_SETTINGS_WRITE) {
        WriterSettings(message, (WriterSettingRequest*)param, status);
        return;
    }
    if(WriterTransfer(message, (UsbRequest_t*)param, status)) {
        if(g_usb_connected) {
            if(g_mode == FONT_MENU) {
                FontMenuClose();
                g_mode = EDIT;
            }
            SearchCancel();
            WordToolsCancel();
        }
        return;
    }
    if(!g_usb_connected &&
       (message == MSG_IDLE || message == MSG_KEY || message == MSG_CHAR ||
        message == MSG_REFRESH) &&
       DocumentsReconcile()) {
        SearchCancel();
        Complete(DocumentsStart());
    }
    if(message == MSG_INIT) {
        g_writer_magic = 0x57524954;
        return;
    }
    if(message == MSG_GET_ID) {
        *status = __header.id;
        return;
    }
    if(message == MSG_SETFOCUS) {
        ++g_focus_count;
        FontMenuClose();
        WordToolsCancel();
        SearchCancel();
        Complete(DocumentsStart());
        return;
    }
    if(message == MSG_KILLFOCUS) {
        FontMenuClose();
        WordToolsCancel();
        SearchCancel();
        HistoryBreakGroup();
        DocumentsReconcile();
        g_error = DocumentsSave();
        DocumentsCheckpoint();
        WriterTransferReset();
        SetCursorMode(CURSOR_MODE_HIDE);
        return;
    }
    if(message == MSG_REFRESH && param == MSG_REFRESH_FONTS && g_ready) {
        EditorFeaturesReset();
        TextEditorHandleMessage(DocumentsEditor(), message, param, 0, &operation);
        if(!operation) operation = FontMenuApply(DocumentsEditor());
        if(operation)
            Complete(operation);
        else
            Redraw();
        return;
    }
    if(g_mode == FONT_MENU && (message == MSG_KEY || message == MSG_CHAR || message == MSG_IDLE ||
                               message == MSG_REFRESH)) {
        bool closed;
        operation = FontMenuHandle(message, param, &closed);
        if(message == MSG_KEY) ignore_char = TranslateKeyToChar(param);
        if(operation || closed) Complete(operation);
        return;
    }
    if(g_mode == WORD_TOOLS && (message == MSG_KEY || message == MSG_CHAR || message == MSG_IDLE ||
                                message == MSG_REFRESH)) {
        operation = WordToolsHandle(message, param);
        if(message == MSG_KEY && (param & 0xff) == KEY_ENTER) ignore_char = 13;
        if(operation || !WordToolsActive()) Complete(operation);
        return;
    }
    if(message == MSG_REFRESH && g_mode == SEARCH_BUSY && !param) {
        Redraw();
        return;
    }
    if(message == MSG_REFRESH && g_ready) {
        EditorFeaturesReset();
        DocumentsReconcile();
        if(!g_ready) {
            Complete(DocumentsStart());
            return;
        }
        for(i = 0; i < WRITER_SLOTS; ++i) {
            /* Inactive descriptors reload fonts when next activated. */
            if(i == g_active_slot)
                TextEditorHandleMessage(DocumentsEditor(), message, param, 0, &operation);
        }
        g_error = operation;
        if(g_mode != EDIT) Redraw();
        return;
    }
    if(g_mode == EDIT && g_ready && HistoryHandleShortcut(message, param, &operation)) {
        if(operation) Complete(operation);
        return;
    }
    if(message == MSG_KEY) {
        param &= ~KEY_MOD_CAPS_LOCK;
        uint16_t key = param & 0xff, modifiers = param & 0xfc00;
        ignore_char = 0;
        if(key & KEY_MOD_KEY_UP) return;
        if(FileGetUserName(1, NULL)) {
            g_ready = 0;
            Complete(WRITER_ERROR_UNSUPPORTED);
            return;
        }
        if(!modifiers) {
            for(i = 0; i < WRITER_SLOTS; ++i)
                if(key == g_slot_keys[i]) {
                    pending_open = 0;
                    SearchCancel();
                    HistoryBreakGroup();
                    Complete(DocumentsActivate(i));
                    return;
                }
        }
        if(g_mode == FIND || g_mode == REPLACE_FIELDS) {
            if(key == KEY_ESC && !modifiers) {
                ignore_char = 27;
                Complete(0);
            } else if(key == KEY_ENTER && !modifiers) {
                ignore_char = 13;
                AcceptSearch();
            } else if(key == KEY_TAB && !modifiers && g_mode == REPLACE_FIELDS) {
                ignore_char = 9;
                search_field = !search_field;
                Redraw();
            } else if(modifiers == KEY_MOD_CTRL && (key == KEY_T || key == KEY_W)) {
                g_search.have_match = 0;
                if(key == KEY_T)
                    g_search.case_sensitive = !g_search.case_sensitive;
                else
                    g_search.whole_words = !g_search.whole_words;
                Redraw();
            } else if(WriterFieldKey(search_field ? &replacement_field : &find_field, param)) {
                if(key == KEY_BACKSPACE) ignore_char = 8;
                Redraw();
            }
            return;
        }
        if(g_mode == SEARCH_ACTIONS) {
            if(key == KEY_ESC)
                Complete(0);
            else if(key == KEY_ENTER) {
                ignore_char = 13;
                SearchAction();
            } else {
                if(key == KEY_DOWN && search_choice < 6) ++search_choice;
                if(key == KEY_UP && search_choice) --search_choice;
                Redraw();
            }
            return;
        }
        if(g_mode == SEARCH_NOTICE || g_mode == SEARCH_BUSY) {
            if(key == KEY_ESC || (g_mode == SEARCH_NOTICE && key == KEY_ENTER)) {
                SearchCancel();
                ignore_char = key == KEY_ENTER ? 13 : 27;
                Complete(0);
            }
            return;
        }
        if(g_mode != EDIT) {
            if(key == KEY_ESC) {
                pending_open = 0;
                g_mode = g_ready ? EDIT : NOTICE;
                Redraw();
            } else if(key == KEY_ENTER) {
                ignore_char = 13;
                Confirm();
            } else if(g_mode == LIST && g_list_count) {
                if(key == KEY_DOWN && g_list_choice + 1 < g_list_count) ++g_list_choice;
                if(key == KEY_UP && g_list_choice) --g_list_choice;
                Redraw();
            } else if(g_mode == NAME && WriterFieldKey(&name_field, param)) {
                if(key == KEY_BACKSPACE) ignore_char = 8;
                Redraw();
            }
            return;
        }
        if(!g_ready) return;
        if(key == KEY_F && modifiers == (KEY_MOD_CTRL | KEY_MOD_ALT | KEY_MOD_CMD)) {
            if(FontMenuOpen())
                g_mode = FONT_MENU;
            else
                Complete(TEXT_ERROR_UNIMPLEMENTED);
            return;
        }
        if(key == KEY_SPELL_CHECK) {
            WordToolsStartSpelling(modifiers);
            if(WordToolsActive()) {
                g_mode = WORD_TOOLS;
                Redraw();
            } else
                Complete(0);
            return;
        }
        if(key == KEY_T && modifiers == KEY_MOD_CTRL) {
            WordToolsStartThesaurus();
            if(WordToolsActive()) {
                g_mode = WORD_TOOLS;
                Redraw();
            } else
                Complete(0);
            return;
        }
        if((key == KEY_FIND && !modifiers) || (key == KEY_F && modifiers == KEY_MOD_CTRL)) {
            OpenFind(false);
            return;
        }
        if(key == KEY_F && (modifiers == (KEY_MOD_CTRL | KEY_MOD_LEFTSHIFT) ||
                            modifiers == (KEY_MOD_CTRL | KEY_MOD_RIGHTSHIFT))) {
            OpenFind(true);
            return;
        }
        if((key == KEY_FIND && modifiers == KEY_MOD_CTRL) ||
           (key == KEY_G && modifiers == KEY_MOD_CTRL)) {
            if(g_search.have_query)
                SearchOutcome(SearchFindNext(true, false));
            else
                OpenFind(false);
            return;
        }
        if(key == KEY_CLEAR_FILE && !modifiers) {
            if(DocumentsNamed(DocumentsEditor()->file_id))
                Complete(DocumentsClose());
            else {
                g_mode = CLEAR;
                Redraw();
            }
            return;
        }
        if(modifiers == KEY_MOD_CTRL || modifiers == (KEY_MOD_CTRL | KEY_MOD_LEFTSHIFT) ||
           modifiers == (KEY_MOD_CTRL | KEY_MOD_RIGHTSHIFT)) {
            if(key == KEY_R) {
                Complete(DocumentsRecover((modifiers & KEY_MOD_SHIFT) != 0));
                return;
            }
            if(modifiers == KEY_MOD_CTRL) {
                if(key == KEY_S) {
                    pending_open = 0;
                    BeginName();
                    return;
                }
                if(key == KEY_N) {
                    Complete(DocumentsClose());
                    return;
                }
                if(key == KEY_H) {
                    g_mode = HELP;
                    Redraw();
                    return;
                }
                if(key == KEY_O) {
                    g_error = DocumentsSave();
                    g_list_choice = 0;
                    g_mode = LIST;
                    Redraw();
                    return;
                }
            }
        }
        if(modifiers == (KEY_MOD_CTRL | KEY_MOD_ALT) && key == KEY_D) {
            g_mode = DELETE;
            Redraw();
            return;
        }
    }
    if(message == MSG_CHAR) {
        if(FileGetUserName(1, NULL)) {
            g_ready = 0;
            Complete(WRITER_ERROR_UNSUPPORTED);
            return;
        }
        if(ignore_char && param == ignore_char) {
            ignore_char = 0;
            return;
        }
        ignore_char = 0;
        if(g_mode != EDIT && param == 13) {
            if(g_mode == FIND || g_mode == REPLACE_FIELDS)
                AcceptSearch();
            else if(g_mode == SEARCH_ACTIONS)
                SearchAction();
            else if(g_mode == SEARCH_NOTICE)
                Complete(0);
            else if(g_mode != SEARCH_BUSY)
                Confirm();
            return;
        }
        if(g_mode != EDIT && param == 27) {
            SearchCancel();
            pending_open = 0;
            g_mode = g_ready ? EDIT : NOTICE;
            Redraw();
            return;
        }
        if(g_mode == REPLACE_FIELDS && param == 9) {
            search_field = !search_field;
            Redraw();
            return;
        }
        if(g_mode == NAME || g_mode == FIND || g_mode == REPLACE_FIELDS) {
            WriterField* field = g_mode == NAME ? &name_field
                                 : search_field ? &replacement_field
                                                : &find_field;
            if(param == 8 ? WriterFieldKey(field, KEY_BACKSPACE)
                          : WriterFieldCharacter(field, param))
                Redraw();
            return;
        }
        if(g_mode != EDIT) return;
    }
    if(message == MSG_IDLE && g_mode == SEARCH_BUSY) {
        operation = SearchStepAll();
        sprintf(search_notice, "%lu replacements", (unsigned long)g_search.replacements);
        if(operation)
            Complete(operation);
        else {
            if(!g_search.bulk_active) g_mode = SEARCH_NOTICE;
            Redraw();
            SearchKeepAwake();
        }
        return;
    }
    if(g_mode == EDIT && g_ready &&
       (message == MSG_IDLE || message == MSG_KEY || message == MSG_CHAR)) {
        if(message == MSG_IDLE || !EditorFeaturesHandle(message, param, &operation))
            TextEditorHandleMessage(DocumentsEditor(), message, param, 0, &operation);
        g_error = operation;
        if(operation) Complete(operation);
    }
}

void ProcessMessage(Message_e message, uint32_t param, uint32_t* status) {
#if WRITER_HISTORY_TEST
    if((uint32_t)message == 0x10000f0) {
        const uint8_t* bytes = (const uint8_t*)param;
        *status = HistoryTestBatch(bytes + 4, *(const uint32_t*)bytes);
        return;
    }
#endif
    g_event_message = message;
    g_event_phase = 1;
    Dispatch(message, param, status);
    g_event_phase = 0;
}
