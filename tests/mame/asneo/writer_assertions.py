"""Writer-specific assertions; generic LCD readers/comparators stay separate."""
import struct
import json
import hashlib
import importlib.util
from pathlib import Path
from PIL import Image, ImageChops
from neo_reader import FONT, decode
from screen_bitmap import compare
from writer_history import split as split_history, validate_source

def verify(out):
    checks=json.loads((out/'checks.json').read_text())
    class UnsupportedText(ValueError): pass
    def plain(raw):
        raw,_=split_history(raw)
        result=bytearray();i=0
        while i<len(raw):
            c=raw[i]
            if c==0xa7 or c==0x8f: i+=1
            elif c in (0xb0,0xb1,0xb2):
                assert i+2<len(raw) and raw[i+2]==c,'invalid framed token'
                if c==0xb0: result.append(raw[i+1])
                i+=3
            else:
                if c in (0xa8,0x9d,0xbf): raise UnsupportedText('unsupported captured content')
                result.append(32 if c==0x81 else c);i+=1
        return result.decode('latin1')

    glyphs=Image.open(FONT).convert('L')
    profile=json.loads((out/'font-profile.json').read_text()) if (out/'font-profile.json').exists() else {'kind':'terminal'}
    faces=None;height=8
    if profile['kind']=='sans':
        root=Path(__file__).resolve().parents[3]
        spec=importlib.util.spec_from_file_location('writer_fontgen',root/'fonts/fontgen.py')
        fontgen=importlib.util.module_from_spec(spec);spec.loader.exec_module(fontgen)
        faces=[fontgen.load((out/'font-bdfs'/f'BetaWiseSans-Small-{face}.bdf') if (out/'font-bdfs').is_dir() else root/f'fonts/build/bdf/BetaWiseSans/BetaWiseSans-Small-{face}.bdf','iso8859-1',0x3f)
               for face in ('Regular','Bold','Italic','BoldItalic')]
        height=13
    # Independently extract the hash-pinned ROM system font, never a captured screen.
    root=Path(__file__).resolve().parents[3]
    inventory=json.loads((root/'research/abi-audit/rom-inventory.json').read_text())
    rom_name=json.loads((out/'rom-profile.json').read_text())['name'] if (out/'rom-profile.json').exists() else 'neo_3_15'
    legacy_rom=rom_name=='neo_3_01'
    entry=next(item for item in inventory if item['name']==rom_name)
    rom=(root.parent/entry['path']).read_bytes()
    assert hashlib.sha256(rom).hexdigest()==entry['sha256']
    h,w,stride,pad,widths,offsets,bitmap=struct.unpack_from('>4BIII',rom,(0x5efa50 if legacy_rom else 0x44af8e)-entry['base'])
    assert (h,w,stride,widths,offsets)==(16,6,12,0,0)
    system_glyphs=[]
    for code in range(256):
        data=rom[bitmap-entry['base']+stride*code:bitmap-entry['base']+stride*(code+1)]
        tile=Image.new('L',(w,h),255)
        for y in range(h):
            for x in range(w):
                if data[(y//8)*w+x] & (1<<(y%8)):tile.putpixel((x,y),0)
        system_glyphs.append(tile)
    from picker_reference import PickerReference
    from writer_fonts import editor_fonts
    picker_reference=PickerReference()
    from word_menu_reference import WordMenuReference
    word_menu_reference=WordMenuReference(rom,legacy_rom)
    if legacy_rom:
        faces=[[ImageChops.invert(tile)for tile in system_glyphs]]*4
        height=16
    default_faces,default_height=faces,height
    results=[]
    for index,check in enumerate(checks,1):
        if check.get('document_font') or check.get('family_picker'):
            baseline=check.get('global_font_reference',2)
            if baseline is not None:assert (out/f'global-font-{index:02d}.bin').read_bytes()==(out/f'global-font-{baseline:02d}.bin').read_bytes(),'owned picker changed global font selection'
        faces,height=default_faces,default_height
        font_tiles=editor_fonts(out,index,check,root,rom) if check.get('document_font') else None
        if font_tiles:height=check['font_height'];faces=None
        state=json.loads((out/f'state-{index:02d}.json').read_text())
        table=(out/f'table-{index:02d}.bin').read_bytes()
        records=[]
        for n in range(state['file_count']):
            record=table[n*72:(n+1)*72]
            raw=(out/f'file-{index:02d}-{n+1:02d}.bin').read_bytes()
            tag=int.from_bytes(record[70:72],'big')
            invalid_tags=[0x2d,0x2c,4,15,14,10,1,39]
            intentional_invalid=any(tag==invalid_tags[slot-1]for slot in check.get('invalid_history_slots',[]))
            if intentional_invalid:source=None;history=None
            else:
                try: source=plain(raw)
                except UnsupportedText: source=None
                body,history=split_history(raw)
                if source is not None:validate_source(source,history)
            records.append(dict(id=int.from_bytes(record[68:70],'big'),tag=int.from_bytes(record[70:72],'big'),
                                name=record[52:68].split(b'\0')[0].decode('ascii'),
                                password=record[24:31].hex(),saved_length=int.from_bytes(record[8:12],'big'),
                                reserved_length=int.from_bytes(record[16:20],'big'),
                                retained_sha256=hashlib.sha256((out/f'retained-{index:02d}-{n+1:02d}.bin').read_bytes()).hexdigest() if (out/f'retained-{index:02d}-{n+1:02d}.bin').exists() else hashlib.sha256(raw).hexdigest(),
                                raw_sha256=hashlib.sha256(raw).hexdigest(),source=source,history_count=history['count']if history else 0))
        editor=(out/f'editor-{index:02d}.bin').read_bytes()
        if 'maximum' in check:assert int.from_bytes(editor[2:6],'big')==check['maximum'],(check['name'],'encoded content limit')
        current_id=int.from_bytes(editor[:2],'big')
        current=next(r for r in records if r['id']==current_id)
        if 'render' in check:
            raw=(out/f'file-{index:02d}-{next(i for i,r in enumerate(records,1) if r["id"]==current_id):02d}.bin').read_bytes()
            raw,_=split_history(raw)
            actual=[];pos=flags=0
            while pos<len(raw):
                c=raw[pos]
                if c in (0xa7,0x8f):pos+=1;continue
                if c in (0xb1,0xb2):
                    assert pos+2<len(raw) and raw[pos+2]==c
                    flags=flags|raw[pos+1] if c==0xb1 else flags&~raw[pos+1]
                    assert not flags&~12,'unsupported derived flags'
                    pos+=3;continue
                if c==0xb0:assert raw[pos+2]==c;pos+=3
                else:pos+=1
                actual.append((1 if flags&4 else 0)|(2 if flags&8 else 0))
            expected_faces=[face for text,face in check.get('source_render',check['render']) for _ in text]
            assert actual==expected_faces,(check['name'],'source faces',actual,expected_faces)
        if 'same_history_as' in check or 'same_transactions_as' in check:
            previous_index=check.get('same_history_as',check.get('same_transactions_as'))
            previous_editor=(out/f'editor-{previous_index:02d}.bin').read_bytes()
            old_id=int.from_bytes(previous_editor[:2],'big')
            old_table=(out/f'table-{previous_index:02d}.bin').read_bytes()
            old_slot=next(n for n in range(len(old_table)//72)if int.from_bytes(old_table[n*72+68:n*72+70],'big')==old_id)
            old_raw=(out/f'file-{previous_index:02d}-{old_slot+1:02d}.bin').read_bytes()
            new_raw=(out/f'file-{index:02d}-{next(n for n,r in enumerate(records,1)if r["id"]==current_id):02d}.bin').read_bytes()
            _,old_root=split_history(old_raw);_,new_root=split_history(new_raw)
            assert old_root and new_root,(check['name'],'missing journal')
            if 'same_transactions_as' in check:
                assert all(old_root[key]==new_root[key] for key in ('current','next','count','transactions')),(check['name'],'font operation changed undo transactions')
            else:
                assert old_raw[-old_root['bytes']:]==new_raw[-new_root['bytes']:],(check['name'],'history changed on retrieval')
        if 'history_count' in check:assert current['history_count']==check['history_count'],(check['name'],'history count')
        if 'file_count' in check:assert len(records)==check['file_count'],(check['name'],'file count',len(records))
        if 'clipboard_faces' in check:
            raw=(out/f'clipboard-{index:02d}.bin').read_bytes();pos=flags=0;actual=[]
            while pos<len(raw):
                c=raw[pos]
                if c in (0xb1,0xb2):
                    assert pos+2<len(raw) and raw[pos+2]==c
                    flags=flags|raw[pos+1] if c==0xb1 else flags&~raw[pos+1];pos+=3;continue
                if c==0x8f:pos+=1;continue
                if c==0xb0:assert raw[pos+2]==c;pos+=3
                else:pos+=1
                actual.append((1 if flags&4 else 0)|(2 if flags&8 else 0))
            assert actual==check['clipboard_faces'],(check['name'],'clipboard faces',actual)
        if 'file_id' in check: assert current_id==check['file_id'],(check['name'],current_id)
        if 'text' in check: assert current['source']==check['text'],(check['name'],current)
        for field in ('filename','tag'):
            if field in check: assert current['name' if field=='filename' else field]==check[field],(check['name'],field,current)
        for name,source in check.get('named',{}).items():
            assert any(r['name']==name and r['source']==source for r in records),name
        for slot,payload in check.get('raw_unchanged',{}).items():
            tag=[0x2d,0x2c,4,15,14,10,1,39][int(slot)-1]
            record=next(r for r in records if r['tag']==tag)
            assert record['raw_sha256']==hashlib.sha256(payload.encode('latin1')).hexdigest(),check['name']
        if 'clipboard_format' in check:
            assert (out/f'clipboard-format-{index:02d}.bin').read_bytes()==bytes([check['clipboard_format']]),(check['name'],'clipboard format')
        if 'clipboard' in check:
            assert (out/f'clipboard-{index:02d}.bin').read_bytes()==check['clipboard'].encode('latin1'),check['name']
        if 'clipboard_raw_since' in check:
            old=check['clipboard_raw_since']
            assert (out/f'clipboard-{index:02d}.bin').read_bytes()==(out/f'clipboard-{old:02d}.bin').read_bytes(),(check['name'],'clipboard changed')
            before=(out/f'clipboard-info-{old:02d}.bin').read_bytes()
            after=(out/f'clipboard-info-{index:02d}.bin').read_bytes()
            assert before[8:12]==after[8:12] and before[20:24]==after[20:24],(check['name'],'clipboard length/position changed')
            assert (out/f'clipboard-format-{old:02d}.bin').read_bytes()==(out/f'clipboard-format-{index:02d}.bin').read_bytes(),(check['name'],'clipboard format changed')
        if 'clipboard_source' in check:
            assert plain((out/f'clipboard-{index:02d}.bin').read_bytes())==check['clipboard_source'],check['name']
        if 'preserve_from' in check:
            before=results[check['preserve_from']-1]['files']
            for old in before:
                new=next(r for r in records if r['name']==old['name'])
                for field in ('saved_length','reserved_length','password','source'):
                    assert old[field]==new[field],(check['name'],old['name'],field)
                if old['name']=='File 2': assert old['retained_sha256']==new['retained_sha256'],'dormant recoverable bytes changed'
        other=out/f'other-table-{index:02d}.bin'
        if other.exists():
            assert len(other.read_bytes())==8*72,'original AlphaWord namespace changed'
            for n in range(8):
                assert plain((out/f'other-file-{index:02d}-{n+1:02d}.bin').read_bytes())=='','private writer changed AlphaWord text'
        if 'caret' in check:
            raw=(out/f'file-{index:02d}-{next(i for i,r in enumerate(records,1) if r["id"]==current_id):02d}.bin').read_bytes()
            caret=int.from_bytes(editor[36:40],'big')
            assert len(plain(raw[:caret]))==check['caret'],(check['name'],'caret',caret)
        if 'viewport' in check:
            raw=(out/f'file-{index:02d}-{next(i for i,r in enumerate(records,1) if r["id"]==current_id):02d}.bin').read_bytes()
            viewport=int.from_bytes(editor[24:28],'big')
            assert len(plain(raw[:viewport]))==check['viewport'],(check['name'],'viewport',viewport)
        screen=check.get('screen',check.get('text','')).replace('\r','\n')
        system_dialog=(state['mode']!=0 or check.get('usb',False) or check.get('native_dialog',False))and not check.get('document_view',False)
        active_height=16 if system_dialog else height
        screen_height=64 if system_dialog else (65 if faces or font_tiles else 64)
        expected=Image.new('L',(264,screen_height),255)
        x=12 if system_dialog else 0
        y=ordinal=0
        drawing=[] if check.get('family_picker') or check.get('word_menu') else [(c,face)for text,face in check.get('render',[(screen,0)]) for c in text.replace('\r','\n')]
        for c,face in drawing:
            if c=='\n':
                if 'invert' in check and check['invert'][0]<=ordinal<check['invert'][1]:
                    expected.paste(0,(x,y,264,y+active_height))
                x=12 if system_dialog else 0;y+=active_height;ordinal+=1;continue
            if system_dialog:
                width=6;tile=system_glyphs[ord(c)]
            elif font_tiles:
                tile=font_tiles[face][ord(c)];width=tile.width
            elif faces:
                glyph=faces[face][ord(c)];width=glyph.width
                tile=ImageChops.invert(glyph.convert('L'))
            else:
                width=6;tile=glyphs.crop((ord(c)*6,0,ord(c)*6+6,8))
            assert x+width<=264 and y<screen_height,'reference needs explicit wrap/viewport'
            if y+active_height>screen_height:
                assert font_tiles and ImageChops.invert(tile.crop((0,screen_height-y,width,tile.height))).getbbox() is None,'font has ink beyond the verified display rows'
            if 'invert' in check and check['invert'][0]<=ordinal<check['invert'][1]: tile=ImageChops.invert(tile)
            expected.paste(tile,(x,y));x+=width;ordinal+=1
        if check.get('word_menu'):
            expected=word_menu_reference.render(check['word_menu'])
            packed_file=out/f'packed-words-{index:02d}.bin'
            if packed_file.exists():
                raw=b''.join(word.encode('latin1')+b'\0'for word in check['word_menu']['items'])
                spec=importlib.util.spec_from_file_location('packed_cache_oracle',root/'research/dictionaries/measure-word-packing.py')
                packing=importlib.util.module_from_spec(spec);spec.loader.exec_module(packing)
                wanted=packing.pack(raw);actual=packed_file.read_bytes()
                count,bits=struct.unpack_from('>HH',actual)
                assert count==len(check['word_menu']['items'])
                assert bits==sum(5 if byte in packing.CODES else 13 for byte in raw)
                assert actual[4:4+len(wanted)]==wanted,'production packed cache differs from independent encoding'
            screen_height=64
        if check.get('family_picker'):
            expected=picker_reference.render(check,rom).crop((0,0,264,64))
            screen_height=64
        if font_tiles and 'caret' in check and '\r' not in check['text']:
            prefix=[(ord(c),face)for text,face in check.get('render',[(check['text'],0)])for c in text][:check['caret']]
            expected_x=sum(font_tiles[face][c].width for c,face in prefix)
            assert struct.unpack_from('>HH',editor,60)==(expected_x,0),(check['name'],'asset-derived caret geometry')
        if not legacy_rom and not check.get('family_picker') and not check.get('word_menu') and check.get('state') not in ('menu','notice'):
            from editor_scrollbar import draw_scrollbar
            source=(out/f'file-{index:02d}-{next(i for i,r in enumerate(records,1) if r["id"]==current_id):02d}.bin').read_bytes()
            # Only editor views own the right-hand strip; dialogs retain their references.
            if not system_dialog:
                assert int.from_bytes(editor[10:14],'big')&4,'writer scrollbar enabled'
                draw_scrollbar(expected,editor,source,active_height,rom)
        reference=out/f'expected-{index:02d}.png';expected.save(reference)
        comparison=compare([out/f'checkpoint-{index:02d}.lcd.json'],reference,out/f'bitmap-{index:02d}',screen_size=(264,screen_height))
        if 'callback_budget' in check:
            budget=check['callback_budget']
            timings=json.loads((out/'callback-times.json').read_text())
            elapsed=[t['milliseconds']for t in timings if t['check']==index and t['message']==budget['message']]
            assert elapsed and max(elapsed)<=budget['milliseconds'],(check['name'],'callback budget',elapsed,budget)
        if 'perf_parsed_budget' in check:
            checkpoint,budget=check['perf_parsed_budget']
            before=int.from_bytes((out/f'perf-{checkpoint:02d}.bin').read_bytes()[16:20],'big')
            after=int.from_bytes((out/f'perf-{index:02d}.bin').read_bytes()[16:20],'big')
            assert 0<=after-before<=budget,(check['name'],'parsed budget',after-before,budget)
        if 'perf_not_parsed_since' in check:
            before=(out/f'perf-{check["perf_not_parsed_since"]:02d}.bin').read_bytes()
            after=(out/f'perf-{index:02d}.bin').read_bytes()
            assert before[16:20]==after[16:20],check['name']
        if check.get('native_byte_profile'):
            # The canonical reader intentionally excludes Latin-1 C1 controls.
            # These explicit expected Neo bytes instead use the reviewed 256-slot
            # terminal bitmap profile and its native charset mapping above.
            charset=(root/'os3k/charsets/neo-us.txt').read_text()
            mapping={int(fields[0],0):int(fields[1],0)for line in charset.splitlines()if line and not line.startswith('#')and (fields:=line.split())[1]!='UNMAPPED'}
            assert mapping[0x97]==0x2014 and all(ord(c)<128 or ord(c)==0x97 for c in screen)
            assert ImageChops.invert(glyphs.crop((0x97*6,0,0x98*6,8))).getbbox()
        if 'invert' not in check and not font_tiles and not faces and not system_dialog and not check.get('native_byte_profile'):
            reading=decode(out/f'checkpoint-{index:02d}.lcd.json',region=(0,0,258,64) if int.from_bytes(editor[10:14],'big')&12 else None)
            # Canonical reader trims empty rows at both ends. The independent
            # complete bitmap assertion above still verifies their geometry.
            decoded_expected='\n'.join(line.rstrip(' ') for line in screen.split('\n')).strip('\n')
            assert reading.clean and reading.text==decoded_expected,(check['name'],reading)
        results.append(dict(name=check['name'],state=state,files=records,bitmap=comparison))
    timing_file=out/'callback-times.json'
    if timing_file.exists():
        timings=json.loads(timing_file.read_text())
        observed=[t for t in timings if t.get('minimum_sp',0) and t['observed_stack_bytes']>0]
        if observed:
            lowest=min(t['minimum_sp']for t in observed)
            assert lowest>=0x7d800+1024,('insufficient reserved stack headroom',hex(lowest))
            (out/'stack-summary.json').write_text(json.dumps(dict(
                minimum_sp=lowest,headroom_bytes=lowest-0x7d800,
                maximum_callback_bytes=max(t['observed_stack_bytes']for t in observed),
                guard_bytes=512,interrupts='native execution, including interrupts during callbacks'))+'\n')
    (out/'results.json').write_text(json.dumps(results,indent=2)+'\n')
    return results
