import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('prepare',ROOT/'deploy/m04/prepare.py')
prepare=importlib.util.module_from_spec(spec);spec.loader.exec_module(prepare)
class DeploymentTests(unittest.TestCase):
    def test_new_directory_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'prepared'; manifest=prepare.prepare(target)
            self.assertGreater(len(manifest),8)
            before=(target/'hostapd.conf').read_bytes()
            with self.assertRaises(ValueError):prepare.prepare(target)
            self.assertEqual(before,(target/'hostapd.conf').read_bytes())
            (Path(tmp)/'alias').symlink_to(target,target_is_directory=True)
            with self.assertRaises(ValueError):prepare.prepare(Path(tmp)/'alias'/'new')
    def test_templates_and_shell_syntax(self):
        templates=ROOT/'deploy/m04/templates'
        subprocess.run(['sh','-n',str(templates/'create-ap.sh')],check=True)
        mqtt=(templates/'mosquitto.conf').read_text()
        for line in ['listener 1883 192.168.50.1','listener 1883 127.0.0.1','allow_anonymous false','retain_available false']:
            self.assertIn(line,mqtt)
        self.assertNotIn('0.0.0.0',mqtt)
        self.assertFalse(any(line.strip().startswith('local ') for line in (templates/'chrony.conf').read_text().splitlines()))
