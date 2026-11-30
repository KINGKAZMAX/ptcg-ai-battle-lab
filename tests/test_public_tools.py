import importlib.util
import random
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


assets = module('official_assets', ROOT / 'tools/official_assets.py')
baseline = module('random_baseline', ROOT / 'source/project/agent/random_baseline.py')


class PublicToolsTests(unittest.TestCase):
    def test_zip_traversal_rejected_before_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            archive = p / 'bad.zip'
            with zipfile.ZipFile(archive, 'w') as zf:
                zf.writestr('safe.txt', 'valid')
                zf.writestr('../private.txt', 'invalid')
            with self.assertRaises(ValueError):
                assets.extract_safe(archive, p / 'out')
            self.assertFalse((p / 'private.txt').exists())
            self.assertFalse((p / 'out/safe.txt').exists())

    def test_random_baseline_matches_historical_sampling(self):
        for size in range(1, 10):
            for count in range(size + 1):
                obs = {'select': {'option': list(range(size)), 'minCount': count, 'maxCount': count}}
                random.seed(71)
                expected = random.sample(list(range(size)), count)
                random.seed(71)
                self.assertEqual(baseline.random_agent(obs), expected)

    def test_nested_engine_discovery_with_synthetic_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            cg = p / 'download/nested/sample_submission/cg'
            cg.mkdir(parents=True)
            (cg / 'api.py').write_text('# synthetic test; not official engine', encoding='utf-8')
            # The installer uses ROOT for its receipt paths, so supply a tiny temporary root.
            original = assets.ROOT
            assets.ROOT = p
            try:
                result = assets.install_engine(p / 'download', p / 'project')
                self.assertFalse(result['card_csv_found'])
                self.assertTrue((p / result['cg'] / 'api.py').exists())
            finally:
                assets.ROOT = original


if __name__ == '__main__':
    unittest.main()
