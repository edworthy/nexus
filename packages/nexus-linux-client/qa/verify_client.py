#!/usr/bin/env python3
"""Audit the standalone endpoint DEB without installing or starting it."""
import argparse
import re
from io import BytesIO
from pathlib import Path
import subprocess
import tarfile
import xml.etree.ElementTree as ET

REQUIRED = {
    "usr/lib/nexus-linux-client/client_core.py",
    "usr/lib/nexus-linux-client/client_pair.py",
    "usr/lib/nexus-linux-client/client_enrollment.py",
    "usr/lib/nexus-linux-client/client_update.py",
    "usr/lib/nexus-linux-client/folder_report.py",
    "usr/lib/nexus-linux-client/tray_config.py",
    "usr/lib/nexus-linux-client/client_tray.py",
    "usr/bin/nexus-client-tray",
    "usr/share/applications/org.nexus.LinuxClient.tray.desktop",
    "usr/lib/nexus-linux-client/client_gui.py",
    "usr/lib/nexus-linux-client/classic-glass.css",
    "usr/lib/nexus-linux-client/VERSION",
    "usr/lib/nexus-linux-client/client_presentation.py",
    "usr/lib/nexus-linux-client/add_folder.py",
    "usr/lib/nexus-linux-client/pair_server.py",
    "usr/lib/nexus-linux-client/update_client.py",
    "usr/bin/nexus-linux-client",
    "usr/share/applications/org.nexus.LinuxClient.desktop",
    "usr/share/polkit-1/actions/org.nexus.linux-client.policy",
    "usr/share/polkit-1/actions/org.nexus.linux-client.pair.policy",
    "usr/share/polkit-1/actions/org.nexus.linux-client.enroll.policy",
    "usr/share/polkit-1/actions/org.nexus.linux-client.update.policy",
    "etc/nexus-linux-client",
}


def output(*args: str) -> bytes:
    return subprocess.check_output(args)


def expected_deb() -> Path:
    """Resolve the DEB using this checkout's version manifest."""
    root = Path(__file__).resolve().parents[3]
    manifest = root / "installer/packaging/versions.env"
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if line.startswith("NEXUS_LINUX_CLIENT_VERSION="):
            version = line.partition("=")[2].strip()
            if not re.fullmatch(r"[0-9A-Za-z.+~:-]+", version):
                raise ValueError("Invalid Linux Client version in manifest")
            return root / "out/nexus-client" / f"nexus-linux-client_{version}_all.deb"
    raise ValueError("NEXUS_LINUX_CLIENT_VERSION missing from versions.env")


def verify(deb: Path) -> None:
    if not deb.is_file():
        raise FileNotFoundError(
            f"Linux Client DEB not found: {deb}\n"
            "Build it first with: bash packages/nexus-linux-client/build-deb.sh "
            "'$PWD/out/nexus-client'\n"
            "Or run: bash ./build-next-deb.sh --fast"
        )
    if output("dpkg-deb", "-f", str(deb), "Package").decode().strip() != "nexus-linux-client":
        raise ValueError("Not a Nexus Linux Client package")
    depends = output("dpkg-deb", "-f", str(deb), "Depends").decode()
    for requirement in ("python3-gi", "gir1.2-gtk-4.0", "pkexec"):
        if requirement not in depends:
            raise ValueError("Missing GUI/authorisation dependency: " + requirement)
    ctrl = tarfile.open(fileobj=BytesIO(output("dpkg-deb", "--ctrl-tarfile", str(deb))), mode="r:")
    if any(item.name.removeprefix("./") in ("postinst", "preinst", "prerm", "postrm") for item in ctrl):
        raise ValueError("Client package must not execute maintainer scripts")
    archive = tarfile.open(fileobj=BytesIO(output("dpkg-deb", "--fsys-tarfile", str(deb))), mode="r:")
    entries = {item.name.removeprefix("./").rstrip("/"): item for item in archive}
    if not REQUIRED.issubset(entries):
        raise ValueError("Missing client component: " + str(REQUIRED - entries.keys()))
    version_member = archive.extractfile(entries["usr/lib/nexus-linux-client/VERSION"])
    package_version = output("dpkg-deb", "-f", str(deb), "Version").decode("ascii").strip()
    if version_member is None or version_member.read().decode("ascii").strip() != package_version:
        raise ValueError("Client banner version must match Debian package Version")
    for name, item in entries.items():
        if not (item.isdir() or item.isfile()):
            raise ValueError("Unexpected symlink or special file: " + name)
        if item.mode & 0o6000:
            raise ValueError("Unexpected setuid/setgid file: " + name)
        if item.isfile() and item.mode & 0o022:
            raise ValueError("Writable package member: " + name)
    for filename in ("usr/lib/nexus-linux-client/add_folder.py", "usr/lib/nexus-linux-client/pair_server.py", "usr/lib/nexus-linux-client/update_client.py", "usr/bin/nexus-linux-client"):
        if entries[filename].mode & 0o111 != 0o111:
            raise ValueError("Missing executable mode: " + filename)
    xml_item = archive.extractfile(entries["usr/share/polkit-1/actions/org.nexus.linux-client.policy"])
    if xml_item is None:
        raise ValueError("Cannot read polkit policy")
    root = ET.fromstring(xml_item.read())
    action = root.find("./action[@id='org.nexus.linux-client.add-folder']")
    if action is None or action.findtext("./defaults/allow_active") != "auth_admin":
        raise ValueError("Local admin auth policy must be explicit per operation")
    if action.findtext("./defaults/allow_any") != "no" or action.findtext("./defaults/allow_inactive") != "no":
        raise ValueError("No inactive or unauthenticated authorisation")
    annotations = {a.get("key"): a.text for a in action.findall("annotate")}
    if annotations.get("org.freedesktop.policykit.exec.path") != "/usr/lib/nexus-linux-client/add_folder.py":
        raise ValueError("Policy not scoped to installed helper")
    if annotations.get("org.freedesktop.policykit.exec.argv1") != "--path":
        raise ValueError("Policy not scoped to folder-add operation")
    pairing = archive.extractfile(entries["usr/share/polkit-1/actions/org.nexus.linux-client.pair.policy"])
    if pairing is None:
        raise ValueError("Cannot read pairing policy")
    pairing_action = ET.fromstring(pairing.read()).find("./action[@id='org.nexus.linux-client.pair-server']")
    if pairing_action is None:
        raise ValueError("Missing pairing policy")
    if (pairing_action.findtext("./defaults/allow_active") != "auth_admin" or
            pairing_action.findtext("./defaults/allow_any") != "no" or
            pairing_action.findtext("./defaults/allow_inactive") != "no"):
        raise ValueError("Pairing requires local admin authorisation")
    pairing_annotations = {a.get("key"): a.text for a in pairing_action.findall("annotate")}
    if pairing_annotations.get("org.freedesktop.policykit.exec.path") != "/usr/lib/nexus-linux-client/pair_server.py":
        raise ValueError("Pairing policy not scoped to the local helper")
    if pairing_annotations.get("org.freedesktop.policykit.exec.argv1") != "--pair":
        raise ValueError("Pairing policy does not match the fixed operation")
    enrollment = archive.extractfile(entries["usr/share/polkit-1/actions/org.nexus.linux-client.enroll.policy"])
    if enrollment is None:
        raise ValueError("Cannot read enrollment policy")
    enrollment_action = ET.fromstring(enrollment.read()).find("./action[@id='org.nexus.linux-client.enroll-server']")
    if (enrollment_action is None or
            enrollment_action.findtext("./defaults/allow_active") != "auth_admin" or
            enrollment_action.findtext("./defaults/allow_any") != "no" or
            enrollment_action.findtext("./defaults/allow_inactive") != "no"):
        raise ValueError("Enrollment requires active-session administrator authorisation")
    enrollment_annotations = {a.get("key"): a.text for a in enrollment_action.findall("annotate")}
    if (enrollment_annotations.get("org.freedesktop.policykit.exec.path") != "/usr/lib/nexus-linux-client/pair_server.py" or
            enrollment_annotations.get("org.freedesktop.policykit.exec.argv1") != "--enroll"):
        raise ValueError("Enrollment policy must be scoped to the fixed local helper operation")
    update_policy = archive.extractfile(entries["usr/share/polkit-1/actions/org.nexus.linux-client.update.policy"])
    if update_policy is None:
        raise ValueError("Cannot read client update policy")
    update_root = ET.fromstring(update_policy.read())
    for action_id, operation in (
            ("org.nexus.linux-client.trust-update-server", "--trust"),
            ("org.nexus.linux-client.install-update", "--install")):
        action = update_root.find(f"./action[@id='{action_id}']")
        if (action is None or action.findtext("./defaults/allow_active") != "auth_admin" or
                action.findtext("./defaults/allow_any") != "no" or
                action.findtext("./defaults/allow_inactive") != "no"):
            raise ValueError("Update trust/install must require active-session administrator approval")
        annotations = {a.get("key"): a.text for a in action.findall("annotate")}
        if (annotations.get("org.freedesktop.policykit.exec.path") != "/usr/lib/nexus-linux-client/update_client.py" or
                annotations.get("org.freedesktop.policykit.exec.argv1") != operation):
            raise ValueError("Update PolicyKit action is not scoped to its fixed helper operation")
    client_update = archive.extractfile(entries["usr/lib/nexus-linux-client/client_update.py"])
    update_helper = archive.extractfile(entries["usr/lib/nexus-linux-client/update_client.py"])
    if client_update is None or update_helper is None:
        raise ValueError("Cannot audit server-backed update files")
    update_text = client_update.read().decode("utf-8")
    update_helper_text = update_helper.read().decode("utf-8")
    if ("/etc/nexus-linux-client/update-source.json" not in update_text or
            "hmac.compare_digest(actual, expected)" not in update_text or
            "nexus-linux-client.deb.sha256" not in update_text or
            "/downloads/nexus-linux-client.deb" not in update_text or
            "dpkg-deb" not in update_text or "--install" not in update_helper_text or
            "--trust" not in update_helper_text):
        raise ValueError("Pinned HTTPS download, checksum verification or bounded update helper is missing")
    if entries["etc/nexus-linux-client"].mode & 0o777 != 0o755:
        raise ValueError("Client update-source directory permissions must be root-managed and non-writable")
    gui = archive.extractfile(entries["usr/lib/nexus-linux-client/client_gui.py"])
    helper = archive.extractfile(entries["usr/lib/nexus-linux-client/pair_server.py"])
    enroll_module = archive.extractfile(entries["usr/lib/nexus-linux-client/client_enrollment.py"])
    if gui is None or helper is None or enroll_module is None:
        raise ValueError("Cannot audit Linux client enrollment files")
    gui_text = gui.read().decode("utf-8")
    helper_text = helper.read().decode("utf-8")
    enrollment_text = enroll_module.read().decode("utf-8")
    if ("https://www.urbackup.org/download.html" not in gui_text or
            "Set up and connect" not in gui_text or "['--enroll']" not in helper_text or
            "enroll_and_pair" not in helper_text or
            "hmac.compare_digest(actual, expected)" not in enrollment_text or
            "/api/v1/client-setup/redeem" not in enrollment_text):
        raise ValueError("Guided, pinned server enrollment flow is incomplete")
    print("Nexus Client package audit passed: GTK4 + bounded folder, pairing, pinned enrollment and server-update PolicyKit helpers")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("deb", nargs="?", type=Path,
                    help="Defaults to the DEB version declared in this checkout")
    args = ap.parse_args()
    try:
        verify(args.deb if args.deb is not None else expected_deb())
    except (FileNotFoundError, ValueError) as exc:
        ap.exit(2, f"Package verification failed: {exc}\n")


if __name__ == "__main__":
    main()
