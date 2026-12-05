#!/usr/bin/env bash
# Run from a separate Linux test client. Password is prompted by smbclient.
set -euo pipefail
if (( $# != 4 )); then
  echo 'Usage: linux-smoke.sh <private-LAN-IP> <share> <user> <ro|rw>' >&2
  exit 2
fi
host="$1"; share="$2"; user="$3"; mode="$4"
[[ "$host" =~ ^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)[0-9.]+$ ]] || { echo 'Private-LAN IPv4 only' >&2; exit 2; }
[[ "$share" =~ ^[A-Za-z][A-Za-z0-9_-]{2,31}$ ]] || exit 2
[[ "$user" =~ ^[a-z][a-z0-9_-]{2,31}$ ]] || exit 2
[[ "$mode" == ro || "$mode" == rw ]] || exit 2
command -v smbclient >/dev/null || { echo 'Install smbclient first' >&2; exit 2; }
endpoint="//$host/$share"
echo "[1/3] Verify SMB3 authenticated file listing (password prompt)"
smbclient "$endpoint" -m SMB3 -U "$user" -c 'ls'
echo "[2/3] Ensure guest with NO password cannot read share"
guest_log="$(mktemp)"
trap 'rm -f "$guest_log"' EXIT
if smbclient "$endpoint" -m SMB3 -N -U guest -c 'ls' >"$guest_log" 2>&1; then
  echo 'FAIL: guest connection unexpectedly succeeded' >&2
  exit 1
fi
echo 'Guest access rejected'
echo "[3/3] Verify write policy using a uniquely named disposable file"
tmp="$(mktemp)"
result="$(mktemp)"
trap 'rm -f "$guest_log" "$tmp" "$tmp.download" "$result"' EXIT
printf 'Nexus SMB temporary QA only\n' > "$tmp"
name="nexus_qa_$(date +%s)_$$.txt"
# smbclient may return 0 even when one command failed: inspect the response.
if [[ "$mode" == rw ]]; then
  smbclient "$endpoint" -m SMB3 -U "$user" -c "put $tmp $name; get $name $tmp.download; del $name" >"$result" 2>&1
  grep -qiE 'putting file' "$result" || { echo 'FAIL: upload did not succeed' >&2; exit 1; }
  cmp "$tmp" "$tmp.download" || { echo 'FAIL: readback contents differ' >&2; exit 1; }
  echo 'Authenticated write/readback/delete passed'
else
  smbclient "$endpoint" -m SMB3 -U "$user" -c "put $tmp $name" >"$result" 2>&1 || true
  if grep -qiE 'putting file' "$result"; then
    echo 'FAIL: read-only share accepted a write' >&2
    exit 1
  fi
  grep -qiE 'NT_STATUS_ACCESS_DENIED|ACCESS_DENIED|permission denied' "$result" ||
    { echo 'INCONCLUSIVE: no positive access-denied proof' >&2; exit 2; }
  echo 'Read-only write denial passed'
fi
echo 'PASS: Linux SMB client test completed; save redacted logs and repeat after reboot'
