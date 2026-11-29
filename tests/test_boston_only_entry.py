"""İzole dal: eski yola sessiz dönüş yok; Boston kilidi değişmemeli."""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'motor'))
import boston206


class BostonOnlyEntryTests(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / 'motor/uret.py'), *args],
                              cwd=ROOT, capture_output=True, text=True)

    def test_locked_version_intact(self):
        self.assertEqual(boston206.verify_template_lock()['version'], 'boston-v1-206.2')

    def test_topic_does_not_call_old_pipeline(self):
        result = self.cli('--konu', 'Voynich Yazması: 600 yıllık okunamayan kitap', '--kuru')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Eski üretim hattı devre dışı', result.stderr)
        self.assertNotIn('Şablon v2 aktif', result.stdout)

    def test_no_silent_topic_ignored_when_boston_bundle_selected(self):
        result = self.cli('--konu', 'Voynich', '--boston-bundle', '/not-a-bundle',
                          '--boston-output', '/not-created')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('konu paket içinde olmalı', result.stderr)

    def test_boston_handoff_still_available(self):
        result = self.cli('--boston-bundle', '/nonexistent-boston-bundle',
                          '--boston-output', '/nonexistent-boston-output')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Use a new output directory', result.stderr)
        self.assertNotIn('Eski üretim hattı devre dışı', result.stderr)

if __name__ == '__main__':
    unittest.main()
