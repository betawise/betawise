#!/usr/bin/env python3
"""Check optional SDK state using real native links; no emulator or captures."""
from pathlib import Path
import os
import struct
import subprocess
import tempfile

SDK = Path(__file__).resolve().parents[2]
PREFIX = os.environ.get('CROSS_COMPILE', str(SDK/'toolchain/build/install/bin/m68k-elf-'))


def run(*args):
    return subprocess.check_output(list(map(str, args)), stderr=subprocess.STDOUT, text=True)


def main():
    run('make', '-C', SDK/'os3k', '-j2')
    with tempfile.TemporaryDirectory(prefix='sdk-link-') as folder:
        work = Path(folder)
        for name, body, terminal, expected in [
            ('empty', '', False, set()),
            ('empty-minimal', '', False, set()),
            ('hello-minimal', None, False, set()),
            ('rom-minimal', 'PutStringRaw(message);', False, set()),
            ('hello', None, False, set()),
            ('native', 'ClearScreen(); SetCursor(1,1,CURSOR_MODE_HIDE); uint8_t r,c; GetCursorPos(&r,&c); uint32_t n; CallSysInt(0,SYS_INT_GET_ROW_COUNT,&n);', False, set()),
            ('format', 'char n[12]; FormatInt32(123,10,n);', False, set()),
            ('keys', 'char keys[8]; ConsoleKeySequence(KEY_LEFT,keys);', False, set()),
            ('display', 'ClearScreen();', True, {'g_Display'}),
            ('output', 'putchar(65);', False, {'g_Display', 'console'}),
            ('input', 'getchar();', False, {'g_Display', 'console', 'input'}),
        ]:
            source = work/(name+'.c')
            source.write_text((SDK/'applets/HelloWorld/HelloWorld.c').read_text() if body is None else '#include "os3k.h"\nAPPLET_HEADER_BEGIN APPLET_ID(0xA1A0) APPLET_HEADER_END\n'
                              'void ProcessMessage(Message_e m,uint32_t p,uint32_t*s) {'
                              '(void)p; *s=0; if(m==MSG_SETFOCUS) {'+body+'}}\n')
            if name == 'rom-minimal':
                source.write_text(source.read_text().replace('APPLET_HEADER_BEGIN', "static const char message[80000]={'x'};\nAPPLET_HEADER_BEGIN", 1))
            obj, image = work/(name+'.o'), work/(name+'.elf')
            run(PREFIX+'gcc', '-Os', '-ffunction-sections', '-fdata-sections',
                '-I'+str(SDK/'os3k/build'), '-I'+str(SDK/'os3k'), '-c', source, '-o', obj)
            flags = ['-u', '_DisplayRequireTerminal'] if terminal else []
            minimal = name.endswith('-minimal')
            if minimal:
                flags += [SDK/'os3k/build/crt0-minimal.o']
            run(PREFIX+'ld', obj, '--os3k', '--gc-sections', '--emit-relocs', '-static',
                '-T', SDK/'os3k/os3k.lds', *flags, '--start-group', SDK/'os3k/build/libos3k.a',
                run(PREFIX+'gcc', '-print-libgcc-file-name').strip(), '--end-group', '-o', image)
            all_values = {fields[-1]: int(fields[0],16)
                          for line in run(PREFIX+'nm', image).splitlines()
                          if len(fields := line.split()) >= 3}
            symbols = {fields[3]: (int(fields[0],16), int(fields[1],16), fields[2])
                       for line in run(PREFIX+'nm', '-S', image).splitlines()
                       if len(fields := line.split()) == 4}
            for key, size in [('g_Display',20), ('console',42), ('input',10)]:
                if key in symbols:
                    assert symbols[key][1] == size, (name, key, symbols[key][1])
            state = {key for key in ('g_Display','console','input') if key in symbols}
            assert state == expected, (name, state, expected)
            binary = work/(name+'.bin')
            run(PREFIX+'objcopy', '-O', 'binary', image, binary)
            rom, ram = struct.unpack_from('>II', binary.read_bytes(), 4)
            assert rom == binary.stat().st_size
            assert all_values['__os3k_minimal_startup'] == int(minimal)
            assert struct.unpack_from('>I', binary.read_bytes(), 0x84)[0] == all_values['Os3kEntry']
            expected_ram = (sum(symbols[key][1] for key in state)+3)&~3
            assert ram == expected_ram, (name, ram, expected_ram)
            assert not any(key.startswith('FontPicker') for key in all_values)
            assert ('AppletFindById' in all_values) == ('g_Display' in state)
            if 'g_Display' in state:
                assert symbols['_DisplayProcessMessage'][2] == 'T'
                assert symbols['_DisplayClearScreen'][2] == 'T'
            if 'console' in state:
                assert symbols['_ConsoleReset'][2] == 'T'
            if 'input' in state:
                assert symbols['_ConsoleInputReset'][2] == 'T'
            print(f'PASS {name}: {rom} flash bytes, {ram} RAM bytes')


if __name__ == '__main__':
    main()
