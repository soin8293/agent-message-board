from pathlib import Path
import tempfile
import unittest
import zipfile

from scripts.check_docs import check, scan_text


class DocsTests(unittest.TestCase):
    def test_repo_links_and_private_data(self):
        self.assertEqual(check(Path(__file__).resolve().parents[1]), [])

    def test_broken_link_is_found(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'README.md').write_text('[lost](missing.md)', encoding='utf-8')
            self.assertTrue(any('missing local link' in issue for issue in check(root)))

    def test_release_key_is_found(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            release = root / 'assets'; release.mkdir()
            with zipfile.ZipFile(release / 'bad.zip', 'w') as archive:
                archive.writestr('hidden.key', 'fake test data')
            self.assertTrue(any('key file' in issue for issue in check(root, release)))

    def test_user_path_is_found(self):
        path = '/Us' + 'ers/example/private/file'
        self.assertTrue(scan_text('sample.md', path.encode()))


if __name__ == '__main__':
    unittest.main()
