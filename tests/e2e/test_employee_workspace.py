"""Explicit fixed ZIP -> new workspace, without installing or touching an installed Skill."""
import hashlib,importlib.util,json,stat,subprocess,sys,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
from zipfile import ZipFile,ZipInfo
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('workspace_tool',ROOT/'packaging/workbuddy/employee_workspace.py');tool=importlib.util.module_from_spec(spec);spec.loader.exec_module(tool)

class EmployeeWorkspace(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='test-employee-workspace-',dir=ROOT/'projects');self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name)
        self.payload={'SKILL.md':b'entry','README.md':b'instructions',
          'factory/config/delivery-status.json':b'{"fixture":true}',
          'factory/scripts/doctor.py':b'raise RuntimeError("do not run while creating")',
          'factory/packaging/workbuddy/bootstrap.py':b'raise RuntimeError("no installation")',
          'factory/packaging/workbuddy/employee_workspace.py':b'fixture',
          'factory/scripts/workflow/state.py':b'fixture'}
        self.manifest={'schema_version':1,'source_commit':'a'*40,'release_status':'source_locked','candidate_overlays':{},'files':{n:hashlib.sha256(b).hexdigest() for n,b in self.payload.items()}}
        self.package=self.base/'tool.zip';self.make_zip()
    def make_zip(self):
        with ZipFile(self.package,'w') as archive:
            for n,b in self.payload.items():archive.writestr(n,b)
            archive.writestr('MANIFEST.json',json.dumps(self.manifest))
        self.sha=tool.sha(self.package)
    def test_real_cli_without_site_packages_creates_exact_copy_and_explicit_root(self):
        output=self.base/'new-workspace'
        run=subprocess.run([sys.executable,'-S',str(ROOT/'packaging/workbuddy/employee_workspace.py'),'create','--package',str(self.package),'--expected-sha256',self.sha,'--output',str(output)],capture_output=True,text=True,encoding='utf-8',timeout=20)
        self.assertEqual(run.returncode,0,run.stdout+run.stderr);report=json.loads(run.stdout)
        self.assertEqual(report['status'],'created_not_environment_ready');self.assertFalse(report['installation_performed'])
        self.assertEqual(Path(report['execution_root']),output/'factory')
        self.assertEqual((output/'factory/scripts/doctor.py').read_bytes(),self.payload['factory/scripts/doctor.py'])
        self.assertTrue((output/'factory/projects').is_dir());self.assertFalse((output/'factory/.venv').exists())
    def test_wrong_hash_and_existing_output_preserve_everything(self):
        with self.assertRaises(ValueError):tool.create(self.package,'0'*64,self.base/'wrong')
        self.assertFalse((self.base/'wrong').exists())
        output=self.base/'existing';output.mkdir();(output/'user.txt').write_bytes(b'keep')
        with self.assertRaises(FileExistsError):tool.create(self.package,self.sha,output)
        self.assertEqual((output/'user.txt').read_bytes(),b'keep')
    def test_old_package_or_worktree_overlay_refused(self):
        self.manifest['release_status']='candidate';self.make_zip()
        with self.assertRaisesRegex(ValueError,'fixed source'):tool.create(self.package,self.sha,self.base/'candidate')
        self.manifest['release_status']='source_locked';del self.payload['factory/config/delivery-status.json'];del self.manifest['files']['factory/config/delivery-status.json'];self.make_zip()
        with self.assertRaisesRegex(ValueError,'too old'):tool.create(self.package,self.sha,self.base/'old')
    def test_symlink_archive_and_private_members_refused_before_output(self):
        item=ZipInfo('factory/scripts/link.py');item.create_system=3;item.external_attr=(stat.S_IFLNK|0o777)<<16
        with ZipFile(self.package,'a') as archive:archive.writestr(item,'../outside')
        with self.assertRaisesRegex(ValueError,'Linked'):tool.create(self.package,tool.sha(self.package),self.base/'linked')
        self.make_zip();self.payload['factory/projects/private.txt']=b'private';self.manifest['files']['factory/projects/private.txt']=hashlib.sha256(b'private').hexdigest();self.make_zip()
        with self.assertRaises(ValueError):tool.create(self.package,self.sha,self.base/'private')
    def test_install_plan_is_explicit_and_does_not_execute(self):
        output=self.base/'workspace';tool.create(self.package,self.sha,output);before={p.relative_to(output).as_posix():tool.sha(p) for p in output.rglob('*') if p.is_file()}
        plan=tool.plan(output,sys.executable)
        self.assertEqual(plan['status'],'approval_required_not_executed');self.assertEqual(len(plan['commands']),3);self.assertFalse(plan['global_changes'])
        self.assertEqual(before,{p.relative_to(output).as_posix():tool.sha(p) for p in output.rglob('*') if p.is_file()})
    def test_integrity_drift_prevents_executing_check(self):
        output=self.base/'workspace';tool.create(self.package,self.sha,output)
        (output/'factory/scripts/doctor.py').write_bytes(b'changed')
        result=tool.inspect(output)
        self.assertEqual(result['status'],'incomplete');self.assertEqual(result['changes'],[])
    def test_runtime_binding_preserves_old_bindings_and_installs_nothing(self):
        output=self.base/'workspace';tool.create(self.package,self.sha,output);modules=self.base/'modules';modules.mkdir()
        with patch.object(tool,'inspect',return_value={'status':'ready','source_commit':'a'*40}):
            result=tool.bind(output,sys.executable,modules)
        self.assertFalse(result['runtime']['installation_performed'])
        self.assertEqual(json.loads((output/'factory/config/runtime-paths.json').read_bytes())['bundled_node_modules'],str(modules))
        with self.assertRaises(FileExistsError):tool.bind(output,sys.executable,modules)
    def test_unready_existing_runtime_cannot_be_bound(self):
        output=self.base/'workspace';tool.create(self.package,self.sha,output);modules=self.base/'modules';modules.mkdir()
        with patch.object(tool,'inspect',return_value={'status':'incomplete'}),self.assertRaises(ValueError):
            tool.bind(output,sys.executable,modules)
        self.assertFalse((output/'factory/config/runtime-paths.json').exists())

if __name__=='__main__':unittest.main()
