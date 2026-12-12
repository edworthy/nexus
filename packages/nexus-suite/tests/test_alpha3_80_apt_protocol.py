"""Real APT protocol-3 regression, with synthetic state and a hard stop before dpkg.

No network, host package database, maintainer scripts or service changes. Run as
an ordinary build user or in a disposable Debian 13 environment.
"""
from pathlib import Path
import os
import shlex
import shutil
import subprocess
import tempfile
import unittest

from test_alpha3_79_maintenance import m


@unittest.skipUnless(shutil.which('apt-get') and shutil.which('dpkg-deb'), 'APT tools required')
class AptProtocolTests(unittest.TestCase):
    def test_real_install_upgrade_remove_and_pending_configure(self):
        with tempfile.TemporaryDirectory(prefix='nexus-apt-qa-') as temp:
            root = Path(temp)
            root.chmod(0o755)
            for name in ('etc/apt/apt.conf.d', 'etc/apt/sources.list.d', 'etc/apt/preferences.d',
                         'state/lists/partial', 'cache/archives/partial', 'log', 'pkg/DEBIAN'):
                (root / name).mkdir(parents=True)
            (root / 'etc/apt/sources.list').touch()
            status = root / 'state/status'
            native = subprocess.check_output(['dpkg', '--print-architecture'], text=True).strip()
            package = root / 'nexus-probe_2.0-1_all.deb'
            (root / 'pkg/DEBIAN/control').write_text(
                'Package: nexus-probe\nVersion: 2.0-1\nArchitecture: all\n'
                'Maintainer: Nexus test <test@example.invalid>\nDescription: Synthetic APT fixture\n')
            subprocess.run(['dpkg-deb', '--root-owner-group', '--build', str(root / 'pkg'), str(package)],
                           check=True, capture_output=True, timeout=20)
            hook, guard, captured = root / 'capture', root / 'dpkg-guard', root / 'hook.txt'
            hook.write_text('#!/bin/sh\ncat > ' + shlex.quote(str(captured)) +
                            '\nprintf "%s\\n" "$APT_HOOK_INFO_FD" > ' + shlex.quote(str(root / 'fd.txt')) + '\nexit 91\n')
            guard.write_text('#!/bin/sh\ncase "$1" in --print-architecture|--print-foreign-architectures|--assert-*|--version) '
                             'exec /usr/bin/dpkg "$@" ;; esac\nprintf "Blocked dpkg call: %s\\n" "$*" >&2\nexit 92\n')
            hook.chmod(0o755); guard.chmod(0o755)
            config = root / 'apt.conf'
            config.write_text(f'Dir::Etc "{root}/etc/apt";\nDir::State "{root}/state";\n'
                              f'Dir::State::status "{status}";\nDir::Cache "{root}/cache";\n'
                              f'Dir::Log "{root}/log";\nDir::Bin::dpkg "{guard}";\n'
                              f'APT::Architecture "{native}";\nAPT::Get::List-Cleanup "false";\n')
            env = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C', 'APT_CONFIG': str(config),
                   'HOME': str(root), 'DEBIAN_FRONTEND': 'noninteractive'}
            base = ['apt-get', '--no-install-recommends', '-o', 'DPkg::Lock::Timeout=0',
                    '-o', 'DPkg::ConfigurePending=false']
            def installed(name, version, arch, state='installed'):
                return (f'Package: {name}\nStatus: install ok {state}\nPriority: optional\nSection: misc\n'
                        f'Installed-Size: 1\nMaintainer: Nexus test <test@example.invalid>\nArchitecture: {arch}\n'
                        f'Version: {version}\nDescription: Synthetic fixture\n\n')
            cases = [('install', '', ['install', str(package)]),
                     ('upgrade', installed('nexus-probe', '1.0-1', 'all'), ['install', str(package)]),
                     ('remove', installed('nexus-unused', '1.0-1', native), ['remove', 'nexus-unused']),
                     ('configure', installed('nexus-probe', '1.0-1', 'all', 'unpacked'), ['-f', 'install'])]
            for label, before, operation in cases:
                with self.subTest(operation=label):
                    status.write_text(before)
                    captured.unlink(missing_ok=True)
                    simulation = subprocess.check_output([*base, '-s', *operation], env=env, text=True, timeout=30)
                    rows = m.parse_simulation(simulation, native)
                    for row in rows:
                        if row['action'] == 'remove':
                            row['arch'] = native
                    self.assertTrue(rows)
                    run = subprocess.run([*base, '--assume-yes', '-o', 'DPkg::Pre-Install-Pkgs::=' + str(hook),
                                          '-o', f'DPkg::Tools::options::{hook}::Version=3',
                                          '-o', f'DPkg::Tools::options::{hook}::InfoFD=0', *operation],
                                         env=env, capture_output=True, text=True, timeout=30)
                    self.assertNotEqual(run.returncode, 0)
                    self.assertIn('error code (91)', run.stderr)
                    self.assertEqual((root / 'fd.txt').read_text().strip(), '0')
                    self.assertEqual(status.read_text(), before)
                    self.assertNotIn('Blocked dpkg call', run.stderr)
                    raw = captured.read_text()
                    m.validate_hook(raw, {'rows': rows, 'native': native})
                    with self.assertRaises(m.Refused):
                        m.validate_hook(raw.replace('VERSION 3', 'VERSION 2', 1), {'rows': rows, 'native': native})


if __name__ == '__main__':
    unittest.main()
