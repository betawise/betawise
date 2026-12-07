#!/usr/bin/env python3
"""Prepare upstream sources without modifying either pinned submodule."""
from pathlib import Path
import shutil, subprocess
root = Path(__file__).resolve().parent
out = root / 'build'
for name in ('libfizmo', 'libmonospaceif'):
    source = root / name / 'src'
    if not source.is_dir():
        raise SystemExit('Initialize Fizmo submodules first')
    target = out / name
    shutil.copytree(source, target, dirs_exist_ok=True)
    # Ship English only; regenerate other locales when adding a language.
    for locale in (target / 'locales').glob('*.txt'):
        if locale.name != 'en_GB.txt':
            locale.unlink()
    # Generate locales in the disposable copy with the upstream host utility.
    tool = out / (name + '-locales')
    core = out / 'libfizmo'
    subprocess.run(['cc', '-I' + str(core), '-o', str(tool),
        str(target / 'locales/locale_setup.c'),
        *[str(core / ('tools/' + f + '.c')) for f in
          ('z_ucs', 'filesys', 'filesys_c', 'list')]], check=True)
    subprocess.run([str(tool)], cwd=target / 'locales', check=True)
# Do not link the host stdio filesystem implementation into the applet.
p = out / 'libfizmo/tools/filesys.c'
s = p.read_text().replace('= &z_filesys_interface_c', '= NULL')
p.write_text(s)
# POSIX directory scanning is disabled by the embedded configuration.
p = out / 'libfizmo/interpreter/fizmo.c'
p.write_text(p.read_text().replace('#include <dirent.h>', ''))
for filename in ('misc.c', 'config.c'):
    p = out / 'libfizmo/interpreter' / filename
    p.write_text(p.read_text().replace('!defined(__WIN32__) && !defined(__wasi__)', '0 /* No POSIX process services on System 3 */'))
# Integer equivalent of nearest rounding for the positive random range.
p = out / 'libfizmo/interpreter/mathemat.c'
s = p.read_text().replace('((uint16_t)rint((double)random_number * multiplier))',
    '((uint16_t)(((uint64_t)random_number * (op[0] - 1) + 2147483647u) / 4294967295u))')
s = s.replace('multiplier = (double)(op[0] - 1) / (double)GENRAND_INT32_MAX;', '')
p.write_text(s)
p = out / 'libfizmo/interpreter/history.h'
s = p.read_text().replace('8*1024 //', '256 //').replace('128*1024*1024 //', '2048 //').replace('16*1024 //', '64 //')
p.write_text(s)
p = out / 'libfizmo/interpreter/config.h'
p.write_text(p.read_text().replace('NUMBER_OF_REMEMBERED_COMMANDS 100', 'NUMBER_OF_REMEMBERED_COMMANDS 8'))
# Z-code words may start at odd addresses. Prevent GCC combining byte loads
# or stores into a 68000 word access (which would cause an address error).
p = out / 'libfizmo/interpreter/zpu.c'
s = p.read_text().replace('uint16_t load_word(uint8_t *ptr)', 'uint16_t load_word(uint8_t *address)')
s = s.replace('return (*ptr << 8) | (*(ptr + 1));',
    'volatile uint8_t *ptr = address;\n  return (*ptr << 8) | (*(ptr + 1));')
s = s.replace('void store_word(uint8_t *dest, uint16_t data)', 'void store_word(uint8_t *address, uint16_t data)')
s = s.replace('*dest = data >> 8;', 'volatile uint8_t *dest = address;\n  *dest = data >> 8;')
p.write_text(s)
# Restore streams history in bounded chunks; a 4 KiB automatic buffer is
# excessive on a coroutine stack. The history API accepts partial chunks.
p = out / 'libfizmo/interpreter/savegame.c'
p.write_text(p.read_text().replace('HISTORY_BUFFER_INPUT_SIZE 1024',
                                   'HISTORY_BUFFER_INPUT_SIZE 64'))
# The bounded ring reaches wraparound quickly. Upstream's back-state parser
# forgot to decode metadata's +13 offset, eventually treating background 9 as
# colour 22 on subsequent state-block writes. Also retain a valid new background.
p = out / 'libfizmo/interpreter/history.c'
s = p.read_text()
a = s.index('static void process_buffer_back(')
b = s.index('static void ', a + 20)
section = s[a:b]
section = section.replace('(z_font)*current_index', '(z_font)(*current_index - HISTORY_METADATA_DATA_OFFSET)')
section = section.replace('(z_style)*current_index', '(z_style)(*current_index - HISTORY_METADATA_DATA_OFFSET)')
section = section.replace('(z_colour)*current_index', '(z_colour)(*current_index - HISTORY_METADATA_DATA_OFFSET)')
s = s[:a] + section + s[b:]
s = s.replace('      h->history_buffer_front_index_background = parameter;\n    }',
              '    }\n    if (metadata_type == HISTORY_METADATA_TYPE_COLOUR)\n      h->history_buffer_front_index_background = parameter;')
# When the first part fits before the ring end, the source pointer was
# advanced but the remaining length was not. This overread the caller's data
# and copied unrelated stack words into history on wrapping.
needle = '      TRACE_LOG("Entering wrap-around mode.\\n");'
assert s.count(needle) == 1
s = s.replace(needle, '      len -= len_to_write;\n' + needle)
p.write_text(s)
# Locale templates are read-only. Upstream temporarily NUL-terminates a
# prefix while substituting a parameter; emit bounded copies instead, so the
# large English Unicode templates can remain in ROM.
p = out / 'libfizmo/tools/i18n.c'
s = p.read_text()
a = s.index('        buf = start[i-1];')
b = s.index('        // After that, output parameter', a)
s = s[:a] + """        {
          int offset = 0;
          while (offset < i - 1) {
            int chunk = i - 1 - offset;
            if (chunk >= LATIN1_TO_Z_UCS_BUFFER_SIZE)
              chunk = LATIN1_TO_Z_UCS_BUFFER_SIZE - 1;
            memcpy(z_ucs_buffer, start + offset, chunk * sizeof(z_ucs));
            z_ucs_buffer[chunk] = 0;
            if (i18n_send_output(z_ucs_buffer, output_mode,
                  (string_target != NULL ? &string_target : NULL)) != 0)
              exit(-1);
            offset += chunk;
          }
          length += i - 1;
        }

""" + s[b:]
p.write_text(s)
for name in ('libfizmo', 'libmonospaceif'):
    p = out / name / 'locales/locale_data.c'
    s = p.read_text().replace('static z_ucs locale_data_en_GB[]',
                              'static const z_ucs locale_data_en_GB[]')
    s = s.replace('  locale_data_en_GB+', '  (z_ucs *)locale_data_en_GB+')
    s = s.replace(', locale_data_en_GB+', ', (z_ucs *)locale_data_en_GB+')
    p.write_text(s)
# Offset-based story access; keep both pinned submodules pristine.
subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-i',
                str(root / 'split-memory.patch')], cwd=out / 'libfizmo', check=True)
(out / 'prepared').touch()
