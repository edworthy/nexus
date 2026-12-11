"""Certificate-pinned redemption of short-lived Nexus Linux setup codes."""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import json
import re
import ssl
from urllib.parse import urlsplit

from client_core import ClientError, cli_path, command
from client_pair import (PairError, apply_pairing, parse_status,
                         validate_pair_request)
from client_update import ClientUpdateError, save_update_source
from tray_config import validate_console_url

PREFIX = "NEXUS-SETUP-1:"
MAX_CODE = 4096
MAX_REPLY = 8192
FINGERPRINT = re.compile(r"(?:[A-Fa-f0-9]{2}:){31}[A-Fa-f0-9]{2}\Z")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}\Z")
CLIENT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise PairError("Setup code contains duplicate fields.")
        result[key] = value
    return result


def parse_setup_code(value: object) -> dict[str, object]:
    """Decode only the public enrollment metadata and the one-use bearer code."""
    if (not isinstance(value, str) or len(value) > MAX_CODE or
            value != value.strip() or not value.startswith(PREFIX)):
        raise PairError("Paste a complete setup code created in the Nexus console.")
    encoded = value[len(PREFIX):]
    if not encoded or not re.fullmatch(r"[A-Za-z0-9_-]+", encoded):
        raise PairError("Setup code format is invalid.")
    try:
        raw = base64.b64decode(encoded + "=" * (-len(encoded) % 4),
                               altchars=b"-_", validate=True)
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except (ValueError, UnicodeError, json.JSONDecodeError) as exc:
        raise PairError("Setup code could not be read.") from exc
    expected = {"schema", "nexus_url", "tls_fingerprint", "token", "client_name",
                "urbackup_server", "urbackup_port", "expires_epoch"}
    if not isinstance(data, dict) or set(data) != expected or data.get("schema") != 1:
        raise PairError("Setup code has unexpected fields.")
    try:
        nexus_url = validate_console_url(data["nexus_url"])
        host = urlsplit(nexus_url).hostname
    except (ValueError, TypeError) as exc:
        raise PairError("Setup code has an invalid Nexus address.") from exc
    if (not host or not isinstance(data["tls_fingerprint"], str) or
            not FINGERPRINT.fullmatch(data["tls_fingerprint"]) or
            not isinstance(data["token"], str) or not TOKEN.fullmatch(data["token"]) or
            not isinstance(data["client_name"], str) or
            not CLIENT_NAME.fullmatch(data["client_name"]) or
            type(data["urbackup_port"]) is not int or
            not 1024 <= data["urbackup_port"] <= 65535 or
            data["urbackup_port"] == 55414 or
            type(data["expires_epoch"]) is not int or data["expires_epoch"] <= 0):
        raise PairError("Setup code contains invalid connection details.")
    try:
        server = validate_pair_request({
            "server": data["urbackup_server"], "port": data["urbackup_port"],
            "client_name": data["client_name"], "auth_key": "temporaryplaceholder",
        }).server
    except PairError as exc:
        # The placeholder is used only to share the existing host/port/name
        # validators; it is never sent to Nexus or to UrBackup.
        if "authentication key" in str(exc).lower():
            raise PairError("Setup code contains an invalid UrBackup server.") from exc
        raise
    return {**data, "nexus_url": nexus_url,
            "tls_fingerprint": data["tls_fingerprint"].upper(),
            "urbackup_server": server}


def _preflight_local_client(*, cli: str | None = None, runner=command) -> str:
    executable = cli or cli_path()
    if executable is None or executable not in (
            "/usr/local/bin/urbackupclientctl", "/usr/bin/urbackupclientctl",
            "/usr/local/sbin/urbackupclientctl", "/usr/sbin/urbackupclientctl"):
        raise PairError("Install the official UrBackup Linux client first, then refresh this window.")
    try:
        before = runner(executable, ("status",))
        if before.returncode != 0:
            raise PairError("UrBackup status could not be checked before setup.")
        status = parse_status(before.stdout)
    except ClientError as exc:
        raise PairError("UrBackup status is unavailable before setup.") from exc
    if status["internet_connected"] is True or status["servers"]:
        raise PairError("A server is already reported. Existing client setup was not replaced.")
    if status["internet_status"] not in ("no_server", "wait_local"):
        raise PairError("UrBackup already has a connection configuration or an unknown state.")
    return executable


def _redeem(bundle: dict[str, object], *, connection_factory=http.client.HTTPSConnection) -> dict:
    parts = urlsplit(str(bundle["nexus_url"]))
    host = parts.hostname
    port = parts.port or 443
    if not host or parts.path not in ("", "/") or parts.query or parts.fragment:
        raise PairError("Nexus setup address is invalid.")
    connection = None
    try:
        context = ssl._create_unverified_context()
        connection = connection_factory(host, port, timeout=8, context=context)
        connection.connect()
        if connection.sock is None:
            raise PairError("Nexus HTTPS connection could not be checked.")
        certificate = connection.sock.getpeercert(binary_form=True)
        actual = hashlib.sha256(certificate).digest()
        expected = bytes.fromhex(str(bundle["tls_fingerprint"]).replace(":", ""))
        if not hmac.compare_digest(actual, expected):
            raise PairError("Nexus certificate fingerprint does not match the setup code.")
        body = json.dumps({"token": bundle["token"]}, separators=(",", ":")).encode("utf-8")
        connection.request("POST", "/api/v1/client-setup/redeem", body=body,
                           headers={"Content-Type": "application/json",
                                    "Accept": "application/json",
                                    "Cache-Control": "no-store",
                                    "Connection": "close"})
        response = connection.getresponse()
        raw = response.read(MAX_REPLY + 1)
        if len(raw) > MAX_REPLY:
            raise PairError("Nexus enrollment response was too large.")
        if response.status != 200:
            messages = {
                403: "The UrBackup enrollment session expired or was refused.",
                410: "This setup code has expired or was already used. Create a new code in Nexus.",
                429: "Too many setup-code attempts. Wait before trying again.",
                503: "Nexus could not create the UrBackup client. Check the UrBackup account permissions and service.",
            }
            raise PairError(messages.get(response.status,
                "Nexus could not complete client enrollment. Create a new setup code if this attempt timed out."))
        try:
            result = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
        except (ValueError, UnicodeError, json.JSONDecodeError) as exc:
            raise PairError("Nexus returned an invalid enrollment response.") from exc
        expected_fields = {"api_version", "source", "nexus_url", "tls_fingerprint",
                           "client_name", "urbackup_server",
                           "urbackup_port", "auth_key", "credentials_stored",
                           "server_identity_independently_verified", "backup_completed",
                           "restore_verified"}
        if (not isinstance(result, dict) or set(result) != expected_fields or
                result.get("api_version") != "v1" or
                result.get("source") != "urbackup_one_time_client_enrollment" or
                result.get("credentials_stored") is not False or
                result.get("server_identity_independently_verified") is not False or
                result.get("backup_completed") is not False or
                result.get("restore_verified") is not False):
            raise PairError("Nexus enrollment response has unexpected fields.")
        for field in ("client_name", "urbackup_server", "urbackup_port"):
            if result.get(field) != bundle[field]:
                raise PairError("The returned setup does not match the reviewed setup code.")
        if (result.get("nexus_url") != bundle["nexus_url"] or
                result.get("tls_fingerprint", "").upper() != bundle["tls_fingerprint"]):
            raise PairError("The Nexus server identity does not match the setup code.")
        return result
    except PairError:
        raise
    except (OSError, TimeoutError, ssl.SSLError, http.client.HTTPException,
            ValueError, TypeError) as exc:
        raise PairError("Nexus could not be reached securely. Check its address and VPN/network path.") from exc
    finally:
        if connection is not None:
            connection.close()


def enroll_and_pair(code: str, *, cli: str | None = None, runner=command,
                    connection_factory=http.client.HTTPSConnection) -> dict[str, object]:
    """Redeem one server-issued code and apply it after local PolicyKit approval."""
    bundle = parse_setup_code(code)
    executable = _preflight_local_client(cli=cli, runner=runner)
    result = _redeem(bundle, connection_factory=connection_factory)
    request = validate_pair_request({
        "server": result["urbackup_server"], "port": result["urbackup_port"],
        "client_name": result["client_name"], "auth_key": result["auth_key"],
    })
    # The upstream CLI's set-settings interface briefly places the key in its
    # child argv. It is not displayed, saved by Nexus or included in this result.
    outcome = apply_pairing(request, cli=executable, runner=runner)
    if outcome.get("status") in ("connection_reported", "settings_submitted_unverified"):
        try:
            save_update_source(bundle["nexus_url"], bundle["tls_fingerprint"])
            outcome["update_source_saved"] = True
        except ClientUpdateError:
            outcome["update_source_saved"] = False
    return outcome
