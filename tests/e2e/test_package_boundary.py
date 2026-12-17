from pathlib import Path
import importlib.util,unittest,json
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('builder',ROOT/'packaging/workbuddy/build.py');b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
class PackageBoundary(unittest.TestCase):
    def test_exact_help_docs_allowed_private_and_unreviewed_docs_rejected(self):
        for name in ['docs/workbuddy-first-release.md','docs/2.0-joint-delivery.md','docs/2.0-metric-localization.md','docs/workbuddy-receiver-runbook.md','docs/employee-local-edition.md']:self.assertTrue(b.public(name))
        for name in ['docs/install-manifest.json','docs/USER_GUIDE.md','projects/private/data.json','config/runtime-paths.json','docs/../../private.key']:self.assertFalse(b.public(name))
    def test_new_routes_resolve_to_real_local_modules(self):
        routes=json.loads((ROOT/'packaging/workbuddy/routes.json').read_bytes())['routes']
        self.assertTrue((ROOT/routes['metric_html_and_joint']).is_file());self.assertTrue((ROOT/routes['metric_content_localization']).is_file())
        for name in ['recovery_check','installation_integrity','employee_portal_build']:
            self.assertTrue((ROOT/routes[name]).is_file());self.assertTrue(b.public(routes[name]))
if __name__=='__main__':unittest.main()
