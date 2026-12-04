#include "WordTools.h"
#include "WordServices.h"
#include "Dialogs.h"
#include "EditorFeatures.h"
#include "History.h"
#include "TextSource.h"
#include <string.h>

enum WordToolPhase {
    CLOSED,
    SPELL_SCAN,
    SPELL_CHOICES,
    SPELL_EDIT,
    SPELL_CONTEXT,
    SPELL_REPLACE_ALL,
    THESAURUS_QUERY,
    THESAURUS_GROUPS,
    THESAURUS_WORDS,
    THESAURUS_ACTIONS,
    TOOL_NOTICE,
    SPELL_CONFIRM_ALL
};
static uint16_t word_tool_phase;
static enum WordToolPhase notice_return;
static uint32_t provider, next_word, scope_start, scope_end, word_start, word_end;
static uint32_t original_caret, original_anchor, original_viewport, replace_resume;
static uint16_t original_selected, file_id, choice, choice_count, group_choice, related_choice;
static bool spelling, idle_owned, saved_idle_sleep, antonyms, word_only, questioned;
static char current_word[WORD_LIMIT + 1], chosen_word[WORD_LIMIT + 1];
static char replace_word[WORD_LIMIT + 1], ignored_words[500], notice[40];
static uint16_t ignored_used;
static WriterField field;
static ThesaurusGroup groups[WORD_GROUP_LIMIT], opposite;
static int16_t group_count;
static char list_bytes[WORD_LIST_BYTES], labels[WORD_GROUP_LIMIT][WORD_LIMIT + 16];
static const char* choices[WORD_CHOICE_LIMIT];
static uint16_t suppress_character;
static bool auto_notice, selection_scope, translation_lookup;
static uint32_t notice_time, matching_words;
static bool scan_cache_valid;
static uint32_t scan_cache_ordinal, scan_cache_offset;

static void Awake(bool needed) {
    if(needed) {
        if(!idle_owned) {
            saved_idle_sleep = IsIdleSleepEnabled();
            idle_owned = true;
        }
        SetIdleSleepEnabled(false);
    } else if(idle_owned) {
        SetIdleSleepEnabled(saved_idle_sleep);
        idle_owned = false;
    }
}
bool WordToolsActive(void) {
    return word_tool_phase != CLOSED;
}
void WordToolsCancel(void) {
    Awake(false);
    word_tool_phase = CLOSED;
    auto_notice = false;
    scan_cache_valid = false;
}
static void Notice(const char* text, enum WordToolPhase return_to) {
    strncpy(notice, text, sizeof(notice) - 1);
    notice[sizeof(notice) - 1] = 0;
    auto_notice = false;
    notice_return = return_to;
    word_tool_phase = TOOL_NOTICE;
    Awake(false);
}
static bool SameWord(const char* left, const char* right) {
    while(*left && *right)
        if(tolower((uint8_t)*left++) != tolower((uint8_t)*right++)) return false;
    return *left == *right;
}
static bool Letter(uint8_t character) {
    return TextIsWordCharacter(character) || character >= 0xc0;
}
static bool WordByte(uint8_t character) {
    return Letter(character) || character == '\'' || character == 0x92 || character == '-';
}
static int Open(TextView* view) {
    g_editor.native = DocumentsEditor();
    TextSourceInvalidate();
    return TextSourceOpen(view);
}
static uint32_t Ordinal(const TextView* view, uint32_t raw) {
    return TextSourceCharacterIndex(view, TextSourceLogicalOffset(raw));
}
static int Select(uint32_t start, uint32_t end) {
    scan_cache_valid = false;
    TextView view;
    TextScan_t scan;
    int error = Open(&view);
    if(error) return error;
    uint32_t offset = TextSourcePosition(&view, start);
    g_editor.native->selection_anchor = TextSourcePhysicalOffset(offset);
    g_editor.native->selection_flags = TextSourceFlagsAt(&view, offset);
    g_editor.native->selection_state = start != end;
    TextScanInit(g_editor.native, &scan, TEXT_POSITION_START);
    scan.offset = TextSourcePhysicalOffset(TextSourcePosition(&view, end));
    TextSourceInvalidate();
    error = TextEditorSetScanPosition(&scan, true);
    TextSourceInvalidate();
    return error;
}
/* Coordinates are source ordinals, so journal packets, gap bytes and derived
 * faces cannot become dictionary input or move the selected replacement range. */
static int NextWord(uint32_t start, uint32_t limit) {
    TextView view;
    TextAtom atom;
    int error = Open(&view);
    if(error) return -error;
    /* Pure checks cannot alter the document. Keep a logical scanner bookmark
     * between them, but invalidate it on every selection/layout or mutation.
     * Never reuse raw source offsets across prospective formatting edits. */
    TextReader reader = {scan_cache_valid && scan_cache_ordinal == start
                             ? scan_cache_offset
                             : TextSourcePosition(&view, start),
                         0};
    uint32_t index = start, used = 0;
    while(index < limit && TextSourceNext(&view, &reader, &atom) > 0) {
        if(!used) {
            if(!Letter(atom.character)) {
                ++index;
                continue;
            }
            word_start = index;
        } else if(!WordByte(atom.character)) {
            reader.offset = atom.text_offset;
            break;
        }
        if(used < WORD_LIMIT) current_word[used] = atom.character;
        ++used;
        ++index;
    }
    scan_cache_valid = true;
    scan_cache_ordinal = index;
    scan_cache_offset = reader.offset;
    word_end = index;
    next_word = index;
    if(!used) return 0;
    /* SpellCheck explicitly accepts lengths 2..20; longer tokens are skipped
     * just as its check service does. Thesaurus accepts up to 50 bytes. */
    if(used > WORD_LIMIT) {
        current_word[0] = 0;
        return 2;
    }
    current_word[used] = 0;
    return 1;
}
static int WordAtCaret(void) {
    TextView view;
    int error = Open(&view);
    if(error) return error;
    uint32_t position = TextSourceLogicalOffset(g_editor.native->caret_offset);
    uint32_t start = position;
    uint8_t character;
    while(start) {
        uint32_t previous = start;
        if(TextSourcePrevious(&view, &previous, &character) <= 0 || !WordByte(character)) break;
        start = previous;
    }
    uint32_t ordinal = TextSourceCharacterIndex(&view, start);
    uint32_t total = TextSourceCharacterIndex(&view, view.length);
    int result = NextWord(ordinal, total);
    if(result < 0) return -result;
    uint32_t caret = TextSourceCharacterIndex(&view, position);
    if(result != 1 || caret < word_start || caret > word_end) {
        current_word[0] = 0;
        word_start = word_end = caret;
    }
    return 0;
}
static bool Begin(uint16_t identity, bool spell) {
    TextView view;
    WordToolsCancel();
    HistoryBreakGroup();
    spelling = spell;
    translation_lookup = false;
    file_id = DocumentsEditor()->file_id;
    if(Open(&view)) {
        Notice("Unable to read document", CLOSED);
        return false;
    }
    scope_start = 0;
    scope_end = TextSourceCharacterIndex(&view, view.length);
    original_caret = Ordinal(&view, g_editor.native->caret_offset);
    original_anchor = Ordinal(&view, g_editor.native->selection_anchor);
    original_selected = g_editor.native->selection_state;
    original_viewport = Ordinal(&view, g_editor.native->viewport_offset);
    int available = WordServiceFind(identity, &provider);
    if(available) {
        Notice(available == 2 ? "Dictionary service is disabled"
               : spell        ? "SpellCheck SmartApplet not found"
                              : "Thesaurus SmartApplet not found",
               CLOSED);
        return false;
    }
    if(!spell) {
        char name[37];
        if(AppletGetName(provider, name)) translation_lookup = strstr(name, "Spanish") != NULL;
    }
    return true;
}
static const char* ToolTitle(void) {
    return spelling ? "Spell Check" : translation_lookup ? "Spanish-English" : "Thesaurus";
}
void WordToolsStartSpelling(uint16_t modifiers) {
    if(modifiers == (KEY_MOD_ALT | KEY_MOD_CMD)) {
        WordToolsCancel();
        spelling = true;
        file_id = DocumentsEditor()->file_id;
        provider = AppletFindById(0xa005);
        if(!provider) {
            Notice("SpellCheck SmartApplet not found", CLOSED);
            return;
        }
        uint32_t mask = AppletGetDisableMask(provider);
        if(mask & ~UINT32_C(1)) {
            Notice("SpellCheck is in use", CLOSED);
            return;
        }
        WriterDialogBegin("Spell Check permission", "Escape:cancel");
        if(!FilePromptMasterPassword(2, "Master password:")) {
            WordToolsCancel();
            return;
        }
        if(mask & 1)
            AppletClearDisableMask(provider);
        else
            AppletDisable(provider);
        Notice(mask & 1 ? "Spell Check is enabled" : "Spell Check is disabled", CLOSED);
        return;
    }
    if(!Begin(0xa005, true)) return;
    TextView view;
    if(Open(&view)) {
        Notice("Unable to read document", CLOSED);
        return;
    }
    scope_start = 0;
    scope_end = TextSourceCharacterIndex(&view, view.length);
    if(modifiers & KEY_MOD_CMD) {
        if(WordAtCaret()) {
            Notice("Unable to read word", CLOSED);
            return;
        }
        if(word_start == word_end) {
            Notice("Position cursor inside a word", CLOSED);
            return;
        }
        scope_start = word_start;
        scope_end = word_end;
    } else if(modifiers & KEY_MOD_CTRL) {
        if(!original_selected) {
            Notice("Select text to check", CLOSED);
            return;
        }
        scope_start = original_caret < original_anchor ? original_caret : original_anchor;
        scope_end = original_caret > original_anchor ? original_caret : original_anchor;
    }
    word_only = (modifiers & KEY_MOD_CMD) != 0;
    questioned = false;
    selection_scope = (modifiers & KEY_MOD_CTRL) != 0;
    ignored_used = 0;
    next_word = scope_start;
    word_tool_phase = SPELL_SCAN;
    Awake(true);
}
void WordToolsStartThesaurus(void) {
    if(!Begin(0xa017, false)) return;
    if(WordAtCaret()) {
        Notice("Unable to read word", CLOSED);
        return;
    }
    WriterFieldSet(&field, current_word, WORD_LIMIT);
    word_tool_phase = THESAURUS_QUERY;
}
static bool Ignored(void) {
    for(uint16_t offset = 0; offset < ignored_used; offset += strlen(ignored_words + offset) + 1)
        if(SameWord(current_word, ignored_words + offset)) return true;
    return false;
}
static void ResumeSpelling(void) {
    word_tool_phase = SPELL_SCAN;
    Awake(true);
}
static int SplitChoices(bool newline, int16_t expected) {
    uint32_t offset = 0;
    choice = choice_count = 0;
    while(offset < sizeof(list_bytes) &&
          (newline ? list_bytes[offset] != 0 : choice_count < expected)) {
        if(choice_count == WORD_CHOICE_LIMIT) return TEXT_ERROR_INVALID_TEXT;
        choices[choice_count++] = list_bytes + offset;
        while(offset < sizeof(list_bytes) && list_bytes[offset] &&
              (!newline || list_bytes[offset] != '\n'))
            ++offset;
        if(offset == sizeof(list_bytes)) return TEXT_ERROR_INVALID_TEXT;
        if(newline && !list_bytes[offset]) break;
        list_bytes[offset++] = 0;
    }
    return 0;
}
static int QueryGroups(void) {
    int error = WordServiceGroups(provider, field.text, groups, &group_count);
    if(error) return error;
    if(!group_count) {
        Notice("No matching word", THESAURUS_QUERY);
        return 0;
    }
    static const char* classes[] = {"noun", "verb", "adjective", "adverb", "other"};
    for(int16_t i = 0; i < group_count; ++i) {
        char headword[WORD_LIMIT + 1];
        if((error = WordServiceHeadword(provider, groups + i, headword))) return error;
        int kind = groups[i].word_class;
        sprintf(labels[i], "%s (%s)", headword, kind >= 0 && kind < 5 ? classes[kind] : "other");
        choices[i] = labels[i];
    }
    choice = group_choice = 0;
    choice_count = group_count;
    word_tool_phase = THESAURUS_GROUPS;
    antonyms = false;
    return 0;
}
static int Related(bool opposite_words) {
    const ThesaurusGroup* group = groups + group_choice;
    if(opposite_words) {
        int result = WordServiceAntonym(provider, group, &opposite);
        if(result < 0) return -result;
        if(!result) {
            Notice("No antonyms for this category", THESAURUS_WORDS);
            return 0;
        }
        group = &opposite;
    }
    int16_t count;
    int error = WordServiceRelated(provider, group, list_bytes, &count);
    if(!error) error = SplitChoices(false, count);
    if(error) return error;
    antonyms = opposite_words;
    word_tool_phase = THESAURUS_WORDS;
    return 0;
}
static int ReplaceCurrent(const char* text) {
    int error = Select(word_start, word_end);
    if(error) return error;
    error = EditorFeaturesReplaceSelection((const uint8_t*)text, strlen(text));
    if(error) return error;
    uint32_t removed = word_end - word_start, added = strlen(text);
    scope_end = scope_end - removed + added;
    next_word = word_start + added;
    return 0;
}
static int Step(void) {
    int found = NextWord(next_word, scope_end);
    if(found < 0) return -found;
    if(!found) {
        if(word_tool_phase == SPELL_REPLACE_ALL) {
            next_word = replace_resume;
            ResumeSpelling();
        } else {
            Notice(word_only && !questioned ? "Word is spelled correctly" : "Spell check complete",
                   CLOSED);
            auto_notice = true;
            notice_time = GetUptimeSeconds();
            Awake(false);
        }
        return 0;
    }
    if(found != 1) return 0;
    if(word_tool_phase == SPELL_REPLACE_ALL) {
        if(SameWord(current_word, replace_word)) {
            uint32_t start = word_start, removed = word_end - start, added = strlen(chosen_word);
            int error = ReplaceCurrent(chosen_word);
            if(error) return error;
            if(start < replace_resume) replace_resume = replace_resume - removed + added;
        }
        return 0;
    }
    if(Ignored()) return 0;
    uint8_t result;
    int error = WordServiceSpell(provider, MSG_SPELLCHECK_CHECK, current_word, &result);
    if(error) return error;
    if(result == 0 || result == 4) return 0;
    if((error = Select(word_start, word_end))) return error;
    questioned = true;
    Awake(false);
    if((error = WordServiceSuggestions(provider, current_word, list_bytes, sizeof(list_bytes))))
        return error;
    if((error = SplitChoices(true, 0))) return error;
    word_tool_phase = SPELL_CHOICES;
    return 0;
}
void WordToolsDraw(void) {
    char title[80], line[80];
    if(word_tool_phase == SPELL_CONTEXT) {
        int32_t status;
        TextEditorHandleMessage(DocumentsEditor(), MSG_REFRESH, MSG_REFRESH_REDRAW, 0, &status);
        return;
    }
    if(word_tool_phase == TOOL_NOTICE) {
        WriterDialogBegin(ToolTitle(), "Enter:continue  Escape:back");
        WriterDialogRow(2, notice);
    } else if(word_tool_phase == THESAURUS_QUERY || word_tool_phase == SPELL_EDIT) {
        WriterDialogBegin(word_tool_phase == SPELL_EDIT ? "Edit spelling" : ToolTitle(),
                          "Enter:accept  Escape:cancel");
        WriterFieldDraw(&field, 2, word_tool_phase == SPELL_EDIT ? "New:" : "Word:", true);
    } else if(word_tool_phase == SPELL_CONFIRM_ALL) {
        WriterDialogBegin("Replace all occurrences?", "Y:replace all N:one Esc:cancel");
        sprintf(line, "%lu match%s in %s", (unsigned long)matching_words,
                matching_words == 1 ? "" : "es",
                word_only         ? "word"
                : selection_scope ? "selection"
                                  : "file");
        WriterDialogRow(2, line);
        sprintf(line, "With: %.33s", chosen_word);
        WriterDialogRow(3, line);
    } else if(word_tool_phase == SPELL_SCAN || word_tool_phase == SPELL_REPLACE_ALL) {
        WriterDialogBegin("Spell Check", "Escape:cancel");
        WriterDialogRow(2, word_tool_phase == SPELL_SCAN ? "Checking document..."
                                                         : "Replacing matching words...");
    } else if(word_tool_phase == THESAURUS_ACTIONS) {
        static const char* actions[] = {"Replace original word", "Copy word to clipboard",
                                        "Look up selected word"};
        WriterDialogBegin("Use selected word", "Enter:accept  Escape:back");
        sprintf(line, "> %s", actions[choice]);
        WriterDialogRow(2, line);
        WriterDialogRow(3, chosen_word);
    } else {
        sprintf(title, "%s: %.26s",
                spelling                              ? "Spelling"
                : word_tool_phase == THESAURUS_GROUPS ? "Category"
                : antonyms                            ? "Antonyms"
                : translation_lookup                  ? "English words"
                                                      : "Synonyms",
                spelling ? current_word : field.text);
        WriterDialogBegin(title, spelling ? "I:ignore E:edit C:context A:add"
                                 : word_tool_phase == THESAURUS_GROUPS
                                     ? "Enter:category  Escape:back"
                                     : "Enter:use L:lookup A:opposite C:category");
        if(choice_count) {
            sprintf(line, "> %.37s", choices[choice]);
            WriterDialogRow(2, line);
            if(choice + 1 < choice_count) WriterDialogRow(3, choices[choice + 1]);
        } else
            WriterDialogRow(2, "No suggestions");
    }
    Awake(word_tool_phase == SPELL_SCAN || word_tool_phase == SPELL_REPLACE_ALL);
}
static int CountMatches(void) {
    TextView view;
    int error = Open(&view);
    if(error) return error;
    TextReader reader = {TextSourcePosition(&view, scope_start), 0};
    TextAtom atom;
    char candidate[WORD_LIMIT + 1];
    uint32_t used = 0, ordinal = scope_start;
    matching_words = 0;
    while(ordinal < scope_end && TextSourceNext(&view, &reader, &atom) > 0) {
        ++ordinal;
        if(!used && !Letter(atom.character)) continue;
        if(WordByte(atom.character)) {
            if(used < WORD_LIMIT) candidate[used] = atom.character;
            ++used;
        } else {
            if(used <= WORD_LIMIT) {
                candidate[used] = 0;
                if(SameWord(candidate, replace_word)) ++matching_words;
            }
            used = 0;
        }
    }
    if(used && used <= WORD_LIMIT) {
        candidate[used] = 0;
        if(SameWord(candidate, replace_word)) ++matching_words;
    }
    return 0;
}
static void StartReplaceAll(void) {
    replace_resume = word_end;
    next_word = scope_start;
    scan_cache_valid = false;
    word_tool_phase = SPELL_REPLACE_ALL;
    Awake(true);
}
static int AcceptSpelling(bool all) {
    if(!choice_count) return 0;
    if(strlen(choices[choice]) > WORD_LIMIT) return TEXT_ERROR_INVALID_TEXT;
    strcpy(chosen_word, choices[choice]);
    if(all) {
        strcpy(replace_word, current_word);
        int error = CountMatches();
        if(!error) word_tool_phase = SPELL_CONFIRM_ALL;
        return error;
    }
    int error = ReplaceCurrent(chosen_word);
    if(!error) ResumeSpelling();
    return error;
}
static int IgnoreAll(void) {
    uint16_t length = strlen(current_word) + 1;
    if(ignored_used + length > sizeof(ignored_words)) {
        Notice("Ignore list is full", SPELL_CHOICES);
        return 0;
    }
    memcpy(ignored_words + ignored_used, current_word, length);
    ignored_used += length;
    ResumeSpelling();
    return 0;
}
static int Character(uint8_t character) {
    if(word_tool_phase == SPELL_EDIT || word_tool_phase == THESAURUS_QUERY) {
        if(WriterFieldCharacter(&field, character)) return 0;
        if(character == 8) WriterFieldKey(&field, KEY_BACKSPACE);
        return 0;
    }
    character = tolower(character);
    if(word_tool_phase == SPELL_CONFIRM_ALL) {
        if(character == 'y') StartReplaceAll();
        if(character == 'n') {
            int error = ReplaceCurrent(chosen_word);
            if(!error) ResumeSpelling();
            return error;
        }
        return 0;
    }
    if(word_tool_phase == SPELL_CHOICES) {
        if(character == 'i')
            ResumeSpelling();
        else if(character == 'e') {
            WriterFieldSet(&field, current_word, WORD_LIMIT);
            word_tool_phase = SPELL_EDIT;
        } else if(character == 'c')
            word_tool_phase = SPELL_CONTEXT;
        else if(character == 'a') {
            uint8_t result;
            int error =
                WordServiceSpell(provider, MSG_SPELLCHECK_ADD_USER_WORD, current_word, &result);
            if(error) return error;
            if(result == 9)
                Notice("Word added to user dictionary", SPELL_SCAN);
            else
                Notice(result == 12 ? "Dictionary additions are disabled"
                                    : "Unable to add this word",
                       SPELL_CHOICES);
        }
    } else if(word_tool_phase == THESAURUS_WORDS) {
        if(character == 'a') return Related(!antonyms);
        if(character == 'c') {
            uint16_t previous_group = group_choice;
            int error = QueryGroups();
            if(!error) choice = group_choice = previous_group;
            return error;
        }
        if(character == 'l' && choice_count) {
            WriterFieldSet(&field, choices[choice], WORD_LIMIT);
            return QueryGroups();
        }
    }
    return 0;
}
static int Enter(bool control) {
    if(word_tool_phase == SPELL_CHOICES) return AcceptSpelling(control);
    if(word_tool_phase == SPELL_EDIT) {
        int error = ReplaceCurrent(field.text);
        if(!error) ResumeSpelling();
        return error;
    }
    if(word_tool_phase == THESAURUS_QUERY) return QueryGroups();
    if(word_tool_phase == THESAURUS_GROUPS) {
        group_choice = choice;
        return Related(false);
    }
    if(word_tool_phase == THESAURUS_WORDS && choice_count) {
        if(strlen(choices[choice]) > WORD_LIMIT) return TEXT_ERROR_INVALID_TEXT;
        strcpy(chosen_word, choices[choice]);
        related_choice = choice;
        choice = 0;
        word_tool_phase = THESAURUS_ACTIONS;
    } else if(word_tool_phase == THESAURUS_ACTIONS) {
        if(choice == 0) {
            if(word_start == word_end) {
                Notice("No original word to replace", THESAURUS_ACTIONS);
                return 0;
            }
            int error = ReplaceCurrent(chosen_word);
            if(!error) WordToolsCancel();
            return error;
        }
        if(choice == 1) {
            int32_t length = strlen(chosen_word);
            if((uint32_t)length > ClipboardGetCapacity() &&
               FileGetFreeSpace() < WRITER_CREATE_HEADROOM + length)
                return TEXT_ERROR_NO_SPACE;
            if(ClipboardSet(chosen_word, length, 1) != length) return TEXT_ERROR_NO_SPACE;
            WordToolsCancel();
        } else {
            WriterFieldSet(&field, chosen_word, WORD_LIMIT);
            return QueryGroups();
        }
    }
    return 0;
}
int WordToolsHandle(uint32_t message, uint32_t parameter) {
    if(FileGetUserName(1, NULL)) {
        WordToolsCancel();
        return WRITER_ERROR_UNSUPPORTED;
    }
    if(!g_ready) {
        WordToolsCancel();
        return 0;
    }
    if(file_id != DocumentsEditor()->file_id) {
        WordToolsCancel();
        return 0;
    }
    int error = 0;
    if(message == MSG_IDLE) {
        if(word_tool_phase == TOOL_NOTICE && auto_notice) {
            if((uint32_t)(GetUptimeSeconds() - notice_time) >= 2) WordToolsCancel();
            return 0;
        }
        if(word_tool_phase == SPELL_SCAN || word_tool_phase == SPELL_REPLACE_ALL)
            error = Step();
        else
            return 0;
    } else if(message == MSG_REFRESH) {
        WordToolsDraw();
        return 0;
    } else if(message == MSG_CHAR) {
        if(suppress_character && parameter == suppress_character) {
            suppress_character = 0;
            return 0;
        }
        suppress_character = 0;
        if(word_tool_phase == SPELL_CONTEXT)
            word_tool_phase = SPELL_CHOICES;
        else if(word_tool_phase == TOOL_NOTICE) {
            word_tool_phase = notice_return;
            if(word_tool_phase == CLOSED) WordToolsCancel();
            Awake(word_tool_phase == SPELL_SCAN);
        } else if(parameter == 13)
            error = Enter(false);
        else if(parameter == 27)
            return WordToolsHandle(MSG_KEY, KEY_ESC);
        else
            error = Character(parameter);
    } else if(message == MSG_KEY) {
        parameter &= ~KEY_MOD_CAPS_LOCK;
        uint16_t key = parameter & 0xff, modifiers = parameter & 0xfc00;
        if(key & KEY_MOD_KEY_UP) return 0;
        if(word_tool_phase == SPELL_CONTEXT) {
            word_tool_phase = SPELL_CHOICES;
            suppress_character = TranslateKeyToChar(parameter);
        } else if(key == KEY_ESC) {
            suppress_character = 27;
            if(word_tool_phase == SPELL_EDIT || word_tool_phase == SPELL_CONFIRM_ALL)
                word_tool_phase = SPELL_CHOICES;
            else if(word_tool_phase == THESAURUS_ACTIONS) {
                choice = related_choice;
                word_tool_phase = THESAURUS_WORDS;
            } else if(word_tool_phase == TOOL_NOTICE && notice_return != CLOSED)
                word_tool_phase = notice_return;
            else {
                if(!spelling) {
                    error = Select(original_selected ? original_anchor : original_caret,
                                   original_caret);
                    TextView view;
                    if(!Open(&view))
                        DocumentsEditor()->viewport_offset =
                            TextSourcePhysicalOffset(TextSourcePosition(&view, original_viewport));
                }
                WordToolsCancel();
            }
        } else if(word_tool_phase == TOOL_NOTICE) {
            word_tool_phase = notice_return;
            if(word_tool_phase == CLOSED) WordToolsCancel();
            suppress_character = TranslateKeyToChar(parameter);
            Awake(word_tool_phase == SPELL_SCAN);
        } else if(key == KEY_ENTER) {
            suppress_character = 13;
            error = Enter((modifiers & KEY_MOD_CTRL) != 0);
        } else if(word_tool_phase == SPELL_CHOICES && key == KEY_I && (modifiers & KEY_MOD_CTRL)) {
            suppress_character = 9;
            error = IgnoreAll();
        } else if(word_tool_phase == SPELL_EDIT || word_tool_phase == THESAURUS_QUERY) {
            WriterFieldKey(&field, parameter);
            if(key == KEY_BACKSPACE) suppress_character = 8;
        } else if(word_tool_phase == SPELL_CHOICES || word_tool_phase == THESAURUS_GROUPS ||
                  word_tool_phase == THESAURUS_WORDS || word_tool_phase == THESAURUS_ACTIONS) {
            uint16_t count = word_tool_phase == THESAURUS_ACTIONS ? 3 : choice_count;
            if(key == KEY_DOWN && choice + 1 < count) ++choice;
            if(key == KEY_UP && choice) --choice;
            if(key == KEY_HOME) choice = 0;
            if(key == KEY_END && count) choice = count - 1;
        }
    } else
        return 0;
    if(error) {
        WordToolsCancel();
        return error;
    }
    if(word_tool_phase != CLOSED) WordToolsDraw();
    return 0;
}
