"""Exact dependency allowlist, without broadening private template publication."""
import hashlib,importlib.util,json,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('asset_package_builder',ROOT/'packaging/workbuddy/build.py');builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
class AssetPackagePolicy(unittest.TestCase):
    def test_public_design_dependencies_exist_and_are_allowed(self):
        for name in builder.PUBLIC_DESIGN:
            self.assertTrue((ROOT/name).is_file(),name);self.assertTrue(builder.public(name),name)
    def test_arbitrary_templates_and_private_records_are_not_allowed(self):
        for name in ['examples/private.pptx','examples/modular-ui/showcase/other.pptx','design-systems/private.json','projects/library/index.json','templates/user.pptx','config/runtime-paths.json','../outside','scripts/.env']:
            self.assertFalse(builder.public(name),name)
    def test_self_authored_media_provenance_matches(self):
        directory=ROOT/'examples/modular-ui/assets';p=json.loads((directory/'provenance.json').read_bytes())
        for name,wanted in p['files'].items():self.assertEqual(hashlib.sha256((directory/name).read_bytes()).hexdigest(),wanted)
    def test_optional_routes_and_docs_are_in_the_public_closure(self):
        routes=json.loads((ROOT/'packaging/workbuddy/routes.json').read_bytes())['routes']
        for key in ['private_asset_library','private_asset_gallery','design_profile','automatic_component_plan']:
            self.assertTrue(builder.public(routes[key]));self.assertTrue((ROOT/routes[key]).is_file())
        for name in ['docs/2.0-assets.md','docs/2.0-design-profile.md']:self.assertTrue(builder.public(name))
if __name__=='__main__':unittest.main()
