"""Public source cache records failures and never installs, extracts or executes archives."""
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('source_sync',ROOT/'scripts/catalog/source_sync.py')
sync=importlib.util.module_from_spec(spec);spec.loader.exec_module(sync)


class SourceSync(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'projects');self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name)

    def test_registered_source_download_readback_and_existing_cache_protected(self):
        with patch.object(sync,'build_opener') as opener:
            opener.return_value.open.return_value=io.BytesIO(b'opaque-unexecuted-source')
            result=sync.cache('minimal-elegant',self.base/'new')
            self.assertEqual(result['bytes'],len(b'opaque-unexecuted-source'))
            self.assertFalse(result['executed']);self.assertFalse(result['installed']);self.assertFalse(result['gallery_admission'])
            self.assertEqual(json.loads((self.base/'new/download.json').read_bytes()),result)
            with self.assertRaises(ValueError):sync.cache('minimal-elegant',self.base/'new')
            self.assertEqual(opener.call_count,1)

    def test_network_failure_is_not_ready_and_unknown_source_never_calls_network(self):
        with patch.object(sync,'build_opener') as opener:
            with self.assertRaises(ValueError):sync.cache('unknown',self.base/'unknown')
            opener.assert_not_called()
            opener.return_value.open.side_effect=TimeoutError('public network timeout')
            result=sync.cache('minimal-elegant',self.base/'failure')
            self.assertEqual(result['status'],'failed');self.assertEqual(result['error_type'],'TimeoutError')
            self.assertFalse((self.base/'failure/source.zip').exists())

    def test_redirects_cannot_escape_public_archive_hosts(self):
        for url in ['http://codeload.github.com/source','https://127.0.0.1/private','https://example.test/source','https://user:secret@codeload.github.com/source']:
            with self.assertRaises(ValueError):sync.PublicRedirect().redirect_request(None,None,302,'',{},url)


if __name__=='__main__':unittest.main()
