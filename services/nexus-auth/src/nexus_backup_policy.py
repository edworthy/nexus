"""Owner-confirmed, selected-client UrBackup scheduling; no folder/disk changes.

Scope: one authenticated UrBackup client_settings session on fixed loopback.
All optional file/image intervals are predetermined and bounded, never raw
user values. The server must echo saved values in a fresh settings read.
This is NOT proof that a client, backup repository, folder or recovery works.
"""
from __future__ import annotations

import time

SCHEDULE_SECONDS = {
    # file incremental/full, image incremental/full
    "standard": (18000, 2592000, 604800, 5184000),
    "daily": (86400, 1209600, 604800, 2592000),
    "frequent": (3600, 604800, 86400, 2592000),
}
ALLOWED_MODES = ("files", "windows_image", "both")

def _settings_values(mode: str, schedule: str) -> dict[str, str]:
    if mode not in ALLOWED_MODES or schedule not in SCHEDULE_SECONDS:
        raise ValueError("Invalid backup setup option")
    fi, ff, ii, im = SCHEDULE_SECONDS[schedule]
    settings = {}
    if mode in ("files", "both"):
        settings.update(update_freq_incr=str(fi), update_freq_full=str(ff))
    if mode in ("windows_image", "both"):
        settings.update(update_freq_image_incr=str(ii),
                        update_freq_image_full=str(im),
                        image_letters="C")
    return settings


def _verify_settings(payload: object, client_id: int,
                     client_name: str, expected: dict[str, str] | None) -> bool:
    if not isinstance(payload, dict):
        return False
    settings = payload.get("settings")
    if (payload.get("sa") != "clientsettings" or
            not isinstance(settings, dict) or
            type(settings.get("clientid")) is not int or
            settings["clientid"] != client_id or
            settings.get("clientname") != client_name):
        return False
    if expected is None:
        return True
    for key, value in expected.items():
        field = settings.get(key)
        if (not isinstance(field, dict) or
                str(field.get("value")) != value):
            return False
    return True


def save_client_schedule(
    username: str, password: str, client_id: int, client_name: str,
    client_os: str, backup_mode: str, schedule: str, confirmation: str,
    *, provider, api=None, clock=time.time,
) -> dict:
    """Save one client-scoped policy, then verify echoed settings.

    A policy update cannot install a client, choose live source folders,
    verify global image enablement, or establish a finished backup.
    """
    ClientStatusError = provider.ClientStatusError
    api = provider._api if api is None else api
    if (type(client_id) is not int or not 0 < client_id <= 2147483647 or
            not isinstance(client_name, str) or not 1 <= len(client_name) <= 100 or
            client_os not in ("windows", "linux") or
            (client_os == "linux" and backup_mode != "files") or
            confirmation != ("CONFIGURE LINUX FILE BACKUPS" if client_os == "linux"
                             else "CONFIGURE WINDOWS BACKUPS")):
        raise ClientStatusError("Explicit client, platform and authorisation required")
    fields = _settings_values(backup_mode, schedule)
    ses = provider._login_session(username, password, api)
    observed = int(clock())
    clients = provider._clients(api("status", {"ses": ses}), observed)
    matched = [row for row in clients
               if row["id"] == client_id and row["name"] == client_name]
    if len(matched) != 1 or matched[0]["online"] is not True:
        raise ClientStatusError("Selected client is missing or offline")
    base = {"ses": ses, "sa": "clientsettings", "t_clientid": str(client_id)}
    prior = api("settings", base)
    if not _verify_settings(prior, client_id, client_name, None):
        raise ClientStatusError("Selected client settings could not be verified")
    response = api("settings",
                   {**base, "sa": "clientsettings_save", **fields}, method="POST")
    # A failure after sending the request is an unknown outcome: never
    # automatically repeat or claim success.
    if not isinstance(response, dict) or response.get("saved_ok") is not True:
        raise ClientStatusError("UrBackup scheduling acknowledgement unavailable")
    after = api("settings", base)
    if not _verify_settings(after, client_id, client_name, fields):
        raise ClientStatusError("UrBackup policy readback could not be verified")
    return {
        "api_version": "v1",
        "source": "urbackup_client_settings_readback",
        "scope": "one_selected_client_schedule",
        "data_simulated": False,
        "client_id": client_id,
        "client_name": client_name,
        "client_os": client_os,
        "backup_mode": backup_mode,
        "schedule": schedule,
        "policy_saved": True,
        "policy_readback_verified": True,
        "client_os_verified": False,
        "client_backup_folders_verified": False,
        "global_image_enabled_verified": False,
        "automatic_backups_active": False,
        "backup_repository_verified": False,
        "backup_completed": False,
        "restore_verified": False,
        "credentials_stored": False,
        "note": "Schedule settings saved and read back for one client; effective client folders, backup execution and restore remain unverified.",
    }
