"""Offline verification of Nexus Trixie ISO pipeline (does not build an ISO)."""
import hashlib
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
BUILDER = ROOT / "installer/build-iso.sh"


class InstallerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="nexus-installer-test-")
        cls.base = pathlib.Path(cls.tmp.name)
        cls.env = os.environ.copy()
        cls.env["NEXUS_WORKDIR"] = str(cls.base / "workspace")
        subprocess.run([str(BUILDER), "--prepare"], env=cls.env, check=True, capture_output=True, text=True)
        cls.work = cls.base / "workspace"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_local_packages_built(self):
        for name in ["nexus-recovery_0.1.0-3_all.deb", "nexus-welcome_0.1.0-1_all.deb"]:
            self.assertTrue((self.work / "dist" / name).is_file(), name)
            self.assertTrue((self.work / "live/config/packages.chroot" / name).is_file(), name)

    def test_debian_control_metadata(self):
        for name, debian_revision in [("nexus-recovery", "0.1.0-3"), ("nexus-welcome", "0.1.0-1")]:
            result = subprocess.run(
                ["dpkg-deb", "-f", str(self.work / "dist" / (name + "_" + debian_revision + "_all.deb"))],
                check=True, capture_output=True, text=True,
            )
            self.assertIn("Package: " + name, result.stdout)
            self.assertIn("Architecture: all", result.stdout)
        control = subprocess.check_output(
            ["dpkg-deb", "-f", str(self.work / "dist/nexus-welcome_0.1.0-1_all.deb")], text=True
        )
        self.assertIn("Depends: xdg-utils, bash", control)

    def test_debian_baseline(self):
        metadata = (self.work / "live/config/includes.chroot/etc/nexus-release").read_text()
        self.assertIn('DEBIAN_BASELINE="13.8.0"', metadata)
        self.assertIn('DEBIAN_CODENAME="trixie"', metadata)

    def test_installer_and_gnome_listed(self):
        packages = (self.work / "live/config/package-lists/desktop.list.chroot").read_text().splitlines()
        for expected in ["gdm3", "gnome-session", "gnome-shell", "gnome-control-center",
                         "gnome-terminal", "nautilus", "firefox-esr", "calamares-settings-debian",
                         "live-boot", "live-config", "network-manager"]:
            self.assertIn(expected, packages)
        for unwanted in ["task-gnome-desktop", "gnome-core", "gnome", "libreoffice",
                         "epiphany-browser", "chromium", "nodejs", "npm"]:
            self.assertNotIn(unwanted, packages)

    def test_firmware_area_listed(self):
        src = BUILDER.read_text()
        self.assertIn("main non-free-firmware", src)
        packages = (self.work / "live/config/package-lists/firmware.list.chroot").read_text()
        self.assertIn("firmware-iwlwifi", packages)

    def test_first_login_launcher_packaged(self):
        package = str(self.work / "dist/nexus-welcome_0.1.0-1_all.deb")
        listing = subprocess.check_output(["dpkg-deb", "-c", package], text=True)
        for path in ["./usr/bin/nexus-welcome", "./etc/xdg/autostart/nexus-welcome.desktop", "./usr/share/nexus/welcome/index.html"]:
            self.assertIn(path, listing)

    def test_welcome_launcher_is_user_scoped_and_one_time(self):
        import io
        import tarfile
        package = str(self.work / "dist/nexus-welcome_0.1.0-1_all.deb")
        data = subprocess.check_output(["dpkg-deb", "--fsys-tarfile", package])
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
            contents = tar.extractfile("./usr/bin/nexus-welcome").read().decode()
        self.assertIn("XDG_STATE_HOME", contents)
        self.assertIn("welcome-shown", contents)
        self.assertIn("boot=live", contents)
        self.assertIn("xdg-open", contents)
        self.assertNotIn("sudo ", contents)

    def test_welcome_page_labels_unimplemented_modules(self):
        import io
        import tarfile
        package = str(self.work / "dist/nexus-welcome_0.1.0-1_all.deb")
        data = subprocess.check_output(["dpkg-deb", "--fsys-tarfile", package])
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
            html = tar.extractfile("./usr/share/nexus/welcome/index.html").read().decode()
        self.assertIn("Debian 13.8", html)
        self.assertIn("pre-alpha", html)
        self.assertIn("UrBackup", html)
        self.assertIn("not connected", html)
        self.assertIn("http://127.0.0.1:8765/", html)

    def test_loopback_admin_only(self):
        package = str(self.work / "dist/nexus-recovery_0.1.0-3_all.deb")
        config = subprocess.check_output(["dpkg-deb", "--fsys-tarfile", package])
        import io
        import json
        import tarfile
        with tarfile.open(fileobj=io.BytesIO(config), mode="r:") as tar:
            obj = json.load(tar.extractfile("./etc/nexus-recovery/config.json"))
        self.assertEqual(obj["admin_host"], "127.0.0.1")
        self.assertEqual(obj["boot_host"], "127.0.0.1")

    def test_recovery_maintainer_scripts_respect_debian_service_policy(self):
        import io
        import tarfile
        package = str(self.work / "dist/nexus-recovery_0.1.0-3_all.deb")
        data = subprocess.check_output(["dpkg-deb", "--ctrl-tarfile", package])
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
            scripts = {name: archive.extractfile("./" + name).read().decode() for name in ("postinst", "prerm", "postrm")}
        self.assertIn("deb-systemd-helper", scripts["postinst"])
        self.assertIn("deb-systemd-invoke", scripts["postinst"])
        self.assertIn("deb-systemd-invoke", scripts["prerm"])
        self.assertNotIn("systemctl enable --now", scripts["postinst"])
        self.assertNotIn("systemctl disable --now", scripts["prerm"])

    def test_no_disk_or_dhcp_changes_in_nexus_hooks(self):
        for path in [ROOT / "installer/hooks/0950-nexus-enable.hook.chroot", ROOT / "installer/packages/nexus-welcome/build-deb.sh"]:
            text = path.read_text()
            for bad in ["mkfs.ext4", "wipefs --all", "sgdisk --zap-all", "dhcpd -", "parted --script"]:
                self.assertNotIn(bad, text)

    def test_chroot_hook_enables_local_service(self):
        script = self.work / "live/config/hooks/live/0950-nexus-enable.hook.chroot"
        self.assertTrue(script.is_file())
        self.assertIn("systemctl enable nexus-recovery.service", script.read_text())
        self.assertNotIn("systemctl start", script.read_text())

    def test_package_hashes(self):
        sums = (self.work / "dist/SHA256SUMS").read_text().splitlines()
        self.assertEqual(len(sums), 2)
        for line in sums:
            digest, filename = line.split(maxsplit=1)
            path = self.work / "dist" / filename.lstrip("*")
            self.assertEqual(digest, hashlib.sha256(path.read_bytes()).hexdigest())

    def test_no_iso_falsely_reported(self):
        self.assertFalse(list((self.work / "dist").glob("*.iso")))
        self.assertIn("ISO is not built", (self.work / "BUILD-INFO.txt").read_text())

    def test_ubuntu_2604_uses_debian_container(self):
        """No daemon needed: verify argument safety and auto-dispatch with mock Docker."""
        import stat
        with tempfile.TemporaryDirectory(prefix="nexus-ubuntu-dispatch-") as tmp:
            base = pathlib.Path(tmp)
            osv = base / "os-release"
            osv.write_text("ID=ubuntu\nVERSION_CODENAME=resolute\n")
            bindir = base / "bin"
            bindir.mkdir()
            log = base / "docker-calls.log"
            docker = bindir / "docker"
            docker.write_text(
                "#!/bin/sh\n"
                "printf '%s\\n' \"$*\" >> \"$NEXUS_TEST_DOCKER_LOG\"\n"
                "if [ \"$1\" = run ]; then\n"
                "  mkdir -p \"$NEXUS_TEST_WORKSPACE/dist\"\n"
                "  printf test-iso > \"$NEXUS_TEST_WORKSPACE/dist/nexus-13.8.0-gnome-amd64-0.1.0-alpha1.iso\"\n"
                "  cd \"$NEXUS_TEST_WORKSPACE/dist\"\n"
                "  sha256sum nexus-13.8.0-gnome-amd64-0.1.0-alpha1.iso > nexus-13.8.0-gnome-amd64-0.1.0-alpha1.iso.sha256\n"
                "  printf '{\\\"result\\\":\\\"mock_only\\\"}\\n' > nexus-13.8.0-gnome-amd64-0.1.0-alpha1.iso.qa.json\n"
                "fi\n"
                "exit 0\n"
            )
            docker.chmod(docker.stat().st_mode | stat.S_IXUSR)
            workspace = base / "workspace with spaces"
            env = dict(os.environ,
                       NEXUS_OS_RELEASE_FILE=str(osv),
                       NEXUS_TEST_DOCKER_LOG=str(log),
                       NEXUS_TEST_WORKSPACE=str(workspace),
                       NEXUS_WORKDIR=str(workspace),
                       PATH=str(bindir) + os.pathsep + os.environ["PATH"])
            run = subprocess.run([str(BUILDER), "--build"], env=env,
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            calls = log.read_text().splitlines()
            self.assertEqual(len(calls), 3, calls)
            self.assertTrue(calls[0].startswith("info"), calls)
            self.assertTrue(calls[1].startswith("build"), calls)
            self.assertTrue(calls[2].startswith("run"), calls)
            self.assertIn("--privileged", calls[2])
            self.assertIn("target=/nexus-src,readonly", calls[2])
            self.assertIn("target=/nexus-work", calls[2])
            self.assertIn("--build-native", calls[2])
            self.assertIn(str(workspace), calls[2])
            self.assertIn("local/nexus-iso-builder:trixie", calls[2])
            self.assertIn("Debian 13 Docker", run.stdout)

    def test_container_success_without_iso_is_failure(self):
        """Previously the builder printed success when Docker returned 0 but no ISO existed."""
        import stat
        with tempfile.TemporaryDirectory(prefix="nexus-missing-iso-") as tmp:
            base = pathlib.Path(tmp)
            osv = base / "os-release"
            osv.write_text("ID=ubuntu\nVERSION_CODENAME=resolute\n")
            bindir = base / "bin"
            bindir.mkdir()
            docker = bindir / "docker"
            docker.write_text("#!/bin/sh\nexit 0\n")
            docker.chmod(docker.stat().st_mode | stat.S_IXUSR)
            env = dict(os.environ, NEXUS_OS_RELEASE_FILE=str(osv),
                       NEXUS_WORKDIR=str(base / "workspace"),
                       PATH=str(bindir) + os.pathsep + os.environ["PATH"])
            result = subprocess.run([str(BUILDER), "--build"], env=env,
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Docker returned without a complete ISO", result.stderr)

    def test_ubuntu_doctor_and_container_recipe(self):
        with tempfile.TemporaryDirectory(prefix="nexus-ubuntu-doctor-") as tmp:
            osv = pathlib.Path(tmp) / "os-release"
            osv.write_text("ID=ubuntu\nVERSION_CODENAME=resolute\n")
            env = dict(os.environ, NEXUS_OS_RELEASE_FILE=str(osv))
            run = subprocess.run([str(BUILDER), "--doctor"], env=env,
                                 capture_output=True, text=True, check=True)
            self.assertIn("Host: ubuntu:resolute", run.stdout)
            self.assertIn("Docker running Debian 13", run.stdout)
            dockerfile = (ROOT / "installer/container/Dockerfile").read_text()
            self.assertIn("FROM debian:trixie", dockerfile)
            self.assertIn("live-build debootstrap", dockerfile)
            self.assertIn("grub-efi-amd64-bin", dockerfile)
            self.assertIn("isolinux", dockerfile)
            self.assertIn("--build-native", BUILDER.read_text())

    def test_ubuntu_missing_docker_fails_helpfully(self):
        with tempfile.TemporaryDirectory(prefix="nexus-ubuntu-no-docker-") as tmp:
            base = pathlib.Path(tmp)
            osv = base / "os-release"
            osv.write_text("ID=ubuntu\nVERSION_CODENAME=resolute\n")
            env = dict(os.environ, NEXUS_OS_RELEASE_FILE=str(osv),
                       PATH="/usr/bin:/bin")
            # Portable: if Docker exists on the test machine this still fails
            # gracefully if the daemon is unavailable; skip if it is running.
            if subprocess.run(["sh", "-c", "command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1"],
                              capture_output=True).returncode == 0:
                self.skipTest("Host already has a working Docker daemon")
            run = subprocess.run([str(BUILDER), "--build"], env=env,
                                 capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertTrue("Missing build tool: docker" in run.stderr or
                            "Docker is unavailable" in run.stderr)

    def test_shell_syntax(self):
        scripts = [BUILDER, ROOT / "installer/packages/nexus-welcome/build-deb.sh", ROOT / "installer/hooks/0950-nexus-enable.hook.chroot"]
        for script in scripts:
            subprocess.run(["bash", "-n", str(script)], check=True)


if __name__ == "__main__":
    unittest.main()
