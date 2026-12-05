"""Package isolation/integrity and the full software journey from an extracted source tree.

This is explicitly not WorkBuddy UI automation and does not install a model/runtime.
"""
from datetime import datetime
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import unittest
from zipfile import ZipFile,ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[2]
OUTPUT=ROOT/'tests/e2e/output'/('workbuddy-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
spec=importlib.util.spec_from_file_location('package_builder',ROOT/'packaging/workbuddy/build.py')
builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)


class WorkBuddyPackageJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUTPUT.mkdir(parents=True)
        cls.package=OUTPUT/'ppt-factory-candidate.zip'
        cls.build=builder.build(cls.package,candidate=True)
        cls.extracted=OUTPUT/'isolated';cls.extracted.mkdir()
        with ZipFile(cls.package) as archive:archive.extractall(cls.extracted)
        cls.factory=cls.extracted/'factory'

    def test_01_public_commit_only_and_round_trip(self):
        result=builder.verify(self.package)
        self.assertEqual(result['source_commit'],subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip())
        manifest=json.loads((self.extracted/'MANIFEST.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['release_status'],'candidate')
        self.assertTrue(manifest['candidate_overlays'])
        self.assertEqual((self.factory/'README.md').read_bytes(),subprocess.check_output(['git','show','HEAD:README.md'],cwd=ROOT))
        self.assertFalse((self.factory/'config/runtime-paths.json').exists())
        self.assertFalse((self.factory/'projects').exists())
        self.assertTrue((self.extracted/'SKILL.md').is_file())
        self.assertEqual(result['workbuddy_ui'],'not_verified')

    def test_02_corruption_traversal_and_overwrite_rejected(self):
        before=self.package.read_bytes()
        with self.assertRaises(FileExistsError):builder.build(self.package,candidate=True)
        self.assertEqual(before,self.package.read_bytes())
        for value in ['projects/private.pptx','config/runtime-paths.json','tests/e2e/output/evidence.json','packaging/workbuddy/releases/old.zip','../private','scripts/.env']:
            self.assertFalse(builder.public(value),value)
        for name,payload in [('factory/scripts/doctor.py',b'altered'),('../outside',b'invalid')]:
            target=OUTPUT/('corrupt.zip' if name.startswith('factory') else 'traversal.zip')
            with ZipFile(self.package) as a,ZipFile(target,'w',ZIP_DEFLATED) as b:
                for entry in a.infolist():b.writestr(entry,payload if entry.filename==name else a.read(entry.filename))
                if name.startswith('..'):b.writestr(name,payload)
            with self.assertRaises(ValueError):builder.verify(target)

    def test_03_missing_environment_and_reused_local_dependencies(self):
        bootstrap=self.factory/'packaging/workbuddy/bootstrap.py'
        before=subprocess.run([sys.executable,str(bootstrap),'check','--root',str(self.factory)],capture_output=True,text=True,encoding='utf-8',timeout=45)
        self.assertEqual(before.returncode,2,before.stdout+before.stderr)
        missing=json.loads(before.stdout)
        self.assertTrue(missing['missing_skills'])
        self.assertEqual(missing['changes'],[])
        locks=json.loads((ROOT/'config/skills-lock.json').read_text(encoding='utf-8'))
        for item in locks:
            source=ROOT/'.agents/skills'/item['name'];target=self.factory/'.agents/skills'/item['name']
            if not target.exists():shutil.copytree(source,target)
        sys.path.insert(0,str(ROOT/'scripts'))
        from doctor import inspect_environment
        environment=inspect_environment()
        modules=Path(environment['node']['packages']['playwright']['path']).parents[1]
        runtime=self.factory/'config/runtime-paths.json'
        runtime.write_text(json.dumps({'bundled_node_modules':str(modules),'browser':'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'}),encoding='utf-8')
        check=subprocess.run([sys.executable,str(bootstrap),'check','--root',str(self.factory)],capture_output=True,text=True,encoding='utf-8',timeout=45)
        self.assertEqual(check.returncode,0,check.stdout+check.stderr)
        ready=json.loads(check.stdout);self.assertEqual(ready['status'],'ready');self.assertEqual(ready['workbuddy_ui'],'not_verified')
        lab=self.factory/'tests/e2e/output/s11-lab';lab.parent.mkdir(parents=True,exist_ok=True)
        subprocess.run([environment['node']['executable'],'-e',"require('node:fs').symlinkSync(process.argv[1],process.argv[2],'junction')",str(ROOT/'tests/e2e/output/s11-lab'),str(lab)],check=True,capture_output=True,timeout=10)
        (OUTPUT/'isolated-environment.json').write_text(json.dumps({'missing_before':missing,'ready_after':ready,
             'isolation':'fresh extraction and configuration; existing reviewed Skill files copied and existing runtime libraries reused; no download or global change',
             'workbuddy_ui':'not_run'},ensure_ascii=False,indent=2),encoding='utf-8')
        print('Isolated source and dependencies ready; starting serial full regression.',flush=True)

    def test_04_complete_software_regression_in_extracted_directory(self):
        suites=['environment','catalog','workflow','guidance','gallery','authoring','native','native_edit','localization','fit','slidev']
        results=[]
        for suite in suites:
            started=time.monotonic()
            command=[sys.executable,'-X','utf8',str(self.factory/f'tests/e2e/test_{suite}.py')]
            process=subprocess.run(command,cwd=self.factory,capture_output=True,timeout=360,
                                   env={**os.environ,'PPT_FACTORY_E2E_POWERPOINT':'1'})
            log=OUTPUT/(suite+'.log');log.write_bytes(process.stdout+b'\n'+process.stderr)
            result={'suite':suite,'command':command,'exit_code':process.returncode,'seconds':round(time.monotonic()-started,3),'log':str(log),'working_directory':str(self.factory)}
            results.append(result)
            (OUTPUT/'regression.json').write_text(json.dumps({'stage':'S12','host':'isolated_directory_cli_not_workbuddy','results':results},ensure_ascii=False,indent=2),encoding='utf-8')
            print(suite,process.returncode,result['seconds'],flush=True)
            self.assertEqual(process.returncode,0,log.read_text(encoding='utf-8',errors='replace')[-5000:])
            self.assertNotIn(b'skipped=',process.stderr)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(WorkBuddyPackageJourney))
    (OUTPUT/'result.json').write_text(json.dumps({'stage':'S12','passed':result.wasSuccessful(),'tests':result.testsRun,'workbuddy_ui':'not_run','output':str(OUTPUT)},ensure_ascii=False,indent=2),encoding='utf-8')
    print(OUTPUT)
    raise SystemExit(0 if result.wasSuccessful() else 1)
