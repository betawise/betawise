"""Acceptance orchestration must retain failures and finish independent cases."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import interpreters


class AcceptanceControl(unittest.TestCase):
    def test_case_failure_is_preserved_and_later_cases_still_run(self):
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);here=root/'real';here.mkdir();repo=root/'repo';repo.mkdir()
            project=root/'stage';project.mkdir();image=project/'UCBLogo.OS3KApp';image.write_bytes(b'logo')
            font=here/'build/13.1/fonts/build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.OS3KApp'
            font.parent.mkdir(parents=True);font.write_bytes(b'font')
            fw=root/'Ghidra/Alphasmart Neo/SmartApplets';fw.mkdir(parents=True)
            (fw/'alphawordplus.os3kapp').write_bytes(b'word')
            prior={'results':[{'version':'13.1','status':'passed','images':[{'path':str(font),'sha256':hashlib.sha256(font.read_bytes()).hexdigest()}]}]}
            (here/'results.json').write_text(json.dumps(prior));calls=[]
            def execute(command,project,env,log):
                case=command[command.index('--case')+1];out=command[command.index('--output')+1]
                calls.append(case)
                if case=='logo-graphics':raise RuntimeError('deliberate case failure')
                (out/case).mkdir();(out/case/'results.json').write_text(json.dumps([{'name':case}]))
            with patch.object(interpreters,'HERE',here),patch.object(interpreters,'ROOT',repo),patch.object(interpreters,'execute',side_effect=execute):
                with self.assertRaises(interpreters.AcceptanceFailure)as caught:
                    interpreters.acceptance(project,'13.1','UCBLogo',image)
            failure=caught.exception
            self.assertEqual(calls,['logo','logo-graphics','logo-workspace'])
            self.assertEqual(list(failure.checks),['logo','logo-workspace'])
            self.assertEqual([f['case']for f in failure.failures],['logo-graphics'])
            self.assertEqual(failure.image.read_bytes(),image.read_bytes())
            self.assertNotEqual(failure.image,image)


if __name__=='__main__':unittest.main()
