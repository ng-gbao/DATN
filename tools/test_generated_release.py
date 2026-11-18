import importlib.util
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class ReleaseGenerationTests(unittest.TestCase):
    def load(self,name):
        spec=importlib.util.spec_from_file_location(name,ROOT/'tools'/f'{name}.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        return module
    def test_node_registry_is_current(self):
        self.assertEqual((ROOT/'Node/include/telemetry_fields.h').read_text(),self.load('generate_node_contract').generated())
    def test_dashboard_generation_is_current(self):
        import json
        self.assertEqual(json.loads((ROOT/'Server/grafana/dashboards/m04.json').read_text()),self.load('generate_m04_dashboard').generated())
    def test_public_dependency_cache_cannot_contain_private_builds(self):
        workflow=(ROOT/'.github/workflows/node-ci.yml').read_text()
        cache=workflow.split('name: Cache public PlatformIO dependencies only',1)[1].split('name: Install pinned',1)[0]
        self.assertNotIn('Node/.pio/build',cache)
        self.assertNotIn('secrets.h',cache)
        self.assertIn('~/.platformio/packages',cache)
