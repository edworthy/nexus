"""Read-only, deliberately cautious UI labels for the local UrBackup client.

The Linux Client must never imply a successful backup or verified restore from
client discovery or a reported transport connection alone.
"""
from dataclasses import dataclass

from client_core import ClientSnapshot


@dataclass(frozen=True)
class ConnectionPresentation:
    text: str
    style: str


def connection_presentation(snapshot: ClientSnapshot) -> ConnectionPresentation:
    if not snapshot.installed:
        return ConnectionPresentation("UrBackup not installed", "warning")
    if not snapshot.backend_readable or snapshot.reported_servers is None:
        return ConnectionPresentation("Connection status unknown", "unknown")
    if snapshot.reported_servers == 0:
        if snapshot.connected_reported:
            return ConnectionPresentation("Internet link reported; no server listed", "unknown")
        return ConnectionPresentation("No backup server reported", "warning")
    if snapshot.connected_reported and snapshot.internet_status == "connected":
        return ConnectionPresentation("Server connection reported", "reported")
    return ConnectionPresentation("Server listed; connection unverified", "unknown")
