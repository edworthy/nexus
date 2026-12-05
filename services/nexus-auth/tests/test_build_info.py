"""Package-query fixtures; never install or alter packages."""
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import nexus_build_info as build


def result(stdout='', code=0):
    return subprocess.CompletedProcess([], code, stdout, '')


class InstalledBuildTests(unittest.TestCase):
    def test_suite_version_is_observed_not_constant(self):
        run = Mock(return_value=result('install ok installed\t0.1.0~alpha3-42\n'))
        self.assertEqual(build.report(run), {'status': 'installed', 'source': 'dpkg_database', 'package': 'nexus-suite', 'version': '0.1.0~alpha3-42'})
        self.assertEqual(run.call_args.args[0], ['/usr/bin/dpkg-query', '-W', '-f=${Status}\t${Version}\n', 'nexus-suite'])
        self.assertEqual(run.call_count, 1)

    def test_split_glass_package_fallback(self):
        run = Mock(side_effect=[result(code=1), result('hold ok installed\t0.1.0-14\n')])
        self.assertEqual(build.report(run)['package'], 'nexus-web')
        self.assertEqual(run.call_count, 2)

    def test_unpacked_or_removed_not_reported(self):
        for state in ('install ok unpacked', 'deinstall ok config-files', 'install reinstreq installed'):
            run = Mock(return_value=result(state + '\t0.1.0~alpha3-23\n'))
            self.assertEqual(build.report(run)['status'], 'unavailable')

    def test_malformed_version_or_output_not_reported(self):
        for raw in ('', '0.1.0~alpha3-23', 'install ok installed\t<bad>\n', 'install ok installed\t1\nextra', 'install ok installed\t1\t2'):
            self.assertIsNone(build.report(Mock(return_value=result(raw)))['version'])

    def test_timeout_never_fabricates_build(self):
        run = Mock(side_effect=subprocess.TimeoutExpired('dpkg-query', 1))
        self.assertEqual(build.report(run), {'status': 'unavailable', 'source': 'dpkg_database', 'package': None, 'version': None})

    def test_arbitrary_package_not_accepted(self):
        run = Mock()
        with self.assertRaises(ValueError):
            build.installed_version('bash', run)
        run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
