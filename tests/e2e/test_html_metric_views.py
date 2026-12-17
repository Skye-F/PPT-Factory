import json,re,sys,tempfile,unittest,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(ROOT/'tests/e2e'))
from html_reports.metric_views import build,render,engine_digest
from test_html_metrics import fixture

class MetricViews(unittest.TestCase):
    def test_all_three_views_preserve_data_semantics_and_source(self):
        for kind in ('deck','analysis','report'):
            text=render(fixture('ratio'),kind,source_sha256='a'*64)
            payload=json.loads(re.search(r'const PAYLOAD=(.*?),D=PAYLOAD.data',text).group(1))
            self.assertEqual(payload['data'],fixture('ratio'));self.assertEqual(payload['analysis']['summary']['weighted_percent'],'83.33')
            self.assertEqual(payload['provenance']['source_sha256'],'a'*64)
            self.assertIn('BigInt',text);self.assertIn('operations-metrics-html',text)

    def test_script_looking_labels_and_placeholder_text_remain_literal(self):
        data=fixture();data['title']='</script><script>alert(1)</script>';data['metric']['basis']='__SCRIPT__ <img src=x onerror=alert(1)>'
        text=render(data,'report');self.assertNotIn('</script><script>alert(1)',text);self.assertIn('\\u003c/script>',text)
        self.assertEqual(text.count('<script>'),1);self.assertIn('__SCRIPT__ \\u003cimg',text)

    def test_real_candidate_files_and_manifest_read_back_without_clobber(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'projects',prefix='test-metric-views-') as folder:
            folder=Path(folder);source=folder/'data.json';source.write_text(json.dumps(fixture('ratio')),encoding='utf-8')
            result=build(source,folder/'views',synthetic=True,design={'palette':'forest-sand'})
            self.assertEqual(result['engine_sha256'],engine_digest());self.assertFalse(result['approval'])
            for file in result['files']:self.assertEqual(hashlib.sha256((folder/'views'/file['path']).read_bytes()).hexdigest(),file['sha256'])
            self.assertEqual(json.loads((folder/'views/manifest.json').read_text(encoding='utf-8')),result)
            with self.assertRaises(FileExistsError):build(source,folder/'views')

    def test_unsupported_layout_and_unknown_confirmed_fields_fail_before_output(self):
        data=fixture();data['brand']='must preserve'
        with self.assertRaises(ValueError):render(data,'deck')
        data=fixture();data['title']='长'*49
        with self.assertRaisesRegex(ValueError,'48'):render(data,'deck')
        with self.assertRaises(ValueError):render(fixture(),'unknown')

if __name__=='__main__':unittest.main()
