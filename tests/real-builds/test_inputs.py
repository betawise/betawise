"""Frozen matrix inputs and target-flag drift contracts; no network."""
import gzip
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import godbolt_cc
import source_snapshot
from summarize_interpreters import source_profile


class Inputs(unittest.TestCase):
    def test_language_profile_is_scoped_and_rejects_conflicting_flags(self):
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory)
            for name in ['os3k','applets/UCBLogo']:(root/name).mkdir(parents=True)
            (root/'.ce-profile.json').write_text(json.dumps({'language_standards':{'applets/UCBLogo':'gnu17'}}))
            for name,expected in [('os3k',False),('applets/UCBLogo',True)]:
                source=root/name/'probe.c';source.write_text('int value;')
                args=['-S',str(source),'-o',str(root/'out.s')]
                req,_,_=godbolt_cc.bundle(args,root)
                self.assertEqual('-std=gnu17' in req['options']['userArguments'],expected)
                if expected:
                    with self.assertRaisesRegex(ValueError,'conflicting C language'):
                        godbolt_cc.bundle(['-std=gnu99',*args],root)

    def test_snapshot_survives_live_workspace_edits_and_excludes_products(self):
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);seed=root/'source';here=root/'tests';here.mkdir();(here/'logo_stdio_compat.h').write_text('shim')
            for name in ['tools','os3k/build','fonts','applets/HelloWorld','applets/UCBLogo','applets/MicroPython']:
                (seed/name).mkdir(parents=True)
            (seed/'tools/adapter.py').write_text('original')
            (seed/'os3k/Makefile').write_text('./versiongen.py > version.h')
            (seed/'Makefile.common').write_text('CFLAGS=-Os')
            (seed/'os3k/build/local.o').write_bytes(b'not a source')
            with patch.object(source_snapshot,'HERE',here):
                frozen=source_snapshot.snapshot(seed)
                (seed/'tools/adapter.py').write_text('concurrent edit')
                self.assertEqual(source_snapshot.snapshot(seed),frozen)
            self.assertEqual((frozen/'tools/adapter.py').read_text(),'original')
            self.assertFalse((frozen/'os3k/build').exists())
            manifest=json.loads((here/'interpreter-source-manifest.json').read_text())
            self.assertIn('tools/adapter.py',manifest['files'])

    def test_profile_ignores_dump_transport_but_detects_target_flag_or_header_drift(self):
        with tempfile.TemporaryDirectory()as directory:
            project=Path(directory);meta=project/'os3k/build/os3k.o.original.s.ce.json';meta.parent.mkdir(parents=True)
            cache=project/'cache';cache.mkdir();meta.write_text(json.dumps({'cache':str(cache)}))
            req=dict(source='int f(void){return VALUE;}',options={'userArguments':'-m68000 -Os'},files=[{'filename':'os3k/api.h','contents':'#define VALUE 1'}])
            def profile():
                (cache/'request.json.gz').write_bytes(gzip.compress(json.dumps(req).encode()))
                return source_profile(project,'UCBLogo')
            baseline=profile()
            req['options']['userArguments']+=' -fdump-rtl-final=ce.999r.final'
            self.assertEqual(profile(),baseline)
            req['options']['userArguments']='-m68000 -O2'
            self.assertNotEqual(profile(),baseline)
            req['options']['userArguments']='-m68000 -Os'
            req['files'][0]['contents']='#define VALUE 2'
            self.assertNotEqual(profile(),baseline)


if __name__=='__main__':unittest.main()
