"""Offline remote preprocessing contracts, including generated-header stdin."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import godbolt_cc
import remote_preprocessor


class Preprocessor(unittest.TestCase):
    def test_partial_json_never_becomes_a_cache_hit(self):
        with tempfile.TemporaryDirectory() as directory:
            cache=Path(directory)/'capture'
            def fetch(command,**kwargs):Path(command[-1]).write_text('{"code":')
            with patch.dict(os.environ,CE_FETCH='1'),patch('subprocess.run',side_effect=fetch):
                with self.assertRaises(ValueError):godbolt_cc.capture(cache,{'source':'int n;'},'test')
            self.assertFalse((cache/'response.json.gz').exists())
            self.assertEqual((cache/'response.json').read_text(),'{"code":')

    def test_capture_serializes_competing_fetches(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        with tempfile.TemporaryDirectory() as directory:
            cache=Path(directory)/'capture';request={'source':'int n;','options':{}}
            fetching=Event();second=Event()
            def fetch(command,**kwargs):
                fetching.set()
                if not second.wait(5):raise AssertionError('second reader did not start')
                Path(command[-1]).write_text(json.dumps({'code':0}))
            def competing():
                second.set()
                return godbolt_cc.capture(cache,request,'test',compact=True)
            with patch.dict(os.environ,CE_FETCH='1'),patch('subprocess.run',side_effect=fetch) as run,ThreadPoolExecutor(2) as pool:
                first=pool.submit(godbolt_cc.capture,cache,request,'test',True)
                self.assertTrue(fetching.wait(5))
                other=pool.submit(competing)
                self.assertEqual(first.result(5),{'code':0})
                self.assertEqual(other.result(5),{'code':0})
                self.assertEqual(run.call_count,1)
            self.assertEqual(json.loads(godbolt_cc.read_request(cache)),request)
            self.assertFalse((cache/'request.json').exists())

    def test_stdin_identity_unfiltered_output_and_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'os3k').mkdir()
            env=dict(CE_VERSION='14.1',CE_PROJECT_ROOT=str(root),CE_CACHE=str(root/'cache'),CE_FETCH='1')
            requests=[]
            def fetch(command,**kwargs):
                request=json.loads(Path(command[command.index('--data-binary')+1][1:]).read_text())
                requests.append(request)
                self.assertIn('#line 1 "<stdin>"\nQ(test)',request['source'])
                self.assertEqual(request['options']['compilerOptions'],dict(skipAsm=True,producePp={'filter-headers':False,'clang-format':False}))
                Path(command[-1]).write_text(json.dumps(dict(code=0,ppOutput=dict(numberOfLinesFiltered=0,output='CE_PREPROCESSOR_VERSION 14 1 0\n"Q(test)"\n'))))
            for fetch_enabled in ['1','0']:
                output=io.StringIO()
                with patch.dict(os.environ,dict(env,CE_FETCH=fetch_enabled)),patch('sys.stdin',io.StringIO('Q(test)')),redirect_stdout(output),patch('subprocess.run',side_effect=fetch):
                    self.assertEqual(remote_preprocessor.preprocess(['-E','-m68000','-']),0)
                self.assertEqual(output.getvalue(),'\n"Q(test)"\n')
            self.assertEqual(len(requests),1)

    def test_invalid_output_fails_without_local_preprocessor(self):
        for pp in [None,dict(numberOfLinesFiltered=1,output=''),dict(numberOfLinesFiltered=0,output='CE_PREPROCESSOR_VERSION 13 1 0\n')]:
            with self.subTest(pp=pp),tempfile.TemporaryDirectory() as directory:
                root=Path(directory);(root/'os3k').mkdir();source=root/'probe.c';source.write_text('int n;')
                def fetch(command,**kwargs):
                    Path(command[-1]).write_text(json.dumps(dict(code=0,ppOutput=pp)))
                with patch.dict(os.environ,dict(CE_VERSION='14.1',CE_PROJECT_ROOT=str(root),CE_CACHE=str(root/'cache'),CE_FETCH='1')),patch('subprocess.run',side_effect=fetch) as run:
                    with self.assertRaises(ValueError):remote_preprocessor.preprocess(['-E',str(source)])
                    self.assertEqual(run.call_args.args[0][0],'curl')

    def test_explicit_header_and_embedded_c_roots_and_dependencies(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'os3k').mkdir();(root/'lib').mkdir()
            (root/'lib/part.inc').write_text('header');(root/'lib/part.c').write_text('fragment')
            source=root/'os3k/probe.c';source.write_text('int n;')
            cwd=os.getcwd()
            try:
                os.chdir(root)
                with patch.dict(os.environ,CE_HEADER_ROOTS='["lib"]',CE_EMBED_C_ROOTS='["lib"]'):
                    req,_,_=godbolt_cc.bundle(['-c',str(source),'-MD','-MP','-MF','out.d','-MT','out.o','-o','out.o'],root)
                self.assertEqual([f['filename'] for f in req['files']],['lib/part.inc','lib/part.c'])
                self.assertIn('-fdump-rtl-all-lineno=/dev/null',req['options']['userArguments'])
                self.assertIn('-fdump-rtl-final-lineno=ce.999r.final',req['options']['userArguments'])
                self.assertTrue(req['options']['compilerOptions']['produceGccDump']['libraryFunctions'])
                self.assertNotIn('-MD',req['options']['userArguments'])
                self.assertNotIn('out.d',req['options']['userArguments'])
            finally:os.chdir(cwd)


if __name__=='__main__':unittest.main()
