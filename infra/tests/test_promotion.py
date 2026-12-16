import importlib.util
from pathlib import Path
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))


class PromotionTests(unittest.TestCase):
    def test_only_accepted_protocol_on_main_opens_gate(self):
        from promotion import accepted_run
        good = 'Entscheid: freigegeben\nStaging-Run: 1234'
        self.assertEqual(accepted_run(good), '1234')
        for bad in ['', good.replace('freigegeben', 'abgelehnt'), good + '\nEntscheid: abgelehnt',
                    good.replace('1234', 'x'), good + '\nStaging-Run: 45']:
            with self.assertRaises(ValueError):
                accepted_run(bad)

    def test_hotfix_ignores_unreleased_frontend_on_staging(self):
        from unittest.mock import patch
        import promotion as p
        with patch.object(p, 'release', return_value=('sha', {}, 'v1.8.0')), \
                patch.object(p.planner, 'classify_between', return_value={'backend': True, 'frontend': False}):
            actual = p.staging_versions('v1.8.1', {'backend': '1.8.0', 'frontend': '1.10.0'})
            self.assertEqual(actual, {'backend': '1.8.1', 'frontend': '1.8.0'})

    def test_partial_and_skipped_versions_use_actual_target(self):
        import promotion as p
        self.assertTrue(hasattr(p, 'selection'))
        running = dict(backend='1.0.0', frontend='1.1.0')
        self.assertEqual(p.selection(running, dict(backend='1.2.0', frontend='1.1.0')), 'backend')
        self.assertEqual(p.selection(running, dict(backend='1.2.0', frontend='1.2.0')), 'both')
        self.assertEqual(p.selection(running, running), 'none')
        with self.assertRaises(ValueError):
            p.selection({'backend': '1.0.0'}, running)

    def test_reject_wrong_report_target_or_digest(self):
        import promotion as p
        self.assertTrue(hasattr(p, 'check_report'))
        report = dict(environment='staging', tag='v1.2.0', status='passed', run='1234', assets={'x': 'a'})
        p.check_report(report, 'v1.2.0', '1234', {'x': 'a'})
        for key, value in dict(environment='prod', tag='v1.2.1', status='failed', run='12', assets={'x':'b'}).items():
            with self.assertRaises(ValueError):
                p.check_report({**report, key: value}, 'v1.2.0', '1234', {'x': 'a'})
    def test_pre_activation_pins_cover_the_whole_pair(self):
        import promotion as p
        host = p.module(SCRIPTS / 'deploy-release.py')
        self.assertTrue(hasattr(host, 'verify_pins'))
        assets = {'a.jar': '1'*64, 'b.zip': '2'*64, 'runtime.zip': '3'*64}
        host.verify_pins(assets, assets)
        for bad in [{}, {'a.jar': '1'*64}, {**assets, 'b.zip': '0'*64}]:
            with self.assertRaises(ValueError):
                host.verify_pins(assets, bad)
    def test_hotfix_excludes_main_and_operational_changes(self):
        import promotion as p
        self.assertTrue(hasattr(p, 'check_hotfix'))
        files = ['build.gradle', 'CHANGELOG.md', 'src/test/Foo.java', 'src/main/Foo.java']
        p.check_hotfix('v1.8.0', 'v1.8.1', files)
        for tag, paths in [('v1.8.2', files), ('v1.8.1', files[:-2]),
                           ('v1.8.1', files + ['.github/workflows/deploy.yml'])]:
            with self.assertRaises(ValueError):
                p.check_hotfix('v1.8.0', tag, paths)
