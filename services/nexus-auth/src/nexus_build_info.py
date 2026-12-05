"""Observe the installed Debian package version, independently of Nexus Core."""
import re
import subprocess

PACKAGES = ("nexus-suite", "nexus-web")
VERSION = re.compile(r"[0-9][A-Za-z0-9.+:~_-]{0,95}\Z")
SOURCE = "dpkg_database"


def installed_version(package, run=subprocess.run):
    if package not in PACKAGES:
        raise ValueError("Package is not allowlisted")
    try:
        response = run(["/usr/bin/dpkg-query", "-W",
                        "-f=${Status}\t${Version}\n", package],
                       capture_output=True, text=True, check=False, timeout=1,
                       env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"})
        if response.returncode:
            return None
        fields = response.stdout.strip().split("\t")
        if len(fields) != 2 or fields[0].split()[1:] != ["ok", "installed"]:
            return None
        return fields[1] if VERSION.fullmatch(fields[1]) else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def report(run=subprocess.run):
    for package in PACKAGES:
        version = installed_version(package, run)
        if version is not None:
            return {"status": "installed", "source": SOURCE,
                    "package": package, "version": version}
    return {"status": "unavailable", "source": SOURCE, "package": None, "version": None}
