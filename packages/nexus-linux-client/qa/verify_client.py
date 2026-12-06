#!/usr/bin/env python3
"""Audit the standalone endpoint DEB without installing or starting it."""
import argparse
from io import BytesIO
from pathlib import Path
import subprocess
import tarfile
import xml.etree.ElementTree as ET

REQUIRED = {
    "usr/lib/nexus-linux-client/client_core.py",
    "usr/lib/nexus-linux-client/client_gui.py",
    "usr/lib/nexus-linux-client/add_folder.py",
    "usr/bin/nexus-linux-client",
    "usr/share/applications/org.nexus.LinuxClient.desktop",
    "usr/share/polkit-1/actions/org.nexus.linux-client.policy",
}


def output(*args: str) -> bytes:
    return subprocess.check_output(args)


def verify(deb: Path) -> None:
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
    for name, item in entries.items():
        if not (item.isdir() or item.isfile()):
            raise ValueError("Unexpected symlink or special file: " + name)
        if item.mode & 0o6000:
            raise ValueError("Unexpected setuid/setgid file: " + name)
        if item.isfile() and item.mode & 0o022:
            raise ValueError("Writable package member: " + name)
    for filename in ("usr/lib/nexus-linux-client/add_folder.py", "usr/bin/nexus-linux-client"):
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
    print("Nexus Client package audit passed: local GTK4 UI + bounded authenticated helper")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("deb", type=Path)
    args = ap.parse_args()
    verify(args.deb)


if __name__ == "__main__":
    main()
