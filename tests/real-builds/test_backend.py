"""Offline tests for remote source fidelity, data adaptation and eligibility."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import base64

import godbolt_cc as backend
from run import VERSIONS
import compiler_driver


class Backend(unittest.TestCase):
    def project(self, root):
        (root/'os3k').mkdir()
        (root/'fonts').mkdir()
        (root/'os3k/probe.c').write_text('#include <stdint.h>\n#include "project.h"\nuint32_t value;\n')
        (root/'os3k/project.h').write_text('#define PROJECT_VALUE 7\n')
        return ['-m68000','-msoft-float','-msep-data','-fshort-enums','-Os',
                '-I'+str(root/'os3k'),'-c',str(root/'os3k/probe.c'),'-o',str(root/'out.o')]

    def test_bundle_preserves_remote_preprocessing_and_flags(self):
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);args=self.project(root)
            req,output,dump=backend.bundle(args,root)
            self.assertIn('#include <stdint.h>',req['source'])
            self.assertIn('#include "project.h"',req['source'])
            self.assertIn('#line 1 "os3k/probe.c"',req['source'])
            self.assertEqual(req['files'],[dict(filename='os3k/project.h',contents='#define PROJECT_VALUE 7\n')])
            for flag in ['-m68000','-msoft-float','-msep-data','-fshort-enums','-Os','-Ios3k']:
                self.assertIn(flag,req['options']['userArguments'])
            self.assertNotIn(str(root),req['options']['userArguments'])
            self.assertEqual(output,root/'out.o')
            self.assertIsNone(dump)

    def test_base64_translation_assembles_identical_bytes(self):
        payload=bytes(range(256))
        source='.section .rodata\n\t.base64 "'+base64.b64encode(payload).decode()+'"\n'
        result=backend.local_assembly(source)
        self.assertEqual(len(source.splitlines()),len(result.splitlines()))
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);(root/'test.s').write_text(result)
            subprocess.run(['m68k-linux-gnu-as','-m68000',root/'test.s','-o',root/'test.o'],check=True)
            subprocess.run(['m68k-linux-gnu-objcopy','-O','binary',root/'test.o',root/'data.bin'],check=True)
            self.assertEqual((root/'data.bin').read_bytes(),payload)
        for malformed in ['\t.base64 "???"\n','\t.base64 "a"\n']:
            with self.assertRaises((ValueError,base64.binascii.Error)):
                backend.local_assembly(malformed)

    def test_unsupported_c_never_falls_back_to_local_compilation(self):
        with patch.dict(os.environ,CE_VERSION='13.1'),patch.object(subprocess,'call')as call:
            with self.assertRaisesRegex(ValueError,'no local C fallback'):
                backend.main(['-x','c','-c','extensionless','-o','bad.o'])
            call.assert_not_called()
            call.return_value=0
            self.assertEqual(backend.main(['-c','crt0.S','-o','crt0.o']),0)
            self.assertEqual(call.call_args.args[0][1:],['-c','crt0.S','-o','crt0.o'])

    def test_missing_capture_and_bad_cached_response_fail_closed(self):
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);args=self.project(root)
            req,_,_=backend.bundle(args,root)
            key=hashlib.sha256(json.dumps(['cm68kg1310',req],sort_keys=True).encode()).hexdigest()
            cache=root/'cache/cm68kg1310'/key
            env=dict(CE_VERSION='13.1',CE_PROJECT_ROOT=str(root),CE_CACHE=str(root/'cache'),CE_FETCH='0')
            with patch.dict(os.environ,env),patch.object(subprocess,'run')as run:
                with self.assertRaisesRegex(ValueError,'missing remote capture'):
                    backend.main(args)
                run.assert_not_called()
                (cache/'request.json').write_text(json.dumps(req))
                import gzip
                for response,reason in [
                    (dict(code=1,stderr=['error']),'compile failed'),
                    (dict(code=0,truncated=True),'truncated'),
                    (dict(code=0,filteredCount=1),'assembly filtering'),
                    (dict(code=0,asm=[dict(text='.ident "GCC: 13.1.0"'),dict(text='.type f,@function')],
                          gccDumpOutput=dict(selectedPass=None)),'missing final RTL'),
                ]:
                    (cache/'response.json.gz').write_bytes(gzip.compress(json.dumps(response).encode()))
                    with self.assertRaisesRegex(ValueError,reason):
                        backend.main(args)
                    self.assertFalse((root/'out.o').exists())
                run.assert_not_called()

    def test_real_driver_keeps_all_remote_versions_unqualified(self):
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory)
            for version in VERSIONS:
                records=[]
                def fake_run(command,**kwargs):
                    if '-S' in command:
                        Path(command[command.index('-o')+1]).write_text('.type f,@function\nf:\n\trts\n.size f,.-f\n')
                        Path(next(a.split('=',1)[1]for a in command if a.startswith('-fdump-rtl-final='))).write_text('not consumed')
                    return subprocess.CompletedProcess(command,0,version+'.0\n','')
                def make_record(source,output,hints):
                    self.assertEqual(hints,{})
                    return dict(assembly=source,sites=[dict(label='site')])
                def compile_record(record,output,disabled):
                    records.append(record);output.write_bytes(b'object')
                    return subprocess.CompletedProcess([],0,'','')
                with self.subTest(version=version),patch.dict(os.environ,OS3K_RTL_HINTS='1'):
                    self.assertEqual(compiler_driver.compile_source(
                        ['-c','probe.c','-msep-data','-o',str(root/'out.o')],cc='unused',
                        registry=root/'registry',make_record=make_record,compile_record=compile_record,run=fake_run),0)
                    self.assertEqual(records[0]['rtl_stats'],dict(version=version+'.0',status='unqualified-version'))


if __name__=='__main__':
    unittest.main()
